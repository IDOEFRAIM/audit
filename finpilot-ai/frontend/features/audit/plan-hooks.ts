"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { loose } from "./common";

export type Tone = "ok" | "warn" | "bad" | "neutral";

/** Appels du module : GET/POST/PATCH/PUT/DELETE avec corps JSON, rafraîchit toutes les requêtes du dossier de planification. */
export function useCall(base: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { path: string; json?: unknown; method?: string }) =>
      api(a.path.startsWith("/") ? a.path : `${base}/plan/${a.path}`, loose, { method: a.method ?? "POST", json: a.json ?? {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["plan", base] }),
  });
}

export function useGet(base: string, path: string, extra = "") {
  return useQuery({ queryKey: ["plan", base, path + extra], queryFn: () => api(`${base}/plan${path ? "/" + path : ""}${extra}`, loose) });
}
