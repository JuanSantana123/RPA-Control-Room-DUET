export const SAFE_RICH_TEXT_PROTOCOLS = new Set(["http:", "https:"]);
export const SAFE_IMAGE_MEDIA_TYPES = new Set([
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
]);
export const MAX_COMMENT_ATTACHMENTS = 5;
export const MAX_COMMENT_ATTACHMENT_BYTES = 5 * 1024 * 1024;

export function safeWebUrl(value: string): string | null {
    try {
        const url = new URL(value);
        return SAFE_RICH_TEXT_PROTOCOLS.has(url.protocol) ? url.toString() : null;
    } catch {
        return null;
    }
}
