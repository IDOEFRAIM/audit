"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox, Loading } from "@/components/ui/states";
import { API_BASE, api } from "@/lib/api";
import { auditEngagementSchema, type AuditEngagement } from "@/lib/schemas";
import { Limit, type Row, areaCls, asRows, inputCls, loose, money, s } from "./common";

/** Tableau de bord de la mission : avancement, seuils, cumul des anomalies, points bloquants, clôture, PDF. */
export function SummaryTab({ base, e, onChanged }: { base: string; e: AuditEngagement; onChanged: () => void }) {
  const q = useQuery({ queryKey: ["audit-dashboard", base], queryFn: () => api(`${base}/dashboard`, loose) });
  const [closer, setCloser] = useState("");
  const [concl, setConcl] = useState("");
  const close = useMutation({
    mutationFn: () => api(`${base}/close`, auditEngagementSchema, { json: { closed_by: closer, conclusion: concl } }),
    onSuccess: onChanged,
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const pr = (d.procedures ?? {}) as Row;
  const wp = (d.workpapers ?? {}) as Row;
  const ms = (d.misstatements ?? {}) as Row;
  const fi = (d.findings ?? {}) as Row;
  const th = (d.thresholds ?? {}) as Row;
  const blockers = asRows(d.blockers).map(String);
  const tile = (label: string, value: string, sub?: string) => (
    <div className="rounded-lg border border-slate-200 p-3">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="text-lg font-semibold tabular">{value}</div>
      {sub && <div className="text-xs text-slate-500">{sub}</div>}
    </div>
  );
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-4" data-testid="audit-tiles">
        {tile("Seuil de signification", money(th.overall), `travail ${money(th.performance ?? th.working)} · insignifiant ${money(th.trivial)}`)}
        {tile("Procédures", `${Number(pr.done ?? 0) + Number(pr.not_applicable ?? 0)}/${s(pr.total, "0")}`, `${s(pr.reviewed, "0")} revue(s)`)}
        {tile("Feuilles de travail", `${s(wp.concluded, "0")}/${s(wp.total, "0")}`, "conclues")}
        {tile("Points d'audit", s(fi.total, "0"), `${s(fi.high, "0")} à risque élevé`)}
      </div>
      <Card>
        <CardTitle>Anomalies non corrigées</CardTitle>
        <p className="text-sm">Effet net sur le résultat <strong className="tabular">{money(ms.net_effect_result)}</strong> · brut {money(ms.gross_effect_result)}</p>
        {ms.exceeds_materiality != null && <Badge tone={ms.exceeds_materiality ? "bad" : "ok"}>{ms.exceeds_materiality ? "Seuil de signification atteint" : "Sous le seuil de signification"}</Badge>}
        <Limit>{s(ms.reading, "")}</Limit>
      </Card>
      <Card>
        <CardTitle>Dossier de synthèse</CardTitle>
        <a className="text-sm underline" href={`${API_BASE}${base}/report.pdf`} target="_blank" rel="noreferrer">Télécharger le dossier de synthèse (PDF)</a>
        {" · "}
        <a className="text-sm underline" href={`${API_BASE}${base}/export.csv`}>Export CSV des feuilles</a>
        <Limit>Le dossier reprend les seuils, la prise de connaissance, le contrôle interne, le programme et ses visas, les feuilles maîtresses, les feuilles de travail, les anomalies, les points d&apos;audit, le suivi des recommandations et la conclusion saisie par l&apos;auditeur. Ce n&apos;est pas un rapport d&apos;audit.</Limit>
      </Card>
      {e.status === "open" ? (
        <Card>
          <CardTitle>Clôture de la mission</CardTitle>
          {blockers.length > 0 ? (
            <ul className="list-disc pl-5 text-sm text-amber-900" aria-label="Points bloquants">
              {blockers.map((b, i) => <li key={i}>{b}</li>)}
            </ul>
          ) : <p className="text-sm text-emerald-800">Aucun point bloquant : la mission peut être clôturée.</p>}
          <label className="mt-3 block text-xs text-slate-600">Conclusion de l&apos;auditeur (obligatoire, rédigée par vous)
            <textarea className={areaCls} value={concl} onChange={(ev) => setConcl(ev.target.value)} />
          </label>
          <div className="mt-2 flex items-end gap-3">
            <label className="text-xs text-slate-600">Clôturée par<input className={inputCls} value={closer} onChange={(ev) => setCloser(ev.target.value)} /></label>
            <Button disabled={blockers.length > 0 || !closer.trim() || concl.trim().length < 10 || close.isPending} onClick={() => close.mutate()}>Clôturer la mission</Button>
          </div>
          {close.error != null && <div className="mt-2"><ErrorBox error={close.error} /></div>}
          <Limit>Une mission clôturée est immuable.</Limit>
        </Card>
      ) : (
        <Card>
          <CardTitle hint={`clôturée par ${s(e.closed_by)}`}>Conclusion de l&apos;auditeur</CardTitle>
          <p className="whitespace-pre-wrap text-sm">{s(e.conclusion)}</p>
        </Card>
      )}
    </div>
  );
}
