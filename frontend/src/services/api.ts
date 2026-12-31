import type {
  AuditLogItem,
  ChatResponse,
  ConversationItem,
  DataQualityReport,
  ExcelImportRecord,
  ExcelPreviewResponse,
  FeedbackSummary,
  MessageItem,
  ModelTier,
  PendingAuthorMatch,
  ProductionMetrics,
  ReportBundle,
  SourceSnapshot,
  SourcesSummary,
  TokenResponse,
  UserProfile,
} from "@/types/api";

export interface EmbeddingIndexStatus {
  model: string;
  total_publications: number;
  indexed_publications: number;
  coverage_pct: number;
  newly_indexed?: number;
  skipped_up_to_date?: number;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  // Autenticação via cookie HttpOnly emitido pelo backend (sem exposição de JWT ao JavaScript)
  const res = await fetch(path, { ...init, headers, credentials: "include" });
  if (!res.ok) {
    let detail = `Erro HTTP ${res.status}`;
    try {
      const payload = (await res.json()) as { detail?: string };
      if (payload.detail) detail = payload.detail;
    } catch {
      // ignora payload não-JSON
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  login(username: string, password: string): Promise<TokenResponse> {
    return request<TokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
  },

  logout(): Promise<{ status: string }> {
    return request<{ status: string }>("/api/v1/auth/logout", {
      method: "POST",
    });
  },

  me(): Promise<UserProfile> {
    return request<UserProfile>("/api/v1/auth/me");
  },

  sendChatMessage(
    message: string,
    conversationId?: string | null,
    modelTier: ModelTier = "fast",
  ): Promise<ChatResponse> {
    return request<ChatResponse>("/api/v1/chat", {
      method: "POST",
      body: JSON.stringify({
        message,
        conversation_id: conversationId ?? null,
        model_tier: modelTier,
      }),
    });
  },

  async sendChatMessageStream(
    message: string,
    conversationId: string | null | undefined,
    handlers: {
      onStage?: (payload: { stage: string; label: string }) => void;
      onMeta?: (payload: {
        conversation_id: string;
        plan: string[];
        tool_calls: Record<string, unknown>[];
        sources: ChatResponse["sources"];
        report_bundle: ChatResponse["report_bundle"];
        analytics_summary: ChatResponse["analytics_summary"];
      }) => void;
      onDelta?: (payload: { text: string }) => void;
      onThought?: (payload: { text: string }) => void;
      onDone?: (payload: {
        conversation_id: string;
        message_id: string;
        answer: string;
        needs_clarification: boolean;
        elapsed_seconds?: number;
        thinking_text?: string | null;
      }) => void;
    },
    modelTier: ModelTier = "fast",
    signal?: AbortSignal,
  ): Promise<void> {
    const res = await fetch("/api/v1/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      credentials: "include",
      signal,
      body: JSON.stringify({
        message,
        conversation_id: conversationId ?? null,
        model_tier: modelTier,
      }),
    });
    if (!res.ok || !res.body) {
      let detail = `Erro HTTP ${res.status}`;
      try {
        const payload = (await res.json()) as { detail?: string };
        if (payload.detail) detail = payload.detail;
      } catch {
        // ignora payload não-JSON
      }
      throw new ApiError(res.status, detail);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    const dispatchBlock = (rawBlock: string) => {
      const lines = rawBlock.split(/\r?\n/);
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length === 0) return;
      try {
        const parsed = JSON.parse(dataLines.join("\n"));
        if (eventName === "stage") handlers.onStage?.(parsed);
        else if (eventName === "meta") handlers.onMeta?.(parsed);
        else if (eventName === "thought") handlers.onThought?.(parsed);
        else if (eventName === "delta") handlers.onDelta?.(parsed);
        else if (eventName === "done") handlers.onDone?.(parsed);
      } catch {
        // ignora evento malformado
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() ?? "";
      for (const block of blocks) {
        if (block.trim()) dispatchBlock(block);
      }
    }
    if (buffer.trim()) {
      dispatchBlock(buffer);
    }
  },

  listConversations(includeArchived = false): Promise<ConversationItem[]> {
    const query = includeArchived ? "?include_archived=true" : "";
    return request<ConversationItem[]>(`/api/v1/conversations${query}`);
  },

  listMessages(conversationId: string): Promise<MessageItem[]> {
    return request<MessageItem[]>(`/api/v1/conversations/${conversationId}/messages`);
  },

  updateConversation(
    conversationId: string,
    payload: { title?: string; is_pinned?: boolean; is_archived?: boolean },
  ): Promise<ConversationItem> {
    return request<ConversationItem>(`/api/v1/conversations/${conversationId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  deleteConversation(
    conversationId: string,
  ): Promise<{ status: string; conversation_id: string }> {
    return request<{ status: string; conversation_id: string }>(
      `/api/v1/conversations/${conversationId}`,
      { method: "DELETE" },
    );
  },

  listReports(): Promise<ReportBundle[]> {
    return request<ReportBundle[]>("/api/v1/reports");
  },

  async downloadReport(url: string, fallbackFilename: string): Promise<void> {
    const res = await fetch(url, { credentials: "include" });
    if (!res.ok) {
      throw new ApiError(res.status, "Não foi possível descarregar o relatório.");
    }
    const blob = await res.blob();
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = fallbackFilename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(objectUrl);
  },

  syncPortal(nocache = false): Promise<SourceSnapshot> {
    return request<SourceSnapshot>("/api/v1/sync/portal", {
      method: "POST",
      body: JSON.stringify({ nocache }),
    });
  },

  listSnapshots(): Promise<SourceSnapshot[]> {
    return request<SourceSnapshot[]>("/api/v1/sync/snapshots?limit=20");
  },

  getEmbeddingsStatus(): Promise<EmbeddingIndexStatus> {
    return request<EmbeddingIndexStatus>("/api/v1/sync/embeddings/status");
  },

  rebuildEmbeddings(force = false): Promise<EmbeddingIndexStatus> {
    return request<EmbeddingIndexStatus>(`/api/v1/sync/embeddings?force=${force}`, {
      method: "POST",
    });
  },

  previewExcel(file: File, sheetName?: string): Promise<ExcelPreviewResponse> {
    const form = new FormData();
    form.append("file", file);
    const query = sheetName ? `?sheet_name=${encodeURIComponent(sheetName)}` : "";
    return request<ExcelPreviewResponse>(`/api/v1/imports/excel/preview${query}`, {
      method: "POST",
      body: form,
    });
  },

  importExcel(file: File, sheetName?: string): Promise<ExcelImportRecord> {
    const form = new FormData();
    form.append("file", file);
    const query = sheetName ? `?sheet_name=${encodeURIComponent(sheetName)}` : "";
    return request<ExcelImportRecord>(`/api/v1/imports/excel${query}`, {
      method: "POST",
      body: form,
    });
  },

  listExcelImports(): Promise<ExcelImportRecord[]> {
    return request<ExcelImportRecord[]>("/api/v1/imports/excel?limit=20");
  },

  listAuditLogs(): Promise<AuditLogItem[]> {
    return request<AuditLogItem[]>("/api/v1/audit/logs?limit=100");
  },

  listUsers(): Promise<UserProfile[]> {
    return request<UserProfile[]>("/api/v1/users");
  },

  createUser(payload: {
    email: string;
    full_name: string;
    password: string;
    role: string;
  }): Promise<UserProfile> {
    return request<UserProfile>("/api/v1/users", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateUser(
    userId: string,
    payload: { role?: string; is_active?: boolean }
  ): Promise<UserProfile> {
    return request<UserProfile>(`/api/v1/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  listPendingAuthorMatches(): Promise<PendingAuthorMatch[]> {
    return request<PendingAuthorMatch[]>("/api/v1/review/author-matches");
  },

  decideAuthorMatch(
    authorshipId: string,
    action: "approve" | "reject",
    researcherId?: string | null
  ): Promise<Record<string, unknown>> {
    return request<Record<string, unknown>>(`/api/v1/review/author-matches/${authorshipId}`, {
      method: "POST",
      body: JSON.stringify({ action, researcher_id: researcherId ?? null }),
    });
  },

  submitMessageFeedback(
    messageId: string,
    rating: "up" | "down",
    reason?: string
  ): Promise<MessageItem> {
    return request<MessageItem>(`/api/v1/messages/${messageId}/feedback`, {
      method: "POST",
      body: JSON.stringify({ rating, reason: reason?.trim() || null }),
    });
  },

  getSourcesSummary(): Promise<SourcesSummary> {
    return request<SourcesSummary>("/api/v1/sources/summary");
  },

  getDataQuality(): Promise<DataQualityReport> {
    return request<DataQualityReport>("/api/v1/data/quality");
  },

  getProductionMetrics(): Promise<ProductionMetrics> {
    return request<ProductionMetrics>("/api/v1/metrics/production");
  },

  getFeedbackSummary(): Promise<FeedbackSummary> {
    return request<FeedbackSummary>("/api/v1/feedback/summary");
  },

  searchConversations(
    query: string,
  ): Promise<
    Array<{
      id: string;
      title: string;
      is_pinned: boolean;
      is_archived: boolean;
      updated_at: string | null;
      match_source: "title" | "message";
      snippet: string | null;
    }>
  > {
    return request(`/api/v1/conversations/search?q=${encodeURIComponent(query)}&limit=25`);
  },
};
