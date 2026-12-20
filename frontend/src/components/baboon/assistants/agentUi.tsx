// ============================================================
// SAVANNAZ BABOON - AGENTES - PEÇAS COMUNS DAS PÁGINAS
// ============================================================
//
// Peças visuais usadas pelas páginas de Inteligência artificial,
// todas com os tokens do SAVANNAZ:
//
// - AgentHeaderSlot / AgentHeaderActions: os botões principais de
//   cada página ficam no cabeçalho, ao lado do título;
// - AgentMetrics: faixa de números (só números que o Lion calcula);
// - AgentSummary e AgentMeter: resumo da página e barra "N de M";
// - AgentCatalogBar: abas com contagem, busca, filtros e grade/lista;
// - AgentCard: cartão enxuto (topo, título, linha de detalhes e
//   rodapé de ações);
// - AgentActionMenu: menu "..." com as ações que a pessoa pode usar.
//
// Nenhuma peça busca dados: cada página passa o que mostrar e o que
// cada botão faz. As permissões continuam sendo conferidas pelo
// servidor.
// ============================================================

import {
    createContext,
    Fragment,
    useCallback,
    useContext,
    useEffect,
    useId,
    useLayoutEffect,
    useRef,
    useState,
    type KeyboardEvent,
    type ReactNode,
} from "react";
import { createPortal } from "react-dom";

import { LayoutGrid, List, MoreHorizontal, SlidersHorizontal } from "lucide-react";

import { Button, IconButton } from "../../ui/Button";
import SearchField from "../../ui/SearchField";
import { t } from "../../../i18n/index.ts";

// ---------- Botões no cabeçalho da página ----------

const HeaderSlotContext = createContext<HTMLElement | null>(null);

export const AgentHeaderSlotProvider = HeaderSlotContext.Provider;

/** Põe os filhos no cabeçalho da página; sem cabeçalho, desenha no lugar. */
export function AgentHeaderActions({ children }: { children: ReactNode }) {
    const slot = useContext(HeaderSlotContext);
    if (!slot) return <div className="agent-header-actions agent-header-actions--inline">{children}</div>;
    return createPortal(children, slot);
}

// ---------- Faixa de números ----------

export interface AgentMetric {
    label: string;
    value: ReactNode;
    hint?: string;
    icon?: ReactNode;
}

/** Resumo curto de uma página: ícone, número e nome. Só números que o Lion já tem. */
export function AgentSummary({ label, metrics }: { label: string; metrics: AgentMetric[] }) {
    return (
        <section className="agent-summary" aria-label={label}>
            {metrics.map((metric) => (
                <div key={metric.label} className="agent-summary__item">
                    <span className="agent-summary__icon" aria-hidden="true">{metric.icon}</span>
                    <div className="agent-summary__text">
                        <strong>{metric.value}</strong>
                        <span>{metric.label}</span>
                    </div>
                </div>
            ))}
        </section>
    );
}

/** Barra "N de M" de um cartão. */
export function AgentMeter({ label, name, value, total }: { label: string; name: string; value: number; total: number }) {
    return (
        <div className="agent-meter">
            <div className="agent-meter__head">
                <span>{label}</span>
                <span>{t("{value} de {total}", { value, total })}</span>
            </div>
            <div
                className="agent-meter__track"
                role="meter"
                aria-label={t("{label} de {name}", { label, name })}
                aria-valuemin={0}
                aria-valuenow={value}
                aria-valuemax={total}
                aria-valuetext={t("{value} de {total}", { value, total })}
            >
                <span style={{ width: `${total > 0 ? (value / total) * 100 : 0}%` }} />
            </div>
        </div>
    );
}

export function AgentMetrics({ label, metrics }: { label: string; metrics: AgentMetric[] }) {
    return (
        <section className="agent-metrics" aria-label={label}>
            {metrics.map((metric) => (
                <div key={metric.label} className="agent-metric">
                    <span className="agent-metric__label">
                        {metric.icon}
                        {metric.label}
                    </span>
                    <strong className="agent-metric__value">{metric.value}</strong>
                    {metric.hint && <small className="agent-metric__hint">{metric.hint}</small>}
                </div>
            ))}
        </section>
    );
}

// ---------- Barra do catálogo ----------

export interface AgentTab<T extends string> {
    id: T;
    label: string;
    count?: number;
    icon?: ReactNode;
}

export type AgentViewMode = "grid" | "list";

interface AgentCatalogBarProps<T extends string> {
    tabsLabel: string;
    tabs: AgentTab<T>[];
    activeTab: T;
    onTabChange: (tab: T) => void;
    searchLabel: string;
    searchPlaceholder: string;
    query: string;
    onQueryChange: (value: string) => void;
    /** Quantos filtros extras estão ligados; sem onToggleFilters, sem botão. */
    filtersActive?: number;
    filtersOpen?: boolean;
    filtersPanelId?: string;
    onToggleFilters?: () => void;
    view?: AgentViewMode;
    onViewChange?: (view: AgentViewMode) => void;
}

export function AgentCatalogBar<T extends string>({
    tabsLabel,
    tabs,
    activeTab,
    onTabChange,
    searchLabel,
    searchPlaceholder,
    query,
    onQueryChange,
    filtersActive = 0,
    filtersOpen = false,
    filtersPanelId,
    onToggleFilters,
    view,
    onViewChange,
}: AgentCatalogBarProps<T>) {
    return (
        <div className="agent-catalogbar">
            <div className="agent-catalogbar__tabs" role="group" aria-label={tabsLabel}>
                {tabs.map((tab) => (
                    <button
                        key={tab.id}
                        type="button"
                        className={`agent-catalogbar__tab${tab.id === activeTab ? " is-active" : ""}`}
                        aria-pressed={tab.id === activeTab}
                        onClick={() => onTabChange(tab.id)}
                    >
                        {tab.icon}
                        <span>{tab.label}</span>
                        {tab.count !== undefined && <b>{tab.count}</b>}
                    </button>
                ))}
            </div>
            <div className="agent-catalogbar__tools">
                <SearchField
                    label={searchLabel}
                    placeholder={searchPlaceholder}
                    value={query}
                    onValueChange={onQueryChange}
                    containerClassName="agent-catalogbar__search"
                    clearLabel={t("Limpar busca")}
                />
                {onToggleFilters && (
                    <Button
                        variant={filtersOpen || filtersActive ? "secondary" : "ghost"}
                        size="sm"
                        aria-expanded={filtersOpen}
                        aria-controls={filtersPanelId}
                        onClick={onToggleFilters}
                    >
                        <SlidersHorizontal size={15} aria-hidden="true" />
                        {filtersActive ? t("Filtros ({filtersActive})", { filtersActive }) : t("Filtros")}
                    </Button>
                )}
                {view && onViewChange && (
                    <div className="agent-view-toggle" role="group" aria-label={t("Exibição")}>
                        <IconButton
                            size="sm"
                            label={t("Grade")}
                            tooltip={t("Grade")}
                            variant={view === "grid" ? "secondary" : "ghost"}
                            aria-pressed={view === "grid"}
                            icon={<LayoutGrid size={15} aria-hidden="true" />}
                            onClick={() => onViewChange("grid")}
                        />
                        <IconButton
                            size="sm"
                            label={t("Lista")}
                            tooltip={t("Lista")}
                            variant={view === "list" ? "secondary" : "ghost"}
                            aria-pressed={view === "list"}
                            icon={<List size={15} aria-hidden="true" />}
                            onClick={() => onViewChange("list")}
                        />
                    </div>
                )}
            </div>
        </div>
    );
}

// ---------- Menu "..." ----------

export interface AgentMenuItem {
    label: string;
    // Título do grupo. Aparece quando muda de um item para o outro.
    group?: string;
    icon?: ReactNode;
    onSelect: () => void;
    danger?: boolean;
    disabled?: boolean;
}

export function AgentActionMenu({ label, items, disabled, trigger }: {
    label: string;
    items: AgentMenuItem[];
    disabled?: boolean;
    // Texto do botão. Sem ele, o botão é o de três pontos.
    trigger?: ReactNode;
}) {
    const [open, setOpen] = useState(false);
    const [position, setPosition] = useState<{ top: number; right: number } | null>(null);
    const triggerRef = useRef<HTMLButtonElement>(null);
    const menuRef = useRef<HTMLDivElement>(null);
    const menuId = useId();

    const close = useCallback((restoreFocus: boolean) => {
        setOpen(false);
        if (restoreFocus) triggerRef.current?.focus();
    }, []);

    // Põe o menu junto do botão; abre para cima quando não cabe embaixo.
    const place = useCallback(() => {
        if (!triggerRef.current) return;
        const rect = triggerRef.current.getBoundingClientRect();
        const menuHeight = menuRef.current?.offsetHeight ?? 0;
        const below = rect.bottom + 4;
        const top = menuHeight && below + menuHeight > window.innerHeight - 8
            ? Math.max(8, rect.top - menuHeight - 4)
            : below;
        // Perto da borda esquerda, o menu anda para a direita até caber.
        const widest = window.innerWidth - (menuRef.current?.offsetWidth ?? 0) - 8;
        setPosition({ top, right: Math.max(8, Math.min(window.innerWidth - rect.right, widest)) });
    }, []);

    useLayoutEffect(() => {
        if (open) place();
    }, [open, place]);

    useEffect(() => {
        if (!open) return;
        const first = menuRef.current?.querySelector<HTMLButtonElement>('[role="menuitem"]:not(:disabled)');
        // preventScroll: focar não pode rolar a página e tirar o menu do lugar.
        first?.focus({ preventScroll: true });
        const onPointer = (event: PointerEvent) => {
            const target = event.target as Node;
            if (menuRef.current?.contains(target) || triggerRef.current?.contains(target)) return;
            close(false);
        };
        // Rolar ou mudar o tamanho da janela: o menu acompanha o botão.
        // Se o botão sair da tela, fecha.
        const onMove = (event: Event) => {
            if (event.type === "scroll" && menuRef.current?.contains(event.target as Node)) return;
            const rect = triggerRef.current?.getBoundingClientRect();
            if (!rect || rect.bottom < 0 || rect.top > window.innerHeight) {
                close(false);
                return;
            }
            place();
        };
        document.addEventListener("pointerdown", onPointer);
        window.addEventListener("scroll", onMove, true);
        window.addEventListener("resize", onMove);
        return () => {
            document.removeEventListener("pointerdown", onPointer);
            window.removeEventListener("scroll", onMove, true);
            window.removeEventListener("resize", onMove);
        };
    }, [open, close, place]);

    if (!items.length) return null;

    const onMenuKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
        const buttons = Array.from(
            menuRef.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:not(:disabled)') ?? [],
        );
        const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
        if (event.key === "Escape") {
            event.preventDefault();
            event.stopPropagation();
            close(true);
        } else if (event.key === "Tab") {
            close(false);
        } else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key) && buttons.length) {
            event.preventDefault();
            const last = buttons.length - 1;
            const next = event.key === "Home" ? 0
                : event.key === "End" ? last
                    : event.key === "ArrowDown" ? (index >= last ? 0 : index + 1)
                        : (index <= 0 ? last : index - 1);
            buttons[next]?.focus();
        }
    };

    const triggerProps = {
        "aria-haspopup": "menu" as const,
        "aria-expanded": open,
        "aria-controls": open ? menuId : undefined,
        disabled,
        onClick: () => setOpen((value) => !value),
        onKeyDown: (event: KeyboardEvent<HTMLButtonElement>) => {
            if (event.key === "ArrowDown" && !open) {
                event.preventDefault();
                setOpen(true);
            }
        },
    };

    return (
        <>
            {trigger ? (
                <Button ref={triggerRef} size="sm" variant="ghost" aria-label={label} {...triggerProps}>{trigger}</Button>
            ) : (
                <IconButton
                    ref={triggerRef}
                    size="sm"
                    label={label}
                    tooltip={t("Mais ações")}
                    icon={<MoreHorizontal size={16} aria-hidden="true" />}
                    {...triggerProps}
                />
            )}
            {open && createPortal(
                <div
                    ref={menuRef}
                    id={menuId}
                    role="menu"
                    aria-label={label}
                    className="agent-action-menu"
                    style={position
                        ? { top: position.top, right: position.right }
                        : { visibility: "hidden", top: 0, right: 0 }}
                    onKeyDown={onMenuKeyDown}
                >
                    {items.map((item, index) => (
                        <Fragment key={`${index}-${item.label}`}>
                        {item.group && item.group !== items[index - 1]?.group && (
                            <span className="agent-action-menu__group" role="presentation">{item.group}</span>
                        )}
                        <button
                            type="button"
                            role="menuitem"
                            tabIndex={-1}
                            disabled={item.disabled}
                            className={`agent-action-menu__item${item.danger ? " agent-action-menu__item--danger" : ""}`}
                            onClick={() => {
                                close(true);
                                item.onSelect();
                            }}
                        >
                            {item.icon}
                            <span>{item.label}</span>
                        </button>
                        </Fragment>
                    ))}
                </div>,
                document.body,
            )}
        </>
    );
}

// ---------- Cartão ----------

export type AgentTone = "success" | "warning" | "danger" | "neutral" | "info";

export interface AgentBadge {
    label: string;
    tone: AgentTone;
}

interface AgentCardProps {
    icon: ReactNode;
    title: string;
    description?: string | null;
    status?: AgentBadge;
    /** Avisos que precisam ficar visíveis (ex.: rascunho com mudanças). */
    flags?: AgentBadge[];
    /** Linha de detalhes: modelo, chips de ferramentas, máquinas. */
    details?: ReactNode;
    /** Mais detalhes, mostrados só na lista. */
    extra?: ReactNode;
    menu?: ReactNode;
    primary?: ReactNode;
    actions?: ReactNode;
    busy?: boolean;
    className?: string;
}

export function AgentBadgeChip({ badge }: { badge: AgentBadge }) {
    return <span className={`agent-badge agent-badge--${badge.tone}`}>{badge.label}</span>;
}

export function AgentCard({
    icon,
    title,
    description,
    status,
    flags,
    details,
    extra,
    menu,
    primary,
    actions,
    busy,
    className,
}: AgentCardProps) {
    return (
        <li className={["agent-entity", className].filter(Boolean).join(" ")} aria-busy={busy || undefined}>
            <div className="agent-entity__top">
                <span className="agent-entity__icon" aria-hidden="true">{icon}</span>
                <div className="agent-entity__corner">
                    {status && <AgentBadgeChip badge={status} />}
                    {menu}
                </div>
            </div>
            <div className="agent-entity__body">
                <strong className="agent-entity__title">{title}</strong>
                <p className="agent-entity__description">{description || t("Sem descrição.")}</p>
                {flags && flags.length > 0 && (
                    <div className="agent-entity__flags">
                        {flags.map((flag) => <AgentBadgeChip key={flag.label} badge={flag} />)}
                    </div>
                )}
            </div>
            {details && <div className="agent-entity__details">{details}</div>}
            {extra && <div className="agent-entity__extra">{extra}</div>}
            {(primary || actions) && (
                <div className="agent-entity__foot">
                    <div className="agent-entity__primary">{primary}</div>
                    {actions && <div className="agent-entity__actions">{actions}</div>}
                </div>
            )}
        </li>
    );
}

/** Chip pequeno com ícone, usado na linha de detalhes dos cartões. */
export function AgentChip({ icon, children, title }: { icon?: ReactNode; children: ReactNode; title?: string }) {
    return (
        <span className="agent-chip" title={title}>
            {icon}
            <span>{children}</span>
        </span>
    );
}
