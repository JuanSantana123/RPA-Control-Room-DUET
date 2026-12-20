import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Check, ChevronsUpDown, LogOut } from "lucide-react";
import { useAuth } from "../../context/useAuth";
import { useInteraction } from "../../context/useInteraction";
import { currentLocale, LOCALE_NAMES, LOCALES, t, type Locale } from "../../i18n/index.ts";

/** Pessoa conectada, no rodapé do menu. Abre para cima, com o idioma e Sair. */
export function SidebarUserMenu({ rail }: { rail: boolean }) {
  const { user, logout, chooseLocale } = useAuth();
  const { notify } = useInteraction();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const choosing = useRef(false);
  const displayName = user?.name || user?.username || t("Usuário");

  useEffect(() => {
    if (!open) return;
    menuRef.current?.querySelector<HTMLElement>('[aria-checked="true"]')?.focus({ preventScroll: true });
    const onPointer = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointer);
    return () => document.removeEventListener("pointerdown", onPointer);
  }, [open]);

  const choose = async (locale: Locale) => {
    if (choosing.current) return;
    choosing.current = true;
    setOpen(false);
    triggerRef.current?.focus();
    try {
      await chooseLocale(locale);
    } catch {
      notify({ tone: "danger", title: t("O idioma não foi trocado"), message: t("Não foi possível guardar sua escolha. Tente novamente.") });
    } finally {
      choosing.current = false;
    }
  };

  // Setas andam entre os itens, como no padrão de menu.
  const moveFocus = (event: KeyboardEvent) => {
    const items = [...menuRef.current?.querySelectorAll<HTMLElement>("button") ?? []];
    const index = items.indexOf(document.activeElement as HTMLElement);
    const last = items.length - 1;
    const next = event.key === "Home" ? 0 : event.key === "End" ? last
      : event.key === "ArrowDown" ? (index === last ? 0 : index + 1)
        : (index <= 0 ? last : index - 1);
    event.preventDefault();
    items[next]?.focus();
  };

  return (
    <div
      className="sidebar-user"
      ref={rootRef}
      onKeyDown={(event) => {
        if (!open) return;
        if (event.key === "Escape") {
          event.stopPropagation();
          setOpen(false);
          triggerRef.current?.focus();
        } else if (event.key === "Tab") {
          setOpen(false);
        } else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
          moveFocus(event);
        }
      }}
    >
      {open && (
        <div ref={menuRef} id="sidebar-user-menu" className="sidebar-user__menu" role="menu" aria-label={t("Menu de {displayName}", { displayName })}>
          <div role="group" aria-labelledby="sidebar-user-language">
            <span id="sidebar-user-language" className="sidebar-user__heading">{t("Idioma")}</span>
            {LOCALES.map((locale) => (
              <button key={locale} type="button" role="menuitemradio" aria-checked={locale === currentLocale()} lang={locale} className="sidebar-user__item" onClick={() => void choose(locale)}>
                <Check className="sidebar-user__check" size={17} strokeWidth={1.8} aria-hidden="true" />{LOCALE_NAMES[locale]}
              </button>
            ))}
          </div>
          <div role="separator" className="sidebar-user__separator" />
          <button type="button" role="menuitem" className="sidebar-user__item" onClick={() => void logout()}>
            <LogOut size={17} strokeWidth={1.8} aria-hidden="true" />{t("Sair")}
          </button>
        </div>
      )}
      <button
        ref={triggerRef}
        type="button"
        className="sidebar-user__trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? "sidebar-user-menu" : undefined}
        aria-label={t("Menu de {displayName}", { displayName })}
        title={rail ? displayName : undefined}
        onClick={() => setOpen((current) => !current)}
      >
        <span className="header-user-avatar" aria-hidden="true">{displayName.charAt(0).toUpperCase()}</span>
        <span className="sidebar-user__identity">
          <strong>{displayName}</strong>
          <small>{user?.username || t("Sessão ativa")}</small>
        </span>
        <ChevronsUpDown className="sidebar-user__chevron" size={15} aria-hidden="true" />
      </button>
    </div>
  );
}
