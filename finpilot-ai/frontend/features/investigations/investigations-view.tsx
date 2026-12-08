"use client";

import { InfoTip } from "@/components/ui/info-tip";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { OrgGate } from "@/components/org-gate";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle, PageHeader } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { currenciesFromError } from "@/features/analysis/use-analysis";
import { RunNotes } from "@/features/notes/run-notes";
import { api } from "@/lib/api";
import { formatNumber, KIND_LABEL, SEVERITY_LABEL } from "@/lib/format";
import { analysisSchema, investigationSchema, type Investigation } from "@/lib/schemas";

const AGGREGATES = [
  { value: "expenses", label: "Charges" },
  { value: "revenue", label: "Produits" },
  { value: "result", label: "Résultat" },
] as const;

const STATE_LABEL: Record<string, { label: string; tone: "ok" | "warn" | "neutral" }> = {
  ok: { label: "Mouvements présents", tone: "ok" },
  confirmed_zero: { label: "Zéro confirmé", tone: "ok" },
  no_movement: { label: "Sans mouvement (≠ zéro)", tone: "warn" },
  incomplete: { label: "Possiblement incomplète", tone: "warn" },
  absent: { label: "Absente", tone: "warn" },
};

const money = (v: string | null, ccy: string | null) => (v === null ? "—" : `${formatNumber(v, 2)} ${ccy ?? ""}`.trim());

function Result({ r }: { r: Investigation }) {
  const ccy = r.currency;
  if (r.status === "impossible") {
    return (
      <div role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
        <strong>Enquête impossible.</strong> {r.impossible_reason}
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle>
          {AGGREGATES.find((a) => a.value === r.scope.aggregate)?.label} : {r.scope.period_a} → {r.scope.period_b}
        </CardTitle>
        {r.data_version?.number !== undefined && (
          <p className="mb-2 text-xs text-slate-600" data-testid="provenance">
            Cette analyse a été produite avec les <strong>données V{r.data_version.number}</strong> et enregistrée dans le
            dossier ; si les données changent, elle sera signalée comme obsolète (voir <a className="underline" href="/dossier">le dossier</a>).
          </p>
        )}
        <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          <div><dt className="text-xs text-slate-500">{r.scope.period_a}</dt><dd className="tabular font-medium">{money(r.total_a, ccy)}</dd></div>
          <div><dt className="text-xs text-slate-500">{r.scope.period_b}</dt><dd className="tabular font-medium">{money(r.total_b, ccy)}</dd></div>
          <div><dt className="text-xs text-slate-500">Écart</dt><dd className="tabular font-medium">{money(r.total_change, ccy)}</dd></div>
          <div>
            <dt className="text-xs text-slate-500">Variation relative</dt>
            <dd className="tabular font-medium">
              {r.total_change_pct !== null ? `${formatNumber(r.total_change_pct)} %` : "Non définie"}
            </dd>
          </div>
        </dl>
        <div className="mt-3 flex flex-wrap gap-2">
          {r.diagnostics.map((d) => {
            const s = STATE_LABEL[d.state] ?? { label: d.state, tone: "neutral" as const };
            return <Badge key={d.period} tone={s.tone}>{d.period} : {s.label}</Badge>;
          })}
          {r.reconciliation && (
            <Badge tone={r.reconciliation.reconciled ? "ok" : "warn"}>
              {r.reconciliation.reconciled ? "Contributions réconciliées avec l'écart" : `Résidu ${r.reconciliation.residual}`}
            </Badge>
          )}
        </div>
      </Card>

      {r.components && r.components.length > 0 && (
        <Card className="overflow-x-auto" data-testid="components">
          <CardTitle>Décomposition produits / charges</CardTitle>
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs text-slate-500">
                <th className="px-2 py-1">Composante</th><th className="px-2 py-1">{r.scope.period_a}</th>
                <th className="px-2 py-1">{r.scope.period_b}</th><th className="px-2 py-1">Écart</th>
                <th className="px-2 py-1">Effet sur le résultat</th>
              </tr>
            </thead>
            <tbody>
              {r.components.map((c) => (
                <tr key={c.name} className="border-b border-slate-100">
                  <td className="px-2 py-1.5">{c.label}</td>
                  <td className="px-2 py-1.5 tabular">{money(c.amount_a, ccy)}</td>
                  <td className="px-2 py-1.5 tabular">{money(c.amount_b, ccy)}</td>
                  <td className="px-2 py-1.5 tabular">{money(c.delta, ccy)}</td>
                  <td className="px-2 py-1.5 tabular">{money(c.effect_on_result, ccy)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-slate-500">
            Δ résultat = Δ produits − Δ charges{r.components_reconciled === false ? " — NON RÉCONCILIÉ : ne pas utiliser." : " (réconcilié exactement)."}
          </p>
        </Card>
      )}

      {r.rubriques && r.rubriques.length > 0 && (
        <Card className="overflow-x-auto" data-testid="rubriques">
          <CardTitle>Par rubrique</CardTitle>
          <p className="mb-1 text-xs text-slate-500">Regroupement par 2 premiers chiffres du compte ; libellés indicatifs (mapping non validé). Indicateur → rubrique → compte → écritures.</p>
          <ul className="text-sm">
            {r.rubriques.slice(0, 8).map((x) => (
              <li key={x.key} className="tabular">
                {x.key} — {x.label} : {money(x.delta, ccy)}
                {x.share_of_change_pct !== null ? ` (${formatNumber(x.share_of_change_pct)} %)` : ""}
                <span className="text-xs text-slate-500"> comptes {x.accounts.join(", ")}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card>
        <CardTitle>Constats</CardTitle>
        <ul className="space-y-2 text-sm">
          {r.findings.map((f) => (
            <li key={f.id} className="flex gap-2">
              <span className="rounded bg-slate-100 px-1.5 text-[11px] text-slate-600">{f.id}</span>
              <span className={f.severity === "attention" ? "text-amber-900" : "text-slate-800"}>{f.text}</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-slate-500">Convention de signe : {r.sign_convention}</p>
      </Card>

      <Card className="overflow-x-auto">
        <CardTitle>Décomposition par compte</CardTitle>
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-xs text-slate-500">
              <th className="px-2 py-1">Compte</th>
              <th className="px-2 py-1 text-right">{r.scope.period_a}</th>
              <th className="px-2 py-1 text-right">{r.scope.period_b}</th>
              <th className="px-2 py-1 text-right">Contribution</th>
              <th className="px-2 py-1 text-right">Part de l&apos;écart</th>
              <th className="px-2 py-1">Périmètre</th>
            </tr>
          </thead>
          <tbody>
            {r.contributions.map((c) => (
              <tr key={c.account_code} className="border-b border-slate-100">
                <td className="px-2 py-1.5">{c.account_code}{c.account_label ? ` — ${c.account_label}` : ""}</td>
                <td className="tabular px-2 py-1.5 text-right">{formatNumber(c.amount_a, 2)}</td>
                <td className="tabular px-2 py-1.5 text-right">{formatNumber(c.amount_b, 2)}</td>
                <td className="tabular px-2 py-1.5 text-right font-medium">{formatNumber(c.delta, 2)}</td>
                <td className="tabular px-2 py-1.5 text-right">{c.share_of_change_pct === null ? "—" : `${formatNumber(c.share_of_change_pct, 1)} %`}</td>
                <td className="px-2 py-1.5 text-xs text-slate-600">
                  {c.scope === "both" ? "Les deux périodes" : c.scope === "only_b" ? `Seulement ${r.scope.period_b}` : `Seulement ${r.scope.period_a}`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {r.other_accounts_change !== "0" && r.other_accounts_change !== "0.0000" && (
          <p className="mt-2 text-xs text-slate-500">Autres comptes non listés : {formatNumber(r.other_accounts_change, 2)}</p>
        )}
      </Card>

      {r.evidence.length > 0 && (
        <Card>
          <CardTitle>Écritures sources des principaux comptes</CardTitle>
          <div className="space-y-4">
            {r.evidence.map((e) => (
              <details key={`${e.account_code}-${e.period}`} open className="text-sm">
                <summary className="cursor-pointer font-medium">
                  Compte {e.account_code} — {e.period} · {e.line_count} ligne{e.line_count > 1 ? "s" : ""} · total {formatNumber(e.total_effect, 2)}
                  {!e.matches_contribution && <span className="ml-2 text-red-700">(écart avec la contribution !)</span>}
                </summary>
                <div className="overflow-x-auto">
                  <table className="mt-1 w-full text-left text-xs">
                    <thead>
                      <tr className="text-slate-500">
                        <th className="px-2 py-1">Ligne source</th><th className="px-2 py-1">Pièce</th><th className="px-2 py-1">Date</th>
                        <th className="px-2 py-1">Libellé (donnée importée)</th>
                        <th className="px-2 py-1 text-right">Débit</th><th className="px-2 py-1 text-right">Crédit</th>
                      </tr>
                    </thead>
                    <tbody>
                      {e.lines.map((l) => (
                        <tr key={`${l.batch_id}-${l.source_row}`} className="border-t border-slate-100">
                          <td className="px-2 py-1">{l.source_row}</td>
                          <td className="px-2 py-1">{l.entry_id ?? "—"}</td>
                          <td className="px-2 py-1">{l.entry_date ?? "—"}</td>
                          <td className="px-2 py-1">{l.description ?? "—"}</td>
                          <td className="tabular px-2 py-1 text-right">{l.debit === null ? "—" : formatNumber(l.debit, 2)}</td>
                          <td className="tabular px-2 py-1 text-right">{l.credit === null ? "—" : formatNumber(l.credit, 2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {e.truncated && <p className="text-xs text-slate-500">Seules les {e.lines.length} lignes les plus importantes sont affichées.</p>}
              </details>
            ))}
          </div>
        </Card>
      )}

      {r.related_anomalies.length > 0 && (
        <Card>
          <CardTitle>Anomalies liées</CardTitle>
          <ul className="space-y-2 text-sm">
            {r.related_anomalies.map((a) => (
              <li key={a.id}>
                <Badge tone={a.severity === "high" ? "warn" : "neutral"}>{SEVERITY_LABEL[a.severity] ?? a.severity}</Badge>{" "}
                <strong>{KIND_LABEL[a.kind] ?? a.kind}</strong> — {a.description}{" "}
                <span className="text-xs text-slate-500">({a.reason}{a.source_rows.length ? ` Lignes : ${a.source_rows.slice(0, 6).join(", ")}.` : ""})</span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card>
        <CardTitle>Hypothèses (non démontrées) et vérifications</CardTitle>
        <ul className="space-y-2 text-sm">
          {r.hypotheses.map((h) => (
            <li key={h.id}>
              <span className="rounded bg-amber-100 px-1.5 text-[11px] text-amber-900">{h.id} · hypothèse</span> {h.text}
              <div className="text-xs text-slate-500">Motif : {h.basis} Pour vérifier : {h.verification}</div>
            </li>
          ))}
        </ul>
        <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-slate-500">Vérifications proposées</h3>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">{r.suggested_checks.map((c, i) => <li key={i}>{c}</li>)}</ul>
        <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-slate-500">Informations manquantes</h3>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-xs text-slate-600">{r.missing_information.map((m) => <li key={m.id}>{m.text}</li>)}</ul>
      </Card>

      <Card className="text-xs text-slate-600">
        <CardTitle>Données utilisées</CardTitle>
        <ul className="list-disc pl-5">
          {r.data_basis.map((b) => (
            <li key={b.batch_id}>{b.original_name} ({b.kind}) · SHA-256 {b.sha256.slice(0, 12)}…</li>
          ))}
        </ul>
        {r.assumptions.map((a, i) => <p key={i} className="mt-1">Hypothèse de calcul : {a}</p>)}
        <p className="mt-1">Calcul 100 % déterministe (aucune IA). Ce n&apos;est ni un audit ni un avis professionnel.</p>
      </Card>
    </div>
  );
}

function Workspace({ orgId }: { orgId: string }) {
  // Pré-remplissage depuis le diagnostic (lien « Investiguer ce pas ») : lu une seule fois côté client.
  const [init] = useState(() => (typeof window === "undefined" ? new URLSearchParams() : new URLSearchParams(window.location.search)));
  const initAgg = init.get("aggregate");
  const [aggregate, setAggregate] = useState<"expenses" | "revenue" | "result">(
    initAgg === "revenue" || initAgg === "result" || initAgg === "expenses" ? initAgg : "expenses",
  );
  const [a, setA] = useState(init.get("a") ?? "");
  const [b, setB] = useState(init.get("b") ?? "");
  const [currency, setCurrency] = useState("");

  const base = useQuery({
    queryKey: ["analysis-base", orgId, "", currency],
    queryFn: () => api(`/organizations/${orgId}/analysis${currency ? `?currency=${currency}` : ""}`, analysisSchema),
    retry: false,
  });
  const run = useMutation({
    mutationFn: () =>
      api(`/organizations/${orgId}/investigations`, investigationSchema, {
        json: { aggregate, period_a: a, period_b: b, currency: currency || undefined },
      }),
  });

  if (base.isLoading) return <Loading />;
  const currencies = currenciesFromError(base.error);
  if (currencies.length > 0 && !currency) {
    return (
      <Card>
        <CardTitle>Plusieurs devises</CardTitle>
        <p className="mb-2 text-sm text-slate-600">Aucune conversion n&apos;est faite : choisissez la devise à analyser.</p>
        <select className={fieldClass} value={currency} onChange={(e) => setCurrency(e.target.value)} aria-label="Devise">
          <option value="">Choisir…</option>
          {currencies.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </Card>
    );
  }
  if (base.error) return <ErrorBox error={base.error} />;
  const periods = base.data?.periods ?? [];
  if (base.data?.no_data || periods.length < 2) {
    return <EmptyBox>Il faut au moins deux périodes importées pour enquêter sur une variation. Importez un journal ou une balance.</EmptyBox>;
  }
  const pa = a || periods[periods.length - 2];
  const pb = b || periods[periods.length - 1];

  return (
    <div className="space-y-4">
      <Card>
        <CardTitle>Question d&apos;enquête</CardTitle>
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            setA(pa);
            setB(pb);
            run.mutate();
          }}
        >
          <label className="text-xs text-slate-600">
            Pourquoi varie…
            <select className={`${fieldClass} mt-1 w-40`} value={aggregate} onChange={(e) => setAggregate(e.target.value as typeof aggregate)}>
              {AGGREGATES.map((x) => <option key={x.value} value={x.value}>{x.label}</option>)}
            </select>
          </label>
          <label className="text-xs text-slate-600">
            entre
            <select className={`${fieldClass} mt-1 w-32`} value={pa} onChange={(e) => setA(e.target.value)}>
              {periods.map((p) => <option key={p}>{p}</option>)}
            </select>
          </label>
          <label className="text-xs text-slate-600">
            et
            <select className={`${fieldClass} mt-1 w-32`} value={pb} onChange={(e) => setB(e.target.value)}>
              {periods.map((p) => <option key={p}>{p}</option>)}
            </select>
          </label>
          <Button type="submit" disabled={run.isPending}>{run.isPending ? "Analyse…" : "Lancer l'enquête"}</Button>
        </form>
        <p className="mt-2 text-xs text-slate-500">
          Vérifie les données, décompose l&apos;écart par compte, retrouve les écritures sources. Résultat immédiat, sans IA.
        </p>
        {base.data?.mapping_disclaimer && (
          <p className="mt-1 flex items-center gap-2 text-xs text-slate-600">
            <InfoTip tone="warn" label="Avertissement sur le mapping comptable">{base.data.mapping_disclaimer}</InfoTip>
            Mapping simplifié, non validé
          </p>
        )}
      </Card>
      {run.error != null && <ErrorBox error={run.error} />}
      {run.data && <Result r={run.data} />}
      {run.data?.run_id && <RunNotes orgId={orgId} runId={run.data.run_id} />}
    </div>
  );
}

export function InvestigationsView() {
  return (
    <div>
      <PageHeader
        title="Investigations"
        subtitle="Comprendre une variation : décomposition par compte, écritures sources, constats et points à vérifier."
      />
      <OrgGate>{(org) => <Workspace key={org.id} orgId={org.id} />}</OrgGate>
    </div>
  );
}
