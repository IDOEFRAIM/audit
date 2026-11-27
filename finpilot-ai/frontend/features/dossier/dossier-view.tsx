"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { OrgGate } from "@/components/org-gate";
import { Button } from "@/components/ui/button";
import { Card, CardTitle, PageHeader } from "@/components/ui/card";
import { ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { dossierSchema, orgSchema, runSchema, versionDiffSchema, type Dossier, type Run, type VersionDiff } from "@/lib/schemas";
import { AnalysisList } from "./analysis-list";
import { DiffPanel, DossierOverview } from "./dossier-overview";

export function RefreshBanner({ counts }: { counts: Record<string, number> }) {
  const stale = (counts.obsolete ?? 0) + (counts.partially_impacted ?? 0) + (counts.non_reproducible ?? 0);
  if (stale === 0) return null;
  return (
    <div role="alert" className="rounded-md border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900">
      <strong>{stale} analyse{stale > 1 ? "s" : ""} ne reflète{stale > 1 ? "nt" : ""} plus la version actuelle des données.</strong>{" "}
      Les résultats anciens sont conservés tels quels ; relancez les analyses utiles.
    </div>
  );
}

function Actions({ dossier, onChanged }: { dossier: Dossier; onChanged: () => void }) {
  const org = dossier.organization;
  const [name, setName] = useState(org.name);
  const patch = useMutation({
    mutationFn: (body: Record<string, string | null>) =>
      api(`/organizations/${org.id}`, orgSchema, { method: "PATCH", json: body }),
    onSuccess: onChanged,
  });
  const archived = org.status === "archived";
  return (
    <Card>
      <CardTitle>Gérer le dossier</CardTitle>
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-slate-600">
          Nom du dossier
          <input className={`${fieldClass} mt-1 w-64`} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} />
        </label>
        <Button variant="outline" disabled={patch.isPending || !name.trim() || name.trim() === org.name}
          onClick={() => patch.mutate({ name: name.trim() })}>
          Renommer
        </Button>
        <Button variant={archived ? "outline" : "danger"} disabled={patch.isPending}
          onClick={() => patch.mutate({ status: archived ? "active" : "archived" })}>
          {archived ? "Désarchiver" : "Archiver (les données sont conservées)"}
        </Button>
        <Link href="/imports" className="text-sm font-medium underline">Ajouter des données</Link>
        <Link href="/investigations" className="text-sm font-medium underline">Investiguer</Link>
      </div>
      {patch.error != null && <div className="mt-3"><ErrorBox error={patch.error} /></div>}
    </Card>
  );
}

function Workspace({ orgId }: { orgId: string }) {
  const qc = useQueryClient();
  const [diff, setDiff] = useState<VersionDiff | null>(null);
  const [recomputingId, setRecomputingId] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["dossier", orgId],
    queryFn: () => api(`/organizations/${orgId}/dossier`, dossierSchema),
    retry: false,
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["dossier", orgId] });
    void qc.invalidateQueries({ queryKey: ["organizations"] });
  };
  const recompute = useMutation({
    mutationFn: (run: Run) => {
      setRecomputingId(run.id);
      return api(`/organizations/${orgId}/runs/${run.id}/recompute`, runSchema, { method: "POST", json: {} });
    },
    onSettled: () => setRecomputingId(null),
    onSuccess: refresh,
  });
  const loadDiff = useMutation({
    mutationFn: (versionId: string) => api(`/organizations/${orgId}/versions/${versionId}/diff`, versionDiffSchema),
    onSuccess: setDiff,
  });

  if (q.isLoading) return <Loading label="Chargement du dossier…" />;
  if (q.error != null) return <ErrorBox error={q.error} />;
  if (!q.data) return null;
  const d = q.data;
  return (
    <div className="space-y-4">
      <RefreshBanner counts={d.status_counts} />
      <Actions key={d.organization.id + d.organization.name + d.organization.status} dossier={d} onChanged={refresh} />
      <DossierOverview dossier={d} onShowVersionDiff={(id) => loadDiff.mutate(id)} />
      {d.current_version && (
        <Card>
          <CardTitle hint="Chaque analyse garde la version des données qui l'a produite">Analyses récentes</CardTitle>
          <AnalysisList
            runs={d.runs}
            recomputingId={recomputingId}
            onRecompute={(r) => recompute.mutate(r)}
            onShowDiff={(r) => loadDiff.mutate(r.data_version.id)}
          />
          {recompute.error != null && <div className="mt-3"><ErrorBox error={recompute.error} /></div>}
        </Card>
      )}
      {loadDiff.error != null && <ErrorBox error={loadDiff.error} />}
      {diff && <DiffPanel diff={diff} onClose={() => setDiff(null)} />}
    </div>
  );
}

export function DossierView() {
  return (
    <div>
      <PageHeader
        title="Dossier d'analyse"
        subtitle="Données importées, versions, historique et fraîcheur des analyses. Mono-utilisateur local."
      />
      <OrgGate>{(org) => <Workspace key={org.id} orgId={org.id} />}</OrgGate>
    </div>
  );
}
