"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE, api } from "@/lib/api";
import { CYCLE_LABEL, Limit, type Row, asRows, loose, money, s } from "./common";

const DONE = new Set(["received", "explained", "not_applicable"]);

/**
 * Demandes de pièces au client (PBC) et circularisation (confirmations de tiers) : suivi par statuts, écart entre
 * le solde confirmé et le solde comptable saisi, taux de couverture, exports Word/Excel. L'envoi se fait hors outil.
 */
export function RequestsView({ base, open, author }: { base: string; open: boolean; author: string }) {
  const root = `${base}/requests`;
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["audit-requests", base], queryFn: () => api(root, loose) });
  const act = useMutation({
    mutationFn: (a: { path?: string; json: unknown }) => api(a.path ? `${root}/${a.path}` : root, loose, { json: a.json }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["audit-requests", base] }),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const statuses = d.statuses as Record<string, string>;
  const items = asRows(d.items);
  const conf = items.filter((i) => i.kind === "confirmation");
  const pbc = items.filter((i) => i.kind === "pbc");
  const cs = d.confirmation_summary as Row;
  const ps = d.pbc_summary as Row;
  const who = author.trim();
  const canWrite = open && !!who;
  const setStatus = (id: unknown, json: Record<string, unknown>) => act.mutate({ path: `${s(id)}/status`, json: { ...json, created_by: who } });
  return (
    <div className="space-y-4">
      {act.error != null && <ErrorBox error={act.error} />}

      <Card className="overflow-x-auto">
        <CardTitle hint="confirmation directe des soldes par les tiers">Circularisation</CardTitle>
        <div className="mb-2 flex flex-wrap items-center gap-2" data-testid="conf-summary">
          <Badge tone="neutral">{s(cs.total)} demande(s)</Badge>
          <Badge tone="neutral">{s(cs.replied)} réponse(s)</Badge>
          <Badge tone={Number(cs.to_explain) > 0 ? "bad" : "ok"}>{s(cs.to_explain)} écart(s) à expliquer</Badge>
          {Number(cs.no_reply) > 0 && <Badge tone="warn">{s(cs.no_reply)} sans réponse</Badge>}
          {conf.length > 0 && <a className="text-sm underline" href={`${API_BASE}${root}/letters.docx`}>Lettres de confirmation (Word)</a>}
        </div>
        <table className="mb-3 w-full text-left text-xs" aria-label="Taux de couverture">
          <thead><tr className="text-slate-500"><th className="pr-3">Comptes</th><th className="pr-3" data-num>Balance (solde absolu)</th><th className="pr-3" data-num>Circularisé</th><th className="pr-3" data-num>Réponses reçues</th></tr></thead>
          <tbody>
            {asRows(d.coverage).map((c) => (
              <tr key={s(c.prefix)} className="border-t border-slate-100">
                <td className="pr-3">{s(c.label)} ({s(c.prefix)}x)</td>
                <td className="pr-3 tabular">{c.population == null ? "—" : money(c.population)}</td>
                {c.selected_pct == null
                  ? <td colSpan={2} className="pr-3 text-slate-600">{Number(c.requests) > 0 ? `Non calculable : ${s(c.reason)}` : "Aucune confirmation demandée"}</td>
                  : <><td className="pr-3 tabular">{money(c.selected)} ({s(c.selected_pct)} %)</td><td className="pr-3 tabular">{money(c.replied)} ({s(c.replied_pct)} %)</td></>}
              </tr>
            ))}
          </tbody>
        </table>
        {canWrite && <NewRequest kind="confirmation" pending={act.isPending} onCreate={(b) => act.mutate({ json: { ...b, created_by: who } })} />}
        {conf.length === 0 ? <p className="mt-2 text-sm text-slate-600">Aucune confirmation demandée.</p> : (
          <table className="mt-3 w-full text-left text-xs">
            <thead><tr className="text-slate-500"><th className="pr-3">Tiers</th><th className="pr-3">Compte</th><th className="pr-3" data-num>Solde comptable</th><th className="pr-3" data-num>Solde confirmé</th><th className="pr-3" data-num>Écart</th><th className="pr-3">Statut</th><th /></tr></thead>
            <tbody>
              {conf.map((i) => (
                <tr key={s(i.id)} className="border-t border-slate-100 align-top">
                  <td className="pr-3">{s(i.counterparty)}</td>
                  <td className="pr-3">{s(i.account)}</td>
                  <td className="pr-3 tabular">{i.book_balance == null ? "—" : money(i.book_balance)}</td>
                  <td className="pr-3 tabular">{i.declared_balance == null ? "—" : money(i.declared_balance)}</td>
                  <td className="pr-3 tabular">
                    {i.difference == null ? "—" : money(i.difference)}
                    {i.needs_explanation === true && <> <Badge tone="bad">à expliquer</Badge></>}
                  </td>
                  <td className="pr-3 whitespace-nowrap"><StatusChip statuses={statuses} value={s(i.status)} /></td>
                  <td>{canWrite && <StatusForm confirmation statuses={statuses} pending={act.isPending} onSubmit={(b) => setStatus(i.id, b)} label={s(i.counterparty)} />}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card className="overflow-x-auto">
        <CardTitle hint="liste des documents à préparer par le client">Pièces demandées au client (PBC)</CardTitle>
        <div className="mb-2 flex flex-wrap items-center gap-2" data-testid="pbc-summary">
          <Badge tone="neutral">{s(ps.received)}/{s(ps.total)} reçue(s) ou sans objet</Badge>
          {Number(ps.overdue) > 0 && <Badge tone="bad">{s(ps.overdue)} en retard</Badge>}
          {pbc.length > 0 && <><a className="text-sm underline" href={`${API_BASE}${root}/pbc.docx`}>Liste (Word)</a><a className="text-sm underline" href={`${API_BASE}${root}/pbc.xlsx`}>Liste (Excel)</a></>}
          {canWrite && <Button variant="outline" disabled={act.isPending} onClick={() => act.mutate({ path: "pbc-template", json: { created_by: who } })}>Ajouter la liste type</Button>}
        </div>
        {canWrite && <NewRequest kind="pbc" pending={act.isPending} onCreate={(b) => act.mutate({ json: { ...b, created_by: who } })} />}
        {pbc.length === 0 ? <p className="mt-2 text-sm text-slate-600">Aucune pièce demandée. « Ajouter la liste type » crée un modèle générique à adapter.</p> : (
          <table className="mt-3 w-full text-left text-xs">
            <thead><tr className="text-slate-500"><th className="pr-3">Cycle</th><th className="pr-3">Pièce</th><th className="pr-3">Échéance</th><th className="pr-3">Statut</th><th /></tr></thead>
            <tbody>
              {pbc.map((i) => (
                <tr key={s(i.id)} className="border-t border-slate-100 align-top">
                  <td className="pr-3">{i.cycle ? (CYCLE_LABEL[s(i.cycle)] ?? s(i.cycle)) : "Général"}</td>
                  <td className="pr-3">{s(i.title)}</td>
                  <td className="pr-3 whitespace-nowrap">{s(i.due_date, "")} {i.overdue === true && <Badge tone="bad">en retard</Badge>}</td>
                  <td className="pr-3 whitespace-nowrap"><StatusChip statuses={statuses} value={s(i.status)} /></td>
                  <td>
                    {canWrite && !DONE.has(s(i.status)) && (
                      <div className="flex flex-wrap gap-1">
                        <Button variant="outline" disabled={act.isPending} aria-label={`Marquer reçue : ${s(i.title)}`} onClick={() => setStatus(i.id, { status: "received" })}>Reçue</Button>
                        <StatusForm statuses={statuses} pending={act.isPending} onSubmit={(b) => setStatus(i.id, b)} label={s(i.title)} />
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      <Limit>{s(d.limits, "")}</Limit>
      {items.length === 0 && <EmptyBox>Rien n&apos;est encore demandé pour cette mission.</EmptyBox>}
    </div>
  );
}

function StatusChip({ statuses, value }: { statuses: Record<string, string>; value: string }) {
  const tone = value === "received" || value === "explained" ? "ok" : value === "no_reply" ? "bad" : value === "requested" ? "neutral" : "warn";
  return <Badge tone={tone}>{statuses[value] ?? value}</Badge>;
}

function StatusForm({ statuses, confirmation, pending, onSubmit, label }: {
  statuses: Record<string, string>; confirmation?: boolean; pending: boolean; label: string;
  onSubmit: (b: { status: string; note?: string; declared_balance?: string }) => void;
}) {
  const [status, setStatus] = useState("");
  const [note, setNote] = useState("");
  const [bal, setBal] = useState("");
  const needsNote = ["explained", "no_reply", "not_applicable"].includes(status);
  const needsBal = confirmation && status === "received";
  const bad = !status || (needsNote && !note.trim()) || (needsBal && !bal.trim());
  return (
    <div className="flex flex-wrap items-center gap-1">
      <select className="h-8 rounded-md border border-slate-300 px-1" value={status} onChange={(e) => setStatus(e.target.value)} aria-label={`Statut de ${label}`}>
        <option value="">Statut…</option>
        {Object.entries(statuses).filter(([k]) => k !== "requested" && (confirmation || k !== "explained")).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      {needsBal && <input className="h-8 w-28 rounded-md border border-slate-300 px-2" inputMode="decimal" placeholder="Solde confirmé" value={bal} onChange={(e) => setBal(e.target.value)} aria-label={`Solde confirmé par ${label}`} />}
      {(needsNote || status === "reminded" || status === "sent") && <input className="h-8 w-40 rounded-md border border-slate-300 px-2" placeholder={needsNote ? "Commentaire (obligatoire)" : "Commentaire"} value={note} onChange={(e) => setNote(e.target.value)} aria-label={`Commentaire pour ${label}`} />}
      <Button variant="outline" disabled={bad || pending} onClick={() => { onSubmit({ status, note: note || undefined, declared_balance: needsBal ? bal.replace(/\s/g, "").replace(",", ".") : undefined }); setStatus(""); setNote(""); setBal(""); }}>OK</Button>
    </div>
  );
}

function NewRequest({ kind, pending, onCreate }: { kind: "pbc" | "confirmation"; pending: boolean; onCreate: (b: Record<string, unknown>) => void }) {
  const [f, setF] = useState({ title: "", counterparty: "", account: "", book_balance: "", due_date: "", cycle: "" });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  const isConf = kind === "confirmation";
  const ready = isConf ? f.counterparty.trim() : f.title.trim();
  const submit = () => {
    onCreate({
      kind,
      title: isConf ? `Confirmation de solde — ${f.counterparty.trim()}` : f.title.trim(),
      counterparty: isConf ? f.counterparty.trim() : undefined,
      account: f.account.trim() || undefined,
      book_balance: isConf && f.book_balance.trim() ? f.book_balance.replace(/\s/g, "").replace(",", ".") : undefined,
      due_date: f.due_date || undefined,
      cycle: !isConf && f.cycle ? f.cycle : undefined,
    });
    setF({ title: "", counterparty: "", account: "", book_balance: "", due_date: "", cycle: "" });
  };
  return (
    <form className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5" onSubmit={(e) => { e.preventDefault(); if (ready) submit(); }}>
      {isConf ? (
        <>
          <label className="text-xs">Tiers à circulariser<input className={fieldClass} value={f.counterparty} onChange={set("counterparty")} /></label>
          <label className="text-xs">Compte (ex. 411000)<input className={fieldClass} value={f.account} onChange={set("account")} /></label>
          <label className="text-xs">Solde comptable (débit +, crédit −)<input className={fieldClass} inputMode="decimal" value={f.book_balance} onChange={set("book_balance")} /></label>
        </>
      ) : (
        <>
          <label className="text-xs lg:col-span-2">Pièce demandée<input className={fieldClass} value={f.title} onChange={set("title")} /></label>
          <label className="text-xs">Cycle
            <select className={fieldClass} value={f.cycle} onChange={set("cycle")}>
              <option value="">Général</option>
              {Object.entries(CYCLE_LABEL).filter(([k]) => k !== "unassigned" && k !== "journal").map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
        </>
      )}
      <label className="text-xs">Échéance<input className={fieldClass} type="date" value={f.due_date} onChange={set("due_date")} /></label>
      <div className="flex items-end"><Button type="submit" variant="outline" disabled={!ready || pending}>{isConf ? "+ Ajouter la confirmation" : "+ Ajouter la pièce"}</Button></div>
    </form>
  );
}
