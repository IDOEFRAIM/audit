"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { api } from "@/lib/api";
import { FINDING_STATUS, Limit, MS_KIND, MS_STATUS, RISK, RISK_TONE, type Row, areaCls, asRows, inputCls, loose, looseList, money, s } from "./common";

type Line = { account: string; side: "debit" | "credit"; amount: string };

/** Écarts relevés (anomalies au sens des normes) : écriture de correction proposée (effets calculés), décision de l'entité, cumul. */
export function MisstatementsTab({ base, open, author }: { base: string; open: boolean; author: string }) {
  const qc = useQueryClient();
  const key = ["audit-ms", base];
  const q = useQuery({ queryKey: key, queryFn: () => api(`${base}/misstatements`, loose) });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: key });
    qc.invalidateQueries({ queryKey: ["audit-dashboard", base] });
  };
  const [decider, setDecider] = useState("");
  const decide = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => api(`${base}/misstatements/${id}/decision`, loose, { json: { status, decided_by: decider } }),
    onSuccess: refresh,
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const items = asRows(q.data!.items);
  const sm = (q.data!.summary ?? {}) as Row;
  return (
    <div className="space-y-4">
      <Card data-testid="ms-summary">
        <CardTitle hint={`seuil global ${money(sm.overall_materiality)}`}>Cumul des écarts non corrigés</CardTitle>
        <p className="text-sm">
          Effet net sur le résultat <strong className="tabular">{money(sm.net_effect_result)}</strong> · brut {money(sm.gross_effect_result)} · capitaux propres {money(sm.net_effect_equity)} · {s(sm.undecided)} sans décision · {s(sm.below_trivial)} insignifiante(s) exclue(s)
        </p>
        {sm.exceeds_materiality != null && (
          <Badge tone={sm.exceeds_materiality ? "bad" : "ok"}>{sm.exceeds_materiality ? "Seuil de signification atteint" : "Sous le seuil de signification"}</Badge>
        )}
        <Limit>{s(sm.reading, "")} Les effets sont calculés à partir des lignes de l&apos;écriture de correction (comptes de gestion et capitaux propres).</Limit>
      </Card>
      {items.length === 0 && <EmptyBox>Aucun écart relevé.</EmptyBox>}
      {items.length > 0 && (
        <Card className="overflow-x-auto">
          <CardTitle>Écarts relevés</CardTitle>
          {open && <label className="mb-2 block max-w-xs text-xs text-slate-600">Décision prise par (entité)<input className={inputCls} value={decider} onChange={(e) => setDecider(e.target.value)} /></label>}
          <table className="w-full text-left text-xs">
            <thead><tr className="text-slate-500"><th className="pr-2">Description</th><th className="pr-2">Nature</th><th className="pr-2">Écriture</th><th className="pr-2">Effet résultat</th><th className="pr-2">Effet CP</th><th className="pr-2">Statut</th><th /></tr></thead>
            <tbody>
              {items.map((m) => (
                <tr key={s(m.id)} className="border-t border-slate-100 align-top">
                  <td className="pr-2">{s(m.description)}</td>
                  <td className="pr-2">{MS_KIND[s(m.kind)]}</td>
                  <td className="pr-2">{asRows(m.lines).map((l, i) => <div key={i}>{s(l.account)} {Number(l.debit) > 0 ? `D ${money(l.debit)}` : `C ${money(l.credit)}`}</div>)}</td>
                  <td className="pr-2 tabular">{money(m.effect_result)}</td>
                  <td className="pr-2 tabular">{money(m.effect_equity)}</td>
                  <td className="pr-2">{MS_STATUS[s(m.status)]}{m.decided_by ? ` (${s(m.decided_by)})` : ""}</td>
                  <td>
                    {open && (
                      <div className="flex gap-1">
                        <Button disabled={!decider.trim()} onClick={() => decide.mutate({ id: s(m.id), status: "corrected" })}>Corrigée</Button>
                        <Button disabled={!decider.trim()} onClick={() => decide.mutate({ id: s(m.id), status: "uncorrected" })}>Non corrigée</Button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {decide.error != null && <div className="mt-2"><ErrorBox error={decide.error} /></div>}
        </Card>
      )}
      {open && <NewMisstatement base={base} author={author} onCreated={refresh} />}
    </div>
  );
}

/** Formulaire d'un écart d'audit (écriture de correction proposée) ; réutilisé depuis le contrôle des cycles. */
export function NewMisstatement({ base, author, cycle, onCreated }: { base: string; author: string; cycle?: string | null; onCreated?: () => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ description: "", kind: "factual" });
  const [lines, setLines] = useState<Line[]>([{ account: "", side: "debit", amount: "" }, { account: "", side: "credit", amount: "" }]);
  const add = useMutation({
    mutationFn: () => api(`${base}/misstatements`, loose, {
      json: {
        description: f.description, kind: f.kind, cycle: cycle || null, created_by: author,
        lines: lines.filter((l) => l.account && l.amount).map((l) => ({ account: l.account, [l.side]: l.amount })),
      },
    }),
    onSuccess: () => {
      setF({ description: "", kind: "factual" });
      setLines([{ account: "", side: "debit", amount: "" }, { account: "", side: "credit", amount: "" }]);
      qc.invalidateQueries({ queryKey: ["audit-ms", base] });
      qc.invalidateQueries({ queryKey: ["audit-dashboard", base] });
      onCreated?.();
    },
  });
  const tot = (side: "debit" | "credit") => lines.filter((l) => l.side === side).reduce((a, l) => a + (Number(l.amount) || 0), 0);
  return (
    <Card>
      <CardTitle hint={cycle ? `cycle ${cycle}` : undefined}>Nouvel écart (écriture de correction proposée)</CardTitle>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="text-xs text-slate-600 sm:col-span-2">Description<input className={inputCls} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        <label className="text-xs text-slate-600">Nature
          <select className={inputCls} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
            {Object.entries(MS_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
      </div>
      <table className="mt-2 text-xs">
        <tbody>
          {lines.map((l, i) => (
            <tr key={i}>
              <td className="pr-2"><input aria-label={`Compte ${i + 1}`} className={inputCls} placeholder="Compte" value={l.account} onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, account: e.target.value } : x)))} /></td>
              <td className="pr-2">
                <select aria-label={`Sens ${i + 1}`} className={inputCls} value={l.side} onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, side: e.target.value as Line["side"] } : x)))}>
                  <option value="debit">Débit</option><option value="credit">Crédit</option>
                </select>
              </td>
              <td><input aria-label={`Montant ${i + 1}`} className={inputCls} inputMode="decimal" placeholder="Montant" value={l.amount} onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)))} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-2 flex items-center gap-3">
        <Button onClick={() => setLines([...lines, { account: "", side: "debit", amount: "" }])}>Ajouter une ligne</Button>
        <span className={`text-xs ${tot("debit") === tot("credit") ? "text-slate-500" : "text-red-700"}`}>Débit {tot("debit")} / crédit {tot("credit")} (affichage indicatif ; contrôle exact côté serveur)</span>
      </div>
      <div className="mt-2"><Button disabled={f.description.trim().length < 3 || !author.trim() || add.isPending} onClick={() => add.mutate()}>Enregistrer l&apos;écart</Button></div>
      {add.error != null && <div className="mt-2"><ErrorBox error={add.error} /></div>}
    </Card>
  );
}

/** Points d'audit : constat, risque, recommandation, réponse de la direction (lettre de recommandations). */
export function FindingsTab({ base, open, author }: { base: string; open: boolean; author: string }) {
  const qc = useQueryClient();
  const key = ["audit-findings", base];
  const q = useQuery({ queryKey: key, queryFn: () => api(`${base}/findings`, looseList) });
  const refresh = () => { qc.invalidateQueries({ queryKey: key }); qc.invalidateQueries({ queryKey: ["audit-dashboard", base] }); };
  const [f, setF] = useState({ title: "", observation: "", risk: "medium", recommendation: "" });
  const add = useMutation({
    mutationFn: () => api(`${base}/findings`, loose, { json: { ...f, created_by: author } }),
    onSuccess: () => { setF({ title: "", observation: "", risk: "medium", recommendation: "" }); refresh(); },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-4">
      {q.data!.length === 0 && <EmptyBox>Aucun point d&apos;audit.</EmptyBox>}
      {q.data!.map((x) => <Finding key={s(x.id)} base={base} f={x} open={open} onChanged={refresh} />)}
      {open && (
        <Card>
          <CardTitle>Nouveau point d&apos;audit</CardTitle>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-xs text-slate-600 sm:col-span-2">Titre<input className={inputCls} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
            <label className="text-xs text-slate-600">Risque
              <select className={inputCls} value={f.risk} onChange={(e) => setF({ ...f, risk: e.target.value })}>
                {Object.entries(RISK).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
          </div>
          <label className="mt-2 block text-xs text-slate-600">Constat<textarea className={areaCls} value={f.observation} onChange={(e) => setF({ ...f, observation: e.target.value })} /></label>
          <label className="mt-2 block text-xs text-slate-600">Recommandation<textarea className={areaCls} value={f.recommendation} onChange={(e) => setF({ ...f, recommendation: e.target.value })} /></label>
          <div className="mt-2"><Button disabled={f.title.trim().length < 3 || f.observation.trim().length < 3 || f.recommendation.trim().length < 3 || !author.trim() || add.isPending} onClick={() => add.mutate()}>Enregistrer le point</Button></div>
          {add.error != null && <div className="mt-2"><ErrorBox error={add.error} /></div>}
        </Card>
      )}
    </div>
  );
}

function Finding({ base, f, open, onChanged }: { base: string; f: Row; open: boolean; onChanged: () => void }) {
  const [resp, setResp] = useState(s(f.management_response, ""));
  const patch = useMutation({
    mutationFn: (body: Row) => api(`${base}/findings/${s(f.id)}`, loose, { method: "PATCH", json: body }),
    onSuccess: onChanged,
  });
  return (
    <Card>
      <CardTitle hint={FINDING_STATUS[s(f.status)]}>{s(f.title)}</CardTitle>
      <Badge tone={RISK_TONE[s(f.risk)] ?? "neutral"}>Risque {RISK[s(f.risk)]}</Badge>
      <p className="mt-2 text-sm"><strong>Constat.</strong> {s(f.observation)}</p>
      <p className="mt-1 text-sm"><strong>Recommandation.</strong> {s(f.recommendation)}</p>
      <p className="mt-1 text-sm"><strong>Réponse de la direction.</strong> {s(f.management_response, "en attente")}</p>
      {open && (
        <div className="mt-2 grid gap-2 sm:grid-cols-3">
          <label className="text-xs text-slate-600 sm:col-span-2">Réponse de la direction<textarea className={areaCls} value={resp} onChange={(e) => setResp(e.target.value)} /></label>
          <div className="flex flex-col gap-1 self-end">
            <Button disabled={patch.isPending} onClick={() => patch.mutate({ management_response: resp || undefined, status: "communicated" })}>Communiqué</Button>
            <Button disabled={patch.isPending} onClick={() => patch.mutate({ status: "closed" })}>Clore</Button>
          </div>
        </div>
      )}
      {patch.error != null && <div className="mt-2"><ErrorBox error={patch.error} /></div>}
    </Card>
  );
}
