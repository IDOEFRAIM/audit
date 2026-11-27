"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { fetchHealth } from "@/lib/api";
import { isDemo, useOrg } from "@/lib/org-context";
import { fieldClass } from "@/components/ui/states";

export const NAV = [
  { href: "/dossiers", label: "Dossiers" },
  { href: "/dossier", label: "Dossier actif" },
  { href: "/", label: "Vue d'ensemble" },
  { href: "/imports", label: "Imports" },
  { href: "/documents", label: "Documents" },
  { href: "/analyses", label: "Analyses financières" },
  { href: "/diagnostic", label: "Diagnostic financier" },
  { href: "/investigations", label: "Investigations" },
  { href: "/anomalies", label: "Anomalies" },
  { href: "/audit", label: "Audit" },
  { href: "/analyste-ia", label: "Analyste IA" },
  { href: "/rapports", label: "Rapports" },
  { href: "/parametres", label: "Paramètres" },
] as const;

function BackendStatus() {
  const { data, isError, isPending } = useQuery({ queryKey: ["health"], queryFn: fetchHealth });
  if (isPending) return <p className="text-xs text-slate-500">Connexion au serveur…</p>;
  if (isError) return <p className="text-xs text-red-700">Serveur d&apos;analyse injoignable</p>;
  return (
    <p className="text-xs text-slate-500">
      Serveur connecté · mode local mono-utilisateur
      {!data.multi_tenant_security && " (sans sécurité multi-tenant)"}
    </p>
  );
}

function OrgSwitcher() {
  const { orgs, active, setActiveId } = useOrg();
  if (orgs.length === 0) return null;
  return (
    <label className="mt-4 block text-xs text-slate-500">
      Organisation
      <select
        className={`${fieldClass} mt-1`}
        value={active?.id ?? ""}
        onChange={(e) => setActiveId(e.target.value)}
      >
        {orgs.map((o) => (
          <option key={o.id} value={o.id}>
            {o.name}
          </option>
        ))}
      </select>
    </label>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { active } = useOrg();
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="border-b border-slate-200 bg-white p-4 md:w-64 md:shrink-0 md:border-b-0 md:border-r">
        <p className="text-lg font-semibold tracking-tight">FinPilot AI</p>
        <OrgSwitcher />
        <nav className="mt-4 flex flex-wrap gap-1 md:flex-col" aria-label="Navigation principale">
          {NAV.map((item) => {
            const current = item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(item.href + "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={current ? "page" : undefined}
                className={`rounded-md px-3 py-2 text-sm ${
                  current ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="mt-6 hidden md:block">
          <BackendStatus />
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-8">
        {isDemo(active) && (
          <div role="note" className="mb-4 rounded-md border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900">
            <strong>Données de démonstration fictives.</strong> Elles ne reflètent aucune entreprise réelle.
          </div>
        )}
        {children}
      </main>
    </div>
  );
}
