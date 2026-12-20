import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import Sidebar from "../components/navigation/Sidebar";
import Header from "../components/navigation/Header";
import { PageSearchDialog } from "../components/navigation/PageSearchDialog";
import { ProductProvider } from "../components/navigation/ProductContext";
import { navigationTrail } from "../components/navigation/navigationModel";
import { useNavigationTree } from "../components/navigation/useNavigationTree";
import { t } from "../i18n/index.ts";

const RAIL_KEY = "savannaz.nav.encolhido";
/** Abaixo disso o menu é uma gaveta e nunca fica encolhido. */
const WIDE_SCREEN = "(min-width: 1025px)";

function readRail(): boolean {
  try { return window.localStorage.getItem(RAIL_KEY) === "1"; } catch { return false; }
}

function MainLayout() {
  const [navigationOpen, setNavigationOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [railChosen, setRailChosen] = useState(readRail);
  const [wide, setWide] = useState(() => window.matchMedia(WIDE_SCREEN).matches);
  const location = useLocation();
  const tree = useNavigationTree();
  const rail = railChosen && wide;

  useEffect(() => {
    const media = window.matchMedia(WIDE_SCREEN);
    const update = () => setWide(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    const openSearch = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k" || !(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey) return;
      event.preventDefault();
      // Com outra janela aberta, o atalho não põe a busca por cima dela.
      if (document.querySelector('[aria-modal="true"]')) return;
      setNavigationOpen(false);
      setSearchOpen(true);
    };
    window.addEventListener("keydown", openSearch);
    return () => window.removeEventListener("keydown", openSearch);
  }, []);

  const toggleRail = () => {
    const next = !railChosen;
    setRailChosen(next);
    try { window.localStorage.setItem(RAIL_KEY, next ? "1" : "0"); } catch { /* sem armazenamento: só nesta tela */ }
  };

  useEffect(() => {
    if (!navigationOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setNavigationOpen(false);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [navigationOpen]);

  return (
    <ProductProvider pathname={location.pathname}>
      <div className={`layout${rail ? " layout--rail" : ""}`}>
        <a className="skip-link" href="#main-content">{t("Pular para o conteúdo")}</a>
        <Sidebar tree={tree} rail={rail} open={navigationOpen} onClose={() => setNavigationOpen(false)} />
        {navigationOpen && (
          <button className="navigation-backdrop" type="button" aria-label={t("Fechar navegação")} onClick={() => setNavigationOpen(false)} />
        )}
        <div className="app-main">
          <Header
            trail={navigationTrail(tree, location.pathname)}
            rail={rail}
            onMenuOpen={() => setNavigationOpen(true)}
            onRailToggle={toggleRail}
            onSearchOpen={() => setSearchOpen(true)}
          />
          <main className="content" id="main-content" tabIndex={-1}>
            <div className="route-transition" key={location.pathname}>
              <Outlet />
            </div>
          </main>
        </div>
        {searchOpen && <PageSearchDialog tree={tree} onClose={() => setSearchOpen(false)} />}
      </div>
    </ProductProvider>
  );
}

export default MainLayout;
