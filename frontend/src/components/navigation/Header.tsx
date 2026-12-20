import { Menu, PanelLeftClose, PanelLeftOpen, Search } from "lucide-react";
import { ThemeSwitcher } from "../theme/ThemeSwitcher";
import { IconButton } from "../ui/Button";
import { useProductContext } from "./useProductContext";
import { t } from "../../i18n/index.ts";

interface HeaderProps {
  trail: string[];
  rail: boolean;
  onMenuOpen: () => void;
  onRailToggle: () => void;
  onSearchOpen: () => void;
}

function Header({ trail, rail, onMenuOpen, onRailToggle, onSearchOpen }: HeaderProps) {
  const { productId, product } = useProductContext();
  const steps = trail.length ? trail : [product.name];

  return (
    <header className="app-header">
      <IconButton
        className="mobile-menu-button"
        label={t("Abrir navegação")}
        icon={<Menu size={20} aria-hidden="true" />}
        aria-controls="primary-navigation"
        onClick={onMenuOpen}
      />
      <IconButton
        className="rail-toggle"
        label={rail ? t("Expandir menu") : t("Recolher menu")}
        icon={rail ? <PanelLeftOpen size={19} aria-hidden="true" /> : <PanelLeftClose size={19} aria-hidden="true" />}
        aria-controls="primary-navigation"
        aria-expanded={!rail}
        onClick={onRailToggle}
      />
      <nav className="header-trail" aria-label={t("Caminho da página")} data-product-context data-product-id={productId}>
        <ol>
          {steps.map((step, index) => (
            <li key={`${index}-${step}`} aria-current={index === steps.length - 1 ? "page" : undefined}>{step}</li>
          ))}
        </ol>
      </nav>
      <div className="header-actions">
        <button type="button" className="header-search" aria-label={t("Buscar páginas")} aria-keyshortcuts="Control+K" onClick={onSearchOpen}>
          <Search size={16} strokeWidth={1.8} aria-hidden="true" />
          <span>{t("Buscar...")}</span>
          <kbd>Ctrl K</kbd>
        </button>
        <ThemeSwitcher />
      </div>
    </header>
  );
}

export default Header;
