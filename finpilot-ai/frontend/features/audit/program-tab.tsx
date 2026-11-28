"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { api } from "@/lib/api";
import { CYCLE_LABEL, Limit, PROC_STATUS, ProcStatusChip, type Row, areaCls, inputCls, loose, looseList, s } from "./common";

const ASSERT: Record<string, string> = {
  E: "Existence", C: "Exhaustivité", A: "Exactitude", V: "Évaluation", S: "Séparation des exercices", D: "Droits et obligations", P: "Présentation",
};
/** Programme de travail par cycle et assertion, avec visas préparateur / réviseur (personnes distinctes). */
export function ProgramTab({ base, open, author, cycle }: { base: string; open: boolean; author: string; cycle?: string | null }) {
  const qc = useQueryClient();
  const key = ["audit-program", base];
  const q = useQuery({ queryKey: key, queryFn: () => api(`${base}/program`, looseList) });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: key });
    qc.invalidateQueries({ queryKey: ["workpapers", base] });
    qc.invalidateQueries({ queryKey: ["audit-dashboard", base] });
  };
  const init = useMutation({ mutationFn: () => api(`${base}/program/init`, looseList, { json: {} }), onSuccess: refresh });
  const [nf, setNf] = useState({ cycle: "journal", title: "", assertions: "" });
  const nfc = cycle ? { ...nf, cycle } : nf;
  const add = useMutation({
    mutationFn: () => api(`${base}/program`, loose, { json: nfc }),
    onSuccess: () => { setNf({ ...nf, title: "", assertions: "" }); refresh(); },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const procs = q.data!;
  const cycles = [...new Set(procs.map((p) => s(p.cycle)))].filter((c) => cycle == null || c === cycle);
  const done = procs.filter((p) => p.status === "done" || p.status === "not_applicable").length;
  const reviewed = procs.filter((p) => p.reviewed_by).length;
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle hint={`${done}/${procs.length} terminées · ${reviewed} revues`}>{cycle ? `Programme de travail — ${CYCLE_LABEL[cycle] ?? cycle}` : "Programme de travail"}</CardTitle>
        {procs.length === 0 && <EmptyBox>Programme vide. Chargez la bibliothèque de procédures ou ajoutez les vôtres.</EmptyBox>}
        {cycle != null && procs.length > 0 && cycles.length === 0 && <EmptyBox>Aucune procédure pour ce cycle.</EmptyBox>}
        {open && (
          <details className="mt-2" open={procs.length === 0}>
            <summary className="cursor-pointer select-none text-xs text-slate-600">Charger la bibliothèque ou ajouter une procédure</summary>
            <div className="mt-2 flex flex-wrap items-end gap-3">
              <Button disabled={init.isPending} onClick={() => init.mutate()}>Charger la bibliothèque de procédures</Button>
              <label className="text-xs text-slate-600">Cycle<input className={inputCls} value={nfc.cycle} disabled={Boolean(cycle)} onChange={(e) => setNf({ ...nf, cycle: e.target.value })} /></label>
              <label className="min-w-64 flex-1 text-xs text-slate-600">Nouvelle procédure<input className={inputCls} value={nf.title} onChange={(e) => setNf({ ...nf, title: e.target.value })} /></label>
              <label className="text-xs text-slate-600">Assertions (E C A V S D P)<input className={inputCls} value={nf.assertions} onChange={(e) => setNf({ ...nf, assertions: e.target.value })} /></label>
              <Button disabled={nf.title.trim().length < 3 || add.isPending} onClick={() => add.mutate()}>Ajouter</Button>
            </div>
          </details>
        )}
        {(init.error ?? add.error) != null && <div className="mt-2"><ErrorBox error={init.error ?? add.error} /></div>}
        <Limit>Bibliothèque de travail générique, à adapter ; non conforme à une norme d&apos;audit et non validée. Toute modification d&apos;une procédure efface ses visas.</Limit>
      </Card>
      {cycles.map((c) => (
        <Card key={c}>
          {cycle == null && <CardTitle>Cycle : {CYCLE_LABEL[c] ?? c}</CardTitle>}
          <ul className="space-y-3">
            {procs.filter((p) => s(p.cycle) === c).map((p) => <Procedure key={s(p.id)} base={base} p={p} open={open} author={author} onChanged={refresh} />)}
          </ul>
        </Card>
      ))}
    </div>
  );
}

function Procedure({ base, p, open, author, onChanged }: { base: string; p: Row; open: boolean; author: string; onChanged: () => void }) {
  const url = `${base}/program/${s(p.id)}`;
  const [edit, setEdit] = useState(false);
  const [f, setF] = useState({ status: s(p.status), conclusion: s(p.conclusion, ""), na_reason: s(p.na_reason, "") });
  const [signer, setSigner] = useState("");
  const patch = useMutation({
    mutationFn: () => api(url, loose, { method: "PATCH", json: { status: f.status, conclusion: f.conclusion || undefined, na_reason: f.na_reason || undefined } }),
    onSuccess: () => { setEdit(false); onChanged(); },
  });
  const run = useMutation({ mutationFn: () => api(`${url}/run`, loose, { json: { created_by: author } }), onSuccess: onChanged });
  const sign = useMutation({
    mutationFn: (role: "preparer" | "reviewer") => api(`${url}/signoff`, loose, { json: { role, name: signer } }),
    onSuccess: () => { setSigner(""); onChanged(); },
  });
  const err = patch.error ?? run.error ?? sign.error;
  return (
    <li className="rounded-md border border-slate-200 p-3 text-sm" data-testid={`proc-${s(p.id)}`}>
      <div className="flex flex-wrap items-center gap-2">
        <strong>{s(p.title)}</strong>
        <ProcStatusChip value={s(p.status)} />
        {s(p.assertions, "").split(" ").filter(Boolean).map((a) => <span key={a} title={ASSERT[a]} className="rounded bg-slate-100 px-1 text-xs">{a}</span>)}
        {p.test_code != null && <Badge tone="info">Test automatique</Badge>}
        {asCount(p.workpaper_ids) > 0 && <span className="text-xs text-slate-500">{asCount(p.workpaper_ids)} feuille(s) liée(s)</span>}
      </div>
      {Boolean(p.conclusion || p.na_reason) && <p className="mt-1 whitespace-pre-wrap text-slate-700">{s(p.conclusion ?? p.na_reason)}</p>}
      <p className="mt-1 text-xs text-slate-500">
        Préparé : {p.prepared_by ? `${s(p.prepared_by)} (${new Date(s(p.prepared_at)).toLocaleDateString("fr-FR")})` : "—"} · Revu : {p.reviewed_by ? `${s(p.reviewed_by)} (${new Date(s(p.reviewed_at)).toLocaleDateString("fr-FR")})` : "—"}
      </p>
      {open && (
        <div className="mt-2 flex flex-wrap items-end gap-2">
          {p.test_code != null && <Button disabled={!author.trim() || run.isPending} onClick={() => run.mutate()}>Exécuter le test</Button>}
          <Button onClick={() => setEdit(!edit)}>{edit ? "Annuler" : "Renseigner"}</Button>
          <label className="text-xs text-slate-600">Signataire<input className={inputCls} value={signer} onChange={(e) => setSigner(e.target.value)} /></label>
          <Button disabled={!signer.trim() || sign.isPending} onClick={() => sign.mutate("preparer")}>Viser (préparateur)</Button>
          <Button disabled={!signer.trim() || sign.isPending || !p.prepared_by} onClick={() => sign.mutate("reviewer")}>Viser (revue)</Button>
        </div>
      )}
      {edit && (
        <div className="mt-2 grid gap-2 sm:grid-cols-3">
          <label className="text-xs text-slate-600">Statut
            <select className={inputCls} value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
              {Object.entries(PROC_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className="text-xs text-slate-600 sm:col-span-2">{f.status === "not_applicable" ? "Justification (non applicable)" : "Conclusion de la procédure"}
            <textarea className={areaCls} value={f.status === "not_applicable" ? f.na_reason : f.conclusion}
              onChange={(e) => setF(f.status === "not_applicable" ? { ...f, na_reason: e.target.value } : { ...f, conclusion: e.target.value })} />
          </label>
          <div><Button disabled={patch.isPending} onClick={() => patch.mutate()}>Enregistrer</Button></div>
        </div>
      )}
      {err != null && <div className="mt-2"><ErrorBox error={err} /></div>}
    </li>
  );
}

const asCount = (v: unknown) => (Array.isArray(v) ? v.length : 0);
