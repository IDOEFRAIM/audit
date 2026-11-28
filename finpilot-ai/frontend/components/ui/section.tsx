"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { Embedded } from "@/components/ui/card";

/**
 * Section repliable d'un écran composé : le titre est celui du résumé ; la vue intégrée garde son contenu mais
 * pas son titre. S'ouvre aussi quand l'adresse se termine par #id (anciennes adresses redirigées).
 */
export function Section({ id, title, defaultOpen = true, children }: { id: string; title: string; defaultOpen?: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (window.location.hash === `#${id}` && ref.current) {
      ref.current.open = true;
      ref.current.scrollIntoView();
    }
  }, [id]);
  return (
    <details id={id} ref={ref} open={defaultOpen} className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <summary className="cursor-pointer select-none px-4 py-3 text-sm font-semibold">{title}</summary>
      <div className="px-4 pb-4">
        <Embedded>{children}</Embedded>
      </div>
    </details>
  );
}
