// Address of the local API (make api). Override with NEXT_PUBLIC_VERICLAIM_API at build time.
export const API_BASE = (process.env.NEXT_PUBLIC_VERICLAIM_API ?? "http://127.0.0.1:8000").replace(
  /\/$/,
  "",
);

// Attachments of exported claims are copied into the site (/pieces/...); those of claims
// read live from the API are served by the API (/api/claims/<id>/files/...).
export function fileUrl(url: string): string {
  return url.startsWith("/api/") ? `${API_BASE}${url}` : url;
}
