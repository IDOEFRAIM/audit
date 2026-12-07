"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { s } from "./common";
import { obj, rows, strs } from "./control-common";
import { useDCall } from "./control-lotd-common";

/**
 * LOT D — formulaires de structuration assistée : règles d'autorisation (seuils, devise, bornes, autorités, mode) et délégations.
 * Rien n'est prérempli à partir d'un texte : tous les montants, devises et bornes sont saisis par l'auditeur.
 */
const looseAny = z.unknown();
export const MODES: Record<string, string> = { simple: "Simple (une autorité)", alternative: "Alternative (l'une des autorités)", joint: "Conjointe (toutes)", successive: "Successive (ordre imposé)" };

export function useActors(base: string) {
  const q = useQuery({ queryKey: ["ic-actors", base], queryFn: () => api(`${base}/knowledge/actors`, looseAny) });
  return rows(obj(q.data).actors);
}

function Lbl({ t, children }: { t: string; children: React.ReactNode }) {
  return <label className="block text-xs"><span className="text-slate-600">{t}</span>{children}</label>;
}

export function RuleEditor({ base, who, rule, onDone }: { base: string; who: string; rule: Record<string, unknown>; onDone: () => void }) {
  const actors = useActors(base);
  const call = useDCall(base);
  const auths = rows(rule.authorities);
  const [f, setF] = useState({
    operation: s(rule.operation, ""), mode: s(rule.validation_mode, "simple"), a1: s(auths[0]?.actor_id, ""), a2: s(auths[1]?.actor_id, ""),
    min: s(rule.min_amount, ""), max: s(rule.max_amount, ""), minInc: rule.min_inclusive !== false, maxInc: rule.max_inclusive !== false, currency: s(rule.currency, ""),
    from: s(rule.valid_from, ""), to: s(rule.valid_to, ""), prior: rule.prior_required === true, unresolved: s(rule.unresolved_conditions, ""), reason: "", note: "",
  });
  const set = (k: string, v: string | boolean) => setF({ ...f, [k]: v });
  const json = () => ({
    author: who, reason: f.reason, operation: f.operation || null, validation_mode: f.mode, authorities: [f.a1, f.a2].filter(Boolean).map((id, i) => ({ actor_id: id, order: i + 1 })),
    min_amount: f.min || null, max_amount: f.max || null, min_inclusive: f.minInc, max_inclusive: f.maxInc, currency: f.currency || null, valid_from: f.from || null, valid_to: f.to || null,
    prior_required: f.prior, unresolved_conditions: f.unresolved || null,
  });
  const actorSel = (k: "a1" | "a2", label: string) => (
    <Lbl t={label}><select className={fieldClass} aria-label={label} value={f[k]} onChange={(e) => set(k, e.target.value)}><option value="">—</option>{actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select></Lbl>
  );
  return (
    <Card data-testid="rule-editor">
      <CardTitle>Structurer la règle {s(rule.key)} (saisie de l&apos;auditeur)</CardTitle>
      {rule.source_text ? <p className="rounded bg-slate-50 p-2 text-xs">Texte original : « {s(rule.source_text)} » — aucun montant, devise ni borne n&apos;en est déduit.</p> : null}
      <div className="grid gap-2 sm:grid-cols-3">
        <Lbl t="Nature d'opération"><input className={fieldClass} aria-label="Nature d'opération" value={f.operation} onChange={(e) => set("operation", e.target.value)} /></Lbl>
        <Lbl t="Mode de validation"><select className={fieldClass} aria-label="Mode de validation" value={f.mode} onChange={(e) => set("mode", e.target.value)}>{Object.entries(MODES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Lbl>
        <Lbl t="Devise (3 lettres)"><input className={fieldClass} aria-label="Devise" value={f.currency} onChange={(e) => set("currency", e.target.value.toUpperCase())} /></Lbl>
        {actorSel("a1", "Autorité 1")}
        {actorSel("a2", "Autorité 2 (conjointe / alternative / successive)")}
        <Lbl t="Validation préalable"><input type="checkbox" aria-label="Validation préalable" checked={f.prior} onChange={(e) => set("prior", e.target.checked)} /> exigée avant exécution</Lbl>
        <Lbl t="Montant minimal (Decimal)"><input className={fieldClass} aria-label="Montant minimal" value={f.min} onChange={(e) => set("min", e.target.value)} /></Lbl>
        <Lbl t="Montant maximal (Decimal)"><input className={fieldClass} aria-label="Montant maximal" value={f.max} onChange={(e) => set("max", e.target.value)} /></Lbl>
        <div className="text-xs"><label><input type="checkbox" aria-label="Borne basse incluse" checked={f.minInc} onChange={(e) => set("minInc", e.target.checked)} /> borne basse incluse</label><br /><label><input type="checkbox" aria-label="Borne haute incluse" checked={f.maxInc} onChange={(e) => set("maxInc", e.target.checked)} /> borne haute incluse</label></div>
        <Lbl t="Début de validité"><input className={fieldClass} aria-label="Début de validité" placeholder="AAAA-MM-JJ" value={f.from} onChange={(e) => set("from", e.target.value)} /></Lbl>
        <Lbl t="Fin de validité"><input className={fieldClass} aria-label="Fin de validité" placeholder="AAAA-MM-JJ" value={f.to} onChange={(e) => set("to", e.target.value)} /></Lbl>
        <Lbl t="Conditions non exécutables (rendent la règle ambiguë)"><input className={fieldClass} aria-label="Conditions non résolues" value={f.unresolved} onChange={(e) => set("unresolved", e.target.value)} /></Lbl>
      </div>
      <input className={fieldClass} aria-label="Justification de la modification" placeholder="Justification de la modification (10 caractères)" value={f.reason} onChange={(e) => set("reason", e.target.value)} />
      <input className={fieldClass} aria-label="Décision de structuration" placeholder="Décision de structuration de l'auditeur (15 caractères)" value={f.note} onChange={(e) => set("note", e.target.value)} />
      <div className="flex gap-2">
        <Button size="sm" onClick={() => call.mutate({ path: `auth/rules/${s(rule.id)}`, method: "PATCH", json: json() }, { onSuccess: onDone })}>Enregistrer</Button>
        <Button size="sm" onClick={() => call.mutate({ path: `auth/rules/${s(rule.id)}/state`, json: { author: who, state: "structured", note: f.note } }, { onSuccess: onDone })}>Valider la structuration</Button>
      </div>
      {strs(rule.errors).concat(strs(rule.ambiguities)).map((m) => <p key={m} className="text-xs text-amber-800">{m}</p>)}
      {call.error && <ErrorBox error={call.error} />}
    </Card>
  );
}

export function DelegationForm({ base, who }: { base: string; who: string }) {
  const actors = useActors(base);
  const call = useDCall(base);
  const [f, setF] = useState({ from: "", to: "", power: "", ops: "", max: "", cur: "", vf: "", vt: "", source: "", note: "" });
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const sel = (k: "from" | "to", label: string) => (
    <Lbl t={label}><select className={fieldClass} aria-label={label} value={f[k]} onChange={(e) => set(k, e.target.value)}><option value="">—</option>{actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select></Lbl>
  );
  const create = () =>
    call.mutate({ path: "auth/delegations", json: { author: who, from_actor_id: f.from, to_actor_id: f.to, power: f.power || null, operations: f.ops.split(";").map((x) => x.trim()).filter(Boolean), max_amount: f.max || null, currency: f.cur || null, valid_from: f.vf || null, valid_to: f.vt || null, source: f.source || null } }, {
      onSuccess: (d) => call.mutate({ path: `auth/delegations/${s(obj(d).id)}/state`, json: { author: who, state: "structured", note: f.note } }),
    });
  return (
    <Card data-testid="delegation-form">
      <CardTitle>Structurer une délégation (rien n&apos;est inventé : champs vides = information absente)</CardTitle>
      <div className="grid gap-2 sm:grid-cols-3">
        {sel("from", "Délégant")}{sel("to", "Délégataire")}
        <Lbl t="Pouvoir délégué"><input className={fieldClass} aria-label="Pouvoir délégué" value={f.power} onChange={(e) => set("power", e.target.value)} /></Lbl>
        <Lbl t="Opérations (séparées par « ; »)"><input className={fieldClass} aria-label="Opérations" value={f.ops} onChange={(e) => set("ops", e.target.value)} /></Lbl>
        <Lbl t="Plafond (Decimal)"><input className={fieldClass} aria-label="Plafond" value={f.max} onChange={(e) => set("max", e.target.value)} /></Lbl>
        <Lbl t="Devise"><input className={fieldClass} aria-label="Devise de la délégation" value={f.cur} onChange={(e) => set("cur", e.target.value.toUpperCase())} /></Lbl>
        <Lbl t="Début"><input className={fieldClass} aria-label="Début de la délégation" placeholder="AAAA-MM-JJ" value={f.vf} onChange={(e) => set("vf", e.target.value)} /></Lbl>
        <Lbl t="Fin"><input className={fieldClass} aria-label="Fin de la délégation" placeholder="AAAA-MM-JJ" value={f.vt} onChange={(e) => set("vt", e.target.value)} /></Lbl>
        <Lbl t="Source / justificatif"><input className={fieldClass} aria-label="Source de la délégation" value={f.source} onChange={(e) => set("source", e.target.value)} /></Lbl>
      </div>
      <input className={fieldClass} aria-label="Décision de structuration de la délégation" placeholder="Décision de structuration (10 caractères)" value={f.note} onChange={(e) => set("note", e.target.value)} />
      <Button size="sm" onClick={create}>Enregistrer et structurer</Button>
      {call.error && <ErrorBox error={call.error} />}
    </Card>
  );
}
