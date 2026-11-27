"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { OrgGate } from "@/components/org-gate";
import { Badge, severityTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, PageHeader } from "@/components/ui/card";
import { EmptyBox, ErrorBox, fieldClass, Loading } from "@/components/ui/states";
import { api, qs } from "@/lib/api";
import { KIND_LABEL, SEVERITY_LABEL, STATUS_LABEL } from "@/lib/format";
import { cn } from "@/lib/utils";
import { anomalySchema, detectionSchema, sourceLineSchema, type Anomaly } from "@/lib/schemas";

function SourceLines({ orgId, id }: { orgId: string; id: string }) {
  const q = useQuery({
    queryKey: ["anomaly-lines", orgId, id],
    queryFn: () => api(`/organizations/${orgId}/anomalies/${id}/lines`, z.array(sourceLineSchema)),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  if (!q.data?.length) return <p className="text-xs text-slate-500">Aucune ligne source unique (alerte portant sur l&apos;ensemble du fichier).</p>;
  const cols = Object.keys(q.data[0]);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-xs">
        <thead>
          <tr className="text-slate-500">{cols.map((c) => <th key={c} className="px-2 py-1 font-medium">{c}</th>)}</tr>
        </thead>
        <tbody>
          {q.data.map((r, i) => (
            <tr key={i} className="border-t border-slate-100">
              {cols.map((c) => <td key={c} className="tabular max-w-56 truncate px-2 py-1">{String(r[c] ?? "")}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Row({ orgId, a }: { orgId: string; a: Anomaly }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const setStatus = useMutation({
    mutationFn: (status: string) =>
      api(`/organizations/${orgId}/anomalies/${a.id}`, anomalySchema, { method: "PATCH", json: { status } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["anomalies", orgId] }),
  });
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={severityTone(a.severity)}>{SEVERITY_LABEL[a.severity] ?? a.severity}</Badge>
        <span className="text-sm font-medium">{KIND_LABEL[a.kind] ?? a.kind}</span>
        <select
          aria-label="Statut de traitement"
          className={cn(fieldClass, "ml-auto h-8 w-auto text-xs")}
          value={a.status}
          disabled={setStatus.isPending}
          onChange={(e) => setStatus.mutate(e.target.value)}
        >
          {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>
      <p className="mt-1 text-sm text-slate-700">{a.description}</p>
      <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-500">
        <span>Règle : <span className="font-mono">{a.rule}</span></span>
        <span>ID : <span className="font-mono">{a.id}</span></span>
        <Button size="sm" variant="ghost" onClick={() => setOpen((o) => !o)}>
          {open ? "Masquer les lignes sources" : `Voir les lignes sources (${a.source_rows.length})`}
        </Button>
      </div>
      {setStatus.error && <ErrorBox error={setStatus.error} />}
      {open && <div className="mt-2 rounded-md bg-slate-50 p-2"><SourceLines orgId={orgId} id={a.id} /></div>}
    </li>
  );
}

function Body({ orgId }: { orgId: string }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState("open");
  const [severity, setSeverity] = useState("");
  const list = useQuery({
    queryKey: ["anomalies", orgId, status, severity],
    queryFn: () => api(`/organizations/${orgId}/anomalies${qs({ status, severity })}`, z.array(anomalySchema)),
  });
  const detect = useMutation({
    mutationFn: () => api(`/organizations/${orgId}/anomalies/detect`, detectionSchema, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries(),
  });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-slate-600">
          Statut
          <select className={`${fieldClass} mt-1 min-w-36`} value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Tous</option>
            {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label className="text-xs text-slate-600">
          Gravité
          <select className={`${fieldClass} mt-1 min-w-36`} value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="">Toutes</option>
            {Object.entries(SEVERITY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <Button variant="outline" disabled={detect.isPending} onClick={() => detect.mutate()}>
          {detect.isPending ? "Analyse…" : "Lancer la détection statistique"}
        </Button>
      </div>
      {detect.data && (
        <p role="status" className="text-sm text-slate-700">
          {detect.data.batches_analyzed} import(s) analysé(s) : {detect.data.new_anomalies} nouveau(x) signal(aux).
        </p>
      )}
      {detect.error && <ErrorBox error={detect.error} />}
      {list.isLoading && <Loading />}
      {list.error && <ErrorBox error={list.error} />}
      {list.data && list.data.length === 0 && <EmptyBox>Aucune anomalie pour ces filtres.</EmptyBox>}
      {list.data && list.data.length > 0 && (
        <Card>
          <ul className="divide-y divide-slate-100">
            {list.data.map((a) => <Row key={a.id} orgId={orgId} a={a} />)}
          </ul>
        </Card>
      )}
    </div>
  );
}

export function AnomaliesView() {
  return (
    <div>
      <PageHeader
        title="Anomalies"
        subtitle="Signaux explicables à vérifier. Un écart statistique n'est pas une irrégularité ni une fraude."
      />
      <OrgGate>{(org) => <Body key={org.id} orgId={org.id} />}</OrgGate>
    </div>
  );
}
