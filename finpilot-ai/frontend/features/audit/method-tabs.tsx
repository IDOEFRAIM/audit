"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { z } from "zod";
import { missionSteps, withRealWork } from "./steps";
import { Limit, RISK, RISK_TONE, type Row, areaCls, asRows, loose, looseList, s } from "./common";

/** Données réelles des étapes II et III (contrats existants, lecture seule), partagées par la barre du haut et la vue d'ensemble. */
export function useRealWorkData(base: string | null, heavy = true) {
  // Les tableaux de bord « ic » et « lotg » sont coûteux côté serveur (≈ 2 s chacun sur la démo) : la barre du haut, présente sur tous les écrans, ne les charge pas.
  const useGet = (key: string, path: string, on = true) => useQuery({ queryKey: ["cockpit", base, key], queryFn: () => api(`${base}/${path}`, z.unknown()), enabled: base != null && on, retry: false, staleTime: 30_000 });
  return { kn: useGet("kn", "knowledge/dossier"), review: useGet("review", "knowledge/review"), qci: useGet("qci", "control/qci/dashboard"), ic: useGet("ic", "control/dashboard", heavy), g3: useGet("lotg", "control/lotg/dashboard", heavy), scope: useGet("scope", "control/lotg/scope", heavy) };
}
const o = (v: unknown): Row => (v && typeof v === "object" && !Array.isArray(v) ? (v as Row) : {});

/** Données des 7 étapes de la démarche (partagées avec la barre supérieure par la même clé de requête). */
export function useMissionSteps(base: string | null, heavy = false) {
  const q = useQuery({
    queryKey: ["audit-phases", base],
    queryFn: () => api(`${base}/phases`, looseList),
    enabled: base != null,
  });
  const w = useRealWorkData(base, heavy);
  const qcs = o(o(w.qci.data).counts);
  const steps = q.data
    ? withRealWork(missionSteps(q.data), {
        knowledge: w.kn.data ? { counts: o(o(w.kn.data).counts), review: o(w.review.data) } : null,
        control: w.ic.data ? { controls: Number(o(o(w.ic.data).controls).total ?? 0), candidates: Number(o(o(o(w.ic.data).candidates).by_state).candidate ?? 0), qciFilled: Number(qcs.filled ?? 0), qciTotal: Number(qcs.questions ?? 0), closed: o(o(w.g3.data).step3).state === "closed" } : null,
      })
    : null;
  return { ...q, steps };
}

/** Étape 2 : prise de connaissance, sections rédigées par l'auditeur. */
export function KnowledgeTab({ base, open, author }: { base: string; open: boolean; author: string }) {
  const qc = useQueryClient();
  const key = ["audit-knowledge", base];
  const q = useQuery({ queryKey: key, queryFn: () => api(`${base}/knowledge`, loose) });
  const [draft, setDraft] = useState<Record<string, string>>({});
  const save = useMutation({
    mutationFn: ({ k, text }: { k: string; text: string }) => api(`${base}/knowledge/${k}`, loose, { method: "PUT", json: { text, by: author } }),
    onSuccess: (_d, v) => {
      setDraft((d) => { const n = { ...d }; delete n[v.k]; return n; });
      qc.invalidateQueries({ queryKey: key });
      qc.invalidateQueries({ queryKey: ["audit-phases", base] });
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-3">
      {asRows(q.data!.sections).map((sec) => {
        const k = s(sec.key);
        const value = draft[k] ?? s(sec.text, "");
        return (
          <Card key={k}>
            <CardTitle hint={s(sec.hint)}>{s(sec.label)}</CardTitle>
            <textarea aria-label={s(sec.label)} className={areaCls} disabled={!open} value={value} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} />
            <div className="mt-2 flex items-center gap-3 text-xs text-slate-500">
              {open && <Button disabled={!author.trim() || draft[k] === undefined || save.isPending} onClick={() => save.mutate({ k, text: value })}>Enregistrer</Button>}
              {sec.by ? <span>Rédigé par {s(sec.by)}</span> : <span>Non rédigé</span>}
            </div>
          </Card>
        );
      })}
      {!open && <p className="text-xs text-slate-500">Mission clôturée : la prise de connaissance est figée.</p>}
      {save.error != null && <ErrorBox error={save.error} />}
      <Limit>{s(q.data!.note, "")}</Limit>
    </div>
  );
}

const LEVEL_TONE: Record<string, "bad" | "warn" | "neutral"> = { high: "bad", medium: "warn", low: "neutral", not_assessed: "neutral" };

/** Étape 3 : évaluation du contrôle interne (risque, contrôle, conception, fonctionnement). */
export function ControlsTab({ base, open, author }: { base: string; open: boolean; author: string }) {
  const qc = useQueryClient();
  const key = ["audit-controls", base];
  const q = useQuery({ queryKey: key, queryFn: () => api(`${base}/controls`, loose) });
  const cycles = useQuery({ queryKey: ["audit-cycles", base], queryFn: () => api(`${base}/planning`, loose) });
  const empty = { cycle: "", risk: "", risk_level: "not_assessed", control: "" };
  const [f, setF] = useState(empty);
  const refresh = () => {
    qc.invalidateQueries({ queryKey: key });
    qc.invalidateQueries({ queryKey: ["audit-phases", base] });
  };
  const add = useMutation({
    mutationFn: () => api(`${base}/controls`, loose, { json: { ...f, created_by: author } }),
    onSuccess: () => { setF(empty); refresh(); },
  });
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Row }) => api(`${base}/controls/${id}`, loose, { method: "PATCH", json: body }),
    onSuccess: refresh,
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const labels = (q.data!.labels ?? {}) as Record<string, Record<string, string>>;
  const rows = asRows(q.data!.controls);
  const sm = (q.data!.summary ?? {}) as Row;
  const cycleList = asRows(cycles.data?.cycles);
  const cycleLabel = (k: string) => s(cycleList.find((c) => c.key === k)?.label, k);
  const select = (value: string, opts: Record<string, string>, on: (v: string) => void, label: string, disabled = false) => (
    <select aria-label={label} className={fieldClass} disabled={disabled} value={value} onChange={(e) => on(e.target.value)}>
      {Object.entries(opts).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
    </select>
  );
  return (
    <div className="space-y-4">
      <Card data-testid="controls-summary">
        <CardTitle>Matrice des risques et contrôles</CardTitle>
        <p className="text-sm">
          {s(sm.total, "0")} contrôle(s) · conception appréciée : {s(sm.design_assessed, "0")} (défaillante : {s(sm.design_deficient, "0")}) ·
          fonctionnement testé : {s(sm.operating_tested, "0")} (défaillant : {s(sm.operating_deficient, "0")}) · sans procédure liée : {s(sm.without_procedure, "0")}
        </p>
        <Limit>{s(q.data!.note, "")}</Limit>
      </Card>
      <Card className="overflow-x-auto">
        {rows.length === 0 ? <EmptyBox>Aucun contrôle saisi.</EmptyBox> : (
          <table className="w-full text-left text-xs">
            <thead><tr className="text-slate-500"><th className="pr-2">Cycle</th><th className="pr-2">Risque</th><th className="pr-2">Niveau</th><th className="pr-2">Contrôle</th><th className="pr-2">Conception</th><th className="pr-2">Fonctionnement</th></tr></thead>
            <tbody>
              {rows.map((c) => (
                <tr key={s(c.id)} className="border-t border-slate-100 align-top">
                  <td className="pr-2">{cycleLabel(s(c.cycle))}</td>
                  <td className="pr-2">{s(c.risk)}</td>
                  <td className="pr-2">
                    {open ? select(s(c.risk_level), labels.risk ?? {}, (v) => patch.mutate({ id: s(c.id), body: { risk_level: v } }), "Niveau de risque")
                      : <Badge tone={LEVEL_TONE[s(c.risk_level)] ?? "neutral"}>{labels.risk?.[s(c.risk_level)] ?? s(c.risk_level)}</Badge>}
                  </td>
                  <td className="pr-2">{s(c.control)}</td>
                  <td className="pr-2">{select(s(c.design), labels.design ?? {}, (v) => patch.mutate({ id: s(c.id), body: { design: v } }), "Conception", !open)}</td>
                  <td className="pr-2">{select(s(c.operating), labels.operating ?? {}, (v) => patch.mutate({ id: s(c.id), body: { operating: v } }), "Fonctionnement", !open)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {patch.error != null && <ErrorBox error={patch.error} />}
      </Card>
      {open && (
        <Card>
          <CardTitle>Ajouter un contrôle</CardTitle>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-xs text-slate-600">Cycle
              <select className={fieldClass} value={f.cycle} onChange={(e) => setF({ ...f, cycle: e.target.value })}>
                <option value="">—</option>
                {cycleList.map((c) => <option key={s(c.key)} value={s(c.key)}>{s(c.label)}</option>)}
              </select>
            </label>
            <label className="text-xs text-slate-600">Niveau de risque
              {select(f.risk_level, labels.risk ?? { not_assessed: "Non évalué" }, (v) => setF({ ...f, risk_level: v }), "Niveau")}
            </label>
            <label className="text-xs text-slate-600">Risque<textarea aria-label="Risque" className={areaCls} value={f.risk} onChange={(e) => setF({ ...f, risk: e.target.value })} /></label>
            <label className="text-xs text-slate-600">Contrôle en place<textarea aria-label="Contrôle" className={areaCls} value={f.control} onChange={(e) => setF({ ...f, control: e.target.value })} /></label>
          </div>
          <div className="mt-3"><Button disabled={!f.cycle || f.risk.trim().length < 3 || f.control.trim().length < 3 || !author.trim() || add.isPending} onClick={() => add.mutate()}>Ajouter</Button></div>
          {add.error != null && <div className="mt-2"><ErrorBox error={add.error} /></div>}
        </Card>
      )}
    </div>
  );
}

/** Étape 7 : suivi des recommandations, journal en ajout seul, possible après la clôture. */
export function FollowupTab({ base, author }: { base: string; author: string }) {
  const qc = useQueryClient();
  const key = ["audit-followup", base];
  const q = useQuery({ queryKey: key, queryFn: () => api(`${base}/followup`, loose) });
  const [who, setWho] = useState(author);
  const [f, setF] = useState<Record<string, { status: string; owner: string; due_date: string; note: string }>>({});
  const add = useMutation({
    mutationFn: ({ id, v }: { id: string; v: { status: string; owner: string; due_date: string; note: string } }) =>
      api(`${base}/findings/${id}/followup`, loose, {
        json: { status: v.status, owner: v.owner || null, due_date: v.due_date || null, note: v.note || null, by: who },
      }),
    onSuccess: (_d, v) => {
      setF((o) => { const n = { ...o }; delete n[v.id]; return n; });
      qc.invalidateQueries({ queryKey: key });
      qc.invalidateQueries({ queryKey: ["audit-phases", base] });
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const labels = (q.data!.labels ?? {}) as Record<string, string>;
  const items = asRows(q.data!.items);
  const sm = (q.data!.summary ?? {}) as Row;
  return (
    <div className="space-y-4">
      <Card data-testid="followup-summary">
        <CardTitle>Suivi des recommandations</CardTitle>
        <p className="text-sm">{s(sm.findings, "0")} point(s) communiqué(s) · suivis : {s(sm.followed, "0")} · mis en œuvre : {s(sm.implemented, "0")} · en retard : {s(sm.overdue, "0")}</p>
        <label className="mt-2 block max-w-xs text-xs text-slate-600">Votre nom (enregistré sur chaque entrée du journal)
          <input className={fieldClass} value={who} onChange={(e) => setWho(e.target.value)} />
        </label>
        <Limit>{s(q.data!.note, "")}</Limit>
      </Card>
      {items.length === 0 && <EmptyBox>Aucun point d&apos;audit communiqué à la direction. Passez un point au statut « Communiqué » pour le suivre.</EmptyBox>}
      {items.map((it) => {
        const id = s(it.finding_id);
        const v = f[id] ?? { status: "planned", owner: "", due_date: "", note: "" };
        const set = (k: keyof typeof v, val: string) => setF({ ...f, [id]: { ...v, [k]: val } });
        return (
          <Card key={id}>
            <p className="text-sm font-semibold">
              {s(it.title)} <Badge tone={RISK_TONE[s(it.risk)] ?? "neutral"}>{RISK[s(it.risk)] ?? s(it.risk)}</Badge>{" "}
              {it.status ? <Badge tone={it.status === "implemented" ? "ok" : "info"}>{labels[s(it.status)] ?? s(it.status)}</Badge> : <Badge tone="neutral">Non suivi</Badge>}
              {it.overdue === true && <> <Badge tone="bad">En retard</Badge></>}
            </p>
            <p className="mt-1 text-xs text-slate-600">Recommandation : {s(it.recommendation)}</p>
            {it.management_response ? <p className="text-xs text-slate-600">Réponse de la direction : {s(it.management_response)}</p> : null}
            <p className="text-xs text-slate-500">Responsable : {s(it.owner)} · échéance : {s(it.due_date)}</p>
            {asRows(it.history).length > 0 && (
              <ul className="mt-2 space-y-0.5 text-xs text-slate-600">
                {asRows(it.history).map((h) => (
                  <li key={s(h.id)}>{s(h.at).slice(0, 10)} · {labels[s(h.status)] ?? s(h.status)} · {s(h.by)}{h.note ? ` — ${s(h.note)}` : ""}</li>
                ))}
              </ul>
            )}
            <div className="mt-3 grid items-end gap-2 sm:grid-cols-5">
              <select aria-label="Statut du suivi" className={fieldClass} value={v.status} onChange={(e) => set("status", e.target.value)}>
                {Object.entries(labels).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
              <input aria-label="Responsable" placeholder="Responsable" className={fieldClass} value={v.owner} onChange={(e) => set("owner", e.target.value)} />
              <input aria-label="Échéance" type="date" className={fieldClass} value={v.due_date} onChange={(e) => set("due_date", e.target.value)} />
              <input aria-label="Note" placeholder="Note" className={fieldClass} value={v.note} onChange={(e) => set("note", e.target.value)} />
              <Button disabled={!who.trim() || add.isPending} onClick={() => add.mutate({ id, v })}>Ajouter au suivi</Button>
            </div>
          </Card>
        );
      })}
      {add.error != null && <ErrorBox error={add.error} />}
    </div>
  );
}
