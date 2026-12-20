import { useEffect, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import { useDialogFocus } from "../../hooks/ui/useDialogFocus";
import SearchField from "../ui/SearchField";
import { listPages, type NavigationTree, type PageEntry } from "./navigationModel";
import { t } from "../../i18n/index.ts";

const plain = (text: string) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** Busca de páginas (Ctrl+K). Só lista o que a pessoa pode abrir. */
export function PageSearchDialog({ tree, onClose }: { tree: NavigationTree; onClose: () => void }) {
  const navigate = useNavigate();
  const dialogRef = useDialogFocus<HTMLElement>({ open: true, onClose });
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  // Foca já, sem esperar o próximo quadro: quem digita logo após Ctrl+K não perde letra.
  useEffect(() => { dialogRef.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus(); }, [dialogRef]);

  const words = plain(query).split(/\s+/).filter(Boolean);
  const results = listPages(tree).filter(({ item, group }) => {
    const text = plain(`${group} ${item.label}`);
    return words.every((word) => text.includes(word));
  });

  const openPage = (entry: PageEntry | undefined) => {
    if (!entry) return;
    onClose();
    navigate(entry.item.to);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      openPage(results[activeIndex]);
    } else if ((event.key === "ArrowDown" || event.key === "ArrowUp") && results.length) {
      event.preventDefault();
      const next = (activeIndex + (event.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
      setActiveIndex(next);
      document.getElementById(`page-search-${next}`)?.scrollIntoView({ block: "nearest" });
    }
  };

  return createPortal(
    <div className="ui-modal-backdrop page-search-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section ref={dialogRef} className="ui-modal-surface page-search" role="dialog" aria-modal="true" aria-label={t("Buscar páginas")} tabIndex={-1}>
        <SearchField
          label={t("Buscar páginas")}
          placeholder={t("Para onde você quer ir?")}
          autoComplete="off"
          data-autofocus
          role="combobox"
          aria-expanded="true"
          aria-controls="page-search-results"
          aria-activedescendant={results.length ? `page-search-${activeIndex}` : undefined}
          value={query}
          onValueChange={(value) => { setQuery(value); setActiveIndex(0); }}
          onKeyDown={onKeyDown}
        />
        <div id="page-search-results" className="page-search__results" role="listbox" aria-label={t("Páginas")}>
          {results.map((entry, index) => {
            const Icon = entry.item.icon;
            return (
              <div
                key={entry.item.to}
                id={`page-search-${index}`}
                role="option"
                aria-selected={index === activeIndex}
                className="page-search__option"
                onMouseMove={() => setActiveIndex(index)}
                onClick={() => openPage(entry)}
              >
                <Icon size={18} strokeWidth={1.8} aria-hidden="true" />
                <span>{entry.item.label}</span>
                {entry.group && <small>{entry.group}</small>}
              </div>
            );
          })}
        </div>
        {!results.length && <p className="page-search__empty" role="status">{t("Nenhuma página encontrada.")}</p>}
      </section>
    </div>,
    document.body,
  );
}
