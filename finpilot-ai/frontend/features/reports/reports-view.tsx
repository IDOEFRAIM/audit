"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { OrgGate } from "@/components/org-gate";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle, PageHeader } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { API_BASE, api } from "@/lib/api";
import { analysisReportSchema, reportDraftSchema, runSchema } from "@/lib/schemas";
import { ReportEditor } from "./report-editor";

function Drafts({ orgId, onOpen }: { orgId: string; onOpen: (id: string) => void }) {
  const qc = useQueryClient();
  const [picked, setPicked] = useState<string[]>([]);
  const drafts = useQuery({
    queryKey: ["report-drafts", orgId],
    queryFn: () => api(`/organizations/${orgId}/report-drafts`, z.array(reportDraftSchema)),
  });
  const runs = useQuery({
    queryKey: ["runs", orgId, "all"],
    queryFn: () => api(`/organizations/${orgId}/runs`, z.array(runSchema)),
  });
  const create = useMutation({
    mutationFn: () =>
      api(`/organizations/${orgId}/report-drafts`, reportDraftSchema, {
        json: {
          investigation_run_ids: picked.filter((id) => runs.data?.find((r) => r.id === id)?.kind === "investigation"),
          diagnostic_run_ids: picked.filter((id) => runs.data?.find((r) => r.id === id)?.kind === "diagnostic"),
        },
      }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ["report-drafts", orgId] });
      onOpen(d.id);
    },
  });
  return (
    <Card>
      <CardTitle>Rapport éditable</CardTitle>
      <p className="text-sm text-slate-600">
        Les chiffres sont calculés par le moteur et figés dans le brouillon (version des données indiquée). Vous
        pouvez ajouter vos commentaires, exclure des sections, ajouter des sections libres, puis finaliser le PDF.
      </p>
      {runs.data && runs.data.filter((r) => r.kind !== "ai_answer").length > 0 && (
        <fieldset className="mt-3">
          <legend className="text-sm font-medium">Diagnostics et investigations à inclure</legend>
          {runs.data.filter((r) => r.kind !== "ai_answer").map((r) => (
            <label key={r.id} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                disabled={r.status !== "current"}
                checked={picked.includes(r.id)}
                onChange={(e) => setPicked((p) => (e.target.checked ? [...p, r.id] : p.filter((x) => x !== r.id)))}
              />
              <span>{r.title}</span>
              <Badge tone="info">Données V{r.data_version.number}</Badge>
              {r.status !== "current" && <Badge tone="bad">Obsolète : relancez-la depuis le dossier</Badge>}
            </label>
          ))}
        </fieldset>
      )}
      <div className="mt-3">
        <Button onClick={() => create.mutate()} disabled={create.isPending}>
          {create.isPending ? "Création…" : "Créer un brouillon"}
        </Button>
      </div>
      {create.error != null && <div className="mt-3"><ErrorBox error={create.error} /></div>}
      {drafts.error != null && <div className="mt-3"><ErrorBox error={drafts.error} /></div>}
      {drafts.data && drafts.data.length > 0 && (
        <ul className="mt-4 divide-y divide-slate-100" aria-label="Brouillons et rapports éditables">
          {drafts.data.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
              <span className="font-medium">{d.title}</span>
              <Badge tone={d.status === "finalized" ? "ok" : "warn"}>{d.status === "finalized" ? "Finalisé" : "Brouillon"}</Badge>
              <Badge tone="info">Données V{d.data_version.number}</Badge>
              {d.stale && <Badge tone="bad">Obsolète (V{d.current_version?.number} disponible)</Badge>}
              <span className="text-xs text-slate-500">{new Date(d.updated_at).toLocaleString("fr-FR")}</span>
              <Button variant="outline" size="sm" className="ml-auto" onClick={() => onOpen(d.id)}>
                {d.status === "finalized" ? "Consulter" : "Ouvrir"}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Reports({ orgId }: { orgId: string }) {
  const qc = useQueryClient();
  const [openId, setOpenId] = useState<string | null>(null);
  const [withAi, setWithAi] = useState(false);
  const list = useQuery({
    queryKey: ["reports", orgId],
    queryFn: () => api(`/organizations/${orgId}/reports`, z.array(analysisReportSchema)),
  });
  const create = useMutation({
    mutationFn: () => api(`/organizations/${orgId}/reports`, analysisReportSchema, { json: { include_ai_summary: withAi } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reports", orgId] }),
  });

  if (openId) {
    return <ReportEditor orgId={orgId} draftId={openId} onBack={() => setOpenId(null)} onOpenDraft={setOpenId} />;
  }

  return (
    <div className="space-y-4">
      <Drafts orgId={orgId} onOpen={setOpenId} />
      <Card>
        <CardTitle>Générer un rapport PDF rapide</CardTitle>
        <p className="text-sm text-slate-600">
          Synthèse, indicateurs (formules et hypothèses), graphique, comparaison des deux dernières périodes,
          anomalies ouvertes et sources. Le rapport est complet sans IA ; ce n&apos;est pas un audit.
        </p>
        <label className="mt-3 flex items-start gap-2 text-sm text-slate-700">
          <input type="checkbox" className="mt-1" checked={withAi} onChange={(e) => setWithAi(e.target.checked)} />
          <span>
            Ajouter un résumé rédigé par l&apos;IA locale, <em>uniquement s&apos;il est validé par le serveur</em>.
            Peut prendre plusieurs minutes sur CPU ; sinon le rapport est généré sans résumé IA.
          </span>
        </label>
        <div className="mt-3 flex items-center gap-3">
          <Button onClick={() => create.mutate()} disabled={create.isPending}>
            {create.isPending ? "Génération…" : "Générer le rapport"}
          </Button>
          {create.data?.ai_summary_note && <span className="text-xs text-amber-700">{create.data.ai_summary_note}</span>}
        </div>
        {create.error != null && <div className="mt-3"><ErrorBox error={create.error} /></div>}
      </Card>

      {list.isLoading && <Loading />}
      {list.error != null && <ErrorBox error={list.error} />}
      {list.data && list.data.length === 0 && <EmptyBox>Aucun rapport généré pour cette organisation.</EmptyBox>}
      {list.data && list.data.length > 0 && (
        <Card className="overflow-x-auto">
          <CardTitle>Rapports générés</CardTitle>
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs text-slate-500">
                <th className="px-2 py-1">Date</th><th className="px-2 py-1">Périodes</th>
                <th className="px-2 py-1">Données</th><th className="px-2 py-1">Résumé IA</th><th className="px-2 py-1" />
              </tr>
            </thead>
            <tbody>
              {list.data.map((r) => (
                <tr key={r.id} className="border-b border-slate-100">
                  <td className="px-2 py-1.5 tabular">{new Date(r.created_at).toLocaleString("fr-FR")}</td>
                  <td className="px-2 py-1.5">{r.period}</td>
                  <td className="px-2 py-1.5">
                    {r.data_version_number != null && <Badge tone="info">V{r.data_version_number}</Badge>}{" "}
                    {r.stale && <Badge tone="bad">Obsolète</Badge>}
                  </td>
                  <td className="px-2 py-1.5">
                    {r.ai_summary_included ? <Badge tone="info">Inclus (validé)</Badge> : <Badge>Sans IA</Badge>}
                  </td>
                  <td className="px-2 py-1.5 text-right">
                    <a
                      className="text-sm font-medium text-slate-900 underline"
                      href={`${API_BASE}/organizations/${orgId}/reports/${r.id}/pdf`}
                      download
                    >
                      Télécharger le PDF
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

export function ReportsView() {
  return (
    <div>
      <PageHeader
        title="Rapports"
        subtitle="Exports PDF d'aide à l'analyse."
        info="Document non certifié : il ne remplace pas un audit ni l'avis d'un professionnel."
      />
      <OrgGate>{(org) => <Reports key={org.id} orgId={org.id} />}</OrgGate>
    </div>
  );
}
