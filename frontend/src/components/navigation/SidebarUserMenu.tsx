import { useEffect, useRef, useState } from "react";
import { ChevronsUpDown, LogOut } from "lucide-react";
import { useAuth } from "../../context/useAuth";

/** Pessoa conectada, no rodapé do menu. Abre para cima, com Sair. */
export function SidebarUserMenu({ rail }: { rail: boolean }) {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const itemRef = useRef<HTMLButtonElement>(null);
  const displayName = user?.name || user?.username || "Usuário";

  useEffect(() => {
    if (!open) return;
    itemRef.current?.focus({ preventScroll: true });
    const onPointer = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointer);
    return () => document.removeEventListener("pointerdown", onPointer);
  }, [open]);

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
        }
      }}
    >
      {open && (
        <div id="sidebar-user-menu" className="sidebar-user__menu" role="menu" aria-label={`Menu de ${displayName}`}>
          <button ref={itemRef} type="button" role="menuitem" className="sidebar-user__item" onClick={() => void logout()}>
            <LogOut size={17} strokeWidth={1.8} aria-hidden="true" />Sair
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
        aria-label={`Menu de ${displayName}`}
        title={rail ? displayName : undefined}
        onClick={() => setOpen((current) => !current)}
      >
        <span className="header-user-avatar" aria-hidden="true">{displayName.charAt(0).toUpperCase()}</span>
        <span className="sidebar-user__identity">
          <strong>{displayName}</strong>
          <small>{user?.username || "Sessão ativa"}</small>
        </span>
        <ChevronsUpDown className="sidebar-user__chevron" size={15} aria-hidden="true" />
      </button>
    </div>
  );
}
