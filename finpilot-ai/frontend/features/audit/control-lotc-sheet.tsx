"use client";

import { useMemo, useRef, useState } from "react";
import { DockedPanel, Pill, SaveIndicator, TableShell, type Tone } from "@/components/ds";
import { ProvLink } from "@/components/provenance";
import { Button } from "@/components/ui/button";
import { ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE } from "@/lib/api";
import { cn } from "@/lib/utils";
import { s } from "./common";
import { obj, rows, strs } from "./control-common";
import { ABSENCE, RESULT_VALUES, useL, useLCall } from "./control-lotc-common";

/**
 * Feuille de test de conformité : une grille de travail au clavier. Chaque cellule est un résultat d'attribut pour une opération ;
 * les mêmes services que l'ancienne feuille sont utilisés (PUT résultats, confirmer/contester un calcul). Aucune conclusion n'est
 * modifiée automatiquement. « Conforme » et « Non testé » s'enregistrent directement (comme avant) ; « Exception », « Non applicable » et
 * « Impossible à tester » ouvrent le panneau de détail car une explication est exigée.
 */
const SYMBOL: Record<string, { sym: string; tone: string; label: string }> = {
  conforms: { sym: "✓", tone: "bg-emerald-50 text-emerald-800", label: "Conforme" },
  exception: { sym: "!", tone: "bg-red-100 font-bold text-red-800", label: "Exception" },
  na: { sym: "NA", tone: "bg-slate-100 text-slate-700", label: "Non applicable" },
  cannot_test: { sym: "⊘", tone: "bg-amber-100 text-amber-900", label: "Impossible à tester" },
  not_tested: { sym: "·", tone: "text-slate-400", label: "Non testé" },
};
const KEYS: Record<string, string> = { c: "conforms", e: "exception", n: "na", t: "cannot_test" };

type Save = { state: "idle" | "saving" | "saved" | "error"; at?: string };

export function SheetGrid({ id, base, canWrite, who, onConclusion }: { id: string; base: string; canWrite: boolean; who: string; onConclusion?: () => void }) {
  const [q, setQ] = useState("");
  const [show, setShow] = useState("");
  const g = useL(base, `tests/${id}/grid`, { q, show });
  const call = useLCall(base);
  const [rawPos, setPos] = useState({ r: 0, c: 0 });
  const [detail, setDetail] = useState<{ ref: string; seq: number; attr?: string } | null>(null);
  const [save, setSave] = useState<Save>({ state: "idle" });
  const [f, setF] = useState({ value: "exception", absence: "absent", observed: "", expected: "", explanation: "", doc: "" });
  const gridRef = useRef<HTMLTableElement>(null);
  const d = obj(g.data);
  const attrs = useMemo(() => rows(d.attributes), [d.attributes]);
  const body = useMemo(() => rows(d.rows), [d.rows]);
  const stats = obj(d.stats);
  const pos = { r: Math.min(rawPos.r, Math.max(0, body.length - 1)), c: Math.min(rawPos.c, Math.max(0, attrs.length - 1)) };
  const frozen = d.frozen === true;
  const w = canWrite && !frozen;

  const focusCell = (r: number, c: number) => {
    setPos({ r, c });
    requestAnimationFrame(() => gridRef.current?.querySelector<HTMLElement>(`[data-cell="${r}-${c}"]`)?.focus());
  };

  const stamp = () => new Date().toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const send = (ref: string, seq: number, attr: string, extra: Record<string, unknown>, after?: () => void) => {
    setSave({ state: "saving" });
    call.mutate({ path: `tests/${id}/results`, method: "PUT", json: { author: who, item_ref: ref, item_seq: seq, attribute_id: attr, ...extra } }, {
      onSuccess: () => { setSave({ state: "saved", at: stamp() }); after?.(); },
      onError: () => setSave({ state: "error" }),
    });
  };
  const cellOf = (r: number, c: number) => obj(obj(body[r]?.cells)[s(attrs[c]?.id)]);
  const editable = (r: number, c: number) => { const row = body[r]; return !!row && w && row.status !== "replaced" && cellOf(r, c).auto_state !== "computed"; };

  const apply = (value: string, r: number, c: number) => {
    const row = body[r]; const a = attrs[c];
    if (!row || !a) return;
    if (!editable(r, c)) { setDetail({ ref: s(row.ref), seq: Number(row.seq), attr: s(a.id) }); return; }
    if (value === "conforms" || value === "not_tested") {
      send(s(row.ref), Number(row.seq), s(a.id), { value }, () => { if (r + 1 < body.length) focusCell(r + 1, c); });
    } else {
      setDetail({ ref: s(row.ref), seq: Number(row.seq), attr: s(a.id) });
      setF({ value, absence: value === "cannot_test" ? "not_provided" : value === "exception" ? "absent" : "", observed: "", expected: s(a.criterion, ""), explanation: "", doc: "" });
    }
  };

  const onKey = (e: React.KeyboardEvent, r: number, c: number) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key;
    const go = (nr: number, nc: number) => { e.preventDefault(); focusCell(Math.max(0, Math.min(body.length - 1, nr)), Math.max(0, Math.min(attrs.length - 1, nc))); };
    if (k === "ArrowDown") go(r + 1, c); else if (k === "ArrowUp") go(r - 1, c); else if (k === "ArrowRight") go(r, c + 1); else if (k === "ArrowLeft") go(r, c - 1);
    else if (k === "Home") go(r, 0); else if (k === "End") go(r, attrs.length - 1);
    else if (k === "Enter" || k === " ") { e.preventDefault(); const row = body[r]; setDetail({ ref: s(row.ref), seq: Number(row.seq), attr: s(attrs[c].id) }); }
    else if (k === "Delete" || k === "Backspace") { e.preventDefault(); apply("not_tested", r, c); }
    else if (KEYS[k.toLowerCase()] && k.length === 1) { e.preventDefault(); apply(KEYS[k.toLowerCase()], r, c); }
    else if (k === "Escape") setDetail(null);
  };

  if (g.isLoading) return <Loading />;
  if (g.error) return <ErrorBox error={g.error} />;
  const row = detail ? body.find((x) => x.ref === detail.ref && x.seq === detail.seq) : undefined;
  const dAttr = detail?.attr ? attrs.find((a) => a.id === detail.attr) : undefined;
  const dCell = row && detail?.attr ? obj(obj(row.cells)[detail.attr]) : {};
  const res = obj(stats.attribute_results);
  const n = (k: string) => Number(res[k] ?? 0);

  return (
    <div className="space-y-2" data-testid="grid-tab">
      <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filtres de la feuille">
        <input className={`${fieldClass} !h-8 !w-48 !text-xs`} placeholder="Rechercher une opération…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Recherche dans la feuille" />
        <select className={`${fieldClass} !h-8 !w-48 !text-xs`} value={show} onChange={(e) => setShow(e.target.value)} aria-label="Filtre de la feuille"><option value="">Toutes les opérations</option><option value="exceptions">Avec exception</option><option value="untested">Non testées</option><option value="cannot_test">Impossibles à tester</option></select>
        {w && <Button size="sm" variant="outline" onClick={() => { setSave({ state: "saving" }); call.mutate({ path: `tests/${id}/auto`, json: { author: who } }, { onSuccess: () => setSave({ state: "saved", at: stamp() }), onError: () => setSave({ state: "error" }) }); }}>Appliquer les règles déterministes</Button>}
        <a className="text-xs text-navy-700 underline" href={`${API_BASE}${base}/control/lotc/export.xlsx?doc=sheet&test_id=${id}`}>Excel</a>
        <a className="text-xs text-navy-700 underline" href={`${API_BASE}${base}/control/lotc/export.pdf?doc=sheet&test_id=${id}`} target="_blank" rel="noreferrer">PDF</a>
        {onConclusion && <Button size="sm" variant="ghost" onClick={onConclusion}>Conclusion et revue →</Button>}
        <span className="ml-auto" data-testid="save-indicator"><SaveIndicator state={save.state} at={save.at} /></span>
      </div>
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-700" data-testid="sheet-stats">
        <span>{s(stats.examined, "0")} opération(s) examinée(s) sur {s(stats.selected, "0")}</span>
        <span>{s(stats.fully_tested, "0")} testée(s) complètement</span>
        <span className={n("exception") ? "font-semibold text-red-800" : ""}>{n("exception")} exception(s) sur {s(stats.items_with_exception, "0")} opération(s)</span>
        <span>{n("cannot_test")} impossible(s) à tester</span><span>{n("not_tested")} non testé(s)</span>
        {Number(stats.auto_pending ?? 0) > 0 && <Pill tone="attention">{s(stats.auto_pending)} calcul(s) à confirmer ou contester</Pill>}
        <span className="text-slate-500">Aucune conclusion n&apos;est calculée.</span>
      </p>
      <div className={detail ? "grid gap-3 xl:grid-cols-[minmax(0,1fr)_24rem]" : ""}>
        <div className="min-w-0">
          <TableShell label="Feuille de test" maxHeight="calc(100vh - 17rem)">
            <table ref={gridRef} role="grid" className="w-full border-collapse text-xs" aria-label="Feuille de test" aria-rowcount={body.length + 1}>
              <thead><tr><th className="w-24 py-1.5">Opération</th><th className="w-24">Date</th><th className="w-28 text-right">Montant</th>{attrs.map((a) => <th key={s(a.id)} className="min-w-20 text-center" title={s(a.criterion)}>{s(a.key)}<span className="block max-w-24 truncate font-normal text-slate-500">{s(a.label)}</span></th>)}<th className="w-28">Statut</th></tr></thead>
              <tbody>
                {body.map((r, ri) => (
                  <tr key={`${s(r.ref)}-${s(r.seq)}`} aria-rowindex={ri + 2} data-testid="grid-row" className={cn(r.has_exception === true && "bg-red-50", r.status === "replaced" && "text-slate-400 line-through", detail && detail.ref === r.ref && "outline outline-1 -outline-offset-1 outline-navy-300")}>
                    <td className="py-1 font-medium"><button type="button" className="underline decoration-dotted" onClick={() => setDetail({ ref: s(r.ref), seq: Number(r.seq) })}>{s(r.ref)}</button></td>
                    <td>{s(r.date, "")}</td><td className="tabular text-right">{s(r.amount, "")}</td>
                    {attrs.map((a, ci) => {
                      const cell = obj(obj(r.cells)[s(a.id)]);
                      const v = s(cell.value, "not_tested");
                      const m = SYMBOL[v] ?? SYMBOL.not_tested;
                      const active = pos.r === ri && pos.c === ci;
                      return (
                        <td key={s(a.id)} role="gridcell" className="p-0 text-center">
                          <button type="button" data-cell={`${ri}-${ci}`} tabIndex={active ? 0 : -1} aria-label={`${s(r.ref)}, ${s(a.key)} ${s(a.label)} : ${m.label}${cell.auto_state === "computed" ? " (calculé, à confirmer)" : ""}`}
                            onFocus={() => setPos({ r: ri, c: ci })} onKeyDown={(e) => onKey(e, ri, ci)} onClick={() => { setPos({ r: ri, c: ci }); setDetail({ ref: s(r.ref), seq: Number(r.seq), attr: s(a.id) }); }}
                            className={cn("h-7 w-full min-w-12 border border-transparent text-xs focus-visible:z-10 focus-visible:border-navy-700 focus-visible:outline-2 focus-visible:outline-navy-600", m.tone)}>
                            {m.sym}{cell.auto_state === "computed" && <sup className="text-amber-700">auto</sup>}
                          </button>
                        </td>
                      );
                    })}
                    <td className="text-slate-600">{r.cannot_test === true ? "impossible à tester" : r.has_exception === true ? "exception" : s(r.status)}</td>
                  </tr>
                ))}
                {body.length === 0 && <tr><td colSpan={attrs.length + 4} className="py-3 text-center text-slate-500">Aucune opération ne correspond au filtre.</td></tr>}
              </tbody>
            </table>
          </TableShell>
          <p className="mt-1 text-[11px] text-slate-500" data-testid="sheet-legend">Flèches : se déplacer · <kbd>C</kbd> conforme · <kbd>E</kbd> exception · <kbd>N</kbd> non applicable · <kbd>T</kbd> impossible à tester · <kbd>Suppr.</kbd> non testé · <kbd>Entrée</kbd> détail · <kbd>Échap</kbd> fermer. Conforme et non testé s&apos;enregistrent immédiatement ; les autres demandent une explication.</p>
        </div>
        {detail && row && (
          <DockedPanel title={`Opération ${s(row.ref)}`} subtitle={`${s(row.date, "date inconnue")} · ${s(row.amount, "montant inconnu")}`} onClose={() => { setDetail(null); }}>
            <div className="space-y-3 text-sm" data-testid="row-detail">
              <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
                {Object.entries(obj(row.data)).map(([k, v]) => <div key={k}><dt className="text-slate-500">{k}</dt><dd className="text-slate-900">{s(v, "Inconnu")}</dd></div>)}
              </dl>
              <ul className="divide-y divide-slate-100 rounded border border-slate-200" aria-label="Résultats par attribut">
                {attrs.map((a) => {
                  const c = obj(obj(row.cells)[s(a.id)]);
                  const m = SYMBOL[s(c.value, "not_tested")] ?? SYMBOL.not_tested;
                  const tone: Tone = c.value === "exception" ? "error" : c.value === "conforms" ? "ok" : c.value === "cannot_test" ? "attention" : "neutral";
                  return (
                    <li key={s(a.id)} className={cn("px-2 py-1.5", detail.attr === a.id && "bg-navy-50")}>
                      <button type="button" className="flex w-full items-center justify-between gap-2 text-left" onClick={() => { setDetail({ ...detail, attr: s(a.id) }); setF({ ...f, expected: s(a.criterion, ""), value: s(c.value, "not_tested") === "not_tested" ? "exception" : s(c.value) }); }}>
                        <span className="text-xs"><b>{s(a.key)}</b> {s(a.label)}</span><Pill tone={tone}>{m.label}</Pill>
                      </button>
                      {strs(c.evidence_ids).length > 0 && <p className="mt-0.5 text-[11px] text-slate-600">Preuves : {strs(c.evidence_ids).map((e) => <ProvLink key={e} kind="evidence" id={e} className="mr-2 text-[11px]">pièce</ProvLink>)}</p>}
                    </li>
                  );
                })}
              </ul>
              {dAttr && (
                <div className="space-y-2 rounded border border-slate-200 p-2" data-testid="cell-editor">
                  <p className="text-xs font-semibold text-navy-900">{s(dAttr.key)} · {s(dAttr.label)}</p>
                  <p className="text-xs text-slate-600">Critère : {s(dAttr.criterion)}</p>
                  {dCell.observed_value ? <p className="text-xs">Constaté : {s(dCell.observed_value)}</p> : null}
                  {dCell.auto_state === "computed" ? (
                    <div className="space-y-1">
                      <p className="text-xs text-amber-900">Résultat calculé par une règle déterministe : à confirmer ou contester.</p>
                      {w && <div className="flex gap-2"><Button size="sm" onClick={() => { setSave({ state: "saving" }); call.mutate({ path: `results/${s(dCell.id)}/confirm`, json: { author: who } }, { onSuccess: () => setSave({ state: "saved", at: stamp() }), onError: () => setSave({ state: "error" }) }); }}>Confirmer le calcul</Button></div>}
                    </div>
                  ) : null}
                  {w && row.status !== "replaced" && (
                    <>
                      <label className="block text-xs"><span className="mb-0.5 block font-medium text-slate-700">Résultat</span>
                        <select className={fieldClass} value={f.value} onChange={(e) => setF({ ...f, value: e.target.value })} aria-label="Résultat">{Object.entries(RESULT_VALUES).filter(([k]) => k !== "not_tested").map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
                      {(f.value === "cannot_test" || f.value === "exception") && <label className="block text-xs"><span className="mb-0.5 block font-medium text-slate-700">Nature de l&apos;absence</span>
                        <select className={fieldClass} value={f.absence} onChange={(e) => setF({ ...f, absence: e.target.value })} aria-label="Nature de l'absence">{Object.entries(ABSENCE).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>}
                      <label className="block text-xs"><span className="mb-0.5 block font-medium text-slate-700">Valeur attendue</span><input className={fieldClass} value={f.expected} onChange={(e) => setF({ ...f, expected: e.target.value })} aria-label="Valeur attendue" /></label>
                      <label className="block text-xs"><span className="mb-0.5 block font-medium text-slate-700">Situation constatée</span><input className={fieldClass} value={f.observed} onChange={(e) => setF({ ...f, observed: e.target.value })} aria-label="Situation constatée" /></label>
                      <label className="block text-xs"><span className="mb-0.5 block font-medium text-slate-700">Document et version</span><input className={fieldClass} value={f.doc} onChange={(e) => setF({ ...f, doc: e.target.value })} aria-label="Document et version" /></label>
                      <label className="block text-xs"><span className="mb-0.5 block font-medium text-slate-700">Explication</span><textarea className="min-h-14 w-full rounded-md border border-slate-300 p-2 text-sm" value={f.explanation} onChange={(e) => setF({ ...f, explanation: e.target.value })} aria-label="Explication" /></label>
                      <p className="text-[11px] text-slate-500">Une information absente de la population n&apos;est pas une exception ; un document non communiqué ou inaccessible est « impossible à tester ». Explication obligatoire pour « non applicable » et « impossible à tester ».</p>
                      <div className="flex gap-2">
                        {dCell.auto_state === "computed"
                          ? <Button size="sm" variant="outline" disabled={f.explanation.trim().length < 10} onClick={() => { setSave({ state: "saving" }); call.mutate({ path: `results/${s(dCell.id)}/contest`, json: { author: who, value: f.value, note: f.explanation } }, { onSuccess: () => setSave({ state: "saved", at: stamp() }), onError: () => setSave({ state: "error" }) }); }}>Contester le calcul</Button>
                          : <Button size="sm" onClick={() => send(s(row.ref), Number(row.seq), s(dAttr.id), { value: f.value, absence_kind: f.absence || null, expected_value: f.expected || null, observed_value: f.observed || null, explanation: f.explanation || null, document_ref: f.doc || null })}>Enregistrer ce résultat</Button>}
                      </div>
                    </>
                  )}
                  {call.error != null && <ErrorBox error={call.error} />}
                </div>
              )}
            </div>
          </DockedPanel>
        )}
      </div>
    </div>
  );
}
