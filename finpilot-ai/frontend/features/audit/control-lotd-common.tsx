"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { api } from "@/lib/api";
import { loose } from "./common";

const looseAny = z.unknown();

export function useD(base: string, path: string, params?: Record<string, string>) {
  const qs = params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString() : "";
  return useQuery({ queryKey: ["ic", base, "lotd", path, qs], queryFn: () => api(`${base}/control/lotd/${path}${qs}`, looseAny) });
}

export function useDCall(base: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { path: string; method?: string; json?: unknown }) => api(`${base}/control/lotd/${a.path}`, loose, { method: a.method ?? "POST", json: a.json ?? {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ic", base] }),
  });
}

