import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowUpIcon,
  BarChart3,
  Check,
  ChevronDown,
  Database,
  FileSpreadsheet,
  FileText,
  GitCompareArrows,
  Loader2,
  Maximize2,
  Minimize2,
  Plus,
  Search,
  Square,
  UserSearch,
  X,
  Zap,
} from "lucide-react";

import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import type { ModelTier } from "@/types/api";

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
  onSteer?: (message: string) => void | Promise<void>;
  onStop?: () => void;
  onNewChat?: () => void;
  onOpenExcelImport?: () => void;
  canUploadExcel?: boolean;
  isLoading?: boolean;
  compact?: boolean;
  placeholder?: string;
  userRole?: string;
  modelTier?: ModelTier;
  onChangeModelTier?: (tier: ModelTier) => void;
}

const MODEL_OPTIONS: Array<{
  id: ModelTier;
  label: string;
  modelLabel: string;
  hint: string;
  external?: boolean;
}> = [
  {
    id: "fast",
    label: "Rápido",
    modelLabel: "Qwen 2.5 7B",
    hint: "Padrão · 100% GPU · ~6,9s (P1–P10)",
  },
  {
    id: "balanced",
    label: "Médio",
    modelLabel: "Qwen 3.5 9B",
    hint: "Equilíbrio · 5/10 P1–P10 · ~12s",
  },
  {
    id: "accurate",
    label: "Lento",
    modelLabel: "Qwen 2.5 14B",
    hint: "GPU+RAM · mais rigor SQL · ~39s",
  },
  {
    id: "cloud",
    label: "Cloud",
    modelLabel: "DeepSeek V4.1 Flash",
    hint: "Externo · OpenRouter · 6/6 N1–N6 · ~3,2s",
    external: true,
  },
];

const SINGLE_LINE_HEIGHT = 36;
const MAX_TEXTAREA_HEIGHT = 200;

export function VercelV0Chat({
  onSend,
  onSteer,
  onStop,
  onNewChat,
  onOpenExcelImport,
  canUploadExcel = false,
  isLoading = false,
  compact = false,
  placeholder,
  userRole,
  modelTier = "fast",
  onChangeModelTier,
}: VercelV0ChatProps) {
  const [value, setValue] = useState("");
  const [mode, setMode] = useState<"chat" | "report">("chat");
  const [isMultiLine, setIsMultiLine] = useState(false);
  const [forceExpanded, setForceExpanded] = useState(false);
  const [plusMenuOpen, setPlusMenuOpen] = useState(false);
  const [modelMenuOpen, setModelMenuOpen] = useState(false);
  const [confirmCloudOpen, setConfirmCloudOpen] = useState(false);
  const [slashIndex, setSlashIndex] = useState(0);

  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const plusMenuRef = useRef<HTMLDivElement>(null);
  const modelMenuRef = useRef<HTMLDivElement>(null);
  const isMultiLineRef = useRef(false);
  const collapseAtLengthRef = useRef<number | null>(null);

  const currentModel = MODEL_OPTIONS.find((m) => m.id === modelTier) ?? MODEL_OPTIONS[0];

  const isExpanded = isMultiLine || forceExpanded;

  const syncTextareaLayout = useCallback((nextValue: string, reset?: boolean) => {
    const textarea = textareaRef.current;
    if (!textarea) return;

    if (reset || !nextValue) {
      textarea.style.height = `${SINGLE_LINE_HEIGHT}px`;
      collapseAtLengthRef.current = null;
      isMultiLineRef.current = false;
      setIsMultiLine(false);
      return;
    }

    textarea.style.height = `${SINGLE_LINE_HEIGHT}px`;
    const scrollH = textarea.scrollHeight;
    const hasNewline = nextValue.includes("\n");
    const wrapped = scrollH > SINGLE_LINE_HEIGHT + 8;

    let nextMulti = isMultiLineRef.current;
    if (!isMultiLineRef.current) {
      if (hasNewline || wrapped) {
        collapseAtLengthRef.current = hasNewline ? null : Math.max(0, nextValue.length - 6);
        nextMulti = true;
      }
    } else if (!hasNewline) {
      if (collapseAtLengthRef.current === null && !wrapped) {
        nextMulti = false;
      } else if (
        collapseAtLengthRef.current !== null &&
        nextValue.length <= collapseAtLengthRef.current
      ) {
        collapseAtLengthRef.current = null;
        nextMulti = false;
      }
    }

    const clamped = Math.max(
      SINGLE_LINE_HEIGHT,
      Math.min(scrollH, MAX_TEXTAREA_HEIGHT),
    );
    textarea.style.height = `${clamped}px`;
    if (nextMulti !== isMultiLineRef.current) {
      isMultiLineRef.current = nextMulti;
      setIsMultiLine(nextMulti);
    }
  }, []);

  useEffect(() => {
    const handleResize = () => syncTextareaLayout(value);
    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, [syncTextareaLayout, value]);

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
    if (!plusMenuOpen && !modelMenuOpen) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (plusMenuRef.current && !plusMenuRef.current.contains(e.target as Node)) {
        setPlusMenuOpen(false);
      }
      if (modelMenuRef.current && !modelMenuRef.current.contains(e.target as Node)) {
        setModelMenuOpen(false);
      }
    };
    window.addEventListener("mousedown", handlePointerDown);
    return () => window.removeEventListener("mousedown", handlePointerDown);
  }, [plusMenuOpen, modelMenuOpen]);

  const applySlashCommand = (cmd: SlashCommand) => {
    setValue(cmd.prompt);
    requestAnimationFrame(() => {
      syncTextareaLayout(cmd.prompt);
      textareaRef.current?.focus();
    });
  };

  const submitMessage = async (textToSend?: string, steerNow = false) => {
    const raw = (textToSend ?? value).trim();
    if (!raw) return;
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
    setForceExpanded(false);
    syncTextareaLayout("", true);
    if (steerNow && isLoading && onSteer) {
      await onSteer(finalMessage);
      return;
    }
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
        syncTextareaLayout("", true);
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
      ? "Descreve o relatório PDF e Excel..."
      : "Escreve / para comandos ou pergunta...");

  return (
    <div
      className={cn(
        "flex flex-col items-center w-full mx-auto",
        compact ? "max-w-3xl px-4 pb-4 pt-2" : "max-w-3xl px-4 py-8 space-y-8",
      )}
    >
      {!compact && (
        <div className="text-center space-y-2.5">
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
          <div className="absolute bottom-full left-0 right-0 mb-2 z-30 rounded-2xl bg-[#2a2a29] border border-white/[0.1] shadow-[0_16px_40px_rgba(0,0,0,0.5)] p-1.5 max-h-72 overflow-y-auto animate-chat-step-enter">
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

        {/* Morphing Composer Surface (Single-line pill <-> Multi-line expanded card) */}
        <div
          className={cn(
            "relative bg-[#2b2b2b] border border-white/[0.1] shadow-[0_12px_36px_rgba(0,0,0,0.35)] focus-within:border-white/[0.2]",
            "flex flex-wrap items-center transition-all duration-200 ease-out",
            isExpanded
              ? "rounded-[22px] px-3.5 pt-3 pb-2.5 gap-y-2"
              : "rounded-[28px] px-2.5 py-1.5 gap-x-1.5",
          )}
        >
          {/* Optional expand/collapse button in expanded mode (top-right, like ChatGPT) */}
          {isExpanded && (
            <button
              type="button"
              onClick={() => {
                setForceExpanded((prev) => !prev);
                textareaRef.current?.focus();
              }}
              title={forceExpanded ? "Reduzir caixa" : "Expandir caixa"}
              className="absolute top-2.5 right-3 p-1.5 rounded-lg text-neutral-500 hover:text-neutral-200 hover:bg-white/[0.06] transition-colors z-10"
            >
              {forceExpanded ? (
                <Minimize2 className="w-3.5 h-3.5" />
              ) : (
                <Maximize2 className="w-3.5 h-3.5" />
              )}
            </button>
          )}

          {/* Textarea stays mounted in the exact same parent to preserve focus during morph */}
          <div
            className={cn(
              "transition-all duration-200 ease-out",
              isExpanded
                ? "order-1 w-full basis-full pr-8"
                : "order-2 flex-1 min-w-[140px]",
            )}
          >
            <Textarea
              ref={textareaRef}
              value={value}
              disabled={isLoading}
              rows={1}
              onChange={(e) => {
                const next = e.target.value;
                setValue(next);
                syncTextareaLayout(next);
              }}
              onKeyDown={handleKeyDown}
              placeholder={resolvedPlaceholder}
              className={cn(
                "w-full resize-none bg-transparent border-none",
                "text-neutral-100 text-[15px] leading-6",
                "focus:outline-none focus-visible:ring-0 focus-visible:ring-offset-0",
                "placeholder:text-neutral-400/75 placeholder:text-[14.5px]",
                "min-h-[36px] py-1.5 px-2",
              )}
              style={{
                height: `${SINGLE_LINE_HEIGHT}px`,
                overflowY: isMultiLine ? "auto" : "hidden",
              }}
            />
          </div>

          {/* Left controls: + button & Chat | Relatório mode pill */}
          <div
            className={cn(
              "flex items-center gap-1.5 shrink-0 transition-all duration-200",
              isExpanded ? "order-2" : "order-1",
            )}
          >
            <div className="relative" ref={plusMenuRef}>
              <button
                type="button"
                onClick={() => setPlusMenuOpen((prev) => !prev)}
                title="Ações rápidas"
                className={cn(
                  "w-8 h-8 rounded-full flex items-center justify-center transition-colors",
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

            {isExpanded && (
              <div className="inline-flex items-center p-0.5 rounded-lg bg-white/[0.05] border border-white/[0.06] animate-chat-step-enter">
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
            )}
          </div>

          {/* Right controls: Mode pill (compact) / Model badge + Send */}
          <div className="order-3 ml-auto flex items-center gap-2 shrink-0">
            {!isExpanded && (
              <div className="hidden sm:inline-flex items-center p-0.5 rounded-full bg-white/[0.05] border border-white/[0.06]">
                <button
                  type="button"
                  onClick={() => setMode("chat")}
                  className={cn(
                    "px-2.5 py-1 rounded-full text-xs font-medium transition-all",
                    mode === "chat"
                      ? "bg-white/[0.12] text-white"
                      : "text-neutral-400 hover:text-neutral-200",
                  )}
                >
                  Chat
                </button>
                <button
                  type="button"
                  onClick={() => setMode("report")}
                  className={cn(
                    "px-2.5 py-1 rounded-full text-xs font-medium transition-all",
                    mode === "report"
                      ? "bg-white/[0.12] text-white"
                      : "text-neutral-400 hover:text-neutral-200",
                  )}
                >
                  Relatório
                </button>
              </div>
            )}

            <div className="relative" ref={modelMenuRef}>
              <button
                type="button"
                onClick={() => setModelMenuOpen((prev) => !prev)}
                title={`Perfil atual: ${currentModel.label} (${currentModel.modelLabel})`}
                className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs text-neutral-300 hover:text-white hover:bg-white/[0.08] transition-colors"
              >
                <span className="font-medium">{currentModel.label}</span>
                <span className="hidden sm:inline text-neutral-500">· {currentModel.modelLabel}</span>
                <ChevronDown className="w-3.5 h-3.5 text-neutral-400" />
              </button>

              {modelMenuOpen && (
                <div className="absolute bottom-full right-0 mb-2 w-64 rounded-2xl bg-[#2f2f2f] border border-white/[0.1] shadow-2xl p-1.5 z-30 text-[13px]">
                  <div className="px-3 py-1 text-[11px] font-medium text-neutral-400">
                    Velocidade & Precisão
                  </div>
                  {MODEL_OPTIONS.map((opt) => {
                    const selected = opt.id === currentModel.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => {
                          setModelMenuOpen(false);
                          if (opt.external && modelTier !== opt.id) {
                            setConfirmCloudOpen(true);
                            return;
                          }
                          onChangeModelTier?.(opt.id);
                        }}
                        className={cn(
                          "w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-left transition-colors",
                          selected ? "bg-white/[0.1] text-white" : "text-neutral-200 hover:bg-white/[0.06]",
                        )}
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5 font-medium">
                            <span>{opt.label}</span>
                            <span className="text-[11px] text-neutral-400 font-normal">
                              · {opt.modelLabel}
                            </span>
                            {opt.external && (
                              <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 text-[9px] font-medium">
                                Externo
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] text-neutral-400 truncate">{opt.hint}</div>
                        </div>
                        {selected && <Check className="w-4 h-4 text-emerald-400 shrink-0" />}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {isLoading && value.trim() && onSteer && (
              <button
                type="button"
                onClick={() => void submitMessage(undefined, true)}
                title="Interromper resposta atual e enviar esta já"
                className="h-8 px-2.5 rounded-full text-[11px] font-medium bg-amber-500/20 text-amber-200 border border-amber-400/30 hover:bg-amber-500/30 transition-colors flex items-center gap-1 cursor-pointer"
              >
                <Zap className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Interpolar já</span>
              </button>
            )}

            {isLoading && !value.trim() && onStop ? (
              <button
                type="button"
                onClick={onStop}
                title="Parar geração atual"
                className="w-8 h-8 rounded-full bg-white text-black hover:bg-neutral-200 transition-all flex items-center justify-center cursor-pointer shadow-sm"
              >
                <Square className="w-3.5 h-3.5 fill-black text-black" />
                <span className="sr-only">Parar</span>
              </button>
            ) : (
              <button
                type="button"
                disabled={!value.trim()}
                onClick={() => void submitMessage()}
                title={isLoading ? "Adicionar à fila de espera" : "Enviar"}
                className={cn(
                  "w-8 h-8 rounded-full text-sm transition-all flex items-center justify-center",
                  value.trim()
                    ? isLoading
                      ? "bg-emerald-400 text-black hover:bg-emerald-300 cursor-pointer shadow-sm"
                      : "bg-white text-black hover:bg-neutral-200 cursor-pointer shadow-sm"
                    : "text-neutral-500 bg-white/[0.08] cursor-not-allowed",
                )}
              >
                {isLoading && !value.trim() ? (
                  <Loader2 className="w-4 h-4 animate-spin text-neutral-300" />
                ) : (
                  <ArrowUpIcon
                    className={cn("w-4 h-4", value.trim() ? "text-black" : "text-neutral-500")}
                  />
                )}
                <span className="sr-only">{isLoading ? "Adicionar à fila" : "Enviar"}</span>
              </button>
            )}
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

      {confirmCloudOpen && (
        <div
          className="fixed inset-0 z-[80] flex items-center justify-center px-4 bg-black/60 backdrop-blur-[2px]"
          onClick={() => setConfirmCloudOpen(false)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-labelledby="confirm-cloud-title"
            className="w-full max-w-[440px] rounded-2xl bg-[#262626] border border-white/[0.1] shadow-[0_24px_64px_rgba(0,0,0,0.65)] p-5 animate-chat-step-enter"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                <h2
                  id="confirm-cloud-title"
                  className="text-base font-semibold text-white tracking-tight"
                >
                  Usar modelo externo (DeepSeek)?
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setConfirmCloudOpen(false)}
                aria-label="Fechar"
                className="p-1 -m-1 rounded-lg text-neutral-400 hover:text-white hover:bg-white/[0.08] transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="mt-3 space-y-2 text-sm text-neutral-300 leading-relaxed">
              <p>
                Este modelo corre via <strong className="text-white">OpenRouter</strong> (servidor
                externo fora da rede local do ISLA).
              </p>
              <p className="text-xs text-neutral-400">
                A pergunta e o contexto necessário para responder serão enviados para fora da
                infraestrutura local e podem gerar custos na conta OpenRouter. O porteiro local{" "}
                <strong className="text-neutral-200">SIM/NAO</strong>, o{" "}
                <strong className="text-neutral-200">RBAC</strong> e o{" "}
                <strong className="text-neutral-200">SQL só-leitura</strong> continuam ativos.
              </p>
            </div>

            <div className="mt-5 flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmCloudOpen(false)}
                className="px-4 py-2 rounded-full bg-neutral-700/70 hover:bg-neutral-700 text-xs font-medium text-neutral-100 transition-colors cursor-pointer"
              >
                Manter local
              </button>
              <button
                type="button"
                onClick={() => {
                  onChangeModelTier?.("cloud");
                  setConfirmCloudOpen(false);
                }}
                className="px-4 py-2 rounded-full bg-amber-500/20 hover:bg-amber-500/30 border border-amber-400/30 text-xs font-medium text-amber-300 hover:text-amber-200 transition-colors cursor-pointer"
              >
                Confirmar e usar DeepSeek
              </button>
            </div>
          </div>
        </div>
      )}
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
