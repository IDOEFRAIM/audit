import Link from "next/link";
import { Badge, severityTone } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/card";
import { formatNumber, SEVERITY_LABEL } from "@/lib/format";
import type { Analysis } from "@/lib/schemas";

export function TopAccounts({ data }: { data: Analysis }) {
  const rows = data.top_accounts;
  const max = Math.max(1, ...rows.map((r) => Math.abs(Number(r.amount)))); // largeur de barre uniquement
  return (
    <Card>
      <CardTitle hint="cumul des périodes affichées">Principaux comptes contributeurs</CardTitle>
      {rows.length === 0 ? (
        <p className="text-sm text-slate-500">Aucun compte de produits ou de charges.</p>
      ) : (
        <ul className="space-y-2">
          {rows.map((r) => (
            <li key={r.account_code} className="text-sm">
              <div className="flex justify-between gap-2">
                <span className="truncate">
                  <span className="tabular text-slate-500">{r.account_code}</span> {r.account_label ?? ""}
                </span>
                <span className="tabular shrink-0 font-medium">
                  {formatNumber(r.amount, 0)} {data.currency}
                </span>
              </div>
              <div className="mt-1 h-1.5 rounded bg-slate-100">
                <div
                  className={`h-1.5 rounded ${r.kind === "revenue" ? "bg-navy-700" : "bg-amber-500"}`}
                  style={{ width: `${(Math.abs(Number(r.amount)) / max) * 100}%` }}
                />
              </div>
              <span className="text-xs text-slate-500">{r.kind === "revenue" ? "Produit" : "Charge"}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function AlertsCard({ data }: { data: Analysis }) {
  const counts = data.data_quality.open_anomalies;
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  return (
    <Card>
      <CardTitle>Alertes comptables à traiter</CardTitle>
      {total === 0 ? (
        <p className="text-sm text-slate-600">Aucune alerte ouverte.</p>
      ) : (
        <div className="flex flex-wrap gap-2">
          {(["high", "medium", "low"] as const).map(
            (s) =>
              counts[s] > 0 && (
                <Badge key={s} tone={severityTone(s)}>
                  {SEVERITY_LABEL[s]} : {counts[s]}
                </Badge>
              ),
          )}
        </div>
      )}
      <Link href="/anomalies" className="mt-3 inline-block text-sm font-medium text-navy-700 underline">
        Ouvrir les anomalies
      </Link>
      <p className="mt-2 text-xs text-slate-500">Un signal à vérifier n&apos;est pas une irrégularité avérée.</p>
    </Card>
  );
}

export function InsufficientCard({ data }: { data: Analysis }) {
  const groups = new Map<string, { label: string; reason: string; periods: number }>();
  for (const m of data.metrics) {
    if (m.status !== "insufficient_data") continue;
    const g = groups.get(m.code);
    if (g) g.periods += 1;
    else groups.set(m.code, { label: m.label, reason: m.reason ?? "", periods: 1 });
  }
  return (
    <Card>
      <CardTitle hint="jamais remplacés par zéro">Indicateurs non calculables</CardTitle>
      {groups.size === 0 ? (
        <p className="text-sm text-slate-600">Tous les indicateurs ont pu être calculés.</p>
      ) : (
        <ul className="space-y-2 text-sm">
          {[...groups.entries()].map(([code, g]) => (
            <li key={code}>
              <span className="font-medium">{g.label}</span>{" "}
              <span className="text-xs text-slate-500">({g.periods} période{g.periods > 1 ? "s" : ""})</span>
              <p className="text-xs text-slate-600">{g.reason}</p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function QualityCard({ data }: { data: Analysis }) {
  const q = data.data_quality;
  return (
    <Card>
      <CardTitle>Qualité des données importées</CardTitle>
      <ul className="space-y-1 text-sm">
        {q.batches.map((b) => (
          <li key={b.batch_id}>
            {b.original_name} <span className="text-xs text-slate-500">· {b.kind === "journal" ? "journal" : "balance"} · {b.row_count} ligne(s)</span>
          </li>
        ))}
      </ul>
      <ul className="mt-2 list-disc pl-5 text-xs text-slate-500">
        {q.notes.map((n) => <li key={n}>{n}</li>)}
        <li>Source utilisée : {data.source === "journal" ? "journal" : "balance"} · référentiel {data.mapping_name}.</li>
      </ul>
    </Card>
  );
}
