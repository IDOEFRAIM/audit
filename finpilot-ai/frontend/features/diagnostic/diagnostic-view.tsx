"use client";

import { InfoTip } from "@/components/ui/info-tip";
import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { OrgGate } from "@/components/org-gate";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle, PageHeader } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { currenciesFromError } from "@/features/analysis/use-analysis";
import { ClassificationCard } from "@/features/classification/classification-card";
import { RunNotes } from "@/features/notes/run-notes";
import { api } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { analysisSchema, diagnosticSchema, type Diagnostic } from "@/lib/schemas";

type Tone = "ok" | "warn" | "bad" | "neutral" | "info";
export const DIM_META: Record<Diagnostic["dimensions"][number]["status"], { tone: Tone }> = {
  favorable: { tone: "ok" },
  watch: { tone: "warn" },
  degradation: { tone: "bad" },
  insufficient: { tone: "neutral" },
  not_evaluated: { tone: "neutral" },
};
const CERTAINTY: Record<string, string> = { limited: "Limitée", moderate: "Moyenne", insufficient: "Insuffisante" };
const STATE: Record<string, { label: string; tone: Tone }> = {
  ok: { label: "Données lues", tone: "ok" },
  no_movement: { label: "Sans mouvement (≠ zéro)", tone: "warn" },
  incomplete: { label: "Possiblement incomplète", tone: "warn" },
};

const num = (v: string | null, ccy?: string | null) => (v === null ? "Données insuffisantes" : `${formatNumber(v, 2)} ${ccy ?? ""}`.trim());
const pct = (v: string | null) => (v === null ? "n/d" : `${formatNumber(v)} %`);

export function DiagnosticResult({ d, orgId }: { d: Diagnostic; orgId: string }) {
  if (d.status === "impossible") {
    return (
      <div role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
        <strong>Diagnostic impossible.</strong> {d.impossible_reason}
        <p className="mt-1 text-xs">Aucune valeur n&apos;est inventée : ajoutez ou corrigez les données, puis relancez.</p>
      </div>
    );
  }
  const ccy = d.currency;
  const evaluated = d.dimensions.filter((x) => x.status !== "not_evaluated");
  const notEvaluated = d.dimensions.filter((x) => x.status === "not_evaluated");
  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center gap-2">
          <CardTitle>Diagnostic de performance</CardTitle>
          {d.data_version?.number !== undefined && <Badge tone="info">Données V{d.data_version.number}</Badge>}
        </div>
        <p role="note" className="mt-2 rounded-md border border-amber-200 bg-amber-50 p-2 text-sm text-amber-900" data-testid="global-statement">
          {d.global_statement}
        </p>
        {d.data_version?.number !== undefined && (
          <p className="mt-2 text-xs text-slate-600">
            Enregistré dans le dossier avec les données V{d.data_version.number} ; signalé obsolète si elles changent (
            <Link className="underline" href="/dossier">dossier</Link>).
          </p>
        )}
        {d.comparability && (d.comparability.gaps.length > 0 || d.comparability.notes.length > 0) && (
          <ul className="mt-2 list-disc pl-5 text-xs text-slate-700" aria-label="Comparabilité des périodes">
            {[...d.comparability.gaps, ...d.comparability.notes].map((t, i) => <li key={i}>{t}</li>)}
          </ul>
        )}
      </Card>

      <div className="grid gap-3 md:grid-cols-3" aria-label="Dimensions évaluées">
        {evaluated.map((x) => (
          <Card key={x.key} data-testid={`dim-${x.key}`}>
            <CardTitle>{x.label}</CardTitle>
            <Badge tone={DIM_META[x.status].tone}>{x.status_label}</Badge>
            <ul className="mt-2 list-disc pl-4 text-xs text-slate-600">
              {x.status_basis.map((b, i) => <li key={i}>{b}</li>)}
            </ul>
            <p className="mt-2 text-xs text-slate-500">
              Certitude : <strong>{CERTAINTY[x.certainty.level]}</strong> — {x.certainty.justification[0]}
            </p>
            {x.missing.filter(Boolean).length > 0 && (
              <p className="mt-1 text-xs text-slate-500">Manque : {x.missing.filter(Boolean).join(" ")}</p>
            )}
          </Card>
        ))}
      </div>

      <Card>
        <CardTitle>Dimensions non évaluées</CardTitle>
        <ul className="space-y-1 text-sm" aria-label="Dimensions non évaluées">
          {notEvaluated.map((x) => (
            <li key={x.key}>
              <Badge>{x.status_label}</Badge> <strong>{x.label}</strong> — <span className="text-slate-600">{x.missing[0]}</span>
            </li>
          ))}
        </ul>
        <h3 className="mt-3 text-sm font-medium">Indicateurs non calculés</h3>
        <ul className="list-disc pl-5 text-xs text-slate-600">
          {d.not_computable.map((n) => <li key={n.code}>{n.label} : {n.reason}</li>)}
        </ul>
      </Card>

      <Card className="overflow-x-auto">
        <CardTitle>Lecture des périodes</CardTitle>
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-xs text-slate-500">
              <th className="px-2 py-1">Période</th><th className="px-2 py-1">Produits</th>
              <th className="px-2 py-1">Charges</th><th className="px-2 py-1">Résultat</th><th className="px-2 py-1">État</th>
            </tr>
          </thead>
          <tbody>
            {d.readings.map((r) => {
              const none = r.state === "no_movement";
              return (
                <tr key={r.period} className="border-b border-slate-100">
                  <td className="px-2 py-1.5 tabular">{r.period}</td>
                  <td className="px-2 py-1.5 tabular">{num(none ? null : r.revenue, ccy)}</td>
                  <td className="px-2 py-1.5 tabular">{num(none ? null : r.expenses, ccy)}</td>
                  <td className="px-2 py-1.5 tabular">{num(none ? null : r.result, ccy)}</td>
                  <td className="px-2 py-1.5"><Badge tone={STATE[r.state].tone}>{STATE[r.state].label}</Badge></td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-slate-500">Produits = classe 7 du mapping (pas un « chiffre d&apos;affaires » établi) ; charges = classe 6.</p>
      </Card>

      {d.balance && d.balance.periods.length > 0 && (
        <Card className="overflow-x-auto" data-testid="balance-section">
          <CardTitle>Bilan : liquidité, structure, BFR, trésorerie</CardTitle>
          <p className="text-xs text-slate-600">
            Calculé sur la balance de clôture avec la classification <strong>déclarée par {String(d.balance.classification?.confirmed_by ?? "n/d")}</strong>{" "}
            (empreinte {d.balance.classification_fingerprint}), non validée par un professionnel. Un indicateur dont une catégorie
            n&apos;est pas renseignée reste « Données insuffisantes ».
          </p>
          {d.balance.periods.map((p) => (
            <div key={p.period} className="mt-3" data-testid={`balance-${p.period}`}>
              <h3 className="text-sm font-medium">
                Balance {p.period} {!p.usable && <Badge tone="warn">Inutilisable</Badge>}
                {p.usable && p.identity_gap !== null && p.identity_gap !== undefined && (
                  <Badge tone={Number(p.identity_gap) === 0 ? "ok" : "bad"}>
                    {Number(p.identity_gap) === 0 ? "FRNG − BFR = trésorerie nette vérifié" : `Écart de rapprochement ${p.identity_gap}`}
                  </Badge>
                )}
              </h3>
              {!p.usable && <p className="text-xs text-amber-800">{p.reasons.join(" ")}</p>}
              {p.usable && (
                <table className="mt-1 w-full text-left text-sm">
                  <tbody>
                    {p.indicators.filter((i) => i.code !== "treasury_identity").map((i) => (
                      <tr key={i.code} className="border-b border-slate-100">
                        <td className="px-2 py-1">{i.label}</td>
                        <td className="px-2 py-1 tabular">
                          {i.value === null ? <span className="text-slate-500">Données insuffisantes</span> : `${formatNumber(i.value, 2)} ${i.unit === "ratio" ? "" : i.unit}`.trim()}
                        </td>
                        <td className="px-2 py-1 text-xs text-slate-500">{i.value === null ? i.reason : i.formula}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {p.unclassified.length > 0 && (
                <p className="mt-1 text-xs text-amber-800">
                  Comptes de bilan non classés (non interprétés) : {p.unclassified.map((u) => `${u.account_code} (${formatNumber(u.balance, 0)})`).join(", ")}
                </p>
              )}
              {p.sign_warnings.map((w, i) => <p key={i} className="text-xs text-amber-800">{w}</p>)}
            </div>
          ))}
        </Card>
      )}

      {d.balance?.funds.map((f) => (
        <Card key={`${f.period_a}-${f.period_b}`} className="overflow-x-auto" data-testid={`funds-${f.period_a}-${f.period_b}`}>
          <CardTitle>Emplois et ressources : {f.period_a} → {f.period_b}</CardTitle>
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-xs text-slate-500"><th className="px-2 py-1">Poste</th><th className="px-2 py-1">Début</th><th className="px-2 py-1">Fin</th><th className="px-2 py-1">Variation</th><th className="px-2 py-1">Nature</th></tr>
            </thead>
            <tbody>
              {f.lines.map((x) => (
                <tr key={x.key} className="border-b border-slate-100">
                  <td className="px-2 py-1">{x.label}</td>
                  <td className="px-2 py-1 tabular">{formatNumber(x.value_a, 0)}</td>
                  <td className="px-2 py-1 tabular">{formatNumber(x.value_b, 0)}</td>
                  <td className="px-2 py-1 tabular">{formatNumber(x.delta, 0)}</td>
                  <td className="px-2 py-1">
                    <Badge tone={x.kind === "use" ? "warn" : x.kind === "resource" ? "info" : "neutral"}>
                      {x.kind === "use" ? "Emploi" : x.kind === "resource" ? "Ressource" : "Sans variation"}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {f.total_uses !== null && f.total_resources !== null ? (
            <p className="mt-2 text-sm">
              Total emplois {formatNumber(f.total_uses, 0)} · total ressources {formatNumber(f.total_resources, 0)}{" "}
              <Badge tone={f.reconciled ? "ok" : "bad"}>{f.reconciled ? "Réconcilié" : "Non réconcilié"}</Badge>
            </p>
          ) : (
            <p className="mt-2 text-sm text-amber-800">Totaux non calculés (données insuffisantes pour réconcilier).</p>
          )}
          {f.shares_b && (
            <p className="mt-1 text-xs text-slate-600">
              Structure des ressources à {f.period_b} : capitaux propres {formatNumber(f.shares_b.equity ?? "0", 1)} %, dettes financières LT{" "}
              {formatNumber(f.shares_b.long_term_financial_debt ?? "0", 1)} %, dettes financières CT {formatNumber(f.shares_b.short_term_financial_debt ?? "0", 1)} %.
            </p>
          )}
          {f.notes.map((n, i) => <p key={i} className="text-xs text-amber-800">{n}</p>)}
          <p className="mt-1 text-xs text-slate-500">{f.limits}</p>
        </Card>
      ))}

      {d.steps.map((s) => (
        <Card key={s.id} className="overflow-x-auto" data-testid={`step-${s.id}`}>
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>
              {s.kind === "year_over_year" ? "N/N-1 · " : ""}{s.period_a} → {s.period_b}
            </CardTitle>
            {!s.consecutive && <Badge tone="warn">Périodes non consécutives</Badge>}
            {s.revenue_up_result_down && <Badge tone="warn">Produits ↑, résultat ↓</Badge>}
            {s.reconciliation && (
              <Badge tone={s.reconciliation.reconciled ? "ok" : "bad"}>
                {s.reconciliation.reconciled ? "Contributions réconciliées" : `Résidu ${s.reconciliation.residual}`}
              </Badge>
            )}
          </div>
          <table className="mt-2 w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs text-slate-500">
                <th className="px-2 py-1">Mesure</th><th className="px-2 py-1">{s.period_a}</th><th className="px-2 py-1">{s.period_b}</th>
                <th className="px-2 py-1">Écart</th><th className="px-2 py-1">Écart %</th><th className="px-2 py-1" />
              </tr>
            </thead>
            <tbody>
              {s.measures.map((m) => (
                <tr key={m.name} className="border-b border-slate-100">
                  <td className="px-2 py-1.5">{m.label}</td>
                  <td className="px-2 py-1.5 tabular">{num(m.value_a)}</td>
                  <td className="px-2 py-1.5 tabular">{num(m.value_b)}</td>
                  <td className="px-2 py-1.5 tabular">{num(m.delta)}</td>
                  <td className="px-2 py-1.5 tabular">{pct(m.pct)}</td>
                  <td className="px-2 py-1.5 text-xs">
                    {m.status !== "defined" ? <span className="text-amber-800">{m.reason}</span> : m.notable ? <Badge tone="info">Notable (seuil de travail)</Badge> : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {s.contributions.length > 0 && (
            <>
              <h3 className="mt-3 text-sm font-medium">Comptes contributeurs à la variation du résultat</h3>
              <ul className="mt-1 text-sm">
                {s.contributions.slice(0, 5).map((c) => (
                  <li key={c.account_code} className="tabular">
                    {c.account_code} {c.account_label ?? ""} : {num(c.delta, ccy)}
                    {c.share_of_change_pct !== null ? ` (${pct(c.share_of_change_pct)})` : ""}
                  </li>
                ))}
              </ul>
            </>
          )}
          <div className="mt-3">
            <Link
              className="text-sm font-medium underline"
              href={`/investigations?aggregate=result&a=${encodeURIComponent(s.period_a)}&b=${encodeURIComponent(s.period_b)}`}
            >
              Investiguer ce pas (écritures sources)
            </Link>
          </div>
        </Card>
      ))}

      <Card>
        <CardTitle>Constats</CardTitle>
        <ul className="space-y-1.5 text-sm">
          {d.findings.map((f) => (
            <li key={f.id} className="flex gap-2">
              <Badge tone={f.severity === "attention" ? "warn" : "neutral"}>{f.id}</Badge>
              <span>{f.text}</span>
            </li>
          ))}
        </ul>
        {d.hypotheses.length > 0 && (
          <>
            <h3 className="mt-3 text-sm font-medium">Hypothèses — non démontrées</h3>
            <ul className="list-disc pl-5 text-sm">
              {d.hypotheses.map((h) => <li key={h.id}>{h.text} <span className="text-xs text-slate-500">(à vérifier : {h.verification})</span></li>)}
            </ul>
          </>
        )}
        <h3 className="mt-3 text-sm font-medium">Informations manquantes</h3>
        <ul className="list-disc pl-5 text-xs text-slate-600">{d.missing_information.map((m) => <li key={m.id}>{m.text}</li>)}</ul>
        <p className="mt-3 text-xs text-slate-500">
          Seuil de variation notable : {String(d.thresholds.rupture_threshold_pct)} % — seuil de travail configurable, non normatif.
          Calcul 100 % déterministe ; ce n&apos;est ni un audit ni un avis professionnel.
        </p>
      </Card>

      {d.run_id && <RunNotes orgId={orgId} runId={d.run_id} />}
      <p className="text-sm">
        <Link className="font-medium underline" href="/rapports">Préparer un rapport avec ce diagnostic</Link>
      </p>
    </div>
  );
}

function Workspace({ orgId }: { orgId: string }) {
  const [chosen, setChosen] = useState<string[] | null>(null);
  const [currency, setCurrency] = useState("");
  const [threshold, setThreshold] = useState("30");
  const base = useQuery({
    queryKey: ["analysis-base", orgId, "", currency],
    queryFn: () => api(`/organizations/${orgId}/analysis${currency ? `?currency=${currency}` : ""}`, analysisSchema),
    retry: false,
  });
  const periods = base.data?.periods ?? [];
  const selected = chosen ?? periods;
  const run = useMutation({
    mutationFn: () =>
      api(`/organizations/${orgId}/diagnostics`, diagnosticSchema, {
        json: { periods: selected, currency: currency || undefined, rupture_threshold_pct: threshold },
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
  if (base.data?.no_data || periods.length === 0) {
    return <EmptyBox>Aucune donnée dans ce dossier. Importez un journal ou une balance pour lancer un diagnostic.</EmptyBox>;
  }
  const toggle = (p: string) => setChosen(selected.includes(p) ? selected.filter((x) => x !== p) : [...selected, p]);
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle>Périodes à analyser</CardTitle>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run.mutate();
          }}
        >
          <fieldset className="flex flex-wrap gap-3">
            <legend className="sr-only">Périodes</legend>
            {periods.map((p) => (
              <label key={p} className="flex items-center gap-1 text-sm">
                <input type="checkbox" checked={selected.includes(p)} onChange={() => toggle(p)} /> {p}
              </label>
            ))}
          </fieldset>
          <div className="mt-3 flex flex-wrap items-end gap-3">
            <label className="text-xs text-slate-600">
              Seuil de variation notable (%)
              <input className={`${fieldClass} mt-1 w-28`} inputMode="decimal" value={threshold} onChange={(e) => setThreshold(e.target.value)} />
            </label>
            <Button type="submit" disabled={run.isPending || selected.length === 0}>
              {run.isPending ? "Analyse…" : "Lancer le diagnostic"}
            </Button>
          </div>
        </form>
        <p className="mt-2 text-xs text-slate-500">
          Résultat immédiat, sans IA, rattaché à la version courante des données. Le seuil est un réglage de travail, pas une norme.
        </p>
        {base.data?.mapping_disclaimer && (
          <p className="mt-1 flex items-center gap-2 text-xs text-amber-900">
            <InfoTip tone="warn" label="Avertissement sur le mapping comptable">{base.data.mapping_disclaimer}</InfoTip>
            Mapping simplifié, non validé
          </p>
        )}
      </Card>
      {run.error != null && <ErrorBox error={run.error} />}
      {run.data && <DiagnosticResult d={run.data} orgId={orgId} />}
      <details className="rounded-md border border-slate-200 bg-white p-0">
        <summary className="cursor-pointer px-4 py-3 text-sm font-medium">Classification du bilan (liquidité, structure, BFR, trésorerie)</summary>
        <div className="px-1 pb-1"><ClassificationCard orgId={orgId} /></div>
      </details>
    </div>
  );
}

export function DiagnosticView() {
  return (
    <div>
      <PageHeader
        title="Diagnostic financier"
        subtitle="Performance sur plusieurs périodes : variations, contributions par compte, qualité des données."
        info="Aucun verdict global : le diagnostic présente des faits calculés et leurs limites."
      />
      <OrgGate>{(org) => <Workspace key={org.id} orgId={org.id} />}</OrgGate>
    </div>
  );
}
