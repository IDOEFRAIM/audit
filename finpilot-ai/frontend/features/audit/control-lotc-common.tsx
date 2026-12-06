"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { api } from "@/lib/api";
import { loose } from "./common";

/**
 * Étape III, LOT C — accès aux appréciations, populations, tests et résultats. Les trois appréciations (conception, mise en œuvre,
 * fonctionnement) sont indépendantes ; aucun score ni aucune conclusion automatique n'est affiché.
 */
const looseAny = z.unknown();

export function useL(base: string, path: string, params?: Record<string, string>, enabled = true) {
  const qs = params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString() : "";
  return useQuery({ queryKey: ["ic", base, "lotc", path, qs], queryFn: () => api(`${base}/control/lotc/${path}${qs}`, looseAny), enabled });
}

export function useLCall(base: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { path: string; method?: string; json?: unknown }) => api(`${base}/control/lotc/${a.path}`, loose, { method: a.method ?? "POST", json: a.json ?? {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ic", base] }),
  });
}

export const RESULTS: Record<string, Record<string, string>> = {
  design: { not_assessed: "Non évaluée", adequate: "Adéquate", partial: "Partiellement adéquate", inadequate: "Inadéquate", inconclusive: "Non concluante" },
  implementation: { not_verified: "Non vérifiée", established: "Mise en œuvre constatée", partial: "Mise en œuvre partiellement constatée", not_established: "Mise en œuvre non constatée", inconclusive: "Non concluante" },
  functioning: { not_assessed: "Non évalué", effective_on_scope: "Efficace sur le périmètre testé", deficient_on_scope: "Déficient sur le périmètre testé", inconclusive: "Non concluant" },
};
export const KIND_LABEL: Record<string, string> = { design: "Conception", implementation: "Mise en œuvre", functioning: "Fonctionnement" };
export const METHODS: Record<string, string> = { interview: "Entretien", observation: "Observation", document_inspection: "Inspection documentaire", operation_review: "Revue d'une opération", walkthrough: "Cheminement (walkthrough)", it_inspection: "Inspection d'un paramétrage informatique", other: "Autre méthode motivée" };
export const CRITERION_STATES: Record<string, string> = { not_examined: "Non examiné", met: "Satisfait", partial: "Partiellement satisfait", not_met: "Non satisfait", excluded: "Exclu (justifié)" };
export const RESULT_VALUES: Record<string, string> = { not_tested: "Non testé", conforms: "Conforme", exception: "Exception", na: "Non applicable", cannot_test: "Impossible à tester" };
export const ABSENCE: Record<string, string> = { "": "—", absent: "Document effectivement absent", not_provided: "Document non communiqué", inaccessible: "Document inaccessible", not_examined: "Information non encore examinée" };
export const EXC_DECISIONS: Record<string, string> = { open: "Exception ouverte", confirmed: "Exception confirmée", explained: "Exception expliquée", dismissed: "Exception écartée (justifiée)", deepen: "Approfondissement nécessaire" };
export const CONCLUSIONS: Record<string, string> = { not_concluded: "Non conclu", effective: "Efficace sur le périmètre testé", deficient: "Déficient sur le périmètre testé", inconclusive: "Non concluant" };
export const METHOD_SEL: Record<string, string> = { exhaustive: "Exhaustive", random: "Aléatoire reproductible", systematic: "Systématique", targeted: "Ciblée (critères explicites)", manual: "Manuelle motivée" };
export const CHECK_TYPES: Record<string, string> = { presence: "Présence documentaire", concordance: "Concordance de valeurs", date_compare: "Comparaison de dates", amount_compare: "Comparaison de montants", validation: "Présence d'une validation", inspection: "Inspection manuelle", field: "Vérification d'un champ", other: "Autre critère" };
export const CELL_TONE: Record<string, string> = { conforms: "bg-emerald-50", exception: "bg-red-100 font-semibold", na: "bg-slate-100", cannot_test: "bg-amber-100", not_tested: "" };
