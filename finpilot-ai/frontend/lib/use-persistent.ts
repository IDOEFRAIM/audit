"use client";

import { useCallback, useState } from "react";

/**
 * État mémorisé pour la durée de la session du navigateur, **par mission** : la clé contient l'identifiant de la mission, donc aucune
 * donnée d'une autre mission n'est jamais relue. Sert au dernier espace consulté et aux filtres ; jamais à des données métier.
 */
export function usePersistentState<T>(scope: string | null, key: string, initial: T): [T, (v: T) => void] {
  const full = `finpilot.ui.${scope ?? "none"}.${key}`;
  const [value, setValue] = useState<T>(() => {
    if (typeof window === "undefined" || !scope) return initial;
    try { const raw = sessionStorage.getItem(full); return raw === null ? initial : (JSON.parse(raw) as T); } catch { return initial; }
  });
  const set = useCallback((v: T) => {
    setValue(v);
    try { if (scope) sessionStorage.setItem(full, JSON.stringify(v)); } catch { /* ignoré */ }
  }, [full, scope]);
  return [value, set];
}
