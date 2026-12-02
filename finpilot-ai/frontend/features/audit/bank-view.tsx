"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { Limit, type Row, asRows, loose, money, s } from "./common";

/**
 * Rapprochement bancaire d'un compte 52x : relevé (CSV/XLSX) ↔ écritures du journal. Les appariements sont des
 * PROPOSITIONS ; seule une confirmation nommée compte. Un élément non pointé et non expliqué reste un écart.
 */
export function BankView({ base, open, author }: { base: string; open: boolean; author: string }) {
  const root = `${base}/bank-statements`;
  const list = useQuery({ queryKey: ["audit-bank", base], queryFn: () => api(root, loose) });
  const [sel, setSel] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  if (list.isLoading) return <Loading />;
  if (list.error) return <ErrorBox error={list.error} />;
  const statements = asRows(list.data!.statements);
  const current = sel ?? (statements.length > 0 ? s(statements[statements.length - 1].id) : null);
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle hint="un relevé par compte de banque et par période">Relevés importés</CardTitle>
        {statements.length === 0 && <p className="text-sm text-slate-600">Aucun relevé importé pour cette mission.</p>}
        <ul className="flex flex-wrap gap-2" aria-label="Relevés">
          {statements.map((st) => (
            <li key={s(st.id)}>
              <Button variant={s(st.id) === current ? "primary" : "outline"} aria-pressed={s(st.id) === current} onClick={() => { setSel(s(st.id)); setAdding(false); }}>
                {s(st.account)} · {s(st.bank_label, "banque")} · {s(st.period_from)} → {s(st.period_to)}
              </Button>
            </li>
          ))}
          {open && <li><Button variant="outline" onClick={() => setAdding((v) => !v)}>{adding ? "Fermer" : "+ Importer un relevé"}</Button></li>}
        </ul>
        {adding && open && <ImportForm root={root} base={base} author={author} onDone={(id) => { setSel(id); setAdding(false); }} />}
        <Limit>{s(list.data!.limits, "")}</Limit>
      </Card>
      {current ? <Reconciliation key={current} root={root} id={current} open={open} author={author} /> : !adding && <EmptyBox>Importez le relevé de la banque (CSV ou Excel) pour commencer le rapprochement.</EmptyBox>}
    </div>
  );
}

function ImportForm({ root, base, author, onDone }: { root: string; base: string; author: string; onDone: (id: string) => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ account: "521000", bank_label: "", period_from: "", period_to: "", opening_balance: "", closing_balance: "" });
  const [credit, setCredit] = useState(true);
  const [file, setFile] = useState<File | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });
  const m = useMutation({
    mutationFn: () => {
      const form = new FormData();
      Object.entries(f).forEach(([k, v]) => form.append(k, v));
      form.append("credit_is_inflow", String(credit));
      form.append("created_by", author);
      form.append("file", file!);
      return api(root, loose, { form });
    },
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ["audit-bank", base] });
      onDone(s((d.statement as Row).id));
    },
  });
  const ready = file && author.trim() && f.account && f.period_from && f.period_to && f.opening_balance && f.closing_balance;
  return (
    <form className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3" onSubmit={(e) => { e.preventDefault(); if (ready) m.mutate(); }}>
      <label className="text-xs">Compte de banque du journal<input className={fieldClass} value={f.account} onChange={set("account")} required /></label>
      <label className="text-xs">Banque (facultatif)<input className={fieldClass} value={f.bank_label} onChange={set("bank_label")} /></label>
      <label className="text-xs">Fichier du relevé (.csv, .xlsx)<input className={fieldClass} type="file" accept=".csv,.xlsx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required /></label>
      <label className="text-xs">Début du relevé<input className={fieldClass} type="date" value={f.period_from} onChange={set("period_from")} required /></label>
      <label className="text-xs">Fin du relevé<input className={fieldClass} type="date" value={f.period_to} onChange={set("period_to")} required /></label>
      <span />
      <label className="text-xs">Solde d&apos;ouverture (d&apos;après le relevé)<input className={fieldClass} inputMode="decimal" value={f.opening_balance} onChange={set("opening_balance")} required /></label>
      <label className="text-xs">Solde de clôture (d&apos;après le relevé)<input className={fieldClass} inputMode="decimal" value={f.closing_balance} onChange={set("closing_balance")} required /></label>
      <label className="flex items-end gap-2 pb-2 text-xs"><input type="checkbox" checked={credit} onChange={(e) => setCredit(e.target.checked)} />La colonne Crédit du relevé = encaissement</label>
      <div className="sm:col-span-2 lg:col-span-3">
        <Button type="submit" disabled={!ready || m.isPending}>{m.isPending ? "Import…" : "Importer et proposer les pointages"}</Button>
        <span className="ml-3 text-xs text-slate-500">Colonnes attendues : Date, Libellé, et Débit + Crédit (ou Montant signé). Un relevé invalide est refusé en entier.</span>
      </div>
      {m.error != null && <div className="sm:col-span-2 lg:col-span-3"><ErrorBox error={m.error} /></div>}
    </form>
  );
}

const VERDICT_TONE: Record<string, "ok" | "warn" | "bad"> = { complete: "ok", to_verify: "warn", unexplained: "bad" };

// Sommes exactes (montants à 4 décimales) : entiers, jamais de flottants.
const ZERO = BigInt(0);
const SCALE = BigInt(10000);
const units = (v: unknown): bigint => {
  const [i, f = ""] = String(v ?? "0").replace(/\s/g, "").split(".");
  const neg = i.startsWith("-");
  const n = BigInt((neg ? i.slice(1) : i) || "0") * SCALE + BigInt((f + "0000").slice(0, 4));
  return neg ? -n : n;
};
const fromUnits = (n: bigint): string => {
  const neg = n < ZERO;
  const a = neg ? -n : n;
  return `${neg ? "-" : ""}${a / SCALE}.${String(a % SCALE).padStart(4, "0")}`;
};
const total = (rows: Row[]): bigint => rows.reduce((t, r) => t + units(r.amount), ZERO);

function Lot({ banks, entries }: { banks: Row[]; entries: Row[] }) {
  return (
    <div className="grid gap-1 text-xs sm:grid-cols-2">
      <ul className="space-y-0.5">
        {banks.map((b) => <li key={s(b.id)}>Relevé {s(b.date)} · {s(b.label, "(sans libellé)")} · <span className="tabular">{money(b.amount)}</span></li>)}
      </ul>
      <ul className="space-y-0.5">
        {entries.map((en) => <li key={s(en.source_row)}>Journal {s(en.entry_id)} · {s(en.date)} {s(en.description, "")} · <span className="tabular">{money(en.amount)}</span></li>)}
      </ul>
    </div>
  );
}

function Reconciliation({ root, id, open, author }: { root: string; id: string; open: boolean; author: string }) {
  const qc = useQueryClient();
  const [tol, setTol] = useState(5);
  const [selB, setSelB] = useState<string[]>([]);
  const [selK, setSelK] = useState<number[]>([]);
  const url = `${root}/${id}`;
  const q = useQuery({ queryKey: ["audit-bank", root, id, tol], queryFn: () => api(`${url}?tolerance_days=${tol}`, loose) });
  const act = useMutation({
    mutationFn: (a: { path: string; json: unknown }) => api(`${url}/${a.path}`, loose, { json: a.json }),
    onSuccess: () => {
      setSelB([]);
      setSelK([]);
      qc.invalidateQueries({ queryKey: ["audit-bank", root, id] });
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  if (d.status !== "completed") return <EmptyBox>Rapprochement indisponible : {s(d.reason)}</EmptyBox>;
  const sum = d.summary as Row;
  const integ = (d.statement as Row).integrity as Row;
  const cats = asRows(d.categories);
  const who = author.trim();
  const unBank = asRows(d.unexplained_bank);
  const unBook = asRows(d.unexplained_book);
  const gprops = asRows(d.group_proposals);
  const gsearch = (d.group_search ?? {}) as Row;
  const chosenB = unBank.filter((x) => selB.includes(s(x.id)));
  const chosenK = unBook.filter((x) => selK.includes(Number(x.source_row)));
  const diff = total(chosenB) - total(chosenK);
  const shapeOk = (chosenB.length === 1 && chosenK.length >= 2) || (chosenB.length >= 2 && chosenK.length === 1);
  const toggle = <T,>(list: T[], v: T): T[] => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const confirmGroup = (banks: Row[], entries: Row[]) =>
    act.mutate({ path: "groups", json: { bank_line_ids: banks.map((b) => b.id), source_rows: entries.map((en) => en.source_row), created_by: who } });
  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center gap-2" data-testid="bank-summary">
          <Badge tone={VERDICT_TONE[s(sum.verdict)] ?? "warn"}>{s(sum.verdict_label)}</Badge>
          <Badge tone="neutral">{s(sum.matched)} pointé(s)</Badge>
          <Badge tone={Number(sum.to_confirm) > 0 ? "warn" : "neutral"}>{s(sum.to_confirm)} à confirmer</Badge>
          <Badge tone="neutral">{s(sum.grouped)} lot(s) pointé(s)</Badge>
          <Badge tone={Number(sum.to_confirm_groups) > 0 ? "warn" : "neutral"}>{s(sum.to_confirm_groups)} lot(s) à confirmer</Badge>
          <Badge tone="neutral">{s(sum.explained)} expliqué(s)</Badge>
          <Badge tone={Number(sum.unexplained) > 0 ? "bad" : "ok"}>{s(sum.unexplained)} non expliqué(s)</Badge>
        </div>
        <p className={integ.ok === true ? "mt-2 text-xs text-emerald-700" : "mt-2 text-xs font-medium text-amber-800"} role={integ.ok === true ? undefined : "alert"} data-testid="bank-integrity">
          Contrôle du relevé : ouverture + mouvements = {money(integ.computed_closing)} · clôture saisie {money(integ.declared_closing)}
          {integ.ok === true ? " · cohérent." : ` · écart ${money(integ.difference)}. ${s(integ.note)}`}
        </p>
        <p className="mt-1 text-xs text-slate-600">
          Non expliqué : relevé {money(sum.unexplained_bank_net)} · journal {money(sum.unexplained_book_net)}.
        </p>
        <label className="mt-2 flex items-center gap-2 text-xs">
          Tolérance de date pour les propositions
          <input className="h-8 w-16 rounded-md border border-slate-300 px-2" type="number" min={0} max={60} value={tol} onChange={(e) => setTol(Math.min(60, Math.max(0, Number(e.target.value) || 0)))} /> jours
        </label>
        {act.error != null && <div className="mt-2"><ErrorBox error={act.error} /></div>}
      </Card>

      <Card className="overflow-x-auto">
        <CardTitle hint="même montant, dates proches : à confirmer une à une">Propositions de pointage</CardTitle>
        {asRows(d.proposals).length === 0 ? <p className="text-sm text-slate-600">Aucune proposition en attente.</p> : (
          <table className="w-full text-left text-xs">
            <thead><tr className="text-slate-500"><th className="pr-3">Relevé</th><th className="pr-3">Libellé</th><th className="pr-3" data-num>Montant</th><th className="pr-3">Écriture</th><th className="pr-3">Écart</th><th /></tr></thead>
            <tbody>
              {asRows(d.proposals).map((p) => {
                const b = p.bank_line as Row; const en = p.entry as Row;
                return (
                  <tr key={s(b.id)} className="border-t border-slate-100">
                    <td className="pr-3 whitespace-nowrap">{s(b.date)}</td>
                    <td className="pr-3">{s(b.label, "")}</td>
                    <td className="pr-3 tabular">{money(b.amount)}</td>
                    <td className="pr-3">{s(en.entry_id)} · {s(en.date)} {s(en.description, "")}</td>
                    <td className="pr-3 whitespace-nowrap">{s(p.gap_days)} j {p.ambiguous === true && <Badge tone="warn">plusieurs candidats</Badge>}</td>
                    <td>{open && <Button variant="outline" disabled={!who || act.isPending} onClick={() => act.mutate({ path: "matches", json: { bank_line_id: b.id, source_row: en.source_row, created_by: who } })} aria-label={`Confirmer le pointage ${s(b.label, s(b.id))}`}>Confirmer</Button>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>

      <Card>
        <CardTitle hint="un virement ou une remise face à plusieurs écritures (ou l'inverse), somme exacte">Propositions de lots</CardTitle>
        {gprops.length === 0 ? <p className="text-sm text-slate-600">Aucun lot proposé.</p> : (
          <ul className="space-y-3" data-testid="group-proposals">
            {gprops.map((g) => {
              const banks = asRows(g.bank_lines); const entries = asRows(g.entries);
              return (
                <li key={s(banks[0]?.id) + s(entries[0]?.source_row)} className="rounded-md border border-slate-200 p-2">
                  <div className="mb-1 flex flex-wrap items-center gap-2 text-xs">
                    <Badge tone="neutral">{s(g.shape) === "1-n" ? "1 ligne ↔ plusieurs écritures" : "plusieurs lignes ↔ 1 écriture"}</Badge>
                    <span className="text-slate-600">total {money(g.bank_total)} = {money(g.book_total)} · libellés « {s(g.label_prefix)} … »</span>
                    {g.ambiguous === true && <Badge tone="warn">plusieurs combinaisons possibles ou recherche interrompue</Badge>}
                  </div>
                  <Lot banks={banks} entries={entries} />
                  {open && <div className="mt-2"><Button variant="outline" disabled={!who || act.isPending} onClick={() => confirmGroup(banks, entries)} aria-label={`Confirmer le lot ${s(banks[0]?.label, s(banks[0]?.id))}`}>Confirmer le lot</Button></div>}
                </li>
              );
            })}
          </ul>
        )}
        {gsearch.complete === false && (
          <p className="mt-2 text-xs font-medium text-amber-800" role="alert" data-testid="group-search-incomplete">
            Recherche de lots incomplète (trop de candidats ou temps dépassé) : l&apos;absence de proposition ne prouve rien. Sélectionnez les éléments à la main ci-dessous.
          </p>
        )}
        <Limit>Recherche bornée : ±{s(gsearch.window_days)} jours, même premier mot de libellé, {s(gsearch.max_pool)} candidats et {s(gsearch.max_size)} éléments au plus. Une proposition n&apos;est jamais un pointage.</Limit>
      </Card>

      {open && (selB.length > 0 || selK.length > 0) && (
        <Card data-testid="group-selection">
          <CardTitle hint="1 ligne ↔ plusieurs écritures, ou plusieurs lignes ↔ 1 écriture">Pointer en lot (sélection)</CardTitle>
          <p className="text-xs">
            Relevé : {chosenB.length} ligne(s), {money(fromUnits(total(chosenB)))} · Journal : {chosenK.length} écriture(s), {money(fromUnits(total(chosenK)))} · écart <strong className="tabular">{money(fromUnits(diff))}</strong>
          </p>
          {!shapeOk && <p className="mt-1 text-xs text-amber-800">Choisissez une ligne du relevé et au moins deux écritures, ou l&apos;inverse.</p>}
          {shapeOk && diff !== ZERO &&<p className="mt-1 text-xs text-amber-800" role="alert">Les sommes ne sont pas égales : le lot ne peut pas être confirmé.</p>}
          <div className="mt-2 flex gap-2">
            <Button disabled={!who || !shapeOk || diff !== ZERO || act.isPending} onClick={() => confirmGroup(chosenB, chosenK)}>Confirmer le lot</Button>
            <Button variant="outline" onClick={() => { setSelB([]); setSelK([]); }}>Effacer la sélection</Button>
          </div>
        </Card>
      )}

      <div className="grid gap-4 xl:grid-cols-2">
        <Card className="overflow-x-auto">
          <CardTitle hint="ligne du relevé sans écriture">Relevé : non expliqué</CardTitle>
          {asRows(d.unexplained_bank).length === 0 ? <p className="text-sm text-slate-600">Aucun.</p> : (
            <ul className="space-y-3">
              {asRows(d.unexplained_bank).map((x) => (
                <ExplainRow key={s(x.id)} side="bank" cats={cats} open={open && !!who} pending={act.isPending}
                  selected={selB.includes(s(x.id))} onSelect={open ? () => setSelB(toggle(selB, s(x.id))) : undefined}
                  title={`${s(x.date)} · ${s(x.label, "(sans libellé)")}`} amount={money(x.amount)} hint={x.hint ? s(x.hint) : null}
                  onSubmit={(category, note) => act.mutate({ path: "explanations", json: { bank_line_id: x.id, category, note, created_by: who } })} />
              ))}
            </ul>
          )}
        </Card>
        <Card className="overflow-x-auto">
          <CardTitle hint="écriture du journal sans ligne de relevé">Journal : non expliqué</CardTitle>
          {asRows(d.unexplained_book).length === 0 ? <p className="text-sm text-slate-600">Aucun.</p> : (
            <ul className="space-y-3">
              {asRows(d.unexplained_book).map((x) => (
                <ExplainRow key={s(x.source_row)} side="book" cats={cats} open={open && !!who} pending={act.isPending}
                  selected={selK.includes(Number(x.source_row))} onSelect={open ? () => setSelK(toggle(selK, Number(x.source_row))) : undefined}
                  title={`${s(x.date)} · ${s(x.entry_id)} ${s(x.description, "")}`} amount={money(x.amount)} hint={null}
                  onSubmit={(category, note) => act.mutate({ path: "explanations", json: { source_row: x.source_row, category, note, created_by: who } })} />
              ))}
            </ul>
          )}
        </Card>
      </div>

      <GroupDecisions rows={asRows(d.matched_groups)} open={open && !!who} onRevoke={(mid) => act.mutate({ path: `decisions/${mid}/revoke`, json: { revoked_by: who } })} />
      <Decisions title="Pointés" rows={asRows(d.matched)} cats={cats} open={open && !!who} onRevoke={(mid) => act.mutate({ path: `decisions/${mid}/revoke`, json: { revoked_by: who } })} />
      <Decisions title="Expliqués" rows={[...asRows(d.explained_bank), ...asRows(d.explained_book)]} cats={cats} open={open && !!who} onRevoke={(mid) => act.mutate({ path: `decisions/${mid}/revoke`, json: { revoked_by: who } })} />
      <Limit>{s(d.limits, "")}</Limit>
    </div>
  );
}

function GroupDecisions({ rows, open, onRevoke }: { rows: Row[]; open: boolean; onRevoke: (id: string) => void }) {
  if (rows.length === 0) return null;
  return (
    <details className="rounded-xl border border-slate-200 bg-white shadow-sm" open>
      <summary className="cursor-pointer select-none px-4 py-3 text-sm font-semibold">Lots pointés ({rows.length})</summary>
      <ul className="space-y-2 px-4 pb-3 text-xs">
        {rows.map((r) => (
          <li key={s(r.id)} className="border-t border-slate-100 pt-2">
            <div className="mb-1 flex flex-wrap items-center gap-2">
              <Badge tone="neutral">{s(r.shape) === "1-n" ? "1 ↔ n" : "n ↔ 1"}</Badge>
              <span className="tabular">{money(r.bank_total)} = {money(r.book_total)}</span>
              <span className="text-slate-500">par {s(r.by)}</span>
              {r.stale === true && <Badge tone="warn">données réimportées : à revérifier</Badge>}
              {open && <Button variant="outline" onClick={() => onRevoke(s(r.id))} aria-label={`Révoquer le lot ${s(r.id)}`}>Révoquer</Button>}
            </div>
            <Lot banks={asRows(r.bank_lines)} entries={asRows(r.entries)} />
          </li>
        ))}
      </ul>
    </details>
  );
}

function ExplainRow({ side, cats, open, pending, title, amount, hint, onSubmit, selected, onSelect }: {
  side: "bank" | "book"; cats: Row[]; open: boolean; pending: boolean; title: string; amount: string; hint: string | null;
  onSubmit: (category: string, note: string) => void; selected?: boolean; onSelect?: () => void;
}) {
  const mine = cats.filter((c) => c.side === side);
  const [cat, setCat] = useState(hint && mine.some((c) => c.key === hint) ? hint : "");
  const [note, setNote] = useState("");
  const chosen = mine.find((c) => c.key === cat);
  const missing = !chosen || (chosen.note_required === true && !note.trim());
  return (
    <li className="rounded-md border border-slate-200 p-2 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-2">
          {onSelect && <input type="checkbox" checked={!!selected} onChange={onSelect} aria-label={`Sélectionner pour un lot : ${title}`} />}
          {title}
        </span>
        <strong className="tabular">{amount}</strong>
      </div>
      {hint && <p className="mt-1 text-amber-800">Indice : le libellé évoque des frais bancaires (à confirmer par vous).</p>}
      {open && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <select className="h-8 rounded-md border border-slate-300 px-2" value={cat} onChange={(e) => setCat(e.target.value)} aria-label="Nature de l'écart">
            <option value="">Nature…</option>
            {mine.map((c) => <option key={s(c.key)} value={s(c.key)}>{s(c.label)}</option>)}
          </select>
          <input className="h-8 min-w-40 flex-1 rounded-md border border-slate-300 px-2" placeholder={chosen?.note_required === true ? "Commentaire (obligatoire)" : "Commentaire"} value={note} onChange={(e) => setNote(e.target.value)} aria-label="Commentaire" />
          <Button variant="outline" disabled={missing || pending} onClick={() => onSubmit(cat, note)}>Expliquer</Button>
        </div>
      )}
    </li>
  );
}

function Decisions({ title, rows, cats, open, onRevoke }: { title: string; rows: Row[]; cats: Row[]; open: boolean; onRevoke: (id: string) => void }) {
  if (rows.length === 0) return null;
  const label = (k: unknown) => s(cats.find((c) => c.key === k)?.label, "");
  return (
    <details className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <summary className="cursor-pointer select-none px-4 py-3 text-sm font-semibold">{title} ({rows.length})</summary>
      <ul className="space-y-1 px-4 pb-3 text-xs">
        {rows.map((r) => {
          const b = r.bank_line as Row | undefined; const en = r.entry as Row | undefined;
          return (
            <li key={s(r.id)} className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-1">
              <span>{b ? `${s(b.date)} ${s(b.label, "")} ${money(b.amount)}` : ""}{b && en ? " ↔ " : ""}{en ? `${s(en.entry_id)} ${s(en.date)} ${money(en.amount)}` : ""}</span>
              {r.category != null && <Badge tone="neutral">{label(r.category)}</Badge>}
              {r.note != null && <span className="text-slate-600">« {s(r.note)} »</span>}
              <span className="text-slate-500">par {s(r.by)}</span>
              {r.stale === true && <Badge tone="warn">données réimportées : à revérifier</Badge>}
              {open && <Button variant="outline" onClick={() => onRevoke(s(r.id))} aria-label={`Révoquer la décision ${s(r.id)}`}>Révoquer</Button>}
            </li>
          );
        })}
      </ul>
    </details>
  );
}
