export interface DownloadProgress {
  loaded: number;
  /** Total bytes if known (Content-Length or the manifest's sizeBytes). */
  total: number | null;
}

/**
 * fetch() that reports real byte progress by reading the response stream.
 *
 * Content-Length is missing when a CDN gzips on the fly, so the caller can
 * pass `expectedBytes` (from scenes.json) as a fallback for the percentage.
 */
export async function fetchWithProgress(
  url: string,
  onProgress: (p: DownloadProgress) => void,
  { signal, expectedBytes }: { signal?: AbortSignal; expectedBytes?: number } = {},
): Promise<Uint8Array> {
  const res = await fetch(url, { signal });
  if (!res.ok) {
    throw new Error(res.status === 404 ? `File not found (404): ${url}` : `Download failed (${res.status} ${res.statusText}): ${url}`);
  }
  const header = Number(res.headers.get("content-length"));
  const total = Number.isFinite(header) && header > 0 ? header : (expectedBytes ?? null);

  if (!res.body) {
    const buf = new Uint8Array(await res.arrayBuffer());
    onProgress({ loaded: buf.byteLength, total: buf.byteLength });
    return buf;
  }

  const reader = res.body.getReader();
  const chunks: Uint8Array[] = [];
  let loaded = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    loaded += value.byteLength;
    onProgress({ loaded, total });
  }

  const out = new Uint8Array(loaded);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.byteLength;
  }
  onProgress({ loaded, total: loaded });
  return out;
}
