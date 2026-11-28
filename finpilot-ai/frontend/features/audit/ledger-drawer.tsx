"use client";

import { useQuery } from "@tanstack/react-query";
import { Drawer } from "@/components/ui/drawer";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { api } from "@/lib/api";
import { Limit, asRows, loose, money, s } from "./common";

/** Grand livre d'un compte (mouvements du journal dans la période de la mission), ouvert depuis la feuille maîtresse. */
export function LedgerDrawer({
  base, account, label, onClose,
}: {
  base: string; account: string | null; label: string; onClose: () => void;
}) {
  return (
    <Drawer open={account != null} wide title={account ? `Grand livre — ${account}${label ? ` ${label}` : ""}` : "Grand livre"} onClose={onClose}>
      {account && <Ledger base={base} account={account} />}
    </Drawer>
  );
}

function Ledger({ base, account }: { base: string; account: string }) {
  const q = useQuery({
    queryKey: ["audit-ledger", base, account],
    queryFn: () => api(`${base}/ledger?account=${encodeURIComponent(account)}`, loose),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  if (d.status !== "completed") return <EmptyBox>Grand livre indisponible : {s(d.reason)}</EmptyBox>;
  const lines = asRows(d.lines);
  if (lines.length === 0) return <EmptyBox>Aucun mouvement du journal sur ce compte dans la période de la mission (ou aucun journal importé : une balance seule ne donne pas les écritures).</EmptyBox>;
  return (
    <div className="space-y-2">
      <p className="text-sm" data-testid="ledger-totals">
        {s(d.count)} écriture(s) · débit <strong className="tabular">{money(d.total_debit)}</strong> · crédit <strong className="tabular">{money(d.total_credit)}</strong> · solde des mouvements <strong className="tabular">{money(d.balance)}</strong>
      </p>
      {d.truncated === true && <p className="text-xs text-amber-800">Seules les 500 premières écritures sont affichées.</p>}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="text-slate-500">
              <th className="pr-2">Date</th><th className="pr-2">Pièce</th><th className="pr-2">Journal</th><th className="pr-2">Libellé</th>
              <th className="pr-2">Débit</th><th className="pr-2">Crédit</th><th>Solde</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((l) => (
              <tr key={s(l.source_row)} className="border-t border-slate-100">
                <td className="pr-2 whitespace-nowrap">{s(l.entry_date)}</td>
                <td className="pr-2">{s(l.entry_id)}</td>
                <td className="pr-2">{s(l.journal_code, "")}</td>
                <td className="pr-2">{s(l.description, "")}</td>
                <td className="pr-2 tabular">{Number(l.debit) === 0 ? "" : money(l.debit)}</td>
                <td className="pr-2 tabular">{Number(l.credit) === 0 ? "" : money(l.credit)}</td>
                <td className="tabular">{money(l.balance)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Limit>{s(d.limits, "")}</Limit>
    </div>
  );
}
