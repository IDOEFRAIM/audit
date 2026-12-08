import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * Modèles de pages réutilisables, pour les étapes IV à VII. Ce sont des MISES EN PAGE à emplacements : aucune donnée, aucune règle métier.
 * Tous partagent le même ordre vertical : barre d'outils (filtres à gauche, actions à droite) → chiffres descriptifs → surface de travail.
 * Le titre de page et la navigation viennent du cadre commun ; un modèle ne les répète jamais.
 */

/** Barre d'outils : filtres et recherche à gauche, actions à droite (une seule action principale). */
export function Toolbar({ filters, actions }: { filters?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex flex-wrap items-center gap-2">{filters}</div>
      <div className="flex flex-wrap items-center gap-2">{actions}</div>
    </div>
  );
}

/** Surface encadrée avec en-tête de 32 px : la seule « boîte » du produit. */
export function Surface({ title, aside, children, className }: { title?: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn("flex min-w-0 flex-col rounded-md border border-slate-200 bg-white", className)} aria-label={title}>
      {title && (
        <div className="flex h-8 items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3">
          <h3 className="truncate text-xs font-semibold text-slate-700">{title}</h3>
          {aside && <div className="text-xs text-slate-500">{aside}</div>}
        </div>
      )}
      <div className="min-w-0 flex-1">{children}</div>
    </section>
  );
}

/** Volumes comptables et feuilles de travail : outils, chiffres, grille pleine largeur, détail facultatif à droite. */
export function GridTemplate({ toolbar, figures, grid, detail, footnote }: { toolbar: ReactNode; figures?: ReactNode; grid: ReactNode; detail?: ReactNode; footnote?: ReactNode }) {
  return (
    <div className="space-y-2">
      {toolbar}
      {figures}
      <div className={detail ? "grid gap-3 xl:grid-cols-[minmax(0,1fr)_21rem]" : ""}>
        <div className="min-w-0">{grid}</div>
        {detail}
      </div>
      {footnote && <p className="text-xs text-slate-500">{footnote}</p>}
    </div>
  );
}

/** Rapprochement : deux sources côte à côte, les écarts en dessous sur toute la largeur. */
export function ReconciliationTemplate({ toolbar, figures, left, right, differences }: { toolbar: ReactNode; figures: ReactNode; left: ReactNode; right: ReactNode; differences: ReactNode }) {
  return (
    <div className="space-y-2">
      {toolbar}
      {figures}
      <div className="grid gap-3 lg:grid-cols-2">{left}{right}</div>
      {differences}
    </div>
  );
}

/** Analyses financières et visualisations : filtres, chiffres, graphique, puis TOUJOURS le tableau des valeurs. */
export function AnalysisTemplate({ toolbar, figures, chart, table }: { toolbar: ReactNode; figures: ReactNode; chart: ReactNode; table: ReactNode }) {
  return (
    <div className="space-y-2">
      {toolbar}
      {figures}
      <div className="grid gap-3 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">{chart}{table}</div>
    </div>
  );
}

/** Rédaction : plan à gauche, texte au centre (largeur de lecture limitée), sources et preuves à droite. */
export function EditorTemplate({ toolbar, outline, document, context }: { toolbar: ReactNode; outline: ReactNode; document: ReactNode; context: ReactNode }) {
  return (
    <div className="space-y-2">
      {toolbar}
      <div className="grid gap-3 lg:grid-cols-[13rem_minmax(0,1fr)] xl:grid-cols-[13rem_minmax(0,1fr)_18rem]">
        {outline}
        <div className="min-w-0">{document}</div>
        {context}
      </div>
    </div>
  );
}

/** Rapport professionnel : états explicites au-dessus, aperçu fidèle du document, informations de version à droite. */
export function ReportTemplate({ states, preview, side }: { states: ReactNode; preview: ReactNode; side: ReactNode }) {
  return (
    <div className="space-y-2">
      {states}
      <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_18rem]">{preview}{side}</div>
    </div>
  );
}
