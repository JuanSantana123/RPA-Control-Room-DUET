import { Plug } from "lucide-react";
import { useState } from "react";

const ICON_DATA = /^data:image\/(png|jpeg|webp);base64,/;

/** Ícone que o próprio servidor mandou; sem ele (ou se não abrir), o mesmo genérico para todos. */
export default function McpServerIcon({ src, size = 28 }: { src?: string | null; size?: number }) {
    const [failed, setFailed] = useState(false);
    if (!src || failed || !ICON_DATA.test(src)) {
        return <Plug size={size > 22 ? 22 : size} strokeWidth={1.8} aria-hidden="true" />;
    }
    return <img className="mcp-server-icon" src={src} alt="" width={size} height={size} onError={() => setFailed(true)} />;
}
