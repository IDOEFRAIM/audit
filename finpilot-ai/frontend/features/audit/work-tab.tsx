"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { api } from "@/lib/api";
import { auditReviewSchema, auditTestInfoSchema, auditWorkpaperSchema, type AuditWorkpaper } from "@/lib/schemas";
import { LinesTable, Limit, REVIEW, StatusBadge, type Row, areaCls, asRows, inputCls, loose, looseList, money, s } from "./common";

/** Tests d'écritures, échantillonnage (taille MUS, tirage), feuilles de travail, valeurs auditées, évaluation. */
export function WorkTab({
  base, open, author, ids, excludeIds, tools = true,
}: {
  base: string; open: boolean; author: string;
  /** Ne montrer que ces feuilles (feuilles liées aux procédures d'un cycle). */
  ids?: string[];
  /** Masquer ces feuilles (déjà affichées ailleurs). */
  excludeIds?: string[];
  /** Tests d'écritures et échantillonnage (hors cycle). */
  tools?: boolean;
}) {
  const qc = useQueryClient();
  const wk = useQuery({ queryKey: ["workpapers", base], queryFn: () => api(`${base}/workpapers`, z.array(auditWorkpaperSchema)) });
  const catalog = useQuery({ queryKey: ["audit-tests"], queryFn: () => api("/audit/tests", z.array(auditTestInfoSchema)) });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["workpapers", base] });
    qc.invalidateQueries({ queryKey: ["audit-dashboard", base] });
  };
  const run = useMutation({
    mutationFn: (code: string) => api(`${base}/tests`, auditWorkpaperSchema, { json: { code, created_by: author } }),
    onSuccess: refresh,
  });
  const shown = wk.data?.filter((w) => (!ids || ids.includes(w.id)) && !(excludeIds ?? []).includes(w.id));
  return (
    <div className="space-y-4">
      {open && tools && (
        <Card>
          <CardTitle hint="seuil de travail de la planification">Tests sur les écritures</CardTitle>
          <ul className="grid gap-2 sm:grid-cols-2">
            {catalog.data?.map((t) => (
              <li key={t.code} className="rounded-md border border-slate-200 p-2 text-sm">
                <strong>{t.label}</strong>
                <p className="text-xs text-slate-500">{t.objective}</p>
                <p className="text-xs text-slate-400">{t.formula}</p>
                <Button disabled={!author.trim() || run.isPending} onClick={() => run.mutate(t.code)}>Exécuter</Button>
              </li>
            ))}
          </ul>
          {run.error != null && <div className="mt-2"><ErrorBox error={run.error} /></div>}
        </Card>
      )}
      {open && tools && <Sampling base={base} author={author} onDone={refresh} />}
      {wk.isLoading && <Loading />}
      {wk.error != null && <ErrorBox error={wk.error} />}
      {shown && shown.length === 0 && (
        <EmptyBox>
          {ids ? "Aucune feuille de travail liée aux procédures de ce cycle : exécutez le test d'une procédure." : "Aucune feuille de travail : exécutez un test, tirez un échantillon ou figez les feuilles maîtresses."}
        </EmptyBox>
      )}
      {shown?.map((w) => <Workpaper key={w.id} base={base} w={w} open={open} onChanged={refresh} />)}
    </div>
  );
}

function Sampling({ base, author, onDone }: { base: string; author: string; onDone: () => void }) {
  const [size, setSize] = useState({ confidence: "95", tolerable: "" });
  const [spec, setSpec] = useState({ method: "mus", size: "10", interval: "", seed: "" });
  const calc = useMutation({
    mutationFn: () => api(`${base}/sample-size`, loose, { json: { confidence: size.confidence, ...(size.tolerable ? { tolerable: size.tolerable } : {}) } }),
    onSuccess: (r) => setSpec({ ...spec, method: "mus", interval: s(r.interval, "") }),
  });
  const draw = useMutation({
    mutationFn: () => api(`${base}/samples`, auditWorkpaperSchema, {
      json: {
        created_by: author,
        spec: {
          method: spec.method,
          ...(spec.method === "random" ? { size: Number(spec.size) } : { interval: spec.interval }),
          ...(spec.seed.trim() ? { seed: Number(spec.seed) } : {}),
        },
      },
    }),
    onSuccess: onDone,
  });
  const r = calc.data;
  return (
    <Card>
      <CardTitle>Échantillonnage</CardTitle>
      <h3 className="text-sm font-medium">1. Taille d&apos;échantillon par unités monétaires</h3>
      <div className="mt-1 grid gap-3 sm:grid-cols-4">
        <label className="text-xs text-slate-600">Niveau de confiance (%)<input className={inputCls} value={size.confidence} onChange={(e) => setSize({ ...size, confidence: e.target.value })} /></label>
        <label className="text-xs text-slate-600">Erreur tolérable (défaut : seuil de travail)<input className={inputCls} value={size.tolerable} onChange={(e) => setSize({ ...size, tolerable: e.target.value })} /></label>
        <div className="self-end"><Button disabled={calc.isPending} onClick={() => calc.mutate()}>Calculer</Button></div>
      </div>
      {r && (
        <p className="mt-2 text-sm" data-testid="mus-size">
          Population {money(r.book_value)} ({s(r.population_lines)} lignes) · facteur {s(r.reliability_factor)} · <strong>{s(r.size)} éléments</strong> · intervalle <strong>{money(r.interval)}</strong>
        </p>
      )}
      {r && <Limit>{s(r.formula, "")} — {s(r.limits, "")}</Limit>}
      {calc.error != null && <div className="mt-2"><ErrorBox error={calc.error} /></div>}
      <h3 className="mt-4 text-sm font-medium">2. Tirage reproductible</h3>
      <div className="mt-1 grid gap-3 sm:grid-cols-4">
        <label className="text-xs text-slate-600">Méthode
          <select className={inputCls} value={spec.method} onChange={(e) => setSpec({ ...spec, method: e.target.value })}>
            <option value="mus">Unités monétaires (MUS)</option>
            <option value="random">Aléatoire simple</option>
          </select>
        </label>
        {spec.method === "random"
          ? <label className="text-xs text-slate-600">Taille<input className={inputCls} value={spec.size} onChange={(e) => setSpec({ ...spec, size: e.target.value })} /></label>
          : <label className="text-xs text-slate-600">Intervalle<input className={inputCls} value={spec.interval} onChange={(e) => setSpec({ ...spec, interval: e.target.value })} /></label>}
        <label className="text-xs text-slate-600">Graine (facultative)<input className={inputCls} value={spec.seed} onChange={(e) => setSpec({ ...spec, seed: e.target.value })} /></label>
        <div className="self-end"><Button disabled={!author.trim() || draw.isPending} onClick={() => draw.mutate()}>Tirer</Button></div>
      </div>
      {draw.error != null && <div className="mt-2"><ErrorBox error={draw.error} /></div>}
    </Card>
  );
}

function Workpaper({ base, w, open, onChanged }: { base: string; w: AuditWorkpaper; open: boolean; onChanged: () => void }) {
  const r = w.result as Row;
  const rows = asRows(r.items ?? r.exceptions);
  const [status, setStatus] = useState("explained");
  const [text, setText] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [item, setItem] = useState("");
  const add = useMutation({
    mutationFn: () => api(`${base}/workpapers/${w.id}/reviews`, auditReviewSchema, { json: { status, text, reviewer, item_ref: item || null } }),
    onSuccess: () => { setText(""); setItem(""); onChanged(); },
  });
  const summary = w.kind === "sample"
    ? `${s(r.selected)} élément(s) sur ${s(r.population)} (graine ${s(r.seed)})`
    : w.kind === "lead"
      ? `Écarts balance/journal : ${s((r.checks as Row | undefined)?.recon_gaps, "non vérifiable")} · variations ≥ seuil : ${s((r.checks as Row | undefined)?.significant_variations)}`
      : r.status === "completed" ? `${s(r.exceptions_count)} exception(s) sur ${s(r.population)} ligne(s)` : s(r.reason, "");
  const benford = (r.summary ?? {}) as Row;
  return (
    <Card data-testid={`wp-${w.id}`}>
      <CardTitle hint={`${w.created_by} · ${new Date(w.created_at).toLocaleString("fr-FR")}`}>{w.title}</CardTitle>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {r.status != null && r.status !== "completed" && <Badge tone="warn">{r.status === "insufficient" ? "Données insuffisantes" : "Non applicable"}</Badge>}
        <span>{summary}</span>
        {w.stale && w.impact?.state === "impacted" && (
          <Badge tone="bad" title={w.impact.reasons.join(" ; ")}>Données modifiées depuis : à revoir ou à refaire</Badge>
        )}
        {w.stale && w.impact?.state === "unaffected" && (
          <Badge tone="neutral" title={w.impact.reasons.join(" ; ")}>Version antérieure, données utilisées inchangées</Badge>
        )}
        {w.stale && w.impact?.state === "superseded" && (
          <Badge tone="neutral" title={w.impact.reasons.join(" ; ")}>Remplacée par une feuille plus récente</Badge>
        )}
        {w.stale && !w.impact && <Badge tone="warn">Version de données antérieure</Badge>}
        <StatusBadge value={w.conclusion} />
      </div>
      {w.code === "benford" && benford.band != null && (
        <p className="mt-2 text-xs text-slate-600">{s(benford.band)} (MAD {s(benford.mad, "n/d")}) — {s(benford.reading, "")}</p>
      )}
      {w.kind !== "lead" && <LinesTable rows={rows} />}
      {w.kind === "sample" && <SampleWork base={base} w={w} open={open} />}
      <Limit>{s(r.limits, "")}</Limit>
      {w.reviews.length > 0 && (
        <ul className="mt-2 space-y-1 text-sm" aria-label="Revues">
          {w.reviews.map((v) => (
            <li key={v.id} className="rounded-md bg-slate-50 p-2">
              <StatusBadge value={v.status} />{" "}
              <span className="text-xs text-slate-500">{v.reviewer} · {new Date(v.created_at).toLocaleString("fr-FR")}{v.item_ref ? ` · ligne ${v.item_ref}` : ""}</span>
              <p className="whitespace-pre-wrap">{v.text}</p>
            </li>
          ))}
        </ul>
      )}
      {open && (
        <div className="mt-3 grid gap-2 sm:grid-cols-3">
          <label className="text-xs text-slate-600">Conclusion
            <select className={inputCls} value={status} onChange={(e) => setStatus(e.target.value)}>
              {Object.entries(REVIEW).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className="text-xs text-slate-600">Relecteur<input className={inputCls} value={reviewer} onChange={(e) => setReviewer(e.target.value)} /></label>
          <label className="text-xs text-slate-600">Ligne examinée (facultatif)<input className={inputCls} value={item} onChange={(e) => setItem(e.target.value)} /></label>
          <label className="text-xs text-slate-600 sm:col-span-3">Commentaire
            <textarea className={areaCls} value={text} onChange={(e) => setText(e.target.value)} />
          </label>
          <div><Button disabled={!text.trim() || !reviewer.trim() || add.isPending} onClick={() => add.mutate()}>Enregistrer la conclusion</Button></div>
        </div>
      )}
      {add.error != null && <div className="mt-2"><ErrorBox error={add.error} /></div>}
    </Card>
  );
}

/** Saisie des valeurs auditées et évaluation (MUS : limite supérieure d'anomalies ; aléatoire : constat). */
function SampleWork({ base, w, open }: { base: string; w: AuditWorkpaper; open: boolean }) {
  const qc = useQueryClient();
  const items = asRows((w.result as Row).items);
  const iq = useQuery({ queryKey: ["sample-items", w.id], queryFn: () => api(`${base}/workpapers/${w.id}/items`, looseList) });
  const [conf, setConf] = useState("95");
  const ev = useQuery({ queryKey: ["sample-eval", w.id, conf], queryFn: () => api(`${base}/workpapers/${w.id}/evaluation?confidence=${conf}`, loose) });
  const [f, setF] = useState({ ref: "", value: "", note: "", auditor: "" });
  const save = useMutation({
    mutationFn: () => api(`${base}/workpapers/${w.id}/items`, loose, { json: { item_ref: f.ref, audited_value: f.value, note: f.note, auditor: f.auditor } }),
    onSuccess: () => {
      setF({ ...f, ref: "", value: "", note: "" });
      qc.invalidateQueries({ queryKey: ["sample-items", w.id] });
      qc.invalidateQueries({ queryKey: ["sample-eval", w.id] });
    },
  });
  const orgBase = base.split("/audits/")[0];
  const pq = useQuery({ queryKey: ["pieces-justified", orgBase], queryFn: () => api(`${orgBase}/pieces?limit=500`, loose) });
  const justified = new Set(asRows(pq.data?.items).filter((p) => p.justified).map((p) => s(p.entry_id)));
  const done = new Map((iq.data ?? []).map((x) => [s(x.item_ref), x]));
  const e = ev.data;
  return (
    <div className="mt-3 rounded-md border border-slate-200 p-3">
      <h3 className="text-sm font-medium">Valeurs auditées ({done.size}/{items.length})</h3>
      <ul className="mt-1 grid gap-1 text-xs sm:grid-cols-2">
        {items.slice(0, 60).map((it) => {
          const d = done.get(s(it.source_row));
          return (
            <li key={s(it.source_row)}>
              Ligne {s(it.source_row)} · {s(it.entry_id)} · comptable {money(it.amount ?? (Number(it.debit) > 0 ? it.debit : it.credit))} →{" "}
              {d ? <strong>audité {money(d.audited_value)}</strong> : <span className="text-amber-800">à auditer</span>}
              {pq.data && (justified.has(s(it.entry_id)) ? <span className="ml-1 text-emerald-700">· pièce justifiée</span> : <span className="ml-1 text-slate-500">· sans justificatif</span>)}
            </li>
          );
        })}
      </ul>
      {open && (
        <div className="mt-2 grid gap-2 sm:grid-cols-5">
          <label className="text-xs text-slate-600">Ligne<input className={inputCls} value={f.ref} onChange={(e2) => setF({ ...f, ref: e2.target.value })} /></label>
          <label className="text-xs text-slate-600">Valeur auditée<input className={inputCls} inputMode="decimal" value={f.value} onChange={(e2) => setF({ ...f, value: e2.target.value })} /></label>
          <label className="text-xs text-slate-600">Note<input className={inputCls} value={f.note} onChange={(e2) => setF({ ...f, note: e2.target.value })} /></label>
          <label className="text-xs text-slate-600">Auditeur<input className={inputCls} value={f.auditor} onChange={(e2) => setF({ ...f, auditor: e2.target.value })} /></label>
          <div className="self-end"><Button disabled={!f.ref || !f.value || !f.auditor.trim() || save.isPending} onClick={() => save.mutate()}>Enregistrer</Button></div>
        </div>
      )}
      {save.error != null && <div className="mt-2"><ErrorBox error={save.error} /></div>}
      <div className="mt-3 flex items-end gap-2">
        <h3 className="text-sm font-medium">Évaluation</h3>
        <label className="text-xs text-slate-600">Confiance (%)<input className={inputCls} value={conf} onChange={(e2) => setConf(e2.target.value)} /></label>
      </div>
      {e && e.status === "incomplete" && <p className="mt-1 text-xs text-amber-800">{s(e.reason)}</p>}
      {e && e.status === "evaluated" && e.method === "mus" && (
        <div className="mt-1 text-sm" data-testid="mus-eval">
          <p>Précision de base {money(e.basic_precision)} · anomalies extrapolées (surévaluation) {money(e.projected_over)} · <strong>limite supérieure {money(e.uml_over)}</strong> (sous-évaluation {money(e.uml_under)}) · erreur tolérable {money(e.tolerable)}</p>
          <Badge tone={e.tolerable_exceeded ? "bad" : "ok"}>{e.tolerable_exceeded ? "Erreur tolérable dépassée" : "Sous l'erreur tolérable"}</Badge>
          <Limit>{s(e.reading, "")}</Limit>
        </div>
      )}
      {e && e.status === "evaluated" && e.method === "random" && (
        <div className="mt-1 text-sm"><p>Anomalie nette constatée {money(e.net_misstatement)} ({asRows(e.misstatements).length} élément(s) en écart).</p><Limit>{s(e.reading, "")}</Limit></div>
      )}
      {ev.error != null && <ErrorBox error={ev.error} />}
    </div>
  );
}
