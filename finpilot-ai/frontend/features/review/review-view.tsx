"use client";

import { OrgGate } from "@/components/org-gate";
import { PageHeader } from "@/components/ui/card";
import { Section } from "@/components/ui/section";
import { AnalysesView } from "@/features/analysis/analyses-view";
import { Dashboard } from "@/features/dashboard/dashboard";
import { DiagnosticView } from "@/features/diagnostic/diagnostic-view";

/** Revue analytique : vue d'ensemble, indicateurs et diagnostic dans un seul écran, en sections repliables. */
export function ReviewView() {
  return (
    <div>
      <PageHeader
        title="Vue d'ensemble & Diagnostic"
        subtitle="Revue analytique : chiffres clés, indicateurs et évolution entre périodes."
        info="Tous les chiffres sont calculés par le serveur à partir des données importées ; une donnée insuffisante n'est jamais remplacée par zéro."
      />
      <OrgGate>
        {() => (
          <div className="space-y-3">
            <Section id="vue-ensemble" title="Vue d'ensemble"><Dashboard /></Section>
            <Section id="analyses" title="Analyses financières"><AnalysesView /></Section>
            <Section id="diagnostic" title="Diagnostic financier" defaultOpen={false}><DiagnosticView /></Section>
          </div>
        )}
      </OrgGate>
    </div>
  );
}
