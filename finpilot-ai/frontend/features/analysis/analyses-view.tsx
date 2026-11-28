"use client";

import { InfoTip } from "@/components/ui/info-tip";
import { OrgGate } from "@/components/org-gate";
import { PageHeader } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { CompareCard } from "./compare-card";
import { FilterBar } from "./filter-bar";
import { MetricsList } from "./metrics-list";
import { useAnalysis } from "./use-analysis";

function Body({ orgId }: { orgId: string }) {
  const { filters, setFilters, base, data, currencies } = useAnalysis(orgId);
  const bar = <FilterBar filters={filters} setFilters={setFilters} base={base.data} currencies={currencies} />;
  if (currencies.length > 0 && !filters.currency)
    return <>{bar}<EmptyBox>Plusieurs devises présentes : choisissez-en une.</EmptyBox></>;
  if (base.isLoading || (base.isSuccess && data.isLoading)) return <Loading />;
  if (base.error) return <ErrorBox error={base.error} />;
  if (data.error) return <ErrorBox error={data.error} />;
  const a = data.data;
  if (!a) return <Loading />;
  if (a.no_data) return <>{bar}<EmptyBox>Aucune donnée pour ces filtres.</EmptyBox></>;
  return (
    <div className="space-y-4">
      {bar}
      {a.mapping_disclaimer && (
        <p className="flex items-center gap-2 text-xs text-amber-900">
          <InfoTip tone="warn" label="Avertissement sur le mapping comptable">{a.mapping_disclaimer}</InfoTip>
          Mapping simplifié, non validé
        </p>
      )}
      <CompareCard orgId={orgId} periods={a.periods} source={filters.source} currency={filters.currency} />
      <MetricsList data={a} />
    </div>
  );
}

export function AnalysesView() {
  return (
    <div>
      <PageHeader
        title="Analyses financières"
        subtitle="Indicateurs avec formule, comptes sources et hypothèses."
        info="Chaque indicateur indique sa formule, ses comptes sources et ses hypothèses ; sans données suffisantes, il affiche « Données insuffisantes » et jamais zéro."
      />
      <OrgGate>{(org) => <Body key={org.id} orgId={org.id} />}</OrgGate>
    </div>
  );
}
