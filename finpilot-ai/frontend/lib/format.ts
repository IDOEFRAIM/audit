// Mise en forme uniquement : aucune opération financière n'est faite ici.

export const INSUFFICIENT = "Données insuffisantes";

export function formatNumber(value: string | null, maxFraction = 2): string {
  if (value === null) return INSUFFICIENT;
  const n = Number(value);
  if (!Number.isFinite(n)) return INSUFFICIENT;
  return new Intl.NumberFormat("fr-FR", { maximumFractionDigits: maxFraction }).format(n);
}

export function formatMetric(value: string | null, unit: string): string {
  if (value === null) return INSUFFICIENT;
  if (unit === "%") return `${formatNumber(value)} %`;
  if (unit === "ratio") return formatNumber(value);
  return `${formatNumber(value, 0)} ${unit}`;
}

export function toChartNumber(value: string | null): number | null {
  // Valeur d'affichage pour les graphiques uniquement (précision d'affichage, pas de calcul).
  return value === null ? null : Number(value);
}

export const SEVERITY_LABEL: Record<string, string> = {
  high: "Élevée",
  medium: "Moyenne",
  low: "Faible",
};

export const KIND_LABEL: Record<string, string> = {
  unbalanced_entry: "Écriture déséquilibrée",
  potential_duplicate: "Doublon potentiel",
  negative_amount: "Montant négatif",
  debit_and_credit: "Débit et crédit simultanés",
  inconsistent_period: "Période incohérente",
  mixed_currency: "Devises mixtes",
  unbalanced_trial_balance: "Balance déséquilibrée",
  total_mismatch: "Écart de totaux",
  atypical_amount: "Montant atypique",
  period_variation: "Variation entre périodes",
  unusual_date: "Date inhabituelle",
  unexpected_movement: "Mouvement inattendu",
};

export const STATUS_LABEL: Record<string, string> = {
  open: "À traiter",
  reviewed: "Examinée",
  dismissed: "Écartée",
};

export const FIELD_LABEL: Record<string, string> = {
  entry_id: "N° de pièce",
  entry_date: "Date",
  account_code: "Compte",
  account_label: "Libellé du compte",
  description: "Libellé",
  debit: "Débit",
  credit: "Crédit",
  currency: "Devise",
  journal_code: "Journal",
  opening_debit: "Ouverture débit",
  opening_credit: "Ouverture crédit",
  movement_debit: "Mouvement débit",
  movement_credit: "Mouvement crédit",
  closing_debit: "Solde débiteur",
  closing_credit: "Solde créditeur",
  period: "Période",
};
