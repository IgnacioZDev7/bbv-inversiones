// ============================================================
// src/utils/fileDownload.ts
// Single place where an axios blob response becomes a saved file.
// Every download in the app must go through `saveBlobResponse`.
// ============================================================

import type { AxiosResponse } from 'axios';

/**
 * Extract the filename from a `Content-Disposition` header.
 *
 * Supports both `filename="x.csv"` and the RFC 5987 form
 * `filename*=UTF-8''x.csv`. Returns null when the header is missing or
 * unparseable — the browser cannot read the header unless the backend
 * exposes it via CORS (`Access-Control-Expose-Headers`), so callers must
 * always supply a fallback name.
 */
export function parseFilenameFromContentDisposition(
  contentDisposition: string | undefined | null,
): string | null {
  if (!contentDisposition) return null;

  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(contentDisposition);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim());
    } catch {
      return utf8Match[1].trim();
    }
  }

  const plainMatch = /filename="?([^";]+)"?/i.exec(contentDisposition);
  if (plainMatch?.[1]) return plainMatch[1].trim();

  return null;
}

/**
 * Persist an axios blob response as a file in the user's downloads.
 *
 * The filename comes from the `Content-Disposition` header when readable,
 * otherwise from `fallbackFilename`. Returns the filename actually used so
 * callers can surface it in a toast.
 */
export function saveBlobResponse(
  response: AxiosResponse<Blob>,
  fallbackFilename: string,
): string {
  const headerName = parseFilenameFromContentDisposition(
    response.headers?.['content-disposition'] as string | undefined,
  );
  const filename = headerName || fallbackFilename;

  const blob =
    response.data instanceof Blob
      ? response.data
      : new Blob([response.data as BlobPart]);

  const objectUrl = window.URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = objectUrl;
  anchor.download = filename;
  anchor.style.display = 'none';
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);

  // Revoke on the next tick so Firefox/Safari have started the download.
  window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 1000);

  return filename;
}

/** Human readable byte size, e.g. 13_631_488 -> "13.0 MB". */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '—';
  if (bytes === 0) return '0 B';

  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const exponent = Math.min(
    Math.floor(Math.log(bytes) / Math.log(1024)),
    units.length - 1,
  );
  const value = bytes / Math.pow(1024, exponent);
  const decimals = exponent === 0 ? 0 : 1;

  return `${value.toFixed(decimals)} ${units[exponent]}`;
}

/** Timestamp suffix used to build fallback filenames: `20260907_141530`. */
export function downloadTimestamp(date: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return (
    `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}` +
    `_${pad(date.getHours())}${pad(date.getMinutes())}${pad(date.getSeconds())}`
  );
}
