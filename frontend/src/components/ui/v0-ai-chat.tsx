import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowUpIcon,
  BarChart3,
  Database,
  FileSpreadsheet,
  FileText,
  GitCompareArrows,
  Loader2,
  Plus,
  Search,
  UserSearch,
} from "lucide-react";

import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

interface UseAutoResizeTextareaProps {
  minHeight: number;
  maxHeight?: number;
}

function useAutoResizeTextarea({ minHeight, maxHeight }: UseAutoResizeTextareaProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const adjustHeight = useCallback(
    (reset?: boolean) => {
      const textarea = textareaRef.current;
      if (!textarea) return;

      if (reset) {
        textarea.style.height = `${minHeight}px`;
        return;
      }

      textarea.style.height = `${minHeight}px`;
      const newHeight = Math.max(
        minHeight,
        Math.min(textarea.scrollHeight, maxHeight ?? Number.POSITIVE_INFINITY),
      );
      textarea.style.height = `${newHeight}px`;
    },
    [minHeight, maxHeight],
  );

  useEffect(() => {
    const textarea = textareaRef.current;
    if (textarea) {
      textarea.style.height = `${minHeight}px`;
    }
  }, [minHeight]);

  useEffect(() => {
    const handleResize = () => adjustHeight();
    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, [adjustHeight]);

  return { textareaRef, adjustHeight };
}

interface SlashCommand {
  command: string;
  label: string;
  description: string;
  prompt: string;
  icon: typeof BarChart3;
}

const SLASH_COMMANDS: SlashCommand[] = [
  {
    command: "/relatorio-isla",
    label: "Relatório Institucional ISLA",
    description: "Produção científica global com PDF e Excel",
    prompt: "Gera um relatório institucional do ISLA nos últimos 5 anos em PDF e Excel.",
    icon: FileText,
  },
  {
    command: "/relatorio-est",
    label: "Relatório da EST",
    description: "Top docentes, indexação Scopus/WoS e evolução anual",
    prompt:
      "Preciso de um relatório da produção científica da EST nos últimos cinco anos, com os docentes mais produtivos, publicações indexadas e evolução anual.",
    icon: BarChart3,
  },
  {
    command: "/relatorio-esg",
    label: "Relatório da ESG",
    description: "Indicadores e exportação PDF/Excel da ESG",
    prompt: "Quero a produção científica da ESG nos últimos 5 anos com relatório PDF e Excel.",
    icon: BarChart3,
  },
  {
    command: "/comparar",
    label: "Comparar Anos",
    description: "Evolução comparativa entre 2024 e 2025",
    prompt: "Mostra-me um relatório institucional do ISLA com comparação entre 2024 e 2025.",
    icon: GitCompareArrows,
  },
  {
    command: "/docente",
    label: "Consultar Docente",
    description: "Publicações, H-index e métricas de um docente",
    prompt: "Quantas publicações e qual o H-index tem o docente ",
    icon: UserSearch,
  },
  {
    command: "/tema",
    label: "Pesquisar Tema",
    description: "Publicações e autores por área ou palavra-chave",
    prompt: "Há investigação publicada sobre ",
    icon: Search,
  },
  {
    command: "/fontes",
    label: "Estado das Fontes",
    description: "Versão, registos e última sincronização",
    prompt: "Qual é o estado e a data da última atualização das fontes?",
    icon: Database,
  },
];

export interface VercelV0ChatProps {
  onSend?: (message: string) => void | Promise<void>;
  onNewChat?: () => void;
  onOpenExcelImport?: () => void;
  canUploadExcel?: boolean;
  isLoading?: boolean;
  compact?: boolean;
  placeholder?: string;
  userRole?: string;
}

export function VercelV0Chat({
  onSend,
  onNewChat,
  onOpenExcelImport,
  canUploadExcel = false,
  isLoading = false,
  compact = false,
  placeholder,
  userRole,
}: VercelV0ChatProps) {
  const [value, setValue] = useState("");
  const [mode, setMode] = useState<"chat" | "report">("chat");
  const [plusMenuOpen, setPlusMenuOpen] = useState(false);
  const [slashIndex, setSlashIndex] = useState(0);
  const plusMenuRef = useRef<HTMLDivElement>(null);

  const { textareaRef, adjustHeight } = useAutoResizeTextarea({
    minHeight: compact ? 44 : 52,
    maxHeight: 200,
  });

  const isSlashOpen = value.startsWith("/") && !value.includes("\n");
  const slashFilter = isSlashOpen ? value.slice(1).toLowerCase() : "";
  const filteredCommands = isSlashOpen
    ? SLASH_COMMANDS.filter(
        (c) =>
          c.command.toLowerCase().includes(slashFilter) ||
          c.label.toLowerCase().includes(slashFilter),
      )
    : [];

  useEffect(() => {
    setSlashIndex(0);
  }, [value]);

  useEffect(() => {
    if (!plusMenuOpen) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (plusMenuRef.current && !plusMenuRef.current.contains(e.target as Node)) {
        setPlusMenuOpen(false);
      }
    };
    window.addEventListener("mousedown", handlePointerDown);
    return () => window.removeEventListener("mousedown", handlePointerDown);
  }, [plusMenuOpen]);

  const applySlashCommand = (cmd: SlashCommand) => {
    setValue(cmd.prompt);
    requestAnimationFrame(() => {
      adjustHeight();
      textareaRef.current?.focus();
    });
  };

  const submitMessage = async (textToSend?: string) => {
    const raw = (textToSend ?? value).trim();
    if (!raw || isLoading) return;
    const finalMessage =
      mode === "report" &&
      !textToSend &&
      !raw.toLowerCase().includes("pdf") &&
      !raw.toLowerCase().includes("excel") &&
      !raw.toLowerCase().includes("relatório") &&
      !raw.toLowerCase().includes("relatorio")
        ? `Gera um relatório com exportação em PDF e Excel sobre: ${raw}`
        : raw;

    setValue("");
    adjustHeight(true);
    await onSend?.(finalMessage);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (isSlashOpen && filteredCommands.length > 0) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setSlashIndex((prev) => (prev + 1) % filteredCommands.length);
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setSlashIndex((prev) => (prev - 1 + filteredCommands.length) % filteredCommands.length);
        return;
      }
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        applySlashCommand(filteredCommands[slashIndex] ?? filteredCommands[0]);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        setValue("");
        return;
      }
    }

    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void submitMessage();
    }
  };

  const resolvedPlaceholder =
    placeholder ??
    (mode === "report"
      ? "Descreve o relatório PDF e Excel a gerar (ou escreve / para comandos)..."
      : "Escreve / para ver comandos e análises rápidas...");

  return (
    <div
      className={cn(
        "flex flex-col items-center w-full mx-auto",
        compact ? "max-w-3xl px-4 pb-4 pt-2" : "max-w-3xl px-4 py-8 space-y-8",
      )}
    >
      {!compact && (
        <div className="text-center space-y-3">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-white/[0.08] bg-[#2a2a2a] text-[11px] font-mono tracking-wider uppercase text-neutral-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            ISLA · Agente Científico & Institucional
          </div>
          <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-white">
            O que queres analisar hoje?
          </h1>
          <p className="text-sm text-neutral-400 max-w-xl mx-auto leading-relaxed">
            Consulta o Portal Científico e os dados de docentes em linguagem natural, com cálculos
            determinísticos, citação de fontes e exportação imediata em PDF e Excel.
          </p>
        </div>
      )}

      <div className="w-full relative">
        {/* Slash Commands Popover */}
        {isSlashOpen && filteredCommands.length > 0 && (
          <div className="absolute bottom-full left-0 right-0 mb-2 z-30 rounded-2xl bg-[#2a2a29] border border-white/[0.1] shadow-[0_16px_40px_rgba(0,0,0,0.5)] p-1.5 max-h-72 overflow-y-auto">
            <div className="px-3 py-1.5 text-[11px] font-medium text-neutral-400">
              Comandos rápidos
            </div>
            {filteredCommands.map((cmd, idx) => {
              const Icon = cmd.icon;
              const selected = idx === slashIndex;
              return (
                <button
                  key={cmd.command}
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    applySlashCommand(cmd);
                  }}
                  onMouseEnter={() => setSlashIndex(idx)}
                  className={cn(
                    "w-full flex items-center justify-between gap-3 px-3 py-2 rounded-xl text-left transition-colors",
                    selected ? "bg-white/[0.1] text-white" : "text-neutral-300 hover:bg-white/[0.06]",
                  )}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <Icon className="w-4 h-4 text-neutral-400 shrink-0" />
                    <div className="min-w-0">
                      <div className="text-[13px] font-medium truncate">{cmd.label}</div>
                      <div className="text-[11px] text-neutral-400 truncate">{cmd.description}</div>
                    </div>
                  </div>
                  <span className="text-[11px] font-mono text-neutral-500 shrink-0">
                    {cmd.command}
                  </span>
                </button>
              );
            })}
          </div>
        )}

        {/* Composer Surface */}
        <div className="relative bg-[#2b2b2b] rounded-2xl border border-white/[0.1] shadow-[0_12px_36px_rgba(0,0,0,0.35)] focus-within:border-white/[0.2] transition-colors">
          <div className="overflow-y-auto">
            <Textarea
              ref={textareaRef}
              value={value}
              disabled={isLoading}
              onChange={(e) => {
                setValue(e.target.value);
                adjustHeight();
              }}
              onKeyDown={handleKeyDown}
              placeholder={resolvedPlaceholder}
              className={cn(
                "w-full px-4 pt-3.5 pb-1.5",
                "resize-none",
                "bg-transparent",
                "border-none",
                "text-neutral-100 text-[15px] leading-relaxed",
                "focus:outline-none",
                "focus-visible:ring-0 focus-visible:ring-offset-0",
                "placeholder:text-neutral-400/75 placeholder:text-[14.5px]",
                compact ? "min-h-[44px]" : "min-h-[52px]",
              )}
              style={{ overflow: "hidden" }}
            />
          </div>

          <div className="flex items-center justify-between px-3 pb-2.5 pt-1 gap-2">
            {/* Left controls: + and Chat | Relatório segmented pill */}
            <div className="flex items-center gap-2">
              <div className="relative" ref={plusMenuRef}>
                <button
                  type="button"
                  onClick={() => setPlusMenuOpen((prev) => !prev)}
                  title="Ações rápidas"
                  className={cn(
                    "w-8 h-8 rounded-lg flex items-center justify-center transition-colors",
                    plusMenuOpen
                      ? "bg-white/[0.12] text-white"
                      : "text-neutral-400 hover:text-white hover:bg-white/[0.08]",
                  )}
                >
                  <Plus className="w-4 h-4" />
                </button>

                {plusMenuOpen && (
                  <div className="absolute bottom-full left-0 mb-2 w-56 rounded-2xl bg-[#2f2f2f] border border-white/[0.1] shadow-2xl p-1.5 z-30 text-[13px]">
                    <button
                      type="button"
                      onClick={() => {
                        setPlusMenuOpen(false);
                        setValue("/");
                        requestAnimationFrame(() => textareaRef.current?.focus());
                      }}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-neutral-200 hover:bg-white/[0.08] transition-colors"
                    >
                      <Search className="w-4 h-4 text-neutral-400" />
                      <span>Ver comandos (/)</span>
                    </button>

                    {onNewChat && (
                      <button
                        type="button"
                        onClick={() => {
                          setPlusMenuOpen(false);
                          onNewChat();
                        }}
                        className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-neutral-200 hover:bg-white/[0.08] transition-colors"
                      >
                        <Plus className="w-4 h-4 text-neutral-400" />
                        <span>Novo chat</span>
                      </button>
                    )}

                    {canUploadExcel && onOpenExcelImport && (
                      <button
                        type="button"
                        onClick={() => {
                          setPlusMenuOpen(false);
                          onOpenExcelImport();
                        }}
                        className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-neutral-200 hover:bg-white/[0.08] transition-colors"
                      >
                        <FileSpreadsheet className="w-4 h-4 text-emerald-400" />
                        <span>Importar Excel</span>
                      </button>
                    )}
                  </div>
                )}
              </div>

              {/* Segmented Mode Pill */}
              <div className="inline-flex items-center p-0.5 rounded-lg bg-white/[0.05] border border-white/[0.06]">
                <button
                  type="button"
                  onClick={() => setMode("chat")}
                  className={cn(
                    "px-2.5 py-1 rounded-md text-xs font-medium transition-all",
                    mode === "chat"
                      ? "bg-white/[0.12] text-white shadow-sm"
                      : "text-neutral-400 hover:text-neutral-200",
                  )}
                >
                  Chat
                </button>
                <button
                  type="button"
                  onClick={() => setMode("report")}
                  className={cn(
                    "px-2.5 py-1 rounded-md text-xs font-medium transition-all",
                    mode === "report"
                      ? "bg-white/[0.12] text-white shadow-sm"
                      : "text-neutral-400 hover:text-neutral-200",
                  )}
                >
                  Relatório
                </button>
              </div>
            </div>

            {/* Right controls: Model badge + Send */}
            <div className="flex items-center gap-2.5">
              <div className="hidden sm:flex items-center gap-1.5 text-xs">
                <span className="font-medium text-neutral-200">qwen2.5:7b</span>
                <span className="text-neutral-500">Local</span>
                <span className="px-2 py-0.5 rounded-full bg-white/[0.06] border border-white/[0.06] text-[11px] text-neutral-400">
                  Determinístico
                </span>
              </div>

              <button
                type="button"
                disabled={!value.trim() || isLoading}
                onClick={() => void submitMessage()}
                className={cn(
                  "w-8 h-8 rounded-lg text-sm transition-all flex items-center justify-center",
                  value.trim() && !isLoading
                    ? "bg-white text-black hover:bg-neutral-200 cursor-pointer shadow-sm"
                    : "text-neutral-500 bg-white/[0.06] cursor-not-allowed",
                )}
              >
                {isLoading ? (
                  <Loader2 className="w-4 h-4 animate-spin text-neutral-300" />
                ) : (
                  <ArrowUpIcon
                    className={cn("w-4 h-4", value.trim() ? "text-black" : "text-neutral-500")}
                  />
                )}
                <span className="sr-only">Enviar</span>
              </button>
            </div>
          </div>
        </div>

        {!compact && (
          <div className="flex flex-wrap items-center justify-center gap-2.5 mt-4">
            <ActionButton
              icon={<BarChart3 className="w-3.5 h-3.5 text-emerald-400" />}
              label="Relatório EST (últimos 5 anos)"
              onClick={() =>
                void submitMessage(
                  "Preciso de um relatório da produção científica da EST nos últimos cinco anos, com os docentes mais produtivos, publicações indexadas e evolução anual.",
                )
              }
            />
            <ActionButton
              icon={<GitCompareArrows className="w-3.5 h-3.5 text-neutral-300" />}
              label="Comparar 2024 vs 2025"
              onClick={() =>
                void submitMessage(
                  "Mostra-me um relatório institucional do ISLA com comparação entre 2024 e 2025.",
                )
              }
            />
            <ActionButton
              icon={<UserSearch className="w-3.5 h-3.5 text-neutral-300" />}
              label={userRole === "faculty" ? "Minhas publicações" : "Produção da ESG"}
              onClick={() =>
                void submitMessage(
                  userRole === "faculty"
                    ? "Mostra-me as minhas publicações e indicadores científicos."
                    : "Quero a produção científica da ESG nos últimos 5 anos com relatório PDF e Excel.",
                )
              }
            />
            <ActionButton
              icon={<Database className="w-3.5 h-3.5 text-neutral-300" />}
              label="Estado das fontes"
              onClick={() =>
                void submitMessage("Qual é o estado e a data da última atualização das fontes?")
              }
            />
            {canUploadExcel && onOpenExcelImport && (
              <ActionButton
                icon={<FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400" />}
                label="Importar Excel de Docentes"
                onClick={onOpenExcelImport}
              />
            )}
          </div>
        )}
      </div>
    </div>
  );
}

interface ActionButtonProps {
  icon: React.ReactNode;
  label: string;
  onClick?: () => void;
}

function ActionButton({ icon, label, onClick }: ActionButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex items-center gap-2 px-3.5 py-2 bg-[#2a2a2a] hover:bg-[#333333] rounded-full border border-white/[0.08] hover:border-white/[0.16] text-neutral-300 hover:text-white transition-colors"
    >
      {icon}
      <span className="text-xs font-medium">{label}</span>
    </button>
  );
}
