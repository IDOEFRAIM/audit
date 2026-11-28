"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Topbar } from "@/components/topbar";
import { isDemo, useOrg } from "@/lib/org-context";
import { PANIERS, PINNED, findCurrent, isCurrent } from "@/lib/nav";
import { cn } from "@/lib/utils";

function SideLink({ href, label, pathname, compact }: { href: string; label: string; pathname: string; compact?: boolean }) {
  const current = isCurrent(pathname, href) && findCurrent(pathname)?.item.href === href;
  return (
    <Link
      href={href}
      aria-current={current ? "page" : undefined}
      className={cn(
        "block rounded-md px-2.5 text-sm",
        compact ? "py-1" : "py-1.5",
        current ? "bg-slate-900 font-medium text-white" : "text-slate-700 hover:bg-slate-100",
      )}
    >
      {label}
    </Link>
  );
}

/** Menu principal unique : écrans épinglés, puis 5 paniers (seul le panier actif est déplié). */
function Sidebar({ pathname, menuOpen }: { pathname: string; menuOpen: boolean }) {
  const cur = findCurrent(pathname);
  return (
    <aside
      className={cn(
        "border-b border-slate-200 bg-white p-3 md:sticky md:top-11 md:block md:h-[calc(100vh-2.75rem)] md:w-60 md:shrink-0 md:overflow-y-auto md:border-b-0 md:border-r",
        menuOpen ? "block" : "hidden",
      )}
    >
      <nav aria-label="Écrans épinglés">
        <p className="px-1 text-[11px] font-medium uppercase tracking-wide text-slate-500">Épinglés</p>
        <div className="mt-1 space-y-0.5">
          {PINNED.map((i) => (
            <SideLink key={i.href} href={i.href} label={i.label} pathname={pathname} compact />
          ))}
        </div>
      </nav>
      <nav aria-label="Paniers de la mission" className="mt-3 space-y-1">
        <p className="px-1 text-[11px] font-medium uppercase tracking-wide text-slate-500">Mission d&apos;audit</p>
        {PANIERS.map((p) => {
          const active = cur?.panier.id === p.id;
          return (
            <div key={p.id} className={cn("rounded-lg border", active ? "border-slate-300 bg-slate-50" : "border-transparent")}>
              <Link
                href={p.items[0].href}
                aria-current={active ? (p.items.length === 1 ? "page" : "true") : undefined}
                title={`${p.label} (Alt+${p.n})`}
                className={cn(
                  "flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-slate-100",
                  active ? "font-semibold text-slate-900" : "text-slate-700",
                )}
              >
                <span
                  aria-hidden="true"
                  className={cn(
                    "flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px]",
                    active ? "bg-slate-900 text-white" : "bg-slate-200 text-slate-700",
                  )}
                >
                  {p.n}
                </span>
                {p.label}
              </Link>
              {active && p.items.length > 1 && (
                <div className="space-y-0.5 px-1.5 pb-1.5">
                  {p.items.map((i) => (
                    <SideLink key={i.href} href={i.href} label={i.label} pathname={pathname} compact />
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </nav>
    </aside>
  );
}

/** Raccourcis clavier : Alt+1 à Alt+5 ouvrent le premier écran du panier correspondant. */
function useShortcuts() {
  const router = useRouter();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey) return;
      const p = PANIERS.find((x) => String(x.n) === e.key);
      if (!p) return;
      e.preventDefault();
      router.push(p.items[0].href);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router]);
}

/**
 * Tableaux : les colonnes dont toutes les cellules sont des montants (classe « tabular ») voient leur en-tête
 * aligné à droite comme leurs valeurs. Appliqué à tous les écrans sans réécrire chaque tableau.
 */
function useNumericHeaders(ref: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    const root = ref.current;
    if (!root) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run = () => {
      root.querySelectorAll("table").forEach((t) => {
        const head = t.tHead?.rows[0];
        const rows = Array.from(t.tBodies[0]?.rows ?? []);
        if (!head || rows.length === 0) return;
        Array.from(head.cells).forEach((th, i) => {
          const cells = rows.map((r) => r.cells[i]).filter(Boolean);
          const numeric = cells.length > 0 && cells.every((c) => c.classList.contains("tabular"));
          if (numeric !== th.hasAttribute("data-num")) th.toggleAttribute("data-num", numeric);
        });
      });
    };
    // Minuteur plutôt que requestAnimationFrame : ce dernier est suspendu quand la page est masquée.
    const schedule = () => {
      clearTimeout(timer);
      timer = setTimeout(run, 30);
    };
    const obs = new MutationObserver(schedule);
    obs.observe(root, { childList: true, subtree: true });
    schedule();
    return () => {
      obs.disconnect();
      clearTimeout(timer);
    };
  }, [ref]);
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { active } = useOrg();
  const mainRef = useRef<HTMLElement>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  useShortcuts();
  useNumericHeaders(mainRef);
  return (
    <div className="flex min-h-screen flex-col">
      <Topbar onMenu={() => setMenuOpen((v) => !v)} />
      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <Sidebar pathname={pathname} menuOpen={menuOpen} />
        <main ref={mainRef} className="min-w-0 flex-1 p-4 md:p-6">
          {isDemo(active) && (
            <div role="note" className="mb-4 rounded-md border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900">
              <strong>Données de démonstration fictives.</strong> Elles ne reflètent aucune entreprise réelle.
            </div>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}
