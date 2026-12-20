import { t } from "../i18n/index.ts";
export interface InstallerDownloadResponse {
    data: Blob | BlobPart;
    headers: Record<string, unknown>;
}

interface DownloadLink {
    href: string;
    download: string;
    click: () => void;
    remove: () => void;
}

export interface InstallerDownloadEnvironment {
    createObjectURL: (blob: Blob) => string;
    revokeObjectURL: (url: string) => void;
    createLink: () => DownloadLink;
    appendLink: (link: DownloadLink) => void;
}

function browserEnvironment(): InstallerDownloadEnvironment {
    return {
        createObjectURL: (blob) => window.URL.createObjectURL(blob),
        revokeObjectURL: (url) => window.URL.revokeObjectURL(url),
        createLink: () => document.createElement("a"),
        appendLink: (link) => document.body.appendChild(link as HTMLAnchorElement),
    };
}

function safeFilename(value: string, fallback: string): string {
    let decoded = value;
    try {
        decoded = decodeURIComponent(value);
    } catch {
        decoded = value;
    }
    const basename = decoded.split(/[\\/]/).at(-1)?.trim() ?? "";
    const printable = [...basename]
        .map((character) => character.charCodeAt(0) < 32 ? "-" : character)
        .join("");
    const sanitized = printable
        .replace(/[<>:"|?*]/g, "-")
        .replace(/\.+$/g, "")
        .trim();
    return sanitized || fallback;
}

function filenameFromDisposition(disposition: string, fallback: string): string {
    const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
    const plain = disposition.match(/filename="?([^";]+)"?/i)?.[1];
    return safeFilename(encoded ?? plain ?? fallback, fallback);
}

export function deliverInstallerDownload(
    response: InstallerDownloadResponse,
    fallbackName: string,
    environment: InstallerDownloadEnvironment = browserEnvironment(),
): { filename: string } {
    const contentType = String(response.headers["content-type"] ?? "");
    if (!contentType.includes("application/octet-stream")) {
        throw new Error(t("O Control Room não retornou um instalador válido."));
    }

    const blob = response.data instanceof Blob
        ? response.data
        : new Blob([response.data], { type: "application/octet-stream" });
    const objectUrl = environment.createObjectURL(blob);
    const link = environment.createLink();
    const filename = filenameFromDisposition(
        String(response.headers["content-disposition"] ?? ""),
        fallbackName,
    );

    try {
        link.href = objectUrl;
        link.download = filename;
        environment.appendLink(link);
        link.click();
        return { filename };
    } finally {
        link.remove();
        environment.revokeObjectURL(objectUrl);
    }
}
