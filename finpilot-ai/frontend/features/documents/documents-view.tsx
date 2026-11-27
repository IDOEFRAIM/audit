"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { OrgGate } from "@/components/org-gate";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle, PageHeader } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE, api } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { MappingForm, type ValidatedImport } from "@/features/imports/mapping-form";
import { ReportView } from "@/features/imports/report-view";
import { UploadForm } from "@/features/imports/upload-form";
import type { Staged } from "@/lib/schemas";
import { type Row, asRows, loose, looseList, s } from "@/features/audit/common";

const money = (v: unknown) => (v === null || v === undefined || v === "" ? "—" : formatNumber(String(v), 2));
const area = "mt-1 min-h-16 w-full rounded-md border border-slate-300 p-2 text-sm";
const EXTRACT_STATUS: Record<string, { label: string; tone: "ok" | "warn" | "bad" | "neutral" }> = {
  ok: { label: "Texte extrait", tone: "ok" },
  empty: { label: "Aucun texte lisible", tone: "warn" },
  ocr_unavailable: { label: "OCR indisponible", tone: "warn" },
  error: { label: "Extraction en échec", tone: "bad" },
};

export function DocumentsView() {
  return (
    <div>
      <PageHeader
        title="Documents"
        subtitle="Pièces justificatives : dépôt, extraction des données (propositions à vérifier), rattachement aux écritures et aux travaux d'audit, taux de justification."
      />
      <OrgGate>{(org) => <Workspace key={org.id} orgId={org.id} org={org} />}</OrgGate>
    </div>
  );
}

function Workspace({ orgId, org }: { orgId: string; org: { default_currency: string | null } }) {
  const qc = useQueryClient();
  const base = `/organizations/${orgId}`;
  const meta = useQuery({ queryKey: ["doc-meta"], queryFn: () => api("/documents/meta", loose) });
  const [who, setWho] = useState("");
  const [filters, setFilters] = useState({ q: "", doc_type: "", linked: "" });
  const qs = new URLSearchParams(Object.entries(filters).filter(([, v]) => v)).toString();
  const list = useQuery({ queryKey: ["docs", orgId, qs], queryFn: () => api(`${base}/documents${qs ? `?${qs}` : ""}`, looseList) });
  const [sel, setSel] = useState<string | null>(null);
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["docs", orgId] });
    qc.invalidateQueries({ queryKey: ["doc", orgId] });
    qc.invalidateQueries({ queryKey: ["justif", orgId] });
  };
  const types = (meta.data?.doc_types ?? {}) as Record<string, string>;
  return (
    <div className="space-y-4">
      <Card>
        <label className="block max-w-xs text-xs text-slate-600">Votre nom (enregistré sur les dépôts, confirmations et rattachements)
          <input className={fieldClass} value={who} onChange={(e) => setWho(e.target.value)} />
        </label>
        {meta.data && !meta.data.ocr_available && (
          <p className="mt-2 text-xs text-amber-800">OCR non installé sur cette machine : les PDF avec couche texte sont lus ; les scans et images sont conservés sans extraction.</p>
        )}
      </Card>
      <UploadCard base={base} types={types} who={who} onDone={(id) => { setSel(id); refresh(); }} />
      <JournalImport orgId={orgId} currency={org.default_currency} onImported={refresh} />
      <Justification base={base} orgId={orgId} />
      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Card className="overflow-x-auto">
          <CardTitle>Pièces déposées</CardTitle>
          <div className="mb-2 grid gap-2 sm:grid-cols-3">
            <input aria-label="Rechercher" placeholder="Rechercher (nom, tiers, texte…)" className={fieldClass} value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
            <select aria-label="Type" className={fieldClass} value={filters.doc_type} onChange={(e) => setFilters({ ...filters, doc_type: e.target.value })}>
              <option value="">Tous les types</option>
              {Object.entries(types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select aria-label="Rattachement" className={fieldClass} value={filters.linked} onChange={(e) => setFilters({ ...filters, linked: e.target.value })}>
              <option value="">Rattachées ou non</option><option value="true">Rattachées</option><option value="false">Non rattachées</option>
            </select>
          </div>
          {list.isLoading && <Loading />}
          {list.error != null && <ErrorBox error={list.error} />}
          {list.data && list.data.length === 0 && <EmptyBox>Aucune pièce.</EmptyBox>}
          <ul className="divide-y divide-slate-100 text-sm">
            {list.data?.map((d) => (
              <li key={s(d.id)}>
                <button className={`w-full py-2 text-left ${sel === d.id ? "font-semibold" : ""}`} onClick={() => setSel(s(d.id))}>
                  {s(d.original_name)}
                  <span className="ml-2 text-xs text-slate-500">{types[s(d.doc_type)] ?? s(d.doc_type)} · {d.amount_ttc ? money(d.amount_ttc) : "montant non confirmé"}</span>
                  <span className="ml-2">{asRows(d.links).length > 0 ? <Badge tone="ok">Rattachée</Badge> : <Badge tone="neutral">Non rattachée</Badge>}</span>
                  {d.confirmed_by ? null : <span className="ml-1"><Badge tone="warn">À confirmer</Badge></span>}
                </button>
              </li>
            ))}
          </ul>
        </Card>
        {sel ? <Detail key={sel} base={base} orgId={orgId} did={sel} types={types} who={who} onChanged={refresh} /> : <EmptyBox>Sélectionnez une pièce pour la consulter.</EmptyBox>}
      </div>
    </div>
  );
}

function JournalImport({ orgId, currency, onImported }: { orgId: string; currency: string | null; onImported: () => void }) {
  const [staged, setStaged] = useState<Staged | null>(null);
  const [validated, setValidated] = useState<ValidatedImport | null>(null);
  const reset = () => { setStaged(null); setValidated(null); onImported(); };
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-600">
        <strong>Journal de saisie (Excel / CSV)</strong> : déposez un fichier d&apos;écritures. Vous associez les colonnes, le contrôle s&apos;exécute, puis
        les écritures sont imputées au journal du dossier après votre accord.
      </p>
      {!staged && <UploadForm orgId={orgId} onStaged={setStaged} />}
      {staged && !validated && (
        <MappingForm key={staged.batch_id} orgId={orgId} staged={staged} orgCurrency={currency} onValidated={setValidated} onCancel={reset} />
      )}
      {staged && validated && (
        <ReportView orgId={orgId} staged={staged} validated={validated} onBack={() => setValidated(null)} onReset={reset} />
      )}
    </div>
  );
}

function UploadCard({ base, types, who, onDone }: { base: string; types: Record<string, string>; who: string; onDone: (id: string) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [type, setType] = useState("purchase_invoice");
  const send = useMutation({
    mutationFn: () => {
      const form = new FormData();
      form.set("file", file as File);
      form.set("doc_type", type);
      form.set("uploaded_by", who);
      return api(`${base}/documents`, loose, { form });
    },
    onSuccess: (d) => { setFile(null); onDone(s(d.id)); },
  });
  return (
    <Card>
      <CardTitle hint="PDF, PNG, JPEG, TIFF · contenu réel contrôlé · empreinte SHA-256">Déposer une pièce</CardTitle>
      <div className="grid items-end gap-3 sm:grid-cols-4">
        <label className="text-xs text-slate-600 sm:col-span-2">Fichier
          <input aria-label="Fichier" type="file" accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff" className="mt-1 block w-full text-sm" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </label>
        <label className="text-xs text-slate-600">Type
          <select className={fieldClass} value={type} onChange={(e) => setType(e.target.value)}>
            {Object.entries(types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <Button disabled={!file || !who.trim() || send.isPending} onClick={() => send.mutate()}>{send.isPending ? "Dépôt…" : "Déposer"}</Button>
      </div>
      {send.data?.duplicate === true && <p className="mt-2 text-xs text-amber-800">Fichier déjà déposé (même empreinte) : la pièce existante est affichée, rien n&apos;est stocké deux fois.</p>}
      {send.error != null && <div className="mt-2"><ErrorBox error={send.error} /></div>}
    </Card>
  );
}

function Justification({ base, orgId }: { base: string; orgId: string }) {
  const [threshold, setThreshold] = useState("0");
  const q = useQuery({ queryKey: ["justif", orgId, threshold], queryFn: () => api(`${base}/justification?threshold=${encodeURIComponent(threshold || "0")}`, loose) });
  const d = q.data;
  return (
    <Card>
      <CardTitle hint="pièces comptables des données actives">Justification des écritures</CardTitle>
      {q.isLoading && <Loading />}
      {q.error != null && <ErrorBox error={q.error} />}
      {d && (
        <div data-testid="justification">
          <p className="text-sm">
            <strong>{s(d.justified_pieces)}</strong> pièce(s) justifiée(s) sur {s(d.pieces)} ({d.pieces_pct == null ? "n/d" : `${formatNumber(String(d.pieces_pct), 2)} %`} en nombre,{" "}
            {d.amount_pct == null ? "n/d" : `${formatNumber(String(d.amount_pct), 2)} %`} en montant)
          </p>
          <label className="mt-2 block max-w-xs text-xs text-slate-600">Lister les pièces non justifiées à partir de
            <input className={fieldClass} inputMode="decimal" value={threshold} onChange={(e) => setThreshold(e.target.value)} />
          </label>
          {asRows(d.missing).length > 0 && (
            <table className="mt-2 w-full text-left text-xs">
              <thead><tr className="text-slate-500"><th className="pr-2">Pièce</th><th className="pr-2">Date</th><th className="pr-2">Montant</th><th>Libellé</th></tr></thead>
              <tbody>
                {asRows(d.missing).slice(0, 20).map((m) => (
                  <tr key={s(m.entry_id)} className="border-t border-slate-100"><td className="pr-2">{s(m.entry_id)}</td><td className="pr-2">{s(m.date)}</td><td className="pr-2 tabular">{money(m.amount)}</td><td>{s(m.description, "")}</td></tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="mt-2 text-xs text-slate-500">{s(d.note, "")}</p>
        </div>
      )}
    </Card>
  );
}

function Detail({ base, orgId, did, types, who, onChanged }: { base: string; orgId: string; did: string; types: Record<string, string>; who: string; onChanged: () => void }) {
  const url = `${base}/documents/${did}`;
  const q = useQuery({ queryKey: ["doc", orgId, did], queryFn: () => api(url, loose) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  return <DetailBody key={`${s(d.confirmed_at, "")}${asRows(d.links).length}`} url={url} d={d} types={types} who={who} onChanged={onChanged} />;
}

function DetailBody({ url, d, types, who, onChanged }: { url: string; d: Row; types: Record<string, string>; who: string; onChanged: () => void }) {
  const ext = (d.extraction ?? {}) as Row;
  const cand = (ext.candidates ?? null) as Row | null;
  const totals = (cand?.totals ?? {}) as Record<string, Row>;
  const active = d.status === "active";
  const [f, setF] = useState({
    doc_type: s(d.doc_type), doc_date: s(d.doc_date, ""), amount_ht: s(d.amount_ht, ""), amount_vat: s(d.amount_vat, ""),
    amount_ttc: s(d.amount_ttc, ""), currency: s(d.currency, "XOF"), third_party: s(d.third_party, ""), reference: s(d.reference, ""), notes: s(d.notes, ""),
  });
  const set = (k: keyof typeof f, v: string) => setF({ ...f, [k]: v });
  const confirm = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = { confirmed_by: who, doc_type: f.doc_type };
      for (const k of ["doc_date", "amount_ht", "amount_vat", "amount_ttc", "currency", "third_party", "reference", "notes"] as const) if (f[k].trim()) body[k] = f[k].trim();
      return api(url, loose, { method: "PATCH", json: body });
    },
    onSuccess: onChanged,
  });
  const fromCandidates = () => setF({
    ...f,
    amount_ht: s(totals.ht?.value, f.amount_ht), amount_vat: s(totals.vat?.value, f.amount_vat), amount_ttc: s(totals.ttc?.value, f.amount_ttc),
    doc_date: s(asRows(cand?.dates)[0]?.value, f.doc_date), reference: s((cand?.references as string[] | undefined)?.[0], f.reference),
  });
  const st = EXTRACT_STATUS[s(ext.status)] ?? { label: s(ext.status), tone: "neutral" as const };
  const fileUrl = `${API_BASE}${url}/file`;
  const archive = useMutation({ mutationFn: () => api(`${url}/archive`, loose, { json: { by: who } }), onSuccess: onChanged });
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle hint={`déposé par ${s(d.uploaded_by)} · ${new Date(s(d.uploaded_at)).toLocaleString("fr-FR")}`}>{s(d.original_name)}</CardTitle>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge tone={active ? "info" : "neutral"}>{active ? "Active" : "Archivée"}</Badge>
          <Badge tone={st.tone}>{st.label}</Badge>
          {d.confirmed_by ? <Badge tone="ok">Confirmée par {s(d.confirmed_by)}</Badge> : <Badge tone="warn">Métadonnées non confirmées</Badge>}
          <span className="text-slate-500">SHA-256 {s(d.sha256).slice(0, 16)}… · {Math.round(Number(d.size_bytes) / 1024)} Ko</span>
          <a className="underline" href={fileUrl} target="_blank" rel="noreferrer">Ouvrir la pièce</a>
        </div>
        <div className="mt-3 overflow-hidden rounded-md border border-slate-200 bg-slate-50">
          {s(d.mime).startsWith("image/") && s(d.mime) !== "image/tiff"
            ? // eslint-disable-next-line @next/next/no-img-element -- pièce servie par l'API locale, aucune optimisation souhaitée
              <img src={fileUrl} alt={`Aperçu de ${s(d.original_name)}`} className="max-h-96 w-full object-contain" />
            : s(d.mime) === "application/pdf"
              ? <iframe title="Aperçu de la pièce" src={fileUrl} className="h-96 w-full" />
              : <p className="p-3 text-xs text-slate-500">Aperçu indisponible pour ce format : ouvrez la pièce.</p>}
        </div>
        {asRows(ext.warnings).map((w, i) => <p key={i} className="mt-1 text-xs text-amber-800">{String(w)}</p>)}
      </Card>

      {cand && (
        <Card data-testid="candidates">
          <CardTitle hint="extraction automatique : à vérifier sur la pièce">Données proposées</CardTitle>
          <ul className="text-sm">
            {(["ht", "vat", "ttc"] as const).map((k) => totals[k] && (
              <li key={k}>{k === "ht" ? "Total HT" : k === "vat" ? "TVA" : "Total TTC"} : <strong className="tabular">{money(totals[k].value)}</strong> <span className="text-xs text-slate-500">« {s(totals[k].line)} »</span></li>
            ))}
            {asRows(cand.dates).length > 0 && <li>Dates : {asRows(cand.dates).map((x) => s(x.value)).join(", ")}</li>}
            {asRows(cand.references).length > 0 && <li>Références : {(cand.references as string[]).join(", ")}</li>}
            {asRows(cand.tax_ids).length > 0 && <li>Identifiants : {(cand.tax_ids as string[]).join(", ")}</li>}
          </ul>
          {asRows(cand.checks).map((c, i) => <p key={i} className={`mt-1 text-xs ${String(c).startsWith("INCOH") ? "text-red-700" : "text-emerald-800"}`}>{String(c)}</p>)}
          {active && <div className="mt-2"><Button onClick={fromCandidates}>Reprendre dans le formulaire</Button></div>}
        </Card>
      )}

      {active && (
        <Card>
          <CardTitle>Métadonnées (font foi une fois confirmées)</CardTitle>
          <div className="grid gap-2 sm:grid-cols-3">
            <label className="text-xs text-slate-600">Type<select className={fieldClass} value={f.doc_type} onChange={(e) => set("doc_type", e.target.value)}>{Object.entries(types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label className="text-xs text-slate-600">Date de la pièce<input type="date" className={fieldClass} value={f.doc_date} onChange={(e) => set("doc_date", e.target.value)} /></label>
            <label className="text-xs text-slate-600">Tiers<input className={fieldClass} value={f.third_party} onChange={(e) => set("third_party", e.target.value)} /></label>
            <label className="text-xs text-slate-600">Montant HT<input className={fieldClass} inputMode="decimal" value={f.amount_ht} onChange={(e) => set("amount_ht", e.target.value)} /></label>
            <label className="text-xs text-slate-600">TVA<input className={fieldClass} inputMode="decimal" value={f.amount_vat} onChange={(e) => set("amount_vat", e.target.value)} /></label>
            <label className="text-xs text-slate-600">Montant TTC<input className={fieldClass} inputMode="decimal" value={f.amount_ttc} onChange={(e) => set("amount_ttc", e.target.value)} /></label>
            <label className="text-xs text-slate-600">Devise<input className={fieldClass} maxLength={3} value={f.currency} onChange={(e) => set("currency", e.target.value)} /></label>
            <label className="text-xs text-slate-600">Référence<input className={fieldClass} value={f.reference} onChange={(e) => set("reference", e.target.value)} /></label>
          </div>
          <label className="mt-2 block text-xs text-slate-600">Notes<textarea className={area} value={f.notes} onChange={(e) => set("notes", e.target.value)} /></label>
          <div className="mt-2"><Button disabled={!who.trim() || confirm.isPending} onClick={() => confirm.mutate()}>Confirmer les métadonnées</Button></div>
          {confirm.error != null && <div className="mt-2"><ErrorBox error={confirm.error} /></div>}
        </Card>
      )}

      <Links url={url} d={d} who={who} onChanged={onChanged} />

      {active && (
        <div>
          <Button disabled={!who.trim() || archive.isPending} onClick={() => archive.mutate()}>Archiver la pièce</Button>
          <span className="ml-2 text-xs text-slate-500">Archivage logique : le fichier est conservé, jamais supprimé.</span>
          {archive.error != null && <div className="mt-2"><ErrorBox error={archive.error} /></div>}
        </div>
      )}
    </div>
  );
}

const TARGET_LABEL: Record<string, string> = {
  journal_entry: "Pièce comptable", audit_workpaper: "Feuille de travail", audit_procedure: "Procédure d'audit",
  audit_misstatement: "Anomalie relevée", audit_finding: "Point d'audit",
};

function Links({ url, d, who, onChanged }: { url: string; d: Row; who: string; onChanged: () => void }) {
  const active = d.status === "active";
  const [win, setWin] = useState("31");
  const sug = useQuery({ queryKey: ["doc-sug", url, win], queryFn: () => api(`${url}/suggestions?window_days=${win || "31"}`, loose), enabled: active });
  const [manual, setManual] = useState("");
  const add = useMutation({
    mutationFn: (entryId: string) => api(`${url}/links`, loose, { json: { target_kind: "journal_entry", target_id: entryId, created_by: who } }),
    onSuccess: () => { setManual(""); onChanged(); },
  });
  const remove = useMutation({ mutationFn: (lid: string) => api(`${url}/links/${lid}/remove`, loose, { json: { by: who } }), onSuccess: onChanged });
  const links = asRows(d.links);
  return (
    <Card>
      <CardTitle>Rattachements</CardTitle>
      {links.length === 0 && <p className="text-sm text-slate-500">Aucun rattachement.</p>}
      <ul className="space-y-1 text-sm" aria-label="Rattachements">
        {links.map((lk) => (
          <li key={s(lk.id)} className={lk.removed_at ? "text-slate-400 line-through" : ""}>
            {TARGET_LABEL[s(lk.target_kind)] ?? s(lk.target_kind)} <strong>{s(lk.target_id)}</strong>
            <span className="ml-1 text-xs">par {s(lk.created_by)}{lk.removed_at ? ` · détaché par ${s(lk.removed_by)}` : ""}</span>
            {!lk.removed_at && active && <button className="ml-2 text-xs underline" disabled={!who.trim()} onClick={() => remove.mutate(s(lk.id))}>Détacher</button>}
          </li>
        ))}
      </ul>
      {active && (
        <>
          <h3 className="mt-3 text-sm font-medium">Écritures candidates</h3>
          <p className="text-xs text-slate-500">
            Base : {s(sug.data?.basis, "")} · montant {money(sug.data?.amount)} · date {s(sug.data?.date)} ·{" "}
            fenêtre <input aria-label="Fenêtre en jours" className="w-14 rounded border border-slate-300 px-1" value={win} onChange={(e) => setWin(e.target.value)} /> j
          </p>
          {sug.data && asRows(sug.data.items).length === 0 && <p className="text-xs text-slate-500">Aucune écriture candidate (montant exact ou référence).</p>}
          <ul className="mt-1 space-y-1 text-sm" data-testid="suggestions">
            {asRows(sug.data?.items).map((x) => (
              <li key={s(x.entry_id)} className="flex flex-wrap items-center gap-2">
                <strong>{s(x.entry_id)}</strong> {s(x.date)} · {money(x.amount)} · <span className="text-xs text-slate-500">{(x.reasons as string[]).join(" · ")}</span>
                {x.already_linked ? <Badge tone="ok">Déjà rattachée</Badge> : <Button disabled={!who.trim() || add.isPending} onClick={() => add.mutate(s(x.entry_id))}>Rattacher</Button>}
              </li>
            ))}
          </ul>
          <p className="mt-1 text-xs text-slate-500">{s(sug.data?.note, "")}</p>
          <div className="mt-2 flex items-end gap-2">
            <label className="text-xs text-slate-600">Rattacher à la pièce n°<input className={fieldClass} value={manual} onChange={(e) => setManual(e.target.value)} /></label>
            <Button disabled={!manual.trim() || !who.trim() || add.isPending} onClick={() => add.mutate(manual.trim())}>Rattacher</Button>
          </div>
        </>
      )}
      {(add.error ?? remove.error) != null && <div className="mt-2"><ErrorBox error={add.error ?? remove.error} /></div>}
    </Card>
  );
}
