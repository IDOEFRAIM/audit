"use client";

import { useQuery } from "@tanstack/react-query";
import { createContext, useContext, useMemo, useSyncExternalStore } from "react";
import { z } from "zod";
import { api } from "./api";
import { orgSchema, type Org } from "./schemas";

const KEY = "finpilot.activeOrg";

type Ctx = {
  orgs: Org[];
  active: Org | null;
  setActiveId: (id: string) => void;
  isLoading: boolean;
  error: unknown;
};
const OrgContext = createContext<Ctx | null>(null);

// Sélection mémorisée dans localStorage (avec repli mémoire si le stockage est indisponible).
let memoryId: string | null = null;
const listeners = new Set<() => void>();
const subscribe = (cb: () => void) => {
  listeners.add(cb);
  return () => void listeners.delete(cb);
};
function readStored(): string | null {
  try {
    return window.localStorage.getItem(KEY) ?? memoryId;
  } catch {
    return memoryId;
  }
}
function writeStored(id: string) {
  memoryId = id;
  try {
    window.localStorage.setItem(KEY, id);
  } catch {
    /* stockage indisponible : la sélection reste en mémoire */
  }
  listeners.forEach((l) => l());
}

export function OrgProvider({ children }: { children: React.ReactNode }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["organizations"],
    queryFn: () => api("/organizations", z.array(orgSchema)),
  });
  const activeId = useSyncExternalStore(subscribe, readStored, () => null);

  const orgs = useMemo(() => data ?? [], [data]);
  const active = orgs.find((o) => o.id === activeId) ?? orgs[0] ?? null;

  const value = useMemo<Ctx>(
    () => ({
      orgs,
      active,
      isLoading,
      error,
      setActiveId: writeStored,
    }),
    [orgs, active, isLoading, error],
  );
  return <OrgContext.Provider value={value}>{children}</OrgContext.Provider>;
}

export function useOrg(): Ctx {
  const ctx = useContext(OrgContext);
  if (!ctx) throw new Error("useOrg doit être utilisé dans OrgProvider");
  return ctx;
}

export const isDemo = (o: Org | null) => !!o && o.name.startsWith("[DÉMO]");
