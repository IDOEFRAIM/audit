"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE, api } from "@/lib/api";
import { loose, s } from "./common";
import { type CP, obj, rows, strs } from "./control-common";
import { useActors } from "./control-lotd-forms";

/**
 * Étape III, LOT E — contrôles informatiques. Aucun score de maturité, aucune significativité calculée, aucune conclusion automatique ;
 * un domaine hors périmètre n'est pas « satisfaisant » ; la propagation d'alertes ne modifie aucun résultat.
 */
const looseAny = z.unknown();

export function useE(base: string, path: string, params?: Record<string, string>) {
  const qs = params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString() : "";
  return useQuery({ queryKey: ["ic", base, "lote", path, qs], queryFn: () => api(`${base}/control/lote/${path}${qs}`, looseAny) });
}

export function useECall(base: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { path: string; method?: string; json?: unknown }) => api(`${base}/control/lote/${a.path}`, loose, { method: a.method ?? "POST", json: a.json ?? {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ic", base] }),
  });
}

const TABS = [["dashboard", "Tableau de bord"], ["systems", "Systèmes et périmètre"], ["access", "Gestion des accès"], ["records", "Changements, exploitation, rapports"], ["interfaces", "Interfaces et rapprochement"], ["apps", "Contrôles applicatifs et dépendances"], ["review", "Appréciations, alertes et exports"]] as const;
const DOMAINS: Record<string, string> = { access: "Gestion des accès", change: "Gestion des changements", operations: "Exploitation et sauvegardes", interfaces: "Interfaces et échanges de données" };

function Note({ children }: { children: React.ReactNode }) {
  return <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">{children}</p>;
}

function Dashboard({ base }: { base: string }) {
  const q = useE(base, "dashboard");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  return (
    <Card data-testid="lote-dashboard">
      <CardTitle>Avancement documentaire</CardTitle>
      <div className="grid gap-1 text-xs sm:grid-cols-2">
        {Object.entries(d).filter(([k]) => k !== "reading_note").map(([k, v]) => <p key={k}><b>{k}</b> : {typeof v === "object" ? JSON.stringify(v) : s(v)}</p>)}
      </div>
      <Note>{s(d.reading_note)}</Note>
    </Card>
  );
}

function Systems({ base, canWrite, who }: CP) {
  const q = useE(base, "systems");
  const call = useECall(base);
  const [note, setNote] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-2" data-testid="lote-systems">
      <Note>Référentiel des systèmes : étape II (aucun second référentiel). La significativité est une décision motivée de l&apos;auditeur, jamais calculée.</Note>
      {canWrite && <input className={fieldClass} aria-label="Motivation de la décision" placeholder="Motivation (20 caractères au moins)" value={note} onChange={(e) => setNote(e.target.value)} />}
      {!rows(q.data).length ? <EmptyBox>Aucun système recensé à l&apos;étape II.</EmptyBox> : rows(q.data).map((sy) => {
        const sc = obj(sy.scope);
        return (
          <Card key={s(sy.id)} data-testid="lote-system">
            <CardTitle>{s(sy.name)} <Badge>{s(sc.significance_label)}</Badge></CardTitle>
            <p className="text-xs">{s(sy.kind_label)} · Processus : {rows(sy.processes).map((p) => s(p.title)).join(", ") || "—"} · Contrôles : {rows(sy.controls).map((c) => s(c.title)).join(", ") || "—"} · Comptes examinés : {s(sy.accounts, "0")}</p>
            <ul className="text-xs">
              {rows(sc.domains).map((d) => <li key={s(d.domain)}>{s(d.label)} : {s(d.state_label)}{d.justification ? ` — ${s(d.justification)}` : ""}</li>)}
            </ul>
            {sc.source_changed === true && <p className="text-xs text-amber-800">{s(sc.source_note)}</p>}
            {canWrite && (
              <div className="mt-1 flex flex-wrap gap-2">
                <Button size="sm" onClick={() => call.mutate({ path: `systems/${s(sy.id)}/significance`, json: { author: who, significant: true, note } })}>Significatif (décision)</Button>
                <Button size="sm" onClick={() => call.mutate({ path: `systems/${s(sy.id)}/significance`, json: { author: who, significant: false, note } })}>Non significatif (décision)</Button>
                <Button size="sm" onClick={() => call.mutate({ path: `systems/${s(sy.id)}/scope`, method: "PUT", json: { author: who, domains_in: Object.keys(DOMAINS), reason: note || undefined } })}>Retenir les 4 domaines</Button>
              </div>
            )}
          </Card>
        );
      })}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}


function useSystems(base: string) {
  return rows(useE(base, "systems").data);
}

function AccountForm({ base, who }: { base: string; who: string }) {
  const systems = useSystems(base);
  const actors = useActors(base);
  const call = useECall(base);
  const [f, setF] = useState({ system: "", ref: "", person: "", kind: "individual", status: "unknown", declared: "", observed: "", verification: "declared", left: "" });
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const list = (v: string) => v.split(",").map((x) => x.trim()).filter(Boolean);
  return (
    <Card data-testid="account-form">
      <CardTitle>Documenter un compte (saisie de l&apos;auditeur ; rien n&apos;est déduit du type de compte)</CardTitle>
      <div className="grid gap-2 sm:grid-cols-3">
        <select className={fieldClass} aria-label="Système du compte" value={f.system} onChange={(e) => set("system", e.target.value)}><option value="">— système —</option>{systems.map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.name)}</option>)}</select>
        <input className={fieldClass} aria-label="Identifiant du compte" placeholder="Identifiant du compte" value={f.ref} onChange={(e) => set("ref", e.target.value)} />
        <select className={fieldClass} aria-label="Personne associée" value={f.person} onChange={(e) => set("person", e.target.value)}><option value="">— propriétaire inconnu —</option>{actors.filter((a) => a.kind === "person").map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
        <select className={fieldClass} aria-label="Type de compte" value={f.kind} onChange={(e) => set("kind", e.target.value)}>{[["individual", "Individuel"], ["shared", "Partagé"], ["technical", "Technique"], ["privileged", "Privilégié"]].map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={fieldClass} aria-label="Statut du compte" value={f.status} onChange={(e) => set("status", e.target.value)}>{[["unknown", "Statut inconnu"], ["active", "Actif"], ["disabled", "Désactivé"]].map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={fieldClass} aria-label="Vérification" value={f.verification} onChange={(e) => set("verification", e.target.value)}>{[["declared", "Déclaré"], ["documented", "Documenté"], ["observed", "Constaté"], ["verified", "Vérifié sur pièce"]].map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <input className={fieldClass} aria-label="Droits déclarés" placeholder="Droits déclarés (virgules)" value={f.declared} onChange={(e) => set("declared", e.target.value)} />
        <input className={fieldClass} aria-label="Droits constatés" placeholder="Droits constatés (virgules)" value={f.observed} onChange={(e) => set("observed", e.target.value)} />
        <input className={fieldClass} aria-label="Départ de la personne" placeholder="Départ déclaré AAAA-MM-JJ" value={f.left} onChange={(e) => set("left", e.target.value)} />
      </div>
      <Button size="sm" onClick={() => call.mutate({ path: "accounts", json: { author: who, system_id: f.system, account_ref: f.ref, person_id: f.person || null, account_kind: f.kind, status: f.status, verification: f.verification, rights_declared: list(f.declared), rights_observed: list(f.observed), person_left_on: f.left || null } })}>Enregistrer le compte</Button>
      {call.error && <ErrorBox error={call.error} />}
    </Card>
  );
}

type Fld = { k: string; l: string; t: "text" | "date" | "area" | "sel" | "tri" | "list"; o?: [string, string][] };
const PRESENCE: [string, string][] = [["", "— non renseigné —"], ["documented", "Documentée"], ["observed", "Constatée"], ["declared", "Déclarée seulement"], ["none_found", "Effectivement absente"], ["not_provided", "Non communiquée"], ["inaccessible", "Inaccessible"], ["not_examined", "Non encore examinée"]];
const RECORD_FIELDS: Record<string, Fld[]> = {
  change: [{ k: "change_kind", l: "Nature du changement", t: "sel", o: [["", "—"], ["application", "Changement applicatif"], ["parameter", "Changement de paramétrage"], ["fix", "Correction"], ["migration", "Migration"], ["urgent", "Changement urgent"], ["interface", "Modification d'interface"]] }, { k: "requester", l: "Demandeur", t: "text" }, { k: "owner", l: "Responsable", t: "text" },
    { k: "requested_on", l: "Date de demande", t: "date" }, { k: "authorization", l: "Autorisation", t: "sel", o: PRESENCE }, { k: "authorized_by", l: "Autorisé par", t: "text" }, { k: "tests_done", l: "Tests réalisés", t: "text" }, { k: "validated_by", l: "Validé par", t: "text" }, { k: "validated_on", l: "Date de validation", t: "date" },
    { k: "deployed_on", l: "Mise en production", t: "date" }, { k: "version_from", l: "Version antérieure", t: "text" }, { k: "version_to", l: "Nouvelle version", t: "text" }, { k: "financial_impact", l: "Impact financier potentiel (texte)", t: "text" }, { k: "urgent_procedure_ref", l: "Procédure d'urgence applicable", t: "text" }, { k: "documentation", l: "Documentation", t: "area" }],
  backup: [{ k: "frequency_expected", l: "Fréquence prévue", t: "text" }, { k: "data_backed_up", l: "Données sauvegardées", t: "text" }, { k: "method", l: "Méthode", t: "text" }, { k: "owner", l: "Responsable", t: "text" }, { k: "failures", l: "Échecs constatés", t: "area" }, { k: "corrective_actions", l: "Actions correctives", t: "area" }],
  restore: [{ k: "tested", l: "Restauration testée ?", t: "tri" }, { k: "tested_on", l: "Date du test", t: "date" }, { k: "result", l: "Résultat", t: "text" }, { k: "restored_data", l: "Données restaurées", t: "text" }],
  job: [{ k: "schedule", l: "Planification", t: "text" }, { k: "log_available", l: "Journal disponible ?", t: "sel", o: [["", "—"], ["yes", "Oui"], ["no", "Non"], ["unknown", "Inconnu"]] }, { k: "failure", l: "Échec constaté", t: "sel", o: [["", "—"], ["yes", "Oui"], ["no", "Non"], ["unknown", "Inconnu"]] }, { k: "rerun", l: "Relance", t: "text" }, { k: "responsible", l: "Responsable du suivi", t: "text" }, { k: "completeness_control", l: "Contrôle de complétude", t: "text" }, { k: "authorized_correction", l: "Correction autorisée par", t: "text" }],
  incident: [{ k: "severity", l: "Gravité", t: "sel", o: [["", "—"], ["low", "Faible"], ["medium", "Moyenne"], ["high", "Élevée"]] }, { k: "description", l: "Description", t: "area" }, { k: "responsible", l: "Responsable", t: "text" }, { k: "corrective_actions", l: "Actions correctives", t: "area" }, { k: "resolved_on", l: "Date de résolution", t: "date" }, { k: "log_available", l: "Journal disponible ?", t: "sel", o: [["", "—"], ["yes", "Oui"], ["no", "Non"], ["unknown", "Inconnu"]] }],
  report: [{ k: "report_name", l: "Rapport", t: "text" }, { k: "report_version", l: "Version", t: "text" }, { k: "extraction_params", l: "Paramètres d'extraction", t: "text" }, { k: "filters", l: "Filtres", t: "text" }, { k: "generated_on", l: "Date de génération", t: "date" }, { k: "extracted_by", l: "Extrait par", t: "text" }, { k: "completeness_control", l: "Contrôle de complétude", t: "text" }, { k: "accuracy_control", l: "Contrôle d'exactitude", t: "text" },
    { k: "manual_changes", l: "Modifications manuelles ?", t: "sel", o: [["", "—"], ["no", "Non"], ["yes", "Oui"], ["unknown", "Inconnu"]] }, { k: "reliability_limits", l: "Limites de fiabilité", t: "area" }],
  parameter: [{ k: "expected", l: "Paramètre attendu", t: "text" }, { k: "observed", l: "Paramètre constaté", t: "text" }, { k: "criterion_source", l: "Source du critère", t: "text" }, { k: "inspected_on", l: "Date d'inspection", t: "date" }, { k: "access", l: "Accès au paramétrage", t: "sel", o: [["", "—"], ["accessible", "Accessible"], ["inaccessible", "Inaccessible"], ["not_provided", "Non communiqué"]] }, { k: "system_version", l: "Version du système", t: "text" }, { k: "capture", l: "Capture ou document", t: "text" }],
};

function buildData(kind: string, v: Record<string, string>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const f of RECORD_FIELDS[kind] ?? []) {
    const x = (v[f.k] ?? "").trim();
    if (!x) continue;
    out[f.k] = f.t === "tri" ? (x === "yes" ? true : x === "no" ? false : null) : x;
  }
  return out;
}

function RecordForm({ base, who, kind }: { base: string; who: string; kind: string }) {
  const systems = useSystems(base);
  const call = useECall(base);
  const [f, setF] = useState({ system: "", title: "", status: "declared", on: "" });
  const [v, setV] = useState<Record<string, string>>({});
  const set = (k: string, val: string) => setF({ ...f, [k]: val });
  const fields = RECORD_FIELDS[kind] ?? [];
  return (
    <Card data-testid="record-form">
      <CardTitle>Documenter un élément examiné ({kind})</CardTitle>
      <div className="grid gap-2 sm:grid-cols-3">
        <select className={fieldClass} aria-label="Système de l'enregistrement" value={f.system} onChange={(e) => set("system", e.target.value)}><option value="">— système —</option>{systems.map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.name)}</option>)}</select>
        <input className={fieldClass} aria-label="Intitulé de l'enregistrement" placeholder="Intitulé" value={f.title} onChange={(e) => set("title", e.target.value)} />
        <select className={fieldClass} aria-label="Statut de l'enregistrement" value={f.status} onChange={(e) => set("status", e.target.value)}>{[["declared", "Déclaré"], ["documented", "Documenté"], ["observed", "Constaté"], ["verified", "Vérifié sur pièce"]].map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <input className={fieldClass} aria-label="Date" placeholder="Date AAAA-MM-JJ" value={f.on} onChange={(e) => set("on", e.target.value)} />
        {fields.map((fl) => {
          const common = { "aria-label": fl.l, value: v[fl.k] ?? "", onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setV({ ...v, [fl.k]: e.target.value }) };
          if (fl.t === "sel" || fl.t === "tri") {
            const opts: [string, string][] = fl.t === "tri" ? [["", "— non renseigné —"], ["yes", "Oui"], ["no", "Non"], ["unknown", "Inconnu"]] : (fl.o ?? []);
            return <select key={fl.k} className={fieldClass} {...common}>{opts.map(([ov, ol]) => <option key={ov} value={ov}>{ol}</option>)}</select>;
          }
          if (fl.t === "area") return <textarea key={fl.k} className={fieldClass} placeholder={fl.l} {...common} />;
          return <input key={fl.k} className={fieldClass} placeholder={fl.t === "date" ? `${fl.l} (AAAA-MM-JJ)` : fl.l} {...common} />;
        })}
      </div>
      <Button size="sm" onClick={() => call.mutate({ path: "records", json: { author: who, system_id: f.system, kind, title: f.title, status: f.status, occurred_on: f.on || null, data: buildData(kind, v) } })}>Enregistrer</Button>
      {call.error && <ErrorBox error={call.error} />}
    </Card>
  );
}

function Access({ base, canWrite, who }: CP) {
  const acc = useE(base, "accounts");
  const cand = useE(base, "access-candidates");
  if (acc.isLoading || cand.isLoading) return <Loading />;
  if (acc.error) return <ErrorBox error={acc.error} />;
  return (
    <div className="space-y-2" data-testid="lote-access">
      <Note>Un type de compte (partagé, technique, privilégié) n&apos;est jamais une irrégularité en soi ; un droit technique ne prouve pas son usage.</Note>
      {canWrite && <AccountForm base={base} who={who} />}
      <table className="min-w-full text-xs">
        <thead><tr><th className="text-left">Compte</th><th>Personne</th><th>Type</th><th>Statut</th><th>Droits déclarés</th><th>Droits constatés</th><th>Vérification</th></tr></thead>
        <tbody>
          {rows(acc.data).map((a) => <tr key={s(a.id)} className="border-t"><td>{s(a.account_ref)}</td><td>{s(a.person, "(propriétaire inconnu)")}</td><td>{s(a.kind_label)}</td><td>{s(a.status_label)}</td><td>{strs(a.rights_declared).join(", ") || "—"}</td><td>{strs(a.rights_observed).join(", ") || "—"}</td><td>{s(a.verification_label)}</td></tr>)}
        </tbody>
      </table>
      <Card>
        <CardTitle>Candidats à examiner (divergences organisation / accès)</CardTitle>
        {!rows(obj(cand.data).candidates).length ? <EmptyBox>Aucun candidat détecté (cela ne prouve pas l&apos;absence de divergence si les données sont incomplètes).</EmptyBox> : rows(obj(cand.data).candidates).map((c, i) => <p key={i} className="text-xs"><b>{s(c.account)}</b> — {s(c.label)} : {s(c.detail)}</p>)}
      </Card>
    </div>
  );
}

function Records({ base, canWrite, who }: CP) {
  const [kind, setKind] = useState("change");
  const q = useE(base, "records", { kind });
  const kinds: Record<string, string> = { change: "Changements", backup: "Sauvegardes", restore: "Restaurations", job: "Traitements", incident: "Incidents", report: "Rapports informatiques", parameter: "Paramétrages" };
  return (
    <div className="space-y-2" data-testid="lote-records">
      <select className={fieldClass} aria-label="Type d'enregistrement" value={kind} onChange={(e) => setKind(e.target.value)}>{Object.entries(kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      {canWrite && <RecordForm base={base} who={who} kind={kind} />}
      {q.isLoading ? <Loading /> : q.error ? <ErrorBox error={q.error} /> : !rows(q.data).length ? <EmptyBox>Aucun enregistrement.</EmptyBox> : rows(q.data).map((r) => (
        <Card key={s(r.id)}>
          <CardTitle>{s(r.title)} <Badge>{s(r.status_label)}</Badge></CardTitle>
          <p className="text-xs">{s(r.system)} · {s(r.occurred_on, "date inconnue")}</p>
          {strs(r.notes).map((n) => <p key={n} className="text-xs text-amber-800">{n}</p>)}
          {obj(r.comparison).result ? <p className="text-xs">Comparaison du paramétrage : {s(obj(r.comparison).result)} — {s(obj(r.comparison).reason)}</p> : null}
        </Card>
      ))}
    </div>
  );
}

function Interfaces({ base, canWrite, who }: CP) {
  const m = useE(base, "interfaces/map");
  const rc = useE(base, "recon");
  const pops = useQuery({ queryKey: ["ic-pops", base], queryFn: () => api(`${base}/control/lotc/populations`, looseAny) });
  const call = useECall(base);
  const [f, setF] = useState({ src: "", dst: "", keyS: "", keyD: "", sf: "", df: "", tol: "0" });
  const names = Object.fromEntries(rows(obj(m.data).systems).map((x) => [s(x.id), s(x.name)]));
  const run = () => call.mutate({ path: "recon", json: { author: who, source_population_id: f.src, dest_population_id: f.dst, params: { key_source: f.keyS, key_dest: f.keyD, compare: f.sf && f.df ? [{ source_field: f.sf, dest_field: f.df, kind: "amount", tolerance: f.tol || "0" }] : [] } } });
  if (m.isLoading) return <Loading />;
  return (
    <div className="space-y-2" data-testid="lote-interfaces">
      <Card>
        <CardTitle>Cartographie des interfaces</CardTitle>
        {!rows(obj(m.data).edges).length ? <EmptyBox>Aucune interface déclarée.</EmptyBox> : rows(obj(m.data).edges).map((e, i) => <p key={i} className="text-xs">{names[s(e.source_system_id)] ?? s(e.target_name)} → {names[s(e.dest_system_id)] ?? s(e.target_name)} — {s(e.label)} <Badge>{e.state === "documented" ? "Documentée" : "Déclarée seulement"}</Badge></p>)}
        <Note>{s(obj(m.data).note)}</Note>
      </Card>
      {canWrite && (
        <Card data-testid="recon-form">
          <CardTitle>Rapprochement entre deux jeux de données (paramètres choisis par l&apos;auditeur)</CardTitle>
          <div className="grid gap-2 sm:grid-cols-3">
            {(["src", "dst"] as const).map((k) => <select key={k} className={fieldClass} aria-label={k === "src" ? "Jeu source" : "Jeu destination"} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })}><option value="">— {k === "src" ? "jeu source" : "jeu destination"} —</option>{rows(pops.data).map((p) => <option key={s(p.id)} value={s(p.id)}>{s(p.title)}</option>)}</select>)}
            <input className={fieldClass} aria-label="Clé source" placeholder="Clé source (champ)" value={f.keyS} onChange={(e) => setF({ ...f, keyS: e.target.value })} />
            <input className={fieldClass} aria-label="Clé destination" placeholder="Clé destination (champ)" value={f.keyD} onChange={(e) => setF({ ...f, keyD: e.target.value })} />
            <input className={fieldClass} aria-label="Champ source" placeholder="Champ montant source" value={f.sf} onChange={(e) => setF({ ...f, sf: e.target.value })} />
            <input className={fieldClass} aria-label="Champ destination" placeholder="Champ montant destination" value={f.df} onChange={(e) => setF({ ...f, df: e.target.value })} />
            <input className={fieldClass} aria-label="Tolérance" placeholder="Tolérance explicite (Decimal)" value={f.tol} onChange={(e) => setF({ ...f, tol: e.target.value })} />
          </div>
          <Button size="sm" onClick={run}>Exécuter le rapprochement</Button>
          {call.error && <ErrorBox error={call.error} />}
        </Card>
      )}
      {rows(rc.data).map((r) => (
        <Card key={s(r.id)} data-testid="recon-result">
          <CardTitle>{s(r.source)} → {s(r.dest)} (v{s(r.source_version)} / v{s(r.dest_version)})</CardTitle>
          <p className="text-xs">{Object.entries(obj(r.counts)).map(([k, v]) => `${s(obj(r.category_labels)[k], k)} : ${s(v)}`).join(" · ")}</p>
          {obj(r.stale).stale === true && <p className="text-xs text-amber-800">{strs(obj(r.stale).reasons).join(" ; ")}</p>}
          {strs(r.missing_info).map((x) => <p key={x} className="text-xs text-amber-800">{x}</p>)}
          <Note>{s(r.note)}</Note>
        </Card>
      ))}
    </div>
  );
}

function Apps({ base, canWrite, who }: CP) {
  const q = useE(base, "dependencies/matrix");
  const call = useECall(base);
  const [note, setNote] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-2" data-testid="lote-apps">
      <Note>{s(obj(q.data).note)}</Note>
      {canWrite && <input className={fieldClass} aria-label="Motivation de la dépendance" placeholder="Motivation (20 caractères au moins)" value={note} onChange={(e) => setNote(e.target.value)} />}
      {!rows(obj(q.data).rows).length ? <EmptyBox>Aucun contrôle applicatif (automatique ou dépendant d&apos;un système) dans le registre.</EmptyBox> : rows(obj(q.data).rows).map((r, i) => (
        <Card key={i} data-testid="dep-row">
          <CardTitle>{s(r.control)} <span className="text-xs font-normal">v{s(r.control_version)} · nature déclarée : {s(r.declared_mode)} · {s(r.system, "système non précisé")}</span></CardTitle>
          <ul className="text-xs">
            {rows(r.domains).map((d) => (
              <li key={s(d.domain)} className="flex flex-wrap items-center gap-2">
                <span>{s(d.label)} : <b>{({ confirmed: "dépendance confirmée", rejected: "dépendance rejetée", not_assessed: "non évaluée" } as Record<string, string>)[s(d.dependency)]}</b>{obj(d.assessment).label ? ` — ${s(obj(d.assessment).label)}${obj(d.assessment).stale === true ? " (OBSOLÈTE)" : ""}` : ""}</span>
                {canWrite && r.system_id ? ["confirmed", "rejected"].map((st) => <Button key={st} size="sm" onClick={() => call.mutate({ path: "dependencies", json: { author: who, control_id: r.control_id, system_id: r.system_id, domain: d.domain, state: st, note } })}>{st === "confirmed" ? "Confirmer" : "Rejeter"}</Button>) : null}
              </li>
            ))}
          </ul>
          <p className="text-xs">Tests : {rows(r.tests).map((t) => `${s(t.title)} (v${s(t.control_version)})`).join(" ; ") || "aucun"}</p>
        </Card>
      ))}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function AssessmentForm({ base, who }: { base: string; who: string }) {
  const systems = useSystems(base);
  const recs = rows(useE(base, "records").data);
  const call = useECall(base);
  const [f, setF] = useState({ system: "", domain: "access", scope: "", result: "inconclusive", conclusion: "", limits: "" });
  const [picked, setPicked] = useState<string[]>([]);
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const mine = recs.filter((r) => !f.system || s(r.system_id) === f.system);
  return (
    <Card data-testid="assessment-form">
      <CardTitle>Appréciation informatique par système et domaine (jugement de l&apos;auditeur, aucun score)</CardTitle>
      <div className="grid gap-2 sm:grid-cols-3">
        <select className={fieldClass} aria-label="Système apprécié" value={f.system} onChange={(e) => set("system", e.target.value)}><option value="">— système —</option>{systems.map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.name)}</option>)}</select>
        <select className={fieldClass} aria-label="Domaine apprécié" value={f.domain} onChange={(e) => set("domain", e.target.value)}>{Object.entries(DOMAINS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={fieldClass} aria-label="Résultat de l'appréciation" value={f.result} onChange={(e) => set("result", e.target.value)}>{[["not_assessed", "Non évalué"], ["adequate", "Adéquat"], ["partial", "Partiellement adéquat"], ["inadequate", "Inadéquat"], ["inconclusive", "Non concluant"], ["out_of_scope", "Hors périmètre motivé"]].map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <input className={fieldClass} aria-label="Périmètre de l'appréciation" placeholder="Périmètre" value={f.scope} onChange={(e) => set("scope", e.target.value)} />
        <input className={fieldClass} aria-label="Conclusion motivée" placeholder="Conclusion motivée (20 caractères)" value={f.conclusion} onChange={(e) => set("conclusion", e.target.value)} />
        <input className={fieldClass} aria-label="Limites de l'appréciation" placeholder="Limites (15 caractères)" value={f.limits} onChange={(e) => set("limits", e.target.value)} />
      </div>
      <div className="flex flex-wrap gap-2 text-xs">{mine.map((r) => <label key={s(r.id)}><input type="checkbox" checked={picked.includes(s(r.id))} onChange={() => setPicked(picked.includes(s(r.id)) ? picked.filter((x) => x !== s(r.id)) : [...picked, s(r.id)])} /> {s(r.title)} ({s(r.status_label)})</label>)}</div>
      <Button size="sm" onClick={() => call.mutate({ path: "assessments", json: { author: who, kind: "it", system_id: f.system, domain: f.domain, scope: f.scope, result: f.result, conclusion: f.conclusion, limits: f.limits, record_ids: picked } })}>Enregistrer l&apos;appréciation</Button>
      {call.error && <ErrorBox error={call.error} />}
    </Card>
  );
}

function Review({ base, canWrite, who }: CP) {
  const rcall = useECall(base);
  const ass = useE(base, "assessments");
  const al = useE(base, "alerts");
  const docs: [string, string][] = [["systems", "Systèmes"], ["system_process", "Systèmes × processus"], ["questionnaire", "Questionnaire"], ["accounts", "Accès"], ["access_sod", "Incompatibilités informatiques"], ["changes", "Changements"], ["backups", "Sauvegardes"], ["interfaces", "Interfaces"], ["recon", "Rapprochements"], ["tests", "Tests"], ["assessments", "Appréciations"], ["dependencies", "Dépendances"], ["limits", "Exceptions et limites"]];
  return (
    <div className="space-y-2" data-testid="lote-review">
      <Card>
        <CardTitle>Alertes et demandes de réexamen (aucun effet automatique)</CardTitle>
        {!rows(al.data).length ? <EmptyBox>Aucune alerte.</EmptyBox> : rows(al.data).map((a) => <p key={s(a.system_id)} className="text-xs"><b>{s(a.system)}</b> : {strs(a.reasons).join(" ; ")} — contrôles : {rows(obj(a.impacted).controls).map((c) => s(c.title)).join(", ") || "—"} · tests : {rows(obj(a.impacted).tests).length} · appréciations : {rows(obj(a.impacted).assessments).length}</p>)}
      </Card>
      {canWrite && <AssessmentForm base={base} who={who} />}
      <Card>
        <CardTitle>Appréciations informatiques</CardTitle>
        {!rows(ass.data).length ? <EmptyBox>Aucune appréciation.</EmptyBox> : rows(ass.data).map((a) => (
          <div key={s(a.id)} className="flex flex-wrap items-center gap-2 text-xs">
            <span>{s(a.kind_label)} — {s(a.domain_label, s(a.control_id, ""))} : {s(a.result_label)} · revue : {s(a.effective_review_label)}{obj(a.stale).stale === true ? ` · OBSOLÈTE : ${strs(obj(a.stale).reasons).join(" ; ")}` : ""}</span>
            {canWrite && [["in_review", "Soumettre à revue"], ["reviewed", "Marquer revu (autre personne)"]].map(([st, l]) => <Button key={st} size="sm" onClick={() => rcall.mutate({ path: `assessments/${s(a.id)}/review`, json: { author: who, state: st } })}>{l}</Button>)}
          </div>
        ))}
        {rcall.error && <ErrorBox error={rcall.error} />}
      </Card>
      <div className="flex flex-wrap gap-2 text-xs" data-testid="lote-exports">
        {docs.map(([d, l]) => <span key={d}>{l} : <a className="underline" href={`${API_BASE}${base}/control/lote/export.pdf?doc=${d}`}>PDF</a> · <a className="underline" href={`${API_BASE}${base}/control/lote/export.xlsx?doc=${d}`}>Excel</a></span>)}
      </div>
    </div>
  );
}

export function LotETab(p: CP) {
  const [t, setT] = useState<(typeof TABS)[number][0]>("dashboard");
  return (
    <div className="space-y-2" data-testid="lote-tab">
      <div className="flex flex-wrap gap-1" role="tablist" aria-label="Contrôles informatiques">
        {TABS.map(([k, l]) => <Button key={k} size="sm" variant={t === k ? "primary" : "outline"} role="tab" aria-selected={t === k} onClick={() => setT(k)}>{l}</Button>)}
      </div>
      {t === "dashboard" && <Dashboard base={p.base} />}
      {t === "systems" && <Systems {...p} />}
      {t === "access" && <Access {...p} />}
      {t === "records" && <Records {...p} />}
      {t === "interfaces" && <Interfaces {...p} />}
      {t === "apps" && <Apps {...p} />}
      {t === "review" && <Review {...p} />}
    </div>
  );
}
