"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { auditWorkpaperSchema } from "@/lib/schemas";
import { Limit, type Row, asRows, loose, money, s } from "./common";

const STATUS: Record<string, string> = { created: "Créé", removed: "Supprimé", changed: "Modifié" };
const IMPACT: Record<string, { label: string; tone: "bad" | "neutral" | "ok" }> = {
  impacted: { label: "À revoir ou à refaire", tone: "bad" },
  unaffected: { label: "Non impactée", tone: "neutral" },
  superseded: { label: "Remplacée", tone: "neutral" },
};

/**
 * Journal des écarts entre deux versions des données : comptes de la balance créés, supprimés ou modifiés,
 * impact indicatif sur le résultat, et état des feuilles de travail face à la version courante.
 */
export function VersionsView({ base }: { base: string }) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [period, setPeriod] = useState("");
  const list = useQuery({ queryKey: ["audit-versions", base], queryFn: () => api(`${base}/versions`, loose) });
  const q = new URLSearchParams();
  if (from) q.set("from_id", from);
  if (to) q.set("to_id", to);
  if (period) q.set("period", period);
  const cmp = useQuery({
    queryKey: ["audit-versions", base, from, to, period],
    queryFn: () => api(`${base}/versions/compare?${q.toString()}`, loose),
  });
  const sheets = useQuery({
    queryKey: ["audit-workpapers-impact", base],
    queryFn: () => api(`${base}/workpapers`, z.array(auditWorkpaperSchema)),
  });
  if (list.isLoading || cmp.isLoading) return <Loading />;
  if (list.error) return <ErrorBox error={list.error} />;
  if (cmp.error) return <ErrorBox error={cmp.error} />;
  const versions = asRows(list.data!.versions);
  const d = cmp.data!;
  const sum = (d.summary ?? {}) as Row;
  const result = (sum.result_impact ?? {}) as Row;
  const avail = (d.available_periods as string[] | undefined) ?? [];
  const label = (v: Row) => `V${s(v.number)} · ${new Date(s(v.created_at)).toLocaleDateString("fr-FR")} · ${s(v.action)}`;
  const flagged = (sheets.data ?? []).filter((w) => w.impact && w.impact.state !== "current");
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle hint="par défaut : la version précédente contre la version courante">Versions comparées</CardTitle>
        <div className="grid gap-2 sm:grid-cols-3">
          <label className="text-xs">De la version
            <select className={fieldClass} value={from} onChange={(e) => setFrom(e.target.value)} aria-label="Version de départ">
              <option value="">Version précédente</option>
              {versions.map((v) => <option key={s(v.id)} value={s(v.id)}>{label(v)}</option>)}
            </select>
          </label>
          <label className="text-xs">À la version
            <select className={fieldClass} value={to} onChange={(e) => setTo(e.target.value)} aria-label="Version d'arrivée">
              <option value="">Version courante</option>
              {versions.map((v) => <option key={s(v.id)} value={s(v.id)}>{label(v)}</option>)}
            </select>
          </label>
          <label className="text-xs">Période de balance
            <select className={fieldClass} value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Période de balance">
              <option value="">Période retenue</option>
              {avail.map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </label>
        </div>
        <Limit>{s(d.limits, "")}</Limit>
      </Card>

      {d.status !== "completed" ? (
        <EmptyBox>{s(d.reason, "Comparaison indisponible.")}</EmptyBox>
      ) : (
        <>
          <Card>
            <div className="flex flex-wrap items-center gap-2" data-testid="versions-summary">
              <Badge tone="neutral">{s(sum.created)} créé(s)</Badge>
              <Badge tone="neutral">{s(sum.removed)} supprimé(s)</Badge>
              <Badge tone="neutral">{s(sum.changed)} modifié(s)</Badge>
              <Badge tone="neutral">{s(sum.unchanged)} inchangé(s)</Badge>
              <Badge tone={Number(sum.over_threshold) > 0 ? "bad" : "ok"}>{s(sum.over_threshold)} ≥ seuil de travail ({money(d.working_threshold)})</Badge>
            </div>
            <p className="mt-2 text-sm" data-testid="versions-result">
              {result.value != null
                ? <>Impact indicatif sur le résultat : <strong className="tabular">{money(result.value)}</strong> (de {money(result.old_result)} à {money(result.new_result)}).</>
                : <>Impact sur le résultat non calculable : {s(result.reason)}</>}
            </p>
            <p className="mt-1 text-xs text-slate-600">
              Période {s(d.period)} · V{s((d.from_version as Row).number)} → V{s((d.to_version as Row).number)}.
              {" "}Fichiers ajoutés : {asRows((d.imports as Row).added_imports).map((i) => s(i.original_name)).join(", ") || "aucun"} ·
              retirés : {asRows((d.imports as Row).removed_imports).map((i) => s(i.original_name)).join(", ") || "aucun"}.
            </p>
          </Card>

          <Card className="overflow-x-auto">
            <CardTitle hint="triés par écart absolu décroissant">Comptes modifiés entre les deux versions</CardTitle>
            {asRows(d.accounts).length === 0 ? <p className="text-sm text-slate-600">Aucun solde de clôture ne diffère.</p> : (
              <table className="w-full text-left text-xs">
                <thead><tr className="text-slate-500"><th className="pr-3">Compte</th><th className="pr-3">Libellé</th><th className="pr-3">Statut</th><th className="pr-3" data-num>Ancien solde</th><th className="pr-3" data-num>Nouveau solde</th><th data-num>Écart</th></tr></thead>
                <tbody>
                  {asRows(d.accounts).map((a) => (
                    <tr key={s(a.account)} className="border-t border-slate-100">
                      <td className="pr-3 font-medium">{s(a.account)}</td>
                      <td className="pr-3">{s(a.label, "")}</td>
                      <td className="pr-3">{STATUS[s(a.status)] ?? s(a.status)}{a.other_fields_changed === true && " (ouverture ou mouvement)"}</td>
                      <td className="pr-3 tabular">{money(a.old_closing)}</td>
                      <td className="pr-3 tabular">{money(a.new_closing)}</td>
                      <td className="tabular">{money(a.delta)} {a.over_threshold === true && <Badge tone="bad">≥ seuil</Badge>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {d.accounts_truncated === true && <Limit>Liste tronquée : les écarts les plus importants sont affichés, les totaux ci-dessus restent exacts.</Limit>}
          </Card>
        </>
      )}

      <Card>
        <CardTitle hint="seules les feuilles dont les données ont changé sont à revoir">Feuilles de travail face à la version courante</CardTitle>
        {flagged.length === 0 ? <p className="text-sm text-slate-600">Toutes les feuilles sont calculées sur la version courante.</p> : (
          <ul className="space-y-2 text-xs" data-testid="versions-sheets">
            {flagged.map((w) => {
              const i = IMPACT[w.impact!.state] ?? { label: w.impact!.state, tone: "neutral" as const };
              return (
                <li key={w.id} className="flex flex-wrap items-start gap-2 border-t border-slate-100 pt-2">
                  <Badge tone={i.tone}>{i.label}</Badge>
                  <span className="font-medium">{w.title}</span>
                  <span className="text-slate-600">{w.impact!.reasons.join(" ; ")}</span>
                </li>
              );
            })}
          </ul>
        )}
        <Limit>Une feuille remplacée reste consultable et n&apos;est plus bloquante pour la clôture ; une feuille non impactée donnerait le même résultat sur la version courante.</Limit>
      </Card>
    </div>
  );
}
