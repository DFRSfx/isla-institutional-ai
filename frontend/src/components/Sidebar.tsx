import { useEffect, useRef, useState } from "react";
import {
  Check,
  Database,
  FileText,
  LogOut,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  ShieldAlert,
  SquarePen,
  Trash2,
  X,
} from "lucide-react";

import { cn } from "@/lib/utils";
import type { ConversationItem, UserProfile } from "@/types/api";

export type ActiveSection = "chat" | "reports" | "admin" | "audit";

const ROLE_LABELS: Record<string, string> = {
  admin: "Administrador",
  direction: "Direção",
  faculty: "Docente",
  student: "Estudante",
};

interface SidebarProps {
  user: UserProfile;
  activeSection: ActiveSection;
  onSelectSection: (section: ActiveSection) => void;
  conversations: ConversationItem[];
  activeConversationId: string | null;
  onSelectConversation: (id: string) => void;
  onDeleteConversation: (id: string) => void;
  onNewConversation: () => void;
  onLogout: () => void;
  isOpen: boolean;
  onToggleOpen: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "IS";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function Sidebar({
  user,
  activeSection,
  onSelectSection,
  conversations,
  activeConversationId,
  onSelectConversation,
  onDeleteConversation,
  onNewConversation,
  onLogout,
  isOpen,
  onToggleOpen,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (searchOpen && isOpen) {
      searchInputRef.current?.focus();
    }
  }, [searchOpen, isOpen]);

  const canAccessAdmin = user.role === "admin" || user.role === "direction";
  const canViewAudit = user.permissions.includes("view_audit_logs");

  const navItems: { id: ActiveSection; label: string; icon: typeof MessageSquare; visible: boolean }[] =
    [
      { id: "chat", label: "Assistente IA", icon: MessageSquare, visible: true },
      {
        id: "reports",
        label: "Relatórios",
        icon: FileText,
        visible: true,
      },
      {
        id: "admin",
        label: "Fontes & Excel",
        icon: Database,
        visible: canAccessAdmin,
      },
      {
        id: "audit",
        label: "Auditoria",
        icon: ShieldAlert,
        visible: canViewAudit,
      },
    ];

  const normalizedQuery = searchQuery.trim().toLowerCase();
  const filteredConversations = normalizedQuery
    ? conversations.filter((conv) => conv.title.toLowerCase().includes(normalizedQuery))
    : conversations;

  const userInitials = getInitials(user.full_name || user.email);

  const renderExpandedContent = (isMobile = false) => (
    <div className="flex flex-col h-full bg-[#171717] text-neutral-200 select-none">
      {/* Top toolbar */}
      <div className="h-[52px] px-3 flex items-center justify-between shrink-0">
        <button
          type="button"
          onClick={() => {
            onSelectSection("chat");
            onNewConversation();
            if (isMobile) onCloseMobile();
          }}
          className="flex items-center gap-2.5 px-1.5 py-1 rounded-lg hover:bg-white/[0.06] transition-colors"
        >
          <div className="w-7 h-7 rounded-lg bg-white text-black flex items-center justify-center font-mono font-bold text-[11px] tracking-tight shrink-0">
            IS
          </div>
          <span className="text-[13.5px] font-semibold text-neutral-100 tracking-tight">
            ISLA AI
          </span>
        </button>

        <div className="flex items-center gap-0.5">
          <button
            type="button"
            onClick={() => {
              setSearchOpen((prev) => !prev);
              if (searchOpen) setSearchQuery("");
            }}
            title="Pesquisar conversas"
            className={cn(
              "p-2 rounded-lg transition-colors",
              searchOpen
                ? "bg-white/[0.08] text-white"
                : "text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.06]"
            )}
          >
            <Search className="w-4 h-4" />
          </button>

          {isMobile ? (
            <button
              type="button"
              onClick={onCloseMobile}
              title="Fechar menu"
              className="p-2 rounded-lg text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.06] transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          ) : (
            <button
              type="button"
              onClick={onToggleOpen}
              title="Fechar barra lateral"
              className="p-2 rounded-lg text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.06] transition-colors"
            >
              <PanelLeftClose className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {/* New Chat action */}
      <div className="px-2.5 pb-2 shrink-0 space-y-2">
        <button
          type="button"
          onClick={() => {
            onSelectSection("chat");
            onNewConversation();
            if (isMobile) onCloseMobile();
          }}
          className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[13px] font-medium text-neutral-200 hover:bg-white/[0.06] hover:text-white transition-colors"
        >
          <SquarePen className="w-4 h-4 text-neutral-300 shrink-0" />
          <span>Novo chat</span>
        </button>

        {searchOpen && (
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-neutral-500 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              ref={searchInputRef}
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Pesquisar conversas..."
              className="w-full pl-8 pr-7 py-1.5 rounded-lg bg-[#212121] border border-white/[0.08] text-xs text-neutral-100 placeholder:text-neutral-500 focus:outline-none focus:border-white/20"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-neutral-500 hover:text-neutral-200"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        )}
      </div>

      {/* Workspace Navigation */}
      <nav className="px-2.5 pb-3 space-y-0.5 shrink-0 border-b border-white/[0.06]">
        {navItems
          .filter((item) => item.visible)
          .map((item) => {
            const Icon = item.icon;
            const active = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectSection(item.id);
                  if (isMobile) onCloseMobile();
                }}
                className={cn(
                  "w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[13px] transition-colors",
                  active
                    ? "bg-white/[0.09] text-white font-medium"
                    : "text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.05]"
                )}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
      </nav>

      {/* Conversations List */}
      <div className="flex-1 overflow-y-auto px-2.5 py-3 min-h-0">
        <div className="px-2.5 pb-1.5 text-[11px] font-medium text-neutral-500">
          Recentes
        </div>
        {filteredConversations.length === 0 ? (
          <p className="px-2.5 py-2 text-xs text-neutral-600">
            {normalizedQuery ? "Sem resultados para a pesquisa." : "Sem conversas guardadas."}
          </p>
        ) : (
          <div className="space-y-0.5">
            {filteredConversations.map((conv) => {
              const isActive = activeConversationId === conv.id && activeSection === "chat";
              const isConfirming = confirmDeleteId === conv.id;
              return (
                <div
                  key={conv.id}
                  className={cn(
                    "group relative flex items-center rounded-lg transition-colors",
                    isActive
                      ? "bg-white/[0.09] text-white"
                      : "text-neutral-400 hover:bg-white/[0.05] hover:text-neutral-100"
                  )}
                >
                  <button
                    type="button"
                    onClick={() => {
                      setConfirmDeleteId(null);
                      onSelectSection("chat");
                      onSelectConversation(conv.id);
                      if (isMobile) onCloseMobile();
                    }}
                    title={conv.title}
                    className="flex-1 min-w-0 text-left px-2.5 py-2 text-[13px] truncate"
                  >
                    {conv.title}
                  </button>

                  {isConfirming ? (
                    <div className="flex items-center gap-0.5 pr-1.5 shrink-0">
                      <button
                        type="button"
                        title="Confirmar eliminação"
                        onClick={(e) => {
                          e.stopPropagation();
                          setConfirmDeleteId(null);
                          onDeleteConversation(conv.id);
                        }}
                        className="p-1 rounded-md text-red-400 hover:text-red-300 hover:bg-red-950/60 transition-colors"
                      >
                        <Check className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        title="Cancelar"
                        onClick={(e) => {
                          e.stopPropagation();
                          setConfirmDeleteId(null);
                        }}
                        className="p-1 rounded-md text-neutral-400 hover:text-white hover:bg-white/10 transition-colors"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      title="Eliminar conversa"
                      onClick={(e) => {
                        e.stopPropagation();
                        setConfirmDeleteId(conv.id);
                      }}
                      className="opacity-0 group-hover:opacity-100 focus:opacity-100 p-1.5 mr-1 rounded-md text-neutral-500 hover:text-red-400 hover:bg-white/[0.06] transition-all shrink-0"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* User Footer */}
      <div className="p-2.5 border-t border-white/[0.06] shrink-0">
        <div className="flex items-center justify-between gap-2 px-2 py-1.5 rounded-lg hover:bg-white/[0.04] transition-colors">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-full bg-neutral-800 border border-white/10 flex items-center justify-center text-[11px] font-semibold text-neutral-200 shrink-0">
              {userInitials}
            </div>
            <div className="min-w-0">
              <div className="text-[13px] font-medium text-neutral-100 truncate">
                {user.full_name}
              </div>
              <div className="text-[11px] text-neutral-500 truncate">
                {ROLE_LABELS[user.role] ?? user.role}
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={onLogout}
            title="Terminar sessão"
            className="p-1.5 rounded-lg text-neutral-400 hover:text-white hover:bg-white/[0.08] transition-colors shrink-0"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );

  const renderCollapsedRail = () => (
    <div className="flex flex-col items-center h-full w-[52px] bg-[#171717] text-neutral-300 py-2.5 select-none">
      <button
        type="button"
        onClick={onToggleOpen}
        title="Abrir barra lateral"
        className="w-9 h-9 rounded-lg flex items-center justify-center text-neutral-400 hover:text-white hover:bg-white/[0.06] transition-colors mb-2"
      >
        <PanelLeftOpen className="w-4 h-4" />
      </button>

      <button
        type="button"
        onClick={() => {
          onSelectSection("chat");
          onNewConversation();
        }}
        title="Novo chat"
        className="w-9 h-9 rounded-lg flex items-center justify-center text-neutral-300 hover:text-white hover:bg-white/[0.06] transition-colors mb-1"
      >
        <SquarePen className="w-4 h-4" />
      </button>

      <button
        type="button"
        onClick={() => {
          onToggleOpen();
          setSearchOpen(true);
        }}
        title="Pesquisar conversas"
        className="w-9 h-9 rounded-lg flex items-center justify-center text-neutral-400 hover:text-white hover:bg-white/[0.06] transition-colors mb-3"
      >
        <Search className="w-4 h-4" />
      </button>

      <div className="w-6 h-px bg-white/[0.06] mb-3" />

      <div className="flex-1 flex flex-col items-center gap-1">
        {navItems
          .filter((item) => item.visible)
          .map((item) => {
            const Icon = item.icon;
            const active = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectSection(item.id)}
                title={item.label}
                className={cn(
                  "w-9 h-9 rounded-lg flex items-center justify-center transition-colors",
                  active
                    ? "bg-white/[0.1] text-white"
                    : "text-neutral-400 hover:text-white hover:bg-white/[0.06]"
                )}
              >
                <Icon className="w-4 h-4" />
              </button>
            );
          })}
      </div>

      <div className="flex flex-col items-center gap-2 pt-2 border-t border-white/[0.06] w-full">
        <button
          type="button"
          onClick={onLogout}
          title={`${user.full_name} · Terminar sessão`}
          className="w-8 h-8 rounded-full bg-neutral-800 border border-white/10 flex items-center justify-center text-[11px] font-semibold text-neutral-200 hover:border-white/25 transition-colors"
        >
          {userInitials}
        </button>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop Collapsible Sidebar */}
      <aside
        className={cn(
          "hidden lg:flex shrink-0 h-screen sticky top-0 border-r border-white/[0.06] overflow-hidden transition-[width] duration-200 ease-out",
          isOpen ? "w-[268px]" : "w-[52px]"
        )}
      >
        <div className="w-full h-full">
          {isOpen ? renderExpandedContent(false) : renderCollapsedRail()}
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-sm"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-[280px] max-w-[85vw] h-full border-r border-white/[0.08] shadow-2xl">
            {renderExpandedContent(true)}
          </aside>
        </div>
      )}
    </>
  );
}
