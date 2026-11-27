import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { formatMetric } from "@/lib/format";
import type { AskResponse } from "@/lib/schemas";

function Section({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <section className="mt-3">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</h3>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-800">
        {items.map((t, i) => <li key={i}>{t}</li>)}
      </ul>
    </section>
  );
}

export function ModeBadge({ r }: { r: AskResponse }) {
  return r.mode === "llm" ? (
    <Badge tone="info">Rédigé par l&apos;IA locale · chiffres validés par le serveur</Badge>
  ) : (
    <Badge tone="neutral">Synthèse déterministe (sans IA)</Badge>
  );
}

const AGG_LABEL: Record<string, string> = { expenses: "charges", revenue: "produits", result: "résultat" };

function Timings({ r }: { r: AskResponse }) {
  const t = r.timings_ms;
  const s = r.llm_server_timings;
  const sec = (ms: number) => `${(ms / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} s`;
  return (
    <p className="mt-1 text-xs text-slate-500">
      Temps : calcul {t.preparation ?? 0} ms
      {r.mode === "llm" && !r.cache_hit && (
        <>
          {" "}· IA {sec(t.llm ?? 0)}
          {s?.prompt_ms !== undefined && s?.predicted_ms !== undefined && (
            <> (lecture du prompt {sec(s.prompt_ms)}, génération {sec(s.predicted_ms)})</>
          )}
          {" "}· validation {t.validation ?? 0} ms
        </>
      )}
      {r.cache_hit && " · rédaction IA déjà validée, réutilisée (données inchangées)"}
      {" "}· total {sec(t.total ?? 0)}
    </p>
  );
}

export function AnswerView({ r }: { r: AskResponse }) {
  const a = r.answer;
  const c = r.context;
  return (
    <Card className="text-sm">
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <ModeBadge r={r} />
        {r.data_version?.number !== undefined && <Badge tone="info">Données V{r.data_version.number}</Badge>}
        {r.fallback_message && <span className="text-xs text-slate-600">{r.fallback_message}</span>}
      </div>
      {c.aggregate && c.period_a && c.period_b && (
        <p className="text-xs text-slate-500">
          Contexte : {AGG_LABEL[c.aggregate] ?? c.aggregate}, {c.period_a} → {c.period_b}
          {c.follow_up && " (suite de la question précédente)"}
        </p>
      )}
      {c.invalidated && (
        <p className="text-xs text-amber-800">Les données ont changé : le contexte précédent a été écarté.</p>
      )}

      {a.observations.length > 0 && (
        <section className="mt-3">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Observations factuelles</h3>
          <ul className="mt-1 space-y-1">
            {a.observations.map((o, i) => (
              <li key={i} className="flex flex-wrap items-baseline gap-2">
                <span>{o.text}</span>
                <span className="flex gap-1">
                  {o.fact_ids.map((id) => (
                    <span key={id} className="rounded bg-slate-100 px-1.5 text-[11px] text-slate-600" title="Fait source">
                      {id}
                    </span>
                  ))}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <Section title="Interprétations (prudentes)" items={a.interpretations} />
      <Section title="Hypothèses" items={a.hypotheses} />
      <Section title="Points à vérifier" items={a.checks} />

      {a.sources.length > 0 && (
        <details className="mt-3 rounded-md bg-slate-50 p-2 text-xs">
          <summary className="cursor-pointer font-medium text-slate-700">
            Sources utilisées ({a.sources.length} fait{a.sources.length > 1 ? "s" : ""} calculé{a.sources.length > 1 ? "s" : ""})
          </summary>
          <table className="mt-2 w-full text-left">
            <thead>
              <tr className="text-slate-500"><th className="py-1">ID</th><th>Fait</th><th>Valeur</th><th>Origine</th></tr>
            </thead>
            <tbody>
              {a.sources.map((f) => (
                <tr key={f.id} className="border-t border-slate-200 align-top">
                  <td className="py-1 pr-2">{f.id}</td>
                  <td className="pr-2">
                    {f.label}
                    {f.period ? ` (${f.period})` : ""}
                    {f.account_label ? ` — ${f.account_label}` : ""}
                  </td>
                  <td className="tabular pr-2">
                    {f.value === null ? (f.note ?? "—") : formatMetric(f.value, f.unit)}
                  </td>
                  <td className="text-slate-500">{f.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}

      <section className="mt-3 border-t border-slate-100 pt-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Limites</h3>
        <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-slate-600">
          {r.limits.map((l, i) => <li key={i}>{l}</li>)}
        </ul>
        {r.tools_called.length > 0 && (
          <p className="mt-1 text-xs text-slate-500">
            Outils du serveur appelés : {r.tools_called.map((t) => t.name).join(", ")}.
          </p>
        )}
        {c.open_questions.length > 0 && (
          <div className="mt-1 text-xs text-slate-500">
            Questions ouvertes :
            <ul className="list-disc pl-5">{c.open_questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
          </div>
        )}
        <Timings r={r} />
      </section>
    </Card>
  );
}
