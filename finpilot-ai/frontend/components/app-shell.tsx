"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Topbar } from "@/components/topbar";
import { STAGES, WORKSPACE, findCurrent, isCurrent, type NavItem } from "@/lib/nav";
import { cn } from "@/lib/utils";
import { useWorkMode } from "@/lib/work-mode";

function SideLink({ item, pathname }: { item: NavItem; pathname: string }) {
  const current = !item.soon && isCurrent(pathname, item.href) && findCurrent(pathname)?.item.href === item.href;
  if (item.soon) {
    return (
      <span title={item.hint} className="flex items-center justify-between rounded px-2.5 py-1 text-sm text-navy-300">
        {item.label}<span className="rounded bg-navy-800 px-1.5 text-[10px] uppercase tracking-wide text-navy-200">À venir</span>
      </span>
    );
  }
  return (
    <Link
      href={item.href}
      aria-current={current ? "page" : undefined}
      className={cn("flex items-center justify-between rounded px-2.5 py-1 text-sm", current ? "bg-white font-semibold text-navy-900" : "text-navy-100 hover:bg-navy-800")}
    >
      {item.label}
      {item.legacy && <span className={cn("text-[10px] uppercase tracking-wide", current ? "text-slate-500" : "text-navy-300")}>historique</span>}
    </Link>
  );
}

/** Menu principal unique : l'espace de la mission, puis les 7 étapes de la démarche (seule l'étape courante est dépliée). */
function Sidebar({ pathname, menuOpen, collapsed }: { pathname: string; menuOpen: boolean; collapsed: boolean }) {
  const cur = findCurrent(pathname);
  return (
    <aside
      className={cn(
        "bg-navy-950 p-3 text-navy-100 md:sticky md:top-11 md:h-[calc(100vh-2.75rem)] md:w-64 md:shrink-0 md:overflow-y-auto",
        collapsed ? "md:hidden" : "md:block",
        menuOpen ? "block" : "hidden",
      )}
    >
      <nav aria-label="Espace de la mission">
        <p className="px-2.5 text-[11px] font-semibold uppercase tracking-wider text-navy-300">Espace mission</p>
        <div className="mt-1 space-y-0.5">
          {WORKSPACE.map((i) => <SideLink key={i.href} item={i} pathname={pathname} />)}
        </div>
      </nav>
      <nav aria-label="Étapes de la démarche d'audit" className="mt-4">
        <p className="px-2.5 text-[11px] font-semibold uppercase tracking-wider text-navy-300">Démarche d&apos;audit</p>
        <ol className="mt-1 space-y-0.5">
          {STAGES.map((st) => {
            const active = cur?.stage?.id === st.id;
            return (
              <li key={st.id}>
                <Link
                  href={st.items[0].href}
                  aria-current={active ? (st.items.length === 1 ? "page" : "true") : undefined}
                  title={`${st.label} (Alt+${st.n})`}
                  className={cn("flex items-center gap-2 rounded px-2.5 py-1.5 text-sm", active ? "font-semibold text-white" : "text-navy-100 hover:bg-navy-800")}
                >
                  <span aria-hidden className={cn("flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px]", active ? "bg-white text-navy-900" : "bg-navy-800 text-navy-100")}>{st.n}</span>
                  {st.label}
                  {st.partial && <span className="ml-auto text-[10px] uppercase tracking-wide text-navy-300" title="Étape IV non développée : seuls les outils existants sont proposés.">partiel</span>}
                </Link>
                {active && st.items.length > 1 && (
                  <div className="ml-4 mt-0.5 space-y-0.5 border-l border-navy-700 pl-2">
                    {st.items.map((i) => <SideLink key={i.href} item={i} pathname={pathname} />)}
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      </nav>
    </aside>
  );
}

/** Raccourcis clavier : Alt+1 à Alt+7 ouvrent le premier écran de l'étape correspondante. */
function useShortcuts() {
  const router = useRouter();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey) return;
      const p = STAGES.find((x) => String(x.n) === e.key);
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
  const mainRef = useRef<HTMLElement>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const { mode, setMode } = useWorkMode();
  useShortcuts();
  useNumericHeaders(mainRef);
  return (
    <div className="flex min-h-screen flex-col">
      <Topbar onMenu={() => (typeof window !== "undefined" && window.innerWidth >= 768 ? setMode(mode === "standard" ? "wide" : "standard") : setMenuOpen((v) => !v))} />
      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <Sidebar pathname={pathname} menuOpen={menuOpen} collapsed={mode !== "standard"} />
        <main ref={mainRef} data-workmode={mode} className="min-w-0 flex-1 p-3 md:px-5 md:py-3">
          {children}
        </main>
      </div>
    </div>
  );
}
