import { useCallback, useEffect, useRef, useState } from "react";
import { Menu, SquarePen } from "lucide-react";

import { type ActiveSection, Sidebar } from "@/components/Sidebar";
import { AdminPage } from "@/pages/AdminPage";
import { ChatPage } from "@/pages/ChatPage";
import { LoginPage } from "@/pages/LoginPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { ApiError, api } from "@/services/api";
import type { ConversationItem, MessageItem, ModelTier, UserProfile } from "@/types/api";

export function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [bootstrapping, setBootstrapping] = useState(true);
  const [activeSection, setActiveSection] = useState<ActiveSection>("chat");
  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [animatingMessageId, setAnimatingMessageId] = useState<string | null>(null);
  const [streamingMessageId, setStreamingMessageId] = useState<string | null>(null);
  const [liveStageLabel, setLiveStageLabel] = useState<string | null>(null);
  const [liveStages, setLiveStages] = useState<string[]>([]);
  const [liveThinking, setLiveThinking] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [messageQueue, setMessageQueue] = useState<string[]>([]);
  const [chatError, setChatError] = useState<string | null>(null);
  const [modelTier, setModelTier] = useState<ModelTier>("fast");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileOpen, setMobileOpen] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const isSendingRef = useRef(false);
  const suppressAutoQueueRef = useRef(false);
  const activeConversationIdRef = useRef<string | null>(null);
  const runSendRef = useRef<((text: string) => Promise<void>) | null>(null);

  useEffect(() => {
    activeConversationIdRef.current = activeConversationId;
  }, [activeConversationId]);

  const loadConversations = useCallback(async () => {
    try {
      const list = await api.listConversations(true);
      setConversations(list);
    } catch {
      // ignora erro transitório na listagem
    }
  }, []);

  useEffect(() => {
    api
      .me()
      .then((profile) => {
        setUser(profile);
        return loadConversations();
      })
      .catch(() => {
        setUser(null);
      })
      .finally(() => setBootstrapping(false));
  }, [loadConversations]);

  const handleSelectConversation = async (id: string) => {
    setActiveConversationId(id);
    setAnimatingMessageId(null);
    setChatError(null);
    try {
      const history = await api.listMessages(id);
      setMessages(history);
    } catch (err) {
      setChatError(err instanceof ApiError ? err.message : "Erro ao carregar conversação.");
    }
  };

  const handleNewConversation = () => {
    setActiveConversationId(null);
    setAnimatingMessageId(null);
    setMessages([]);
    setChatError(null);
  };

  const handleDeleteConversation = async (id: string) => {
    try {
      await api.deleteConversation(id);
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (activeConversationId === id) {
        setActiveConversationId(null);
        setAnimatingMessageId(null);
        setMessages([]);
        setChatError(null);
      }
    } catch (err) {
      setChatError(err instanceof ApiError ? err.message : "Erro ao eliminar conversação.");
    }
  };

  const runSend = async (text: string) => {
    setChatError(null);
    setLiveStageLabel(null);
    setLiveStages([]);
    setLiveThinking("");
    const optimisticUserMsg: MessageItem = {
      id: `temp-${Date.now()}`,
      role: "user",
      content: text,
      sources_json: [],
      tool_calls_json: [],
      created_at: new Date().toISOString(),
    };
    const streamTempId = `stream-${Date.now()}`;
    let streamCreated = false;
    const controller = new AbortController();
    abortControllerRef.current = controller;
    isSendingRef.current = true;

    const ensureStreamMessage = (patch: Partial<MessageItem> = {}) => {
      if (!streamCreated) {
        streamCreated = true;
        setStreamingMessageId(streamTempId);
        const initial: MessageItem = {
          id: streamTempId,
          role: "assistant",
          content: "",
          sources_json: [],
          tool_calls_json: [],
          created_at: new Date().toISOString(),
          ...patch,
        };
        setMessages((prev) => [...prev, initial]);
      } else if (Object.keys(patch).length > 0) {
        setMessages((prev) =>
          prev.map((m) => (m.id === streamTempId ? { ...m, ...patch } : m)),
        );
      }
    };

    setMessages((prev) => [...prev, optimisticUserMsg]);
    setIsSending(true);
    let wasAborted = false;
    try {
      await api.sendChatMessageStream(
        text,
        activeConversationIdRef.current,
        {
          onStage: (stage) => {
            setLiveStageLabel(stage.label);
            setLiveStages((prev) =>
              prev[prev.length - 1] === stage.label ? prev : [...prev, stage.label],
            );
          },
          onThought: (thought) => {
            if (!thought.text) return;
            setLiveThinking((prev) => prev + thought.text);
          },
          onMeta: (meta) => {
            activeConversationIdRef.current = meta.conversation_id;
            setActiveConversationId(meta.conversation_id);
            if (meta.plan && meta.plan.length > 0) {
              setLiveStages((prev) => [...prev, ...meta.plan]);
            }
            ensureStreamMessage({
              plan: meta.plan,
              tool_calls_json: meta.tool_calls,
              sources_json: meta.sources,
              report_bundle: meta.report_bundle,
              analytics_summary: meta.analytics_summary,
            });
          },
          onDelta: (delta) => {
            if (!delta.text) return;
            if (!streamCreated) {
              ensureStreamMessage({ content: delta.text });
            } else {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === streamTempId ? { ...m, content: m.content + delta.text } : m,
                ),
              );
            }
          },
          onDone: (done) => {
            activeConversationIdRef.current = done.conversation_id;
            setActiveConversationId(done.conversation_id);
            setStreamingMessageId(null);
            setLiveStageLabel(null);
            setLiveStages([]);
            setLiveThinking("");
            setMessages((prev) =>
              prev.map((m) =>
                m.id === streamTempId
                  ? {
                      ...m,
                      id: done.message_id,
                      content: done.answer,
                      needs_clarification: done.needs_clarification,
                      elapsed_seconds: done.elapsed_seconds,
                      thinking_text: done.thinking_text ?? null,
                    }
                  : m,
              ),
            );
          },
        },
        modelTier,
        controller.signal,
      );
      void loadConversations();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        wasAborted = true;
        setStreamingMessageId(null);
        setLiveStageLabel(null);
        setLiveStages([]);
        setLiveThinking("");
        setMessages((prev) =>
          prev.map((m) =>
            m.id === streamTempId && m.content
              ? { ...m, content: `${m.content}\n\n*(Resposta interrompida pelo utilizador.)*` }
              : m,
          ),
        );
      } else {
        setStreamingMessageId(null);
        setLiveStageLabel(null);
        setChatError(err instanceof ApiError ? err.message : "Erro ao comunicar com o agente.");
      }
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
      }
      isSendingRef.current = false;
      setIsSending(false);
      if (!wasAborted && !suppressAutoQueueRef.current) {
        setMessageQueue((prev) => {
          if (prev.length === 0) return prev;
          const [next, ...rest] = prev;
          queueMicrotask(() => {
            void runSendRef.current?.(next);
          });
          return rest;
        });
      }
    }
  };
  runSendRef.current = runSend;

  const handleSendMessage = async (text: string) => {
    if (isSendingRef.current) {
      setMessageQueue((prev) => [...prev, text]);
      return;
    }
    await runSend(text);
  };

  const handleStopStreaming = () => {
    suppressAutoQueueRef.current = true;
    abortControllerRef.current?.abort();
    setTimeout(() => {
      suppressAutoQueueRef.current = false;
    }, 50);
  };

  const handleSteerMessage = async (text: string) => {
    if (isSendingRef.current && abortControllerRef.current) {
      suppressAutoQueueRef.current = true;
      abortControllerRef.current.abort();
      await new Promise((resolve) => setTimeout(resolve, 30));
      suppressAutoQueueRef.current = false;
    }
    await runSend(text);
  };

  const handleRemoveQueuedMessage = (index: number) => {
    setMessageQueue((prev) => prev.filter((_, i) => i !== index));
  };

  const handleSteerQueuedMessage = async (index: number) => {
    const target = messageQueue[index];
    if (!target) return;
    setMessageQueue((prev) => prev.filter((_, i) => i !== index));
    await handleSteerMessage(target);
  };

  const handleTypingComplete = useCallback(() => {
    setAnimatingMessageId(null);
  }, []);

  const handleUpdateConversation = async (
    conversationId: string,
    patch: { title?: string; is_pinned?: boolean; is_archived?: boolean },
  ) => {
    try {
      const updated = await api.updateConversation(conversationId, patch);
      setConversations((prev) =>
        prev
          .map((c) => (c.id === conversationId ? updated : c))
          .sort((a, b) => {
            if (a.is_pinned !== b.is_pinned) return a.is_pinned ? -1 : 1;
            return new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime();
          }),
      );
      if (patch.is_archived && activeConversationId === conversationId) {
        setActiveConversationId(null);
        setMessages([]);
      }
    } catch (err) {
      setChatError(
        err instanceof ApiError ? err.message : "Erro ao atualizar a conversação.",
      );
    }
  };

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // limpa estado local mesmo se a sessão já tiver expirado
    }
    setUser(null);
    setConversations([]);
    setMessages([]);
    setAnimatingMessageId(null);
    setActiveConversationId(null);
  };

  if (bootstrapping) {
    return (
      <div className="min-h-screen bg-neutral-950 flex items-center justify-center text-xs font-mono text-neutral-500">
        A inicializar sessão...
      </div>
    );
  }

  if (!user) {
    return (
      <LoginPage
        onAuthenticated={(profile) => {
          setUser(profile);
          void loadConversations();
        }}
      />
    );
  }

  return (
    <div className="h-screen overflow-hidden bg-[#212121] text-neutral-100 flex">
      <Sidebar
        user={user}
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        conversations={conversations}
        activeConversationId={activeConversationId}
        onSelectConversation={(id) => void handleSelectConversation(id)}
        onUpdateConversation={(id, patch) => void handleUpdateConversation(id, patch)}
        onDeleteConversation={(id) => void handleDeleteConversation(id)}
        onNewConversation={handleNewConversation}
        onLogout={() => void handleLogout()}
        isOpen={sidebarOpen}
        onToggleOpen={() => setSidebarOpen((prev) => !prev)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex-1 flex flex-col min-w-0 min-h-0">
        <header className="h-[52px] px-3 sm:px-4 border-b border-white/[0.05] bg-[#212121]/85 backdrop-blur-md sticky top-0 z-20 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Abrir menu"
              className="lg:hidden p-2 -ml-1 rounded-lg text-neutral-300 hover:text-white hover:bg-white/[0.06] transition-colors"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="flex items-center gap-2 px-2 py-1 rounded-lg">
              <span className="text-[14px] font-semibold text-neutral-100 tracking-tight">
                ISLA AI
              </span>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            {activeSection === "chat" && messages.length > 0 && (
              <button
                type="button"
                onClick={handleNewConversation}
                title="Novo chat"
                className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium text-neutral-300 hover:text-white hover:bg-white/[0.06] transition-colors"
              >
                <SquarePen className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Novo chat</span>
              </button>
            )}
          </div>
        </header>

        {activeSection === "chat" && (
          <ChatPage
            user={user}
            messages={messages}
            animatingMessageId={animatingMessageId}
            streamingMessageId={streamingMessageId}
            liveStageLabel={liveStageLabel}
            liveStages={liveStages}
            liveThinking={liveThinking}
            onTypingComplete={handleTypingComplete}
            isSending={isSending}
            messageQueue={messageQueue}
            error={chatError}
            modelTier={modelTier}
            onChangeModelTier={setModelTier}
            onSendMessage={handleSendMessage}
            onSteerMessage={handleSteerMessage}
            onStopStreaming={handleStopStreaming}
            onRemoveQueuedMessage={handleRemoveQueuedMessage}
            onSteerQueuedMessage={handleSteerQueuedMessage}
            onNewConversation={handleNewConversation}
            onOpenExcelImport={() => setActiveSection("admin")}
          />
        )}

        {activeSection === "reports" && (
          <div className="flex-1 min-h-0 overflow-y-auto">
            <ReportsPage />
          </div>
        )}

        {(activeSection === "admin" || activeSection === "audit") && (
          <div className="flex-1 min-h-0 overflow-y-auto">
            <AdminPage user={user} mode={activeSection} />
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
