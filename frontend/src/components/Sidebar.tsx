import { useEffect, useRef, useState } from "react";
import {
  Archive,
  ArchiveRestore,
  Check,
  ChevronDown,
  ChevronRight,
  Database,
  FileText,
  LogOut,
  MessageCircle,
  MessageSquare,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Pin,
  PinOff,
  Search,
  ShieldAlert,
  SquarePen,
  Trash2,
  X,
} from "lucide-react";

import { api } from "@/services/api";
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
  onUpdateConversation: (
    id: string,
    patch: { title?: string; is_pinned?: boolean; is_archived?: boolean },
  ) => void;
  onDeleteConversation: (id: string) => void;
  onNewConversation: () => void;
  onLogout: () => void;
  isOpen: boolean;
  onToggleOpen: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

interface MenuState {
  conversation: ConversationItem;
  top: number;
  left: number;
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "IS";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

const RECENT_PAGE_SIZE = 20;

export function Sidebar({
  user,
  activeSection,
  onSelectSection,
  conversations,
  activeConversationId,
  onSelectConversation,
  onUpdateConversation,
  onDeleteConversation,
  onNewConversation,
  onLogout,
  isOpen,
  onToggleOpen,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const [pendingDeleteConv, setPendingDeleteConv] = useState<ConversationItem | null>(null);
  const [menuState, setMenuState] = useState<MenuState | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [visibleRecentCount, setVisibleRecentCount] = useState(RECENT_PAGE_SIZE);
  const [loadingMoreChats, setLoadingMoreChats] = useState(false);
  const loadMoreSentinelRef = useRef<HTMLDivElement>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchSelectedIndex, setSearchSelectedIndex] = useState(0);
  const [searchResults, setSearchResults] = useState<
    Array<{
      id: string;
      title: string;
      is_pinned: boolean;
      snippet: string | null;
      match_source: "title" | "message";
    }> | null
  >(null);
  const [isSearching, setIsSearching] = useState(false);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const renameInputRef = useRef<HTMLInputElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleGlobalKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
        setSearchQuery("");
        setSearchSelectedIndex(0);
      }
    };
    window.addEventListener("keydown", handleGlobalKeyDown);
    return () => window.removeEventListener("keydown", handleGlobalKeyDown);
  }, []);

  useEffect(() => {
    if (searchOpen) {
      setSearchSelectedIndex(0);
      requestAnimationFrame(() => searchInputRef.current?.focus());
    }
  }, [searchOpen]);

  useEffect(() => {
    if (editingId) {
      renameInputRef.current?.focus();
      renameInputRef.current?.select();
    }
  }, [editingId]);

  useEffect(() => {
    if (!menuState) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuState(null);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMenuState(null);
        setPendingDeleteConv(null);
        return;
      }
      const key = e.key.toLowerCase();
      const targetConv = menuState.conversation;
      if (key === "p") {
        e.preventDefault();
        onUpdateConversation(targetConv.id, { is_pinned: !targetConv.is_pinned });
        setMenuState(null);
      } else if (key === "r") {
        e.preventDefault();
        setEditingId(targetConv.id);
        setEditingTitle(targetConv.title);
        setMenuState(null);
      } else if (key === "a") {
        e.preventDefault();
        onUpdateConversation(targetConv.id, { is_archived: !targetConv.is_archived });
        setMenuState(null);
      }
    };
    window.addEventListener("mousedown", handlePointerDown);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("mousedown", handlePointerDown);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [menuState, onUpdateConversation]);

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

  useEffect(() => {
    const q = searchQuery.trim();
    if (!searchOpen || q.length < 2) {
      setSearchResults(null);
      setIsSearching(false);
      return;
    }
    let cancelled = false;
    setIsSearching(true);
    const timer = window.setTimeout(() => {
      void api
        .searchConversations(q)
        .then((rows) => {
          if (!cancelled) {
            setSearchResults(rows);
            setSearchSelectedIndex(0);
          }
        })
        .catch(() => {
          if (!cancelled) setSearchResults(null);
        })
        .finally(() => {
          if (!cancelled) setIsSearching(false);
        });
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [searchOpen, searchQuery]);

  const modalConversations: Array<{
    id: string;
    title: string;
    is_pinned: boolean;
    snippet?: string | null;
  }> = normalizedQuery
    ? searchResults !== null
      ? searchResults
      : conversations.filter((conv) => conv.title.toLowerCase().includes(normalizedQuery))
    : conversations;

  const pinnedConversations = conversations.filter((c) => !c.is_archived && c.is_pinned);
  const recentConversations = conversations.filter((c) => !c.is_archived && !c.is_pinned);
  const archivedConversations = conversations.filter((c) => c.is_archived);
  const hasMoreRecent = visibleRecentCount < recentConversations.length;
  const displayedRecentConversations = recentConversations.slice(0, visibleRecentCount);

  useEffect(() => {
    const sentinel = loadMoreSentinelRef.current;
    if (!sentinel || !hasMoreRecent) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting && !loadingMoreChats) {
          setLoadingMoreChats(true);
          window.setTimeout(() => {
            setVisibleRecentCount((prev) => prev + RECENT_PAGE_SIZE);
            setLoadingMoreChats(false);
          }, 220);
        }
      },
      { threshold: 0.1 },
    );
    observer.observe(sentinel);
    return () => observer.disconnect();
  }, [hasMoreRecent, loadingMoreChats, recentConversations.length]);

  const userInitials = getInitials(user.full_name || user.email);

  const commitRename = (conv: ConversationItem) => {
    const trimmed = editingTitle.trim();
    setEditingId(null);
    if (trimmed && trimmed !== conv.title) {
      onUpdateConversation(conv.id, { title: trimmed });
    }
  };

  const openMenu = (e: React.MouseEvent<HTMLButtonElement>, conv: ConversationItem) => {
    e.stopPropagation();
    const rect = e.currentTarget.getBoundingClientRect();
    const menuWidth = 216;
    const menuHeight = 220;
    const left = Math.min(rect.right + 6, window.innerWidth - menuWidth - 12);
    const top = Math.min(rect.top, window.innerHeight - menuHeight - 12);
    setMenuState((prev) =>
      prev?.conversation.id === conv.id ? null : { conversation: conv, top, left },
    );
  };

  const renderConversationRow = (conv: ConversationItem, isMobile: boolean) => {
    const isActive = activeConversationId === conv.id && activeSection === "chat";
    const isMenuOpen = menuState?.conversation.id === conv.id;
    const isEditing = editingId === conv.id;

    if (isEditing) {
      return (
        <div
          key={conv.id}
          className="flex items-center gap-1 px-2 py-1 rounded-lg bg-[#2a2a2a] border border-white/15"
        >
          <input
            ref={renameInputRef}
            type="text"
            value={editingTitle}
            onChange={(e) => setEditingTitle(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                commitRename(conv);
              } else if (e.key === "Escape") {
                e.preventDefault();
                setEditingId(null);
              }
            }}
            onBlur={() => commitRename(conv)}
            className="flex-1 min-w-0 bg-transparent text-[13px] text-white focus:outline-none"
          />
          <button
            type="button"
            onMouseDown={(e) => {
              e.preventDefault();
              commitRename(conv);
            }}
            className="p-1 text-emerald-400 hover:text-emerald-300"
            title="Guardar"
          >
            <Check className="w-3.5 h-3.5" />
          </button>
        </div>
      );
    }

    return (
      <div
        key={conv.id}
        className={cn(
          "group relative flex items-center rounded-lg transition-colors",
          isActive || isMenuOpen
            ? "bg-white/[0.09] text-white"
            : "text-neutral-400 hover:bg-white/[0.05] hover:text-neutral-100",
        )}
      >
        <button
          type="button"
          onClick={() => {
            setMenuState(null);
            onSelectSection("chat");
            onSelectConversation(conv.id);
            if (isMobile) onCloseMobile();
          }}
          title={conv.title}
          className="flex-1 min-w-0 text-left px-2.5 py-2 text-[13px] truncate"
        >
          {conv.title}
        </button>

        <div className="flex items-center pr-1 shrink-0">
          {conv.is_pinned && (
            <Pin
              className={cn(
                "w-3.5 h-3.5 text-neutral-400 mr-0.5 transition-opacity",
                isMenuOpen ? "opacity-100" : "opacity-80 group-hover:opacity-100",
              )}
            />
          )}
          <button
            type="button"
            title="Opções da conversa"
            onClick={(e) => openMenu(e, conv)}
            className={cn(
              "p-1 rounded-md text-neutral-400 hover:text-white hover:bg-white/[0.08] transition-all",
              isMenuOpen || isActive
                ? "opacity-100"
                : "opacity-0 group-hover:opacity-100 focus:opacity-100",
            )}
          >
            <MoreHorizontal className="w-4 h-4" />
          </button>
        </div>
      </div>
    );
  };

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
          className="flex items-center px-1.5 py-1 rounded-lg hover:bg-white/[0.06] transition-colors"
        >
          <img src="/isla-gaia-mono.svg" alt="ISLA Gaia" className="h-8 w-auto" />
        </button>

        <div className="flex items-center gap-0.5">
          <button
            type="button"
            onClick={() => {
              setSearchQuery("");
              setSearchOpen(true);
            }}
            title="Pesquisar conversas (Ctrl+K)"
            className={cn(
              "p-2 rounded-lg transition-colors",
              searchOpen
                ? "bg-white/[0.08] text-white"
                : "text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.06]",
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
                    : "text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.05]",
                )}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
      </nav>

      {/* Conversations List */}
      <div className="flex-1 overflow-y-auto px-2.5 py-3 min-h-0 space-y-4">
        {pinnedConversations.length > 0 && (
          <div>
            <div className="px-2.5 pb-1.5 text-[11px] font-medium text-neutral-500">
              Fixadas
            </div>
            <div className="space-y-0.5">
              {pinnedConversations.map((conv) => renderConversationRow(conv, isMobile))}
            </div>
          </div>
        )}

        <div>
          <div className="px-2.5 pb-1.5 text-[11px] font-medium text-neutral-500">
            Recentes
          </div>
          {recentConversations.length === 0 && pinnedConversations.length === 0 ? (
            <p className="px-2.5 py-2 text-xs text-neutral-600">
              {normalizedQuery ? "Sem resultados para a pesquisa." : "Sem conversas guardadas."}
            </p>
          ) : (
            <div className="space-y-0.5">
              {displayedRecentConversations.map((conv) => renderConversationRow(conv, isMobile))}
              {hasMoreRecent && (
                <div ref={loadMoreSentinelRef} className="px-2.5 pt-2 pb-1 space-y-2.5">
                  <div className="h-3 w-3/4 rounded-full animate-chat-skeleton" />
                  <div className="h-3 w-1/2 rounded-full animate-chat-skeleton" />
                  <div className="h-3 w-2/3 rounded-full animate-chat-skeleton" />
                </div>
              )}
            </div>
          )}
        </div>

        {archivedConversations.length > 0 && (
          <div className="pt-1 border-t border-white/[0.06]">
            <button
              type="button"
              onClick={() => setShowArchived((prev) => !prev)}
              className="w-full flex items-center justify-between px-2.5 py-1.5 text-[11px] font-medium text-neutral-500 hover:text-neutral-300 transition-colors"
            >
              <span>Arquivadas ({archivedConversations.length})</span>
              {showArchived ? (
                <ChevronDown className="w-3.5 h-3.5" />
              ) : (
                <ChevronRight className="w-3.5 h-3.5" />
              )}
            </button>
            {showArchived && (
              <div className="space-y-0.5 mt-1">
                {archivedConversations.map((conv) => renderConversationRow(conv, isMobile))}
              </div>
            )}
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
          setSearchQuery("");
          setSearchOpen(true);
        }}
        title="Pesquisar conversas (Ctrl+K)"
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
                    : "text-neutral-400 hover:text-white hover:bg-white/[0.06]",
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
          isOpen ? "w-[268px]" : "w-[52px]",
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

      {/* Floating ChatGPT-style Conversation Context Menu */}
      {menuState && (
        <div
          ref={menuRef}
          style={{ top: menuState.top, left: menuState.left }}
          className="fixed z-[60] w-[216px] rounded-2xl bg-[#2f2f2f] border border-white/[0.08] shadow-[0_14px_40px_rgba(0,0,0,0.55)] p-1.5 text-[13px] text-neutral-100"
        >
          <button
            type="button"
            onClick={() => {
              onUpdateConversation(menuState.conversation.id, {
                is_pinned: !menuState.conversation.is_pinned,
              });
              setMenuState(null);
            }}
            className="w-full flex items-center justify-between px-3 py-2 rounded-xl hover:bg-white/[0.08] transition-colors"
          >
            <span className="flex items-center gap-2.5">
              {menuState.conversation.is_pinned ? (
                <PinOff className="w-4 h-4 text-neutral-300" />
              ) : (
                <Pin className="w-4 h-4 text-neutral-300" />
              )}
              <span>{menuState.conversation.is_pinned ? "Desafixar" : "Fixar"}</span>
            </span>
            <span className="text-[11px] text-neutral-500 font-mono">P</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setEditingId(menuState.conversation.id);
              setEditingTitle(menuState.conversation.title);
              setMenuState(null);
            }}
            className="w-full flex items-center justify-between px-3 py-2 rounded-xl hover:bg-white/[0.08] transition-colors"
          >
            <span className="flex items-center gap-2.5">
              <Pencil className="w-4 h-4 text-neutral-300" />
              <span>Renomear</span>
            </span>
            <span className="text-[11px] text-neutral-500 font-mono">R</span>
          </button>

          <button
            type="button"
            onClick={() => {
              onUpdateConversation(menuState.conversation.id, {
                is_archived: !menuState.conversation.is_archived,
              });
              setMenuState(null);
            }}
            className="w-full flex items-center justify-between px-3 py-2 rounded-xl hover:bg-white/[0.08] transition-colors"
          >
            <span className="flex items-center gap-2.5">
              {menuState.conversation.is_archived ? (
                <ArchiveRestore className="w-4 h-4 text-neutral-300" />
              ) : (
                <Archive className="w-4 h-4 text-neutral-300" />
              )}
              <span>{menuState.conversation.is_archived ? "Desarquivar" : "Arquivar"}</span>
            </span>
            <span className="text-[11px] text-neutral-500 font-mono">A</span>
          </button>

          <div className="my-1 h-px bg-white/[0.08]" />

          <button
            type="button"
            onClick={() => {
              setPendingDeleteConv(menuState.conversation);
              setMenuState(null);
            }}
            className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-red-400 hover:bg-red-500/10 hover:text-red-300 transition-colors"
          >
            <Trash2 className="w-4 h-4" />
            <span>Eliminar</span>
          </button>
        </div>
      )}

      {/* Modal de confirmação de eliminação (estilo limpo) */}
      {pendingDeleteConv && (
        <div
          className="fixed inset-0 z-[80] flex items-center justify-center px-4 bg-black/60 backdrop-blur-[2px]"
          onClick={() => setPendingDeleteConv(null)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-labelledby="delete-conv-title"
            className="w-full max-w-[420px] rounded-2xl bg-[#262626] border border-white/[0.1] shadow-[0_24px_64px_rgba(0,0,0,0.65)] p-5 animate-chat-step-enter"
          >
            <div className="flex items-start justify-between gap-3">
              <h2
                id="delete-conv-title"
                className="text-base font-semibold text-white tracking-tight"
              >
                Eliminar conversa?
              </h2>
              <button
                type="button"
                onClick={() => setPendingDeleteConv(null)}
                aria-label="Fechar"
                className="p-1 -m-1 rounded-lg text-neutral-400 hover:text-white hover:bg-white/[0.08] transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="mt-2.5 text-sm text-neutral-300 leading-relaxed">
              Esta ação não pode ser anulada. A conversa{" "}
              <span className="font-medium text-white">“{pendingDeleteConv.title}”</span> e todas
              as mensagens associadas serão eliminadas permanentemente.
            </p>

            <div className="mt-5 flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setPendingDeleteConv(null)}
                className="px-4 py-2 rounded-full bg-neutral-700/70 hover:bg-neutral-700 text-xs font-medium text-neutral-100 transition-colors cursor-pointer"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={() => {
                  const id = pendingDeleteConv.id;
                  setPendingDeleteConv(null);
                  onDeleteConversation(id);
                }}
                className="px-4 py-2 rounded-full bg-red-500/15 hover:bg-red-500/25 border border-red-500/25 text-xs font-medium text-red-400 hover:text-red-300 transition-colors cursor-pointer"
              >
                Eliminar conversa
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ChatGPT-style Search Chats Modal */}
      {searchOpen && (
        <div
          className="fixed inset-0 z-[70] flex items-start justify-center pt-[12vh] px-4 bg-black/55 backdrop-blur-[2px]"
          onClick={() => setSearchOpen(false)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-[600px] rounded-2xl bg-[#2a2a29] border border-white/[0.1] shadow-[0_24px_64px_rgba(0,0,0,0.65)] overflow-hidden animate-chat-step-enter"
          >
            {/* Search Input Header */}
            <div className="px-5 py-4 border-b border-white/[0.08] flex items-center gap-3">
              <input
                ref={searchInputRef}
                type="text"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setSearchSelectedIndex(0);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    e.preventDefault();
                    setSearchOpen(false);
                  } else if (e.key === "ArrowDown" && modalConversations.length > 0) {
                    e.preventDefault();
                    setSearchSelectedIndex((prev) => (prev + 1) % modalConversations.length);
                  } else if (e.key === "ArrowUp" && modalConversations.length > 0) {
                    e.preventDefault();
                    setSearchSelectedIndex(
                      (prev) => (prev - 1 + modalConversations.length) % modalConversations.length,
                    );
                  } else if (e.key === "Enter" && modalConversations.length > 0) {
                    e.preventDefault();
                    const picked =
                      modalConversations[searchSelectedIndex] ?? modalConversations[0];
                    if (picked) {
                      onSelectSection("chat");
                      onSelectConversation(picked.id);
                      setSearchOpen(false);
                      onCloseMobile();
                    }
                  }
                }}
                placeholder="Pesquisar..."
                className="flex-1 bg-transparent text-[15px] text-neutral-100 placeholder:text-neutral-400 focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setSearchOpen(false)}
                aria-label="Fechar pesquisa"
                className="p-1 rounded-lg text-neutral-400 hover:text-white hover:bg-white/[0.08] transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Results List */}
            <div className="px-3 py-3 max-h-[58vh] overflow-y-auto">
              <div className="px-3 pb-2 text-xs font-medium text-neutral-400">
                {normalizedQuery
                  ? isSearching
                    ? "A pesquisar nas conversas..."
                    : "Resultados"
                  : "Conversas recentes"}
              </div>
              {modalConversations.length === 0 ? (
                <p className="px-3 py-6 text-sm text-neutral-500 text-center">
                  Nenhuma conversa encontrada.
                </p>
              ) : (
                <div className="space-y-0.5">
                  {modalConversations.map((conv, idx) => {
                    const selected = idx === searchSelectedIndex;
                    return (
                      <button
                        key={conv.id}
                        type="button"
                        onMouseEnter={() => setSearchSelectedIndex(idx)}
                        onClick={() => {
                          onSelectSection("chat");
                          onSelectConversation(conv.id);
                          setSearchOpen(false);
                          onCloseMobile();
                        }}
                        className={cn(
                          "w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl text-left text-[14px] transition-colors",
                          selected
                            ? "bg-white/[0.09] text-white"
                            : "text-neutral-200 hover:bg-white/[0.06]",
                        )}
                      >
                        <div className="flex items-start gap-3 min-w-0">
                          <MessageCircle className="w-4 h-4 text-neutral-400 shrink-0 mt-0.5" />
                          <div className="min-w-0">
                            <div className="truncate">{conv.title}</div>
                            {conv.snippet && (
                              <div className="text-[11px] text-neutral-400 truncate mt-0.5">
                                {conv.snippet}
                              </div>
                            )}
                          </div>
                        </div>
                        {conv.is_pinned && (
                          <Pin className="w-3.5 h-3.5 text-neutral-400 shrink-0" />
                        )}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
