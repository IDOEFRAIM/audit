import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useState } from "react";
import { z } from "zod";
import { api } from "@/lib/api";
import { fieldClass } from "@/components/ui/states";
import { type Row, asRows, loose, s } from "./common";

const looseAny = z.unknown();

export function useK(base: string, path: string) {
  return useQuery({ queryKey: ["kn", base, path], queryFn: () => api(`${base}/knowledge/${path}`, looseAny) });
}
export function useKCall(base: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { path: string; method?: string; json?: unknown }) =>
      api(`${base}/knowledge/${a.path}`, loose, { method: a.method ?? "POST", json: a.json ?? {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["kn", base] }),
  });
}

export const rows = (v: unknown): Row[] => asRows(v);
export const obj = (v: unknown): Row => (v && typeof v === "object" && !Array.isArray(v) ? (v as Row) : {});

export const LABEL: Record<string, string> = {
  initiation: "Initiation", execution: "Exécution", authorisation: "Autorisation", validation: "Validation",
  recording: "Enregistrement", custody: "Garde / conservation", control: "Contrôle", reconciliation: "Rapprochement", review: "Revue",
  planned: "Prévu (modèle)", declared: "Déclaré", observed: "Observé", validated: "Validé", draft: "Brouillon", to_review: "À revoir",
  held: "Tenu", reviewed: "Revu", cancelled: "Annulé", to_deepen: "Point à approfondir", doc_request: "Demande documentaire",
  contradiction: "Contradiction", observation_todo: "Observation à réaliser", procedure_todo: "Procédure à documenter",
  risk_proposal: "Proposition de risque", risk_signal: "Signal de risque", plan_revision: "Révision de la planification", update_request: "Actualisation demandée (étape III)",
  in_review: "En revue", proposal: "Proposition", retained: "Retenu par l'auditeur", rejected: "Écarté", signal: "Signal", open: "Ouvert", in_progress: "En cours", resolved: "Clos", dropped: "Abandonné",
  direction: "Direction", department: "Département", service: "Service", function: "Fonction", person: "Personne",
};
export const fr = (v: unknown) => LABEL[s(v)] ?? s(v);

export type P = { base: string; canWrite: boolean; who: string };

/** Navigation entre onglets liés (preuve → entretien, risque → source…) : le conteneur fournit `go`. */
export const NavContext = createContext<(tab: string) => void>(() => {});
export const useGo = () => useContext(NavContext);

export const CYCLE_FILTER: Record<string, string> = { purchases: "Achats", sales: "Ventes", treasury: "Trésorerie", payroll: "Paie", taxes: "Fiscalité", accounting: "Comptabilité", inventory: "Stocks", fixed_assets: "Immobilisations" };

/** Filtre de liste (texte, cycle, statut) appliqué côté interface : aucun nouveau moteur, mêmes données que les listes. */
export function useFilter() {
  const [text, setText] = useState("");
  const [cycle, setCycle] = useState("");
  const [status, setStatus] = useState("");
  return {
    text, setText, cycle, setCycle, status, setStatus,
    active: !!(text || cycle || status),
    match(hay: string, cyc?: string | null, st?: string | null) {
      if (text && !hay.toLowerCase().includes(text.toLowerCase())) return false;
      if (cycle && cyc !== cycle) return false;
      if (status && st !== status) return false;
      return true;
    },
  };
}
export function FilterBar({ flt, statuses }: { flt: ReturnType<typeof useFilter>; statuses?: Record<string, string> }) {
  return (
    <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filtres">
      <input className={`${fieldClass} !w-56`} placeholder="Rechercher…" value={flt.text} onChange={(e) => flt.setText(e.target.value)} aria-label="Recherche" />
      <select className={`${fieldClass} !w-40`} value={flt.cycle} onChange={(e) => flt.setCycle(e.target.value)} aria-label="Filtre par cycle"><option value="">Tous les cycles</option>{Object.entries(CYCLE_FILTER).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      {statuses && <select className={`${fieldClass} !w-44`} value={flt.status} onChange={(e) => flt.setStatus(e.target.value)} aria-label="Filtre par statut"><option value="">Tous les statuts</option>{Object.entries(statuses).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}
      {flt.active && <button type="button" className="text-xs underline" onClick={() => { flt.setText(""); flt.setCycle(""); flt.setStatus(""); }}>Effacer les filtres</button>}
    </div>
  );
}
