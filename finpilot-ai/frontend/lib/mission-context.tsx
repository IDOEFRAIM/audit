"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { z } from "zod";
import { api } from "./api";
import { useOrg } from "./org-context";
import { auditEngagementSchema, type AuditEngagement } from "./schemas";

type Ctx = {
  /** Missions du dossier client actif. */
  missions: AuditEngagement[];
  /** Mission active : la mission choisie, sinon la mission ouverte la plus récente. */
  current: AuditEngagement | null;
  select: (id: string) => void;
  /** Intervenant dont le nom est enregistré sur les travaux (par mission). */
  author: string;
  setAuthor: (name: string) => void;
  isLoading: boolean;
  /** Préfixe d'API de la mission active (ou null). */
  base: string | null;
  reload: () => void;
};
const MissionContext = createContext<Ctx | null>(null);

const KEY = (orgId: string) => `finpilot.mission.${orgId}`;
function readStored(orgId: string): string | null {
  try {
    return localStorage.getItem(KEY(orgId));
  } catch {
    return null;
  }
}

export function MissionProvider({ children }: { children: React.ReactNode }) {
  const { active } = useOrg();
  const orgId = active?.id ?? null;
  const qc = useQueryClient();
  const [chosen, setChosen] = useState<Record<string, string>>({});
  const [authors, setAuthors] = useState<Record<string, string>>({});
  const list = useQuery({
    queryKey: ["audits", orgId],
    queryFn: () => api(`/organizations/${orgId}/audits`, z.array(auditEngagementSchema)),
    enabled: orgId != null,
  });
  const missions = useMemo(() => list.data ?? [], [list.data]);
  const wanted = orgId ? (chosen[orgId] ?? readStored(orgId)) : null;
  const current = missions.find((m) => m.id === wanted) ?? missions.find((m) => m.status === "open") ?? missions[0] ?? null;

  const select = useCallback(
    (id: string) => {
      if (!orgId) return;
      setChosen((c) => ({ ...c, [orgId]: id }));
      try {
        localStorage.setItem(KEY(orgId), id);
      } catch {
        /* stockage indisponible : le choix reste valable pour cette session */
      }
    },
    [orgId],
  );
  const setAuthor = useCallback((name: string) => current && setAuthors((a) => ({ ...a, [current.id]: name })), [current]);
  const reload = useCallback(() => void qc.invalidateQueries({ queryKey: ["audits", orgId] }), [qc, orgId]);

  const value = useMemo<Ctx>(
    () => ({
      missions,
      current,
      select,
      author: current ? (authors[current.id] ?? current.created_by) : "",
      setAuthor,
      isLoading: list.isLoading,
      base: orgId && current ? `/organizations/${orgId}/audits/${current.id}` : null,
      reload,
    }),
    [missions, current, select, authors, setAuthor, list.isLoading, orgId, reload],
  );
  return <MissionContext.Provider value={value}>{children}</MissionContext.Provider>;
}

export function useMission(): Ctx {
  const ctx = useContext(MissionContext);
  if (!ctx) throw new Error("useMission doit être utilisé dans MissionProvider");
  return ctx;
}
