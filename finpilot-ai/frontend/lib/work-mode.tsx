"use client";

import { createContext, useCallback, useContext, useMemo, useSyncExternalStore, type ReactNode } from "react";

/**
 * Modes de travail du cadre applicatif (un seul cadre, trois densités) :
 *  - standard : menu, en-tête de page et navigation contextuelle ;
 *  - grand espace : menu replié (cartographies, matrices, feuilles) ;
 *  - concentration : menu replié ET repères de page masqués (entretiens, questionnaires, tests, rédaction).
 * Le choix est mémorisé par navigateur. Aucune donnée métier n'est concernée.
 */
export type WorkMode = "standard" | "wide" | "focus";
const KEY = "finpilot.workmode";
const Ctx = createContext<{ mode: WorkMode; setMode: (m: WorkMode) => void }>({ mode: "standard", setMode: () => {} });
export const useWorkMode = () => useContext(Ctx);
export const MODE_LABEL: Record<WorkMode, string> = { standard: "Standard", wide: "Grand espace", focus: "Concentration" };

const listeners = new Set<() => void>();
let memory: WorkMode = "standard"; // repli si le stockage est indisponible
function read(): WorkMode {
  try { const v = localStorage.getItem(KEY); return v === "wide" || v === "focus" || v === "standard" ? v : "standard"; } catch { return memory; }
}
function subscribe(cb: () => void) { listeners.add(cb); return () => { listeners.delete(cb); }; }

export function WorkModeProvider({ children }: { children: ReactNode }) {
  const mode = useSyncExternalStore(subscribe, read, () => "standard" as WorkMode);
  const setMode = useCallback((m: WorkMode) => {
    memory = m;
    try { localStorage.setItem(KEY, m); } catch { /* ignoré */ }
    listeners.forEach((l) => l());
  }, []);
  const value = useMemo(() => ({ mode, setMode }), [mode, setMode]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
