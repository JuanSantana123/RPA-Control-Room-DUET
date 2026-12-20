import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Info } from "lucide-react";
import { t } from "../../i18n/index.ts";

interface InfoTipProps {
  /** O que está sendo explicado. Vira o nome do botão: "Entenda: Falhas". */
  subject: string;
  text: string;
}

const WIDTH = 280;
const MARGIN = 8;

/**
 * Explicação curta ao lado de um rótulo. Abre com mouse, teclado ou toque,
 * fecha com Esc e nunca é cortada pelo painel onde está.
 */
export default function InfoTip({ subject, text }: InfoTipProps) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const [box, setBox] = useState<{ left: number; top?: number; bottom?: number; width: number } | null>(null);
  const open = box !== null;

  const show = () => {
    const anchor = button.current?.getBoundingClientRect();
    if (!anchor) return;
    const width = Math.min(WIDTH, window.innerWidth - 2 * MARGIN);
    const left = Math.min(Math.max(MARGIN, anchor.left + anchor.width / 2 - width / 2), window.innerWidth - width - MARGIN);
    setBox(anchor.top > window.innerHeight / 2
      ? { left, width, bottom: window.innerHeight - anchor.top + 6 }
      : { left, width, top: anchor.bottom + 6 });
  };
  const hide = () => setBox(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === "Escape") hide(); };
    // O foco pelo teclado pode rolar a página: com foco, o balão acompanha o botão.
    const onScroll = () => { if (document.activeElement === button.current) show(); else hide(); };
    document.addEventListener("keydown", onKeyDown);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", hide);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", hide);
    };
  }, [open]);

  return (
    <span className="ui-info-tip" onMouseEnter={show} onMouseLeave={hide}>
      <button ref={button} type="button" className="ui-info-tip__button" aria-label={t("Entenda: {subject}", { subject })}
        aria-describedby={open ? id : undefined} onFocus={show} onBlur={hide} onClick={show}>
        <Info size={14} aria-hidden="true" />
      </button>
      {box && createPortal(<span id={id} role="tooltip" className="ui-info-tip__bubble" style={box}>{text}</span>, document.body)}
    </span>
  );
}
