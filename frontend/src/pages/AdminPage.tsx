import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileSpreadsheet,
  RefreshCw,
  ShieldAlert,
  Upload,
} from "lucide-react";

import { ApiError, api, type EmbeddingIndexStatus } from "@/services/api";
import type {
  AuditLogItem,
  DataQualityReport,
  ExcelImportRecord,
  ExcelPreviewResponse,
  FeedbackSummary,
  PendingAuthorMatch,
  ProductionMetrics,
  SourceSnapshot,
  UserProfile,
} from "@/types/api";

interface AdminPageProps {
  user: UserProfile;
  mode: "admin" | "audit";
}

export function AdminPage({ user, mode }: AdminPageProps) {
  const isAdmin = user.role === "admin";
  const [snapshots, setSnapshots] = useState<SourceSnapshot[]>([]);
  const [imports, setImports] = useState<ExcelImportRecord[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [usersList, setUsersList] = useState<UserProfile[]>([]);
  const [pendingMatches, setPendingMatches] = useState<PendingAuthorMatch[]>([]);
  const [selectedCandidates, setSelectedCandidates] = useState<Record<string, string>>({});
  const [newUserEmail, setNewUserEmail] = useState("");
  const [newUserName, setNewUserName] = useState("");
  const [newUserPassword, setNewUserPassword] = useState("");
  const [newUserRole, setNewUserRole] = useState("faculty");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ExcelPreviewResponse | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [embeddingStatus, setEmbeddingStatus] = useState<EmbeddingIndexStatus | null>(null);
  const [dataQuality, setDataQuality] = useState<DataQualityReport | null>(null);
  const [prodMetrics, setProdMetrics] = useState<ProductionMetrics | null>(null);
  const [fbSummary, setFbSummary] = useState<FeedbackSummary | null>(null);

  const refreshData = useCallback(async () => {
    try {
      if (mode === "audit") {
        setAuditLogs(await api.listAuditLogs());
      } else {
        setSnapshots(await api.listSnapshots());
        if (isAdmin) {
          const [imp, usrs, pending, emb, dq, pm, fbs] = await Promise.all([
            api.listExcelImports(),
            api.listUsers(),
            api.listPendingAuthorMatches(),
            api.getEmbeddingsStatus(),
            api.getDataQuality().catch(() => null),
            api.getProductionMetrics().catch(() => null),
            api.getFeedbackSummary().catch(() => null),
          ]);
          setImports(imp);
          setUsersList(usrs);
          setPendingMatches(pending);
          setEmbeddingStatus(emb);
          setDataQuality(dq);
          setProdMetrics(pm);
          setFbSummary(fbs);
        }
      }
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof ApiError ? err.message : "Erro ao carregar dados.",
      });
    }
  }, [isAdmin, mode]);

  useEffect(() => {
    void refreshData();
  }, [refreshData]);

  const handlePortalSync = async (nocache: boolean) => {
    setBusy(nocache ? "sync-force" : "sync");
    setFeedback(null);
    try {
      const snap = await api.syncPortal(nocache);
      setFeedback({
        type: "ok",
        text: `Portal sincronizado (v${snap.source_version ?? "?"}): ${snap.record_count} registos (${snap.records_created} criados, ${snap.records_updated} atualizados, ${snap.records_removed} removidos).`,
      });
      await refreshData();
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof ApiError ? err.message : "Erro na sincronização do Portal.",
      });
    } finally {
      setBusy(null);
    }
  };

  const handleRebuildEmbeddings = async () => {
    setBusy("embeddings");
    setFeedback(null);
    try {
      const res = await api.rebuildEmbeddings(false);
      setEmbeddingStatus(res);
      setFeedback({
        type: "ok",
        text: `Índice semântico (${res.model}): ${res.indexed_publications}/${res.total_publications} publicações (${res.coverage_pct}%) — ${res.newly_indexed ?? 0} novas, ${res.skipped_up_to_date ?? 0} já atualizadas.`,
      });
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof ApiError ? err.message : "Erro ao indexar o índice semântico.",
      });
    } finally {
      setBusy(null);
    }
  };

  const handlePreviewExcel = async () => {
    if (!selectedFile) return;
    setBusy("preview");
    setFeedback(null);
    try {
      const res = await api.previewExcel(selectedFile);
      setPreview(res);
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof ApiError ? err.message : "Erro ao pré-visualizar Excel.",
      });
    } finally {
      setBusy(null);
    }
  };

  const handleConfirmImport = async () => {
    if (!selectedFile) return;
    setBusy("import");
    setFeedback(null);
    try {
      const res = await api.importExcel(selectedFile, preview?.selected_sheet);
      setFeedback({
        type: "ok",
        text: `Importação concluída (${res.filename}): ${res.created_rows} criados, ${res.updated_rows} atualizados, ${res.duplicate_count} duplicados sinalizados.`,
      });
      setPreview(null);
      setSelectedFile(null);
      await refreshData();
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof ApiError ? err.message : "Erro ao importar Excel.",
      });
    } finally {
      setBusy(null);
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy("create-user");
    setFeedback(null);
    try {
      await api.createUser({
        email: newUserEmail.trim(),
        full_name: newUserName.trim(),
        password: newUserPassword,
        role: newUserRole,
      });
      setNewUserEmail("");
      setNewUserName("");
      setNewUserPassword("");
      setFeedback({ type: "ok", text: "Utilizador criado com sucesso." });
      await refreshData();
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof ApiError ? err.message : "Erro ao criar utilizador.",
      });
    } finally {
      setBusy(null);
    }
  };

  const handleToggleUserActive = async (target: UserProfile) => {
    setBusy(`user-${target.id}`);
    setFeedback(null);
    try {
      await api.updateUser(target.id, { is_active: !target.is_active });
      await refreshData();
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof ApiError ? err.message : "Erro ao atualizar utilizador.",
      });
    } finally {
      setBusy(null);
    }
  };

  const handleAuthorDecision = async (
    item: PendingAuthorMatch,
    action: "approve" | "reject"
  ) => {
    const candidateId =
      selectedCandidates[item.authorship_id] || item.candidates[0]?.id || null;
    if (action === "approve" && !candidateId) return;
    setBusy(`match-${item.authorship_id}`);
    setFeedback(null);
    try {
      await api.decideAuthorMatch(item.authorship_id, action, candidateId);
      setFeedback({
        type: "ok",
        text:
          action === "approve"
            ? "Correspondência validada manualmente."
            : "Hipótese rejeitada e marcada sem correspondência.",
      });
      setPendingMatches((prev) => prev.filter((m) => m.authorship_id !== item.authorship_id));
      setDataQuality((prev) =>
        prev
          ? { ...prev, pending_author_matches: Math.max(0, prev.pending_author_matches - 1) }
          : prev,
      );
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof ApiError ? err.message : "Erro ao registar decisão.",
      });
    } finally {
      setBusy(null);
    }
  };

  const handleBulkApproveMatches = async () => {
    const approvable = pendingMatches
      .map((item) => ({
        item,
        candidateId: selectedCandidates[item.authorship_id] || item.candidates[0]?.id || null,
      }))
      .filter((entry): entry is { item: PendingAuthorMatch; candidateId: string } =>
        Boolean(entry.candidateId),
      );
    if (approvable.length === 0) return;
    setBusy("bulk-approve");
    setFeedback(null);
    try {
      for (const entry of approvable) {
        await api.decideAuthorMatch(entry.item.authorship_id, "approve", entry.candidateId);
      }
      setFeedback({
        type: "ok",
        text: `${approvable.length} correspondência(s) aprovada(s) em lote.`,
      });
      await refreshData();
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof ApiError ? err.message : "Erro ao aprovar correspondências em lote.",
      });
      await refreshData();
    } finally {
      setBusy(null);
    }
  };

  if (mode === "audit") {
    return (
      <div className="flex-1 overflow-y-auto p-6 max-w-5xl mx-auto w-full space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-white">
              Registo de Auditoria
            </h1>
            <p className="text-sm text-neutral-400 mt-1">
              Operações relevantes, acessos negados por RBAC e execuções do agente.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void refreshData()}
            className="px-3 py-1.5 rounded-lg bg-neutral-900 border border-neutral-800 text-xs text-neutral-300 hover:text-white flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Atualizar
          </button>
        </div>

        <div className="rounded-xl border border-neutral-800 bg-neutral-900/60 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-neutral-900 text-neutral-400 font-mono uppercase text-[10px]">
                <tr>
                  <th className="px-4 py-3">Data (UTC)</th>
                  <th className="px-4 py-3">Ação</th>
                  <th className="px-4 py-3">Perfil</th>
                  <th className="px-4 py-3">Estado</th>
                  <th className="px-4 py-3">Recurso</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-800/80">
                {auditLogs.map((log) => (
                  <tr key={log.id} className="hover:bg-neutral-900/80">
                    <td className="px-4 py-2.5 font-mono text-neutral-400 whitespace-nowrap">
                      {log.created_at.slice(0, 19).replace("T", " ")}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-neutral-200">{log.action}</td>
                    <td className="px-4 py-2.5 text-neutral-400">{log.user_role ?? "-"}</td>
                    <td className="px-4 py-2.5">
                      <span
                        className={
                          log.status === "denied"
                            ? "inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-red-950/80 border border-red-900 text-red-300 font-mono text-[10px]"
                            : "inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-950/60 border border-emerald-900/70 text-emerald-300 font-mono text-[10px]"
                        }
                      >
                        {log.status === "denied" && <ShieldAlert className="w-3 h-3" />}
                        {log.status}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-neutral-400 truncate max-w-xs">
                      {log.resource_type}
                      {log.resource_id ? ` · ${log.resource_id}` : ""}
                    </td>
                  </tr>
                ))}
                {auditLogs.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-neutral-500">
                      Sem registos de auditoria.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 max-w-5xl mx-auto w-full space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-white">
          Fontes de Dados & Administração
        </h1>
        <p className="text-sm text-neutral-400 mt-1">
          Sincronização da API do Portal Científico e importação validada de Excel de docentes.
        </p>
      </div>

      {feedback && (
        <div
          className={
            feedback.type === "ok"
              ? "rounded-xl border border-emerald-900/70 bg-emerald-950/40 px-4 py-3 text-xs text-emerald-200 flex items-center gap-2"
              : "rounded-xl border border-red-900/70 bg-red-950/40 px-4 py-3 text-xs text-red-200 flex items-center gap-2"
          }
        >
          {feedback.type === "ok" ? (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          ) : (
            <AlertTriangle className="w-4 h-4 shrink-0" />
          )}
          {feedback.text}
        </div>
      )}

      {isAdmin && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Card 1: Portal Científico */}
          <div className="rounded-2xl bg-neutral-900 border border-neutral-800 p-5 space-y-4">
            <div>
              <h2 className="text-sm font-semibold text-white">Portal Científico do ISLA (API)</h2>
              <p className="text-xs text-neutral-400 mt-1">
                Consulta <code className="font-mono text-emerald-400">GET /api/powerbi/publications</code>{" "}
                no backend com cache de 24h. O token Bearer nunca é exposto ao navegador.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => void handlePortalSync(false)}
                className="px-3.5 py-2 rounded-lg bg-white text-black text-xs font-medium hover:bg-neutral-200 disabled:opacity-50 flex items-center gap-2"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${busy === "sync" ? "animate-spin" : ""}`} />
                Sincronizar (cache 24h)
              </button>
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => void handlePortalSync(true)}
                className="px-3.5 py-2 rounded-lg bg-neutral-950 border border-neutral-700 text-neutral-200 text-xs font-medium hover:bg-neutral-800 disabled:opacity-50"
              >
                Forçar atualização (nocache=1)
              </button>
            </div>
            <div className="pt-3 border-t border-neutral-800 space-y-2">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <h3 className="text-xs font-semibold text-white">Índice semântico (RAG local)</h3>
                  <p className="text-[11px] text-neutral-400 mt-0.5">
                    Embeddings{" "}
                    <code className="font-mono text-emerald-400">
                      {embeddingStatus?.model ?? "nomic-embed-text"}
                    </code>{" "}
                    no Ollama local para pesquisa por tema.
                  </p>
                </div>
                <span className="text-[11px] font-mono text-neutral-300 shrink-0">
                  {embeddingStatus
                    ? `${embeddingStatus.indexed_publications}/${embeddingStatus.total_publications} (${embeddingStatus.coverage_pct}%)`
                    : "—"}
                </span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-neutral-800 overflow-hidden">
                <div
                  className="h-full bg-emerald-500 transition-[width] duration-500"
                  style={{ width: `${embeddingStatus?.coverage_pct ?? 0}%` }}
                />
              </div>
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => void handleRebuildEmbeddings()}
                className="px-3.5 py-2 rounded-lg bg-neutral-950 border border-neutral-700 text-neutral-200 text-xs font-medium hover:bg-neutral-800 disabled:opacity-50 flex items-center gap-2"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${busy === "embeddings" ? "animate-spin" : ""}`} />
                {busy === "embeddings" ? "A indexar..." : "Atualizar índice semântico"}
              </button>
            </div>
          </div>

          {/* Card 2: Excel da Intranet */}
          <div className="rounded-2xl bg-neutral-900 border border-neutral-800 p-5 space-y-4">
            <div>
              <h2 className="text-sm font-semibold text-white">Excel de Docentes da Intranet</h2>
              <p className="text-xs text-neutral-400 mt-1">
                Validação em duas fases: pré-visualiza folhas, duplicados, erros de cabeçalho e
                códigos brutos antes de gravar na base de dados.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="cursor-pointer px-3 py-2 rounded-lg bg-neutral-950 border border-dashed border-neutral-700 hover:border-neutral-500 text-xs text-neutral-300 flex items-center gap-2">
                <Upload className="w-3.5 h-3.5" />
                <span className="truncate max-w-[200px]">
                  {selectedFile ? selectedFile.name : "Selecionar .xlsx"}
                </span>
                <input
                  type="file"
                  accept=".xlsx"
                  className="hidden"
                  onChange={(e) => {
                    setSelectedFile(e.target.files?.[0] ?? null);
                    setPreview(null);
                  }}
                />
              </label>
              <button
                type="button"
                disabled={!selectedFile || busy !== null}
                onClick={() => void handlePreviewExcel()}
                className="px-3 py-2 rounded-lg bg-neutral-800 hover:bg-neutral-700 text-xs font-medium text-white disabled:opacity-40 flex items-center gap-1.5"
              >
                <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400" />
                {busy === "preview" ? "A analisar..." : "Pré-visualizar"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Pré-visualização de Excel */}
      {preview && (
        <div className="rounded-2xl bg-neutral-900 border border-emerald-900/60 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-white">
                Pré-visualização: {preview.filename} (folha: {preview.selected_sheet})
              </h3>
              <p className="text-xs text-neutral-400 font-mono mt-0.5">
                {preview.total_rows} registos · {preview.with_ciencia_vitae_id} com Ciência Vitae (
                {preview.distinct_ciencia_vitae_ids} distintos) · {preview.duplicates.length}{" "}
                duplicados · {preview.warnings.length} avisos · {preview.errors.length} erros
              </p>
            </div>
            <button
              type="button"
              disabled={preview.errors.length > 0 || busy !== null}
              onClick={() => void handleConfirmImport()}
              className="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-black text-xs font-semibold disabled:opacity-40"
            >
              {busy === "import" ? "A importar..." : "Confirmar importação"}
            </button>
          </div>

          {preview.warnings.length > 0 && (
            <div className="rounded-lg bg-neutral-950 border border-neutral-800 p-3 space-y-1">
              <div className="text-[10px] font-mono uppercase text-amber-400">
                Avisos de qualidade detetados
              </div>
              {preview.warnings.slice(0, 8).map((w, i) => (
                <div key={i} className="text-xs text-neutral-300">
                  Linha {w.row}: {w.message}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Histórico de Snapshots */}
      <div className="rounded-2xl bg-neutral-900/60 border border-neutral-800 overflow-hidden">
        <div className="px-4 py-3 border-b border-neutral-800 flex items-center justify-between">
          <h3 className="text-xs font-mono uppercase tracking-wider text-neutral-400">
            Histórico de Snapshots ({snapshots.length})
          </h3>
          {imports.length > 0 && (
            <span className="text-[11px] font-mono text-neutral-500">
              {imports.length} importações Excel registadas
            </span>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-neutral-900 text-neutral-400 font-mono uppercase text-[10px]">
              <tr>
                <th className="px-4 py-2.5">Fonte</th>
                <th className="px-4 py-2.5">Versão</th>
                <th className="px-4 py-2.5">Registos</th>
                <th className="px-4 py-2.5">Alterações (+ / ~ / -)</th>
                <th className="px-4 py-2.5">Data (UTC)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-800/80">
              {snapshots.map((s) => (
                <tr key={s.id}>
                  <td className="px-4 py-2.5 text-neutral-200 font-mono">
                    {s.source_type} · {s.endpoint_or_filename}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-emerald-400">
                    {s.source_version ?? s.content_hash.slice(0, 10)}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-neutral-300">{s.record_count}</td>
                  <td className="px-4 py-2.5 font-mono text-neutral-400">
                    +{s.records_created} / ~{s.records_updated} / -{s.records_removed}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-neutral-400">
                    {s.synced_at.slice(0, 19).replace("T", " ")}
                  </td>
                </tr>
              ))}
              {snapshots.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-neutral-500">
                    Nenhuma sincronização ou importação registada ainda.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {isAdmin && (
        <>
          {/* Revisão de Correspondências Pendentes */}
          <div className="rounded-2xl bg-neutral-900/60 border border-neutral-800 overflow-hidden">
            <div className="px-4 py-3 border-b border-neutral-800 flex items-center justify-between gap-3">
              <h3 className="text-xs font-mono uppercase tracking-wider text-neutral-400">
                Revisão de Correspondências Pendentes ({pendingMatches.length})
              </h3>
              {pendingMatches.some(
                (item) => (selectedCandidates[item.authorship_id] || item.candidates[0]?.id) != null,
              ) && (
                <button
                  type="button"
                  disabled={busy !== null}
                  onClick={() => void handleBulkApproveMatches()}
                  className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-black text-xs font-medium disabled:opacity-40 transition-colors"
                >
                  {busy === "bulk-approve"
                    ? "A aprovar todas..."
                    : `Aprovar todas (${
                        pendingMatches.filter(
                          (item) =>
                            (selectedCandidates[item.authorship_id] || item.candidates[0]?.id) != null,
                        ).length
                      })`}
                </button>
              )}
            </div>
            <div className="divide-y divide-neutral-800/80">
              {pendingMatches.map((item) => (
                <div
                  key={item.authorship_id}
                  className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                >
                  <div className="space-y-0.5 min-w-0">
                    <div className="text-neutral-200 font-medium truncate">
                      {item.raw_name ?? item.raw_ciencia_vitae_id ?? "Autor"} ·{" "}
                      <span className="font-mono text-amber-400">{item.match_method}</span>
                    </div>
                    <div className="text-neutral-400 truncate">
                      {item.publication_title} ({item.publication_year ?? "s/ ano"})
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {item.candidates.length > 0 && (
                      <select
                        value={selectedCandidates[item.authorship_id] ?? item.candidates[0].id}
                        onChange={(e) =>
                          setSelectedCandidates((prev) => ({
                            ...prev,
                            [item.authorship_id]: e.target.value,
                          }))
                        }
                        className="rounded-lg bg-neutral-950 border border-neutral-700 px-2.5 py-1.5 text-xs text-neutral-200"
                      >
                        {item.candidates.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name} ({c.ciencia_vitae_id ?? c.email ?? "s/ ID"})
                          </option>
                        ))}
                      </select>
                    )}
                    <button
                      type="button"
                      disabled={item.candidates.length === 0 || busy !== null}
                      onClick={() => void handleAuthorDecision(item, "approve")}
                      className="px-2.5 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-black font-medium disabled:opacity-40"
                    >
                      Aprovar
                    </button>
                    <button
                      type="button"
                      disabled={busy !== null}
                      onClick={() => void handleAuthorDecision(item, "reject")}
                      className="px-2.5 py-1.5 rounded-lg bg-neutral-800 hover:bg-neutral-700 text-neutral-200 disabled:opacity-40"
                    >
                      Rejeitar
                    </button>
                  </div>
                </div>
              ))}
              {pendingMatches.length === 0 && (
                <div className="px-4 py-6 text-center text-xs text-neutral-500">
                  Sem hipóteses de correspondência pendentes de revisão.
                </div>
              )}
            </div>
          </div>

          {/* Gestão de Utilizadores */}
          <div className="rounded-2xl bg-neutral-900/60 border border-neutral-800 p-5 space-y-4">
            <h3 className="text-xs font-mono uppercase tracking-wider text-neutral-400">
              Gestão de Utilizadores ({usersList.length})
            </h3>
            <form
              onSubmit={(e) => void handleCreateUser(e)}
              className="grid grid-cols-1 sm:grid-cols-5 gap-2"
            >
              <input
                type="text"
                required
                placeholder="Nome completo"
                value={newUserName}
                onChange={(e) => setNewUserName(e.target.value)}
                className="rounded-lg bg-neutral-950 border border-neutral-800 px-3 py-2 text-xs text-white"
              />
              <input
                type="email"
                required
                placeholder="email@islagaia.pt"
                value={newUserEmail}
                onChange={(e) => setNewUserEmail(e.target.value)}
                className="rounded-lg bg-neutral-950 border border-neutral-800 px-3 py-2 text-xs text-white"
              />
              <input
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                placeholder="Password (min. 8)"
                value={newUserPassword}
                onChange={(e) => setNewUserPassword(e.target.value)}
                className="rounded-lg bg-neutral-950 border border-neutral-800 px-3 py-2 text-xs text-white"
              />
              <select
                value={newUserRole}
                onChange={(e) => setNewUserRole(e.target.value)}
                className="rounded-lg bg-neutral-950 border border-neutral-800 px-3 py-2 text-xs text-neutral-200"
              >
                <option value="faculty">Docente</option>
                <option value="direction">Direção</option>
                <option value="admin">Administrador</option>
              </select>
              <button
                type="submit"
                disabled={busy !== null}
                className="rounded-lg bg-white text-black text-xs font-medium px-3 py-2 hover:bg-neutral-200 disabled:opacity-50"
              >
                Criar utilizador
              </button>
            </form>

            <div className="divide-y divide-neutral-800/80 border-t border-neutral-800 pt-2">
              {usersList.map((u) => (
                <div
                  key={u.id}
                  className="py-2.5 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <span className="text-neutral-200 font-medium">{u.full_name}</span>{" "}
                    <span className="text-neutral-500 font-mono">({u.email})</span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="font-mono text-[11px] text-emerald-400">{u.role}</span>
                    {u.id !== user.id && (
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => void handleToggleUserActive(u)}
                        className="px-2.5 py-1 rounded-md bg-neutral-800 hover:bg-neutral-700 text-neutral-300 text-[11px]"
                      >
                        {u.is_active ? "Desativar" : "Ativar"}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {dataQuality && (
            <div className="rounded-2xl border border-neutral-800 bg-[#1a1a1a] p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-white">Qualidade de Dados na Origem</h2>
                <span className="font-mono text-[10px] text-neutral-500">
                  Portal v{dataQuality.portal_version ?? "?"} · {dataQuality.total_active_publications} pub. ativas
                </span>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                <div className="rounded-xl bg-neutral-900/90 border border-neutral-800 p-3">
                  <div className="text-[10px] font-mono uppercase text-neutral-500">Ano futuro (&gt;{dataQuality.reference_year})</div>
                  <div className="text-lg font-semibold text-amber-300 mt-0.5">{dataQuality.future_dated_publications}</div>
                </div>
                <div className="rounded-xl bg-neutral-900/90 border border-neutral-800 p-3">
                  <div className="text-[10px] font-mono uppercase text-neutral-500">Sem quartil</div>
                  <div className="text-lg font-semibold text-white mt-0.5">{dataQuality.missing_quartile_count}</div>
                  <div className="text-[10px] font-mono text-neutral-500">{dataQuality.missing_quartile_pct}%</div>
                </div>
                <div className="rounded-xl bg-neutral-900/90 border border-neutral-800 p-3">
                  <div className="text-[10px] font-mono uppercase text-neutral-500">Doc. D sem Scopus</div>
                  <div className="text-lg font-semibold text-amber-300 mt-0.5">{dataQuality.phd_teachers_missing_scopus_total}</div>
                  <div className="text-[10px] font-mono text-neutral-500">
                    {Object.entries(dataQuality.phd_teachers_missing_scopus_by_school)
                      .map(([k, v]) => `${k}: ${v}`)
                      .join(" · ")}
                  </div>
                </div>
                <div className="rounded-xl bg-neutral-900/90 border border-neutral-800 p-3">
                  <div className="text-[10px] font-mono uppercase text-neutral-500">Estudantes c/ pub.</div>
                  <div className="text-lg font-semibold text-white mt-0.5">
                    {dataQuality.students_with_linked_publications}/{dataQuality.total_students}
                  </div>
                  <div className="text-[10px] font-mono text-neutral-500">
                    {dataQuality.pending_author_matches} matches pendentes
                  </div>
                </div>
              </div>
            </div>
          )}

          {(prodMetrics || fbSummary) && (
            <div className="rounded-2xl border border-neutral-800 bg-[#1a1a1a] p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-white">Observabilidade, Custos &amp; Feedback</h2>
                {prodMetrics && (
                  <span
                    className={`font-mono text-[10px] px-2 py-0.5 rounded-full ${
                      prodMetrics.ollama.status === "ok"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-red-500/15 text-red-300"
                    }`}
                  >
                    Ollama: {prodMetrics.ollama.status} ({prodMetrics.ollama.latency_ms}ms)
                  </span>
                )}
              </div>
              {prodMetrics && (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                  <div className="rounded-xl bg-neutral-900/90 border border-neutral-800 p-3">
                    <div className="text-[10px] font-mono uppercase text-neutral-500">Taxa erro / fallback</div>
                    <div className="text-lg font-semibold text-white mt-0.5">
                      {prodMetrics.error_rate_pct}% / {prodMetrics.fallback_rate_pct}%
                    </div>
                    <div className="text-[10px] font-mono text-neutral-500">{prodMetrics.total_requests} req.</div>
                  </div>
                  <div className="rounded-xl bg-neutral-900/90 border border-neutral-800 p-3">
                    <div className="text-[10px] font-mono uppercase text-neutral-500">Latência p50 / p95</div>
                    <div className="text-lg font-semibold text-white mt-0.5">
                      {prodMetrics.latency_p50_ms} / {prodMetrics.latency_p95_ms}ms
                    </div>
                    <div className="text-[10px] font-mono text-neutral-500">{prodMetrics.domain_gate_blocked} blq. gate</div>
                  </div>
                  <div className="rounded-xl bg-neutral-900/90 border border-neutral-800 p-3">
                    <div className="text-[10px] font-mono uppercase text-neutral-500">Custo / Teto mensal</div>
                    <div className="text-lg font-semibold text-emerald-300 mt-0.5">
                      ${prodMetrics.cost_usd_est.toFixed(4)}
                    </div>
                    <div className="text-[10px] font-mono text-neutral-500">
                      Teto: ${prodMetrics.monthly_cost_cap_usd.toFixed(2)} ({prodMetrics.budget_used_pct}%)
                    </div>
                  </div>
                  {fbSummary && (
                    <div className="rounded-xl bg-neutral-900/90 border border-neutral-800 p-3">
                      <div className="text-[10px] font-mono uppercase text-neutral-500">Feedback chat</div>
                      <div className="text-lg font-semibold text-white mt-0.5">
                        +{fbSummary.up} / -{fbSummary.down}
                      </div>
                      <div className="text-[10px] font-mono text-neutral-500">{fbSummary.total} aval.</div>
                    </div>
                  )}
                </div>
              )}
              {fbSummary && fbSummary.recent_negative.length > 0 && (
                <div className="border-t border-neutral-800 pt-2 space-y-1.5">
                  <div className="text-[10px] font-mono uppercase text-neutral-500">Últimos feedbacks negativos</div>
                  {fbSummary.recent_negative.slice(0, 5).map((item) => (
                    <div key={item.message_id} className="text-[11px] text-neutral-400">
                      <span className="text-red-300 font-medium">{item.reason || "Sem motivo indicado"}</span>
                      {" — "}
                      <span className="text-neutral-500">{item.answer_preview.slice(0, 90)}…</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
