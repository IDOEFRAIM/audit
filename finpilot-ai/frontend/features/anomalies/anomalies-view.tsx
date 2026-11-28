"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { OrgGate } from "@/components/org-gate";
import { Badge, severityTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, PageHeader } from "@/components/ui/card";
import { Drawer } from "@/components/ui/drawer";
import { StatusChip } from "@/components/ui/status";
import { EmptyBox, ErrorBox, fieldClass, Loading } from "@/components/ui/states";
import { api, qs } from "@/lib/api";
import { KIND_LABEL, SEVERITY_LABEL, STATUS_LABEL, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";
import { anomalySchema, detectionSchema, sourceLineSchema, type Anomaly } from "@/lib/schemas";

const AMOUNT_COLS = new Set(["debit", "credit", "amount"]);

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
              {cols.map((c) => (
                <td key={c} className="tabular max-w-56 truncate px-2 py-1">
                  {AMOUNT_COLS.has(c) && r[c] != null && r[c] !== "" ? formatNumber(String(r[c]), 2) : String(r[c] ?? "")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function useSetStatus(orgId: string, id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (status: string) =>
      api(`/organizations/${orgId}/anomalies/${id}`, anomalySchema, { method: "PATCH", json: { status } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["anomalies", orgId] }),
  });
}

function AnomalyStatus({ status }: { status: string }) {
  if (status === "open") return <StatusChip status="anomaly" />;
  if (status === "reviewed") return <StatusChip status="validated" label={STATUS_LABEL.reviewed} />;
  return <Badge tone="neutral">{STATUS_LABEL[status] ?? status}</Badge>;
}

/** Détail d'une anomalie dans un tiroir : les lignes sources s'affichent sans quitter la liste. */
function AnomalyDetail({ orgId, a }: { orgId: string; a: Anomaly }) {
  const setStatus = useSetStatus(orgId, a.id);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={severityTone(a.severity)}>{SEVERITY_LABEL[a.severity] ?? a.severity}</Badge>
        <AnomalyStatus status={a.status} />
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
      <p className="text-sm text-slate-700">{a.description}</p>
      <p className="text-xs text-slate-500">
        Règle : <span className="font-mono">{a.rule}</span> · ID : <span className="font-mono">{a.id}</span>
      </p>
      {setStatus.error && <ErrorBox error={setStatus.error} />}
      <div>
        <h3 className="mb-1 text-sm font-medium">Lignes sources ({a.source_rows.length})</h3>
        <div className="rounded-md bg-slate-50 p-2"><SourceLines orgId={orgId} id={a.id} /></div>
      </div>
    </div>
  );
}

/** Ligne de tableau : gravité, type, compte et détail, actions rapides (examiner, écarter, rouvrir, détail). */
function Row({ orgId, a, onDetail }: { orgId: string; a: Anomaly; onDetail: (a: Anomaly) => void }) {
  const setStatus = useSetStatus(orgId, a.id);
  const account = a.observed.account ?? a.observed.entry_id;
  return (
    <tr className="border-t border-slate-100 align-top">
      <td className="px-3 py-2"><Badge tone={severityTone(a.severity)}>{SEVERITY_LABEL[a.severity] ?? a.severity}</Badge></td>
      <td className="px-3 py-2">
        <div className="font-medium">{KIND_LABEL[a.kind] ?? a.kind}</div>
        {a.status !== "open" && <div className="mt-0.5"><AnomalyStatus status={a.status} /></div>}
      </td>
      <td className="px-3 py-2">
        {account != null && account !== "" && <span className="mr-2 rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs">{String(account)}</span>}
        <span className="text-slate-700" title={a.description}>{a.description}</span>
        {setStatus.error != null && <div className="mt-1"><ErrorBox error={setStatus.error} /></div>}
      </td>
      <td className="whitespace-nowrap px-3 py-2 text-right">
        {a.status === "open" ? (
          <>
            <Button size="sm" variant="outline" disabled={setStatus.isPending} onClick={() => setStatus.mutate("reviewed")}>Examiner</Button>{" "}
            <Button size="sm" variant="ghost" disabled={setStatus.isPending} onClick={() => setStatus.mutate("dismissed")}>Écarter</Button>
          </>
        ) : (
          <Button size="sm" variant="ghost" disabled={setStatus.isPending} onClick={() => setStatus.mutate("open")}>Rouvrir</Button>
        )}{" "}
        <Button size="sm" variant="ghost" aria-label={`Détail et lignes sources (${a.source_rows.length})`} onClick={() => onDetail(a)}>
          Détail ({a.source_rows.length})
        </Button>
      </td>
    </tr>
  );
}

const SEVERITY_RANK: Record<string, number> = { high: 0, medium: 1, low: 2 };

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
  const [detailId, setDetailId] = useState<string | null>(null);
  // Les plus graves d'abord ; l'ordre d'origine est conservé à gravité égale.
  const sorted = [...(list.data ?? [])].sort((x, y) => (SEVERITY_RANK[x.severity] ?? 3) - (SEVERITY_RANK[y.severity] ?? 3));
  const critical = sorted.filter((a) => a.severity === "high").length;
  const detail = sorted.find((a) => a.id === detailId) ?? null;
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
      {critical > 0 && status === "open" && (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-800">
          <strong>{critical}</strong> anomalie(s) de gravité élevée à traiter en priorité.
        </div>
      )}
      {sorted.length > 0 && (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs text-slate-500">
                <th className="px-3 py-2">Gravité</th>
                <th className="px-3 py-2">Type d&apos;anomalie</th>
                <th className="px-3 py-2">Compte &amp; détail</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((a) => <Row key={a.id} orgId={orgId} a={a} onDetail={(x) => setDetailId(x.id)} />)}
            </tbody>
          </table>
        </Card>
      )}
      <Drawer open={detail != null} title={detail ? (KIND_LABEL[detail.kind] ?? detail.kind) : "Détail"} onClose={() => setDetailId(null)}>
        {detail && <AnomalyDetail orgId={orgId} a={detail} />}
      </Drawer>
    </div>
  );
}

export function AnomaliesView() {
  return (
    <div>
      <PageHeader
        title="Anomalies"
        subtitle="Signaux explicables à vérifier, du plus grave au moins grave."
        info="Un écart statistique n'est pas une irrégularité ni une fraude : chaque signal est une piste à vérifier, jamais une conclusion."
      />
      <OrgGate>{(org) => <Body key={org.id} orgId={org.id} />}</OrgGate>
    </div>
  );
}
