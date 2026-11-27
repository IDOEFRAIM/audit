import { z } from "zod";
import { healthSchema } from "./schemas";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000/api";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly details?: unknown,
  ) {
    super(message);
  }
}

type Init = { method?: string; json?: unknown; form?: FormData; signal?: AbortSignal };

export async function api<T>(path: string, schema: z.ZodType<T>, init: Init = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method: init.method ?? (init.json || init.form ? "POST" : "GET"),
      headers: init.json ? { "Content-Type": "application/json" } : undefined,
      body: init.form ?? (init.json ? JSON.stringify(init.json) : undefined),
      cache: "no-store",
      signal: init.signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw new ApiError("Demande annulée.", 0);
    throw new ApiError("Serveur d'analyse injoignable. Vérifiez qu'il est démarré.", 0);
  }
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    const err = (body as { error?: { message?: string; details?: unknown } } | null)?.error;
    const detail = (body as { detail?: unknown } | null)?.detail;
    throw new ApiError(
      err?.message ?? (typeof detail === "string" ? detail : `Erreur ${res.status}`),
      res.status,
      err?.details,
    );
  }
  return schema.parse(body);
}

export const fetchHealth = () => api("/health", healthSchema);

export function qs(params: Record<string, string | number | undefined | null>): string {
  const u = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") u.set(k, String(v));
  const s = u.toString();
  return s ? `?${s}` : "";
}
