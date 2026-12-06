"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { s } from "./common";
import { FilterBar, type P, obj, rows, useFilter, useK, useKCall } from "./understanding-common";

/**
 * Étape II — référentiel des systèmes d'information, responsabilités structurées et délégations. Prépare les sous-étapes 3 à 5
 * de l'étape III sans les réaliser : aucun contrôle n'est évalué, aucune incompatibilité détectée, aucune conformité testée.
 * Une information absente est « manquante » ; « inconnue » est une déclaration explicite ; « aucun (déclaré) » en est une autre.
 */
const CATS: Record<string, string> = { initiation: "Initiation", execution: "Exécution", authorisation: "Autorisation", validation: "Validation", recording: "Enregistrement", custody: "Conservation", control: "Contrôle", reconciliation: "Rapprochement", review: "Revue" };
const BASES: Record<string, string> = { planned: "Prévue", declared: "Déclarée", observed: "Observée" };
const CYCLES: Record<string, string> = { purchases: "Achats", sales: "Ventes", treasury: "Trésorerie", payroll: "Paie", taxes: "Fiscalité", accounting: "Comptabilité", inventory: "Stocks", fixed_assets: "Immobilisations" };
const list = (v: string) => v.split(";").map((x) => x.trim()).filter(Boolean);

export function Systems({ base, canWrite, who }: P) {
  const q = useK(base, "systems");
  const act = useK(base, "actors");
  const call = useKCall(base);
  const init = { name: "", kind: "accounting", function: "", owner: "", tech: "", cycle: "", access: "", backups: "", logging: "", change: "", finData: "", controls: "", ctlNature: "automatic", interfaces: "", incidents: "", profiles: "" };
  const [f, setF] = useState(init);
  const flt = useFilter();
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const actors = rows(obj(act.data).actors);
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const all = rows(d.systems);
  const shown = all.filter((x) => flt.match(`${s(x.name)} ${s(x.function)}`, (x.cycle_keys as string[] | undefined)?.[0], null));
  const save = () => call.mutate({ path: "systems", json: {
    author: who, name: f.name.trim(), kind: f.kind, function: f.function || undefined, business_owner_id: f.owner || undefined, technical_owner: f.tech || undefined,
    cycle_keys: f.cycle ? [f.cycle] : [], access_management: f.access || undefined, backups: f.backups || undefined, logging: f.logging || undefined,
    change_procedure: f.change || undefined, financial_data: list(f.finData),
    controls: list(f.controls).map((text) => ({ text, nature: f.ctlNature, origin: "declared" })),
    interfaces: list(f.interfaces).map((name) => ({ name, direction: "unknown" })),
    incidents: list(f.incidents).map((description) => ({ description })),
    user_profiles: list(f.profiles).map((profile) => ({ profile })),
  } }, { onSuccess: () => setF(init) });
  return (
    <div className="space-y-3" data-testid="systems-tab">
      <p className="text-sm text-slate-600">{s(d.note)}</p>
      <Card>
        <CardTitle>Documenter un système d&apos;information</CardTitle>
        <div className="mt-2 grid gap-2 md:grid-cols-3">
          <input className={fieldClass} placeholder="Nom du système" value={f.name} onChange={(e) => set("name", e.target.value)} aria-label="Nom du système" />
          <select className={fieldClass} value={f.kind} onChange={(e) => set("kind", e.target.value)} aria-label="Type de système">{Object.entries(obj(d.kinds)).map(([k, v]) => <option key={k} value={k}>{String(v)}</option>)}</select>
          <select className={fieldClass} value={f.cycle} onChange={(e) => set("cycle", e.target.value)} aria-label="Cycle du système"><option value="">Cycle…</option>{Object.entries(CYCLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <input className={fieldClass} placeholder="Fonction" value={f.function} onChange={(e) => set("function", e.target.value)} aria-label="Fonction du système" />
          <select className={fieldClass} value={f.owner} onChange={(e) => set("owner", e.target.value)} aria-label="Responsable métier"><option value="">Responsable métier…</option>{actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
          <input className={fieldClass} placeholder="Responsable technique" value={f.tech} onChange={(e) => set("tech", e.target.value)} aria-label="Responsable technique" />
          <input className={fieldClass} placeholder="Gestion des accès (déclarée)" value={f.access} onChange={(e) => set("access", e.target.value)} aria-label="Gestion des accès" />
          <input className={fieldClass} placeholder="Sauvegardes (déclarées)" value={f.backups} onChange={(e) => set("backups", e.target.value)} aria-label="Sauvegardes" />
          <input className={fieldClass} placeholder="Journalisation" value={f.logging} onChange={(e) => set("logging", e.target.value)} aria-label="Journalisation" />
          <input className={fieldClass} placeholder="Procédure de modification" value={f.change} onChange={(e) => set("change", e.target.value)} aria-label="Procédure de modification" />
          <input className={fieldClass} placeholder="Données financières traitées (séparées par ;)" value={f.finData} onChange={(e) => set("finData", e.target.value)} aria-label="Données financières traitées" />
          <input className={fieldClass} placeholder="Profils utilisateurs (séparés par ;)" value={f.profiles} onChange={(e) => set("profiles", e.target.value)} aria-label="Profils utilisateurs" />
          <input className={fieldClass} placeholder="Interfaces avec d'autres systèmes (séparées par ;)" value={f.interfaces} onChange={(e) => set("interfaces", e.target.value)} aria-label="Interfaces" />
          <input className={fieldClass} placeholder="Incidents connus (séparés par ;)" value={f.incidents} onChange={(e) => set("incidents", e.target.value)} aria-label="Incidents connus" />
          <div className="flex gap-2"><input className={fieldClass} placeholder="Contrôles identifiés (séparés par ;)" value={f.controls} onChange={(e) => set("controls", e.target.value)} aria-label="Contrôles informatiques identifiés" />
            <select className={`${fieldClass} !w-36`} value={f.ctlNature} onChange={(e) => set("ctlNature", e.target.value)} aria-label="Nature des contrôles"><option value="automatic">Automatique</option><option value="manual">Manuel</option><option value="unknown">Inconnue</option></select></div>
        </div>
        <Button className="mt-2" size="sm" disabled={!canWrite || !f.name.trim() || call.isPending} onClick={save}>Enregistrer le système</Button>
        {call.error && <ErrorBox error={call.error} />}
      </Card>
      <FilterBar flt={flt} />
      {all.length === 0 ? <EmptyBox>Aucun système documenté : les contrôles informatiques ne pourront pas être préparés pour l&apos;étape III.</EmptyBox> : shown.map((x) => (
        <Card key={s(x.id)}>
          <div className="flex items-center justify-between gap-2"><CardTitle>{s(x.name)}</CardTitle><Badge>{s(x.kind_label)}</Badge></div>
          <p className="text-xs text-slate-500">{s(x.function, "Fonction non renseignée")} · responsable métier : {s(actors.find((a) => a.id === x.business_owner_id)?.name, "manquant")} · responsable technique : {s(x.technical_owner, "manquant")}</p>
          <p className="mt-1 text-sm">{rows(x.controls).length} contrôle(s) identifié(s), <b>non évalué(s)</b> · {rows(x.interfaces).length} interface(s) · {rows(x.incidents).length} incident(s) connu(s)</p>
          {Array.isArray(x.missing) && x.missing.length > 0 && <p className="mt-1 text-xs text-amber-800">Informations manquantes (≠ absence de contrôle) : {(x.missing_labels as string[]).join(", ")}</p>}
          {Array.isArray(x.declared_unknown_labels) && x.declared_unknown_labels.length > 0 && <p className="text-xs text-slate-600">Déclarées inconnues : {(x.declared_unknown_labels as string[]).join(", ")}</p>}
          {Array.isArray(x.missing) && x.missing.length > 0 && (
            <div className="mt-1 flex flex-wrap gap-1">
              {(x.missing as string[]).slice(0, 4).map((k, i) => (
                <Button key={k} size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: `systems/${s(x.id)}`, method: "PATCH", json: { author: who, declared_unknown: [...((x.declared_unknown as string[]) ?? []), k] } })}>Marquer « {(x.missing_labels as string[])[i]} » inconnu(e)</Button>
              ))}
            </div>
          )}
        </Card>
      ))}
    </div>
  );
}

export function Responsibilities({ base, canWrite, who }: P) {
  const m = useK(base, "responsibilities/matrix");
  const act = useK(base, "actors");
  const del = useK(base, "delegations");
  const call = useKCall(base);
  const [f, setF] = useState({ actor: "", activity: "", category: "execution", basis: "declared", from: "", to: "", delegated: "", shared: "" });
  const [dg, setDg] = useState({ actor: "", scope: "", to: "", from: "", until: "", source: "" });
  if (m.isLoading) return <Loading />;
  if (m.error) return <ErrorBox error={m.error} />;
  const d = obj(m.data);
  const actors = rows(obj(act.data).actors);
  const cats = Object.keys(CATS);
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  return (
    <div className="space-y-3" data-testid="responsibilities-tab">
      <p className="text-sm text-slate-600">{s(d.note)}</p>
      <Card>
        <CardTitle>Matrice des responsabilités (fonction ou personne × nature)</CardTitle>
        {rows(d.by_actor).length === 0 ? <p className="mt-1 text-sm text-slate-600">Aucune responsabilité structurée : ajoutez-en ou renseignez les acteurs des activités cartographiées.</p> : (
          <div className="mt-2 overflow-x-auto"><table className="w-full text-left text-sm" aria-label="Matrice des responsabilités">
            <thead><tr><th>Acteur</th>{cats.map((c) => <th key={c}>{CATS[c]}</th>)}</tr></thead>
            <tbody>{rows(d.by_actor).map((a) => <tr key={s(a.actor_id)}><td>{s(a.actor)}</td>{cats.map((c) => { const x = obj(obj(a.categories)[c]); return <td key={c}>{x.count ? `${s(x.count)} (${(x.bases as string[]).map((b) => BASES[b] ?? b).join("/")})` : "—"}</td>; })}</tr>)}</tbody>
          </table></div>
        )}
        {rows(d.effective_by_person).length > 0 && (
          <div className="mt-2 text-sm"><b>Personnes cumulant plusieurs fonctions</b> (responsabilités héritées, non dupliquées) :
            <ul className="list-disc pl-5">{rows(d.effective_by_person).map((x) => <li key={s(x.person_id)}>{s(x.person)} — fonctions : {(x.functions as string[]).join(", ")} — natures : {Object.keys(obj(x.categories)).map((c) => CATS[c] ?? c).join(", ") || "aucune"}</li>)}</ul></div>
        )}
        <p className="mt-1 text-xs text-slate-500">Détection d&apos;incompatibilités : {s(d.incompatibility_detection)}.</p>
      </Card>
      <Card>
        <CardTitle>Ajouter une responsabilité</CardTitle>
        <div className="mt-2 grid gap-2 md:grid-cols-4">
          <select className={fieldClass} value={f.actor} onChange={(e) => set("actor", e.target.value)} aria-label="Acteur de la responsabilité"><option value="">Acteur…</option>{actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
          <input className={fieldClass} placeholder="Activité" value={f.activity} onChange={(e) => set("activity", e.target.value)} aria-label="Activité de la responsabilité" />
          <select className={fieldClass} value={f.category} onChange={(e) => set("category", e.target.value)} aria-label="Nature de la responsabilité">{cats.map((c) => <option key={c} value={c}>{CATS[c]}</option>)}</select>
          <select className={fieldClass} value={f.basis} onChange={(e) => set("basis", e.target.value)} aria-label="Base de la responsabilité">{Object.entries(BASES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <select className={fieldClass} value={f.shared} onChange={(e) => set("shared", e.target.value)} aria-label="Partagée avec"><option value="">Partagée avec…</option>{actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
          <select className={fieldClass} value={f.delegated} onChange={(e) => set("delegated", e.target.value)} aria-label="Déléguée par"><option value="">Déléguée par…</option>{actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
          <input className={fieldClass} type="date" value={f.from} onChange={(e) => set("from", e.target.value)} aria-label="Début de validité" />
          <input className={fieldClass} type="date" value={f.to} onChange={(e) => set("to", e.target.value)} aria-label="Fin de validité" />
        </div>
        <Button className="mt-2" size="sm" disabled={!canWrite || !f.actor || !f.activity.trim() || call.isPending} onClick={() => call.mutate({ path: "responsibilities", json: { author: who, actor_id: f.actor, activity: f.activity.trim(), category: f.category, basis: f.basis, ...(f.shared ? { shared_with: [f.shared] } : {}), ...(f.delegated ? { delegated_from_id: f.delegated } : {}), ...(f.from ? { valid_from: f.from } : {}), ...(f.to ? { valid_to: f.to } : {}) } }, { onSuccess: () => setF({ ...f, activity: "" }) })}>Ajouter</Button>
        {call.error && <ErrorBox error={call.error} />}
      </Card>
      <Card>
        <CardTitle>Délégations déclarées</CardTitle>
        {rows(del.data).length === 0 ? <p className="text-sm text-slate-600">Aucune délégation déclarée (aucune n&apos;est supposée).</p> : (
          <ul className="mt-1 list-disc pl-5 text-sm">{rows(del.data).map((x) => <li key={`${s(x.actor_id)}${s(x.index)}`}>{s(x.holder)} → {s(x.to, "bénéficiaire non précisé")} : {s(x.scope)}{x.temporary ? ` (temporaire : ${s(x.valid_from, "?")} → ${s(x.valid_to, "?")})` : ""}{x.without_source ? " — source non renseignée" : ` — source : ${s(x.source)}`}</li>)}</ul>
        )}
        <div className="mt-2 grid gap-2 md:grid-cols-3">
          <select className={fieldClass} value={dg.actor} onChange={(e) => setDg({ ...dg, actor: e.target.value })} aria-label="Titulaire de la délégation"><option value="">Titulaire…</option>{actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
          <input className={fieldClass} placeholder="Périmètre de la délégation (obligatoire)" value={dg.scope} onChange={(e) => setDg({ ...dg, scope: e.target.value })} aria-label="Périmètre de la délégation" />
          <select className={fieldClass} value={dg.to} onChange={(e) => setDg({ ...dg, to: e.target.value })} aria-label="Bénéficiaire"><option value="">Bénéficiaire…</option>{actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
          <input className={fieldClass} type="date" value={dg.from} onChange={(e) => setDg({ ...dg, from: e.target.value })} aria-label="Début de la délégation" />
          <input className={fieldClass} type="date" value={dg.until} onChange={(e) => setDg({ ...dg, until: e.target.value })} aria-label="Fin de la délégation" />
          <input className={fieldClass} placeholder="Source (entretien, document)" value={dg.source} onChange={(e) => setDg({ ...dg, source: e.target.value })} aria-label="Source de la délégation" />
        </div>
        <Button className="mt-2" size="sm" disabled={!canWrite || !dg.actor || !dg.scope.trim() || call.isPending} onClick={() => {
          const holder = actors.find((a) => a.id === dg.actor);
          const to = actors.find((a) => a.id === dg.to);
          call.mutate({ path: `actors/${dg.actor}`, method: "PATCH", json: { author: who, delegations: [...rows(holder?.delegations), { scope: dg.scope.trim(), ...(dg.to ? { to_id: dg.to, to: s(to?.name) } : {}), ...(dg.from ? { valid_from: dg.from } : {}), ...(dg.until ? { valid_to: dg.until } : {}), ...(dg.source ? { source: dg.source } : {}), basis: "declared" }] } }, { onSuccess: () => setDg({ actor: "", scope: "", to: "", from: "", until: "", source: "" }) });
        }}>Déclarer la délégation</Button>
      </Card>
    </div>
  );
}
