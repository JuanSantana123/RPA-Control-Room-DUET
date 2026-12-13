import { FileCode2, FileJson } from "lucide-react";

export const languageFromFilename = (filename: string): string => {
    const lower = filename.toLowerCase();

    if (lower.endsWith(".py")) return "python";
    if (lower.endsWith(".json")) return "json";
    if (lower.endsWith(".ts") || lower.endsWith(".tsx")) return "typescript";
    if (lower.endsWith(".js") || lower.endsWith(".jsx")) return "javascript";
    if (lower.endsWith(".md")) return "markdown";
    if (lower.endsWith(".css")) return "css";
    if (lower.endsWith(".html")) return "html";
    if (lower.endsWith(".yaml") || lower.endsWith(".yml")) return "yaml";

    return "plaintext";
};

export const fileIcon = (filename: string, size = 15) => {
    if (filename.toLowerCase().endsWith(".json")) {
        return <FileJson size={size} strokeWidth={1.7} />;
    }

    return <FileCode2 size={size} strokeWidth={1.7} />;
};
