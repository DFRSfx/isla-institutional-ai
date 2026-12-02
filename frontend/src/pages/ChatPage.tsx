import { useEffect, useRef } from "react";

import { AgentThinkingIndicator } from "@/components/AgentThinkingIndicator";
import { ChatMessageCard } from "@/components/ChatMessageCard";
import { VercelV0Chat } from "@/components/ui/v0-ai-chat";
import type { MessageItem, ModelTier, UserProfile } from "@/types/api";

interface ChatPageProps {
  user: UserProfile;
  messages: MessageItem[];
  animatingMessageId: string | null;
  streamingMessageId: string | null;
  liveStageLabel: string | null;
  liveStages: string[];
  liveThinking: string;
  onTypingComplete: () => void;
  isSending: boolean;
  error: string | null;
  modelTier: ModelTier;
  onChangeModelTier: (tier: ModelTier) => void;
  onSendMessage: (message: string) => Promise<void>;
  onNewConversation: () => void;
  onOpenExcelImport: () => void;
}

export function ChatPage({
  user,
  messages,
  animatingMessageId,
  streamingMessageId,
  liveStageLabel,
  liveStages,
  liveThinking,
  onTypingComplete,
  isSending,
  error,
  modelTier,
  onChangeModelTier,
  onSendMessage,
  onNewConversation,
  onOpenExcelImport,
}: ChatPageProps) {
  const bottomRef = useRef<HTMLDivElement>(null);
  const threadRef = useRef<HTMLDivElement>(null);
  const canUploadExcel = user.permissions.includes("import_excel");

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, isSending]);

  useEffect(() => {
    if ((!animatingMessageId && !streamingMessageId) || !threadRef.current) return;
    const el = threadRef.current;
    const observer = new ResizeObserver(() => {
      bottomRef.current?.scrollIntoView({ behavior: "auto", block: "end" });
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [animatingMessageId, streamingMessageId]);

  if (messages.length === 0) {
    return (
      <div className="flex-1 min-h-0 flex flex-col items-center justify-center overflow-y-auto">
        {error && (
          <div className="mb-4 max-w-xl rounded-xl border border-red-900/60 bg-red-950/50 px-4 py-2 text-xs text-red-200">
            {error}
          </div>
        )}
        <VercelV0Chat
          onSend={onSendMessage}
          onNewChat={onNewConversation}
          onOpenExcelImport={onOpenExcelImport}
          canUploadExcel={canUploadExcel}
          isLoading={isSending}
          modelTier={modelTier}
          onChangeModelTier={onChangeModelTier}
          userRole={user.role}
        />
      </div>
    );
  }

  return (
    <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
      <div className="flex-1 min-h-0 overflow-y-auto px-4 pt-6 pb-8">
        <div ref={threadRef} className="max-w-3xl mx-auto space-y-6">
          {messages.map((msg) => (
            <ChatMessageCard
              key={msg.id}
              message={msg}
              isStreaming={msg.id === streamingMessageId}
              animateTyping={msg.id === animatingMessageId}
              onTypingComplete={msg.id === animatingMessageId ? onTypingComplete : undefined}
            />
          ))}
          {isSending && !streamingMessageId && (
            <AgentThinkingIndicator
              liveStageLabel={liveStageLabel}
              liveStages={liveStages}
              liveThinking={liveThinking}
            />
          )}
          {error && (
            <div className="rounded-xl border border-red-900/60 bg-red-950/50 px-4 py-2.5 text-xs text-red-200">
              {error}
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      <div className="shrink-0 bg-gradient-to-t from-[#212121] via-[#212121]/95 to-transparent pt-2">
        <VercelV0Chat
          compact
          onSend={onSendMessage}
          onNewChat={onNewConversation}
          onOpenExcelImport={onOpenExcelImport}
          canUploadExcel={canUploadExcel}
          isLoading={isSending}
          modelTier={modelTier}
          onChangeModelTier={onChangeModelTier}
          userRole={user.role}
          placeholder="Pede esclarecimentos ou refina o relatório (ex.: Acrescenta uma comparação entre 2024 e 2025)..."
        />
      </div>
    </div>
  );
}
