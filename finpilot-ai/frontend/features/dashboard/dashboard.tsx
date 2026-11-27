"use client";

import Link from "next/link";
import { OrgGate } from "@/components/org-gate";
import { PageHeader } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { ApiError } from "@/lib/api";
import { FilterBar } from "../analysis/filter-bar";
import { useAnalysis } from "../analysis/use-analysis";
import { ExpenseBreakdown, TrendChart } from "./charts";
import { KpiCards } from "./kpi-cards";
import { AlertsCard, InsufficientCard, QualityCard, TopAccounts } from "./side-cards";

function Body({ orgId }: { orgId: string }) {
  const { filters, setFilters, base, data, currencies } = useAnalysis(orgId);

  const filterBar = (
    <FilterBar filters={filters} setFilters={setFilters} base={base.data} currencies={currencies} />
  );
  if (currencies.length > 0 && !filters.currency)
    return (
      <>
        {filterBar}
        <EmptyBox>Plusieurs devises présentes : choisissez-en une. Aucune conversion automatique n&apos;est effectuée.</EmptyBox>
      </>
    );
  if (base.isLoading || (base.isSuccess && data.isLoading)) return <Loading />;
  if (base.error) {
    const needsChart = base.error instanceof ApiError && base.error.message.includes("Référentiel");
    return (
      <>
        <ErrorBox error={base.error} />
        {needsChart && (
          <p className="mt-3 text-sm">
            <Link className="font-medium underline" href="/parametres">Choisir le référentiel dans Paramètres</Link>
          </p>
        )}
      </>
    );
  }
  if (data.error) return <ErrorBox error={data.error} />;
  const a = data.data;
  if (!a) return <Loading />;
  if (a.no_data)
    return (
      <>
        {filterBar}
        <EmptyBox>
          Aucune donnée pour ces filtres. Importez un journal ou une balance depuis{" "}
          <Link className="font-medium underline" href="/imports">Imports</Link>.
        </EmptyBox>
      </>
    );
  return (
    <div className="space-y-4">
      {filterBar}
      <KpiCards data={a} />
      <div className="grid gap-4 xl:grid-cols-2">
        <TrendChart data={a} />
        <ExpenseBreakdown data={a} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-4">
        <TopAccounts data={a} />
        <AlertsCard data={a} />
        <InsufficientCard data={a} />
        <QualityCard data={a} />
      </div>
    </div>
  );
}

export function Dashboard() {
  return (
    <div>
      <PageHeader
        title="Vue d'ensemble"
        subtitle="Tous les chiffres proviennent des calculs du serveur, à partir des données importées."
      />
      <OrgGate>{(org) => <Body key={org.id} orgId={org.id} />}</OrgGate>
    </div>
  );
}
