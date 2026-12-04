import { z } from "zod";

// Les montants sont des chaînes décimales exactes émises par le backend :
// le frontend les affiche, il ne calcule aucun chiffre financier.
const dec = z.string();

export const orgSchema = z.object({
  id: z.string(),
  name: z.string(),
  company_name: z.string().nullable().optional(),
  status: z.string().optional().default("active"),
  chart_of_accounts: z.string().nullable(),
  default_currency: z.string().nullable(),
  created_at: z.string().nullable().optional(),
  updated_at: z.string().nullable().optional(),
});
export type Org = z.infer<typeof orgSchema>;

export const healthSchema = z.object({
  status: z.string(),
  mode: z.string(),
  multi_tenant_security: z.boolean(),
  llm_configured_url: z.string(),
  demo_mode: z.boolean().optional(),
  release: z.string().optional(),
});

export const stagedSchema = z.object({
  batch_id: z.string(),
  kind: z.enum(["journal", "trial_balance"]),
  original_name: z.string(),
  sha256: z.string(),
  size_bytes: z.number(),
  encoding: z.string().nullable(),
  delimiter: z.string().nullable(),
  columns: z.array(z.string()),
  row_count: z.number(),
  preview: z.array(z.record(z.string(), z.string())),
  suggested_mapping: z.record(z.string(), z.string()),
  required_fields: z.array(z.string()),
  optional_fields: z.array(z.string()),
  duplicate_of_batch: z.string().nullable().optional(),
});
export type Staged = z.infer<typeof stagedSchema>;

export const alertSchema = z.object({
  id: z.string(),
  kind: z.string(),
  severity: z.enum(["low", "medium", "high"]),
  description: z.string(),
  rule: z.string(),
  source_rows: z.array(z.number()),
  observed: z.record(z.string(), z.string()),
  status: z.string(),
  blocking: z.boolean(),
});

export const reportSchema = z.object({
  batch_id: z.string(),
  kind: z.enum(["journal", "trial_balance"]),
  total_rows: z.number(),
  valid_rows: z.number(),
  invalid_rows: z.number(),
  invalid_row_samples: z.array(
    z.object({
      source_row: z.number(),
      issues: z.array(z.object({ field: z.string(), message: z.string() })),
    }),
  ),
  missing_required: z.array(z.string()),
  alerts: z.array(alertSchema),
  checks_not_performed: z.array(z.string()),
  can_commit: z.boolean(),
  blocking_reasons: z.array(z.string()),
});
export type ImportReport = z.infer<typeof reportSchema>;

export const commitSchema = z.object({
  report: reportSchema,
  status: z.literal("committed"),
  imported_rows: z.number(),
  skipped_invalid_rows: z.number(),
  data_version: z.object({ id: z.string(), number: z.number(), fingerprint: z.string() }).partial().nullable().optional(),
  version_created: z.boolean().optional(),
});

export const batchSummarySchema = z.object({
  id: z.string(),
  kind: z.string(),
  status: z.string(),
  original_name: z.string(),
  created_at: z.string(),
  committed_at: z.string().nullable(),
  mode: z.string().optional().default("add"),
  periods: z.array(z.string()).optional().default([]),
  row_count: z.number().nullable().optional(),
  replaces_batch_id: z.string().nullable().optional(),
  superseded_by_batch_id: z.string().nullable().optional(),
  change_note: z.string().nullable().optional(),
  sha256: z.string().nullable().optional(),
});
export type BatchSummary = z.infer<typeof batchSummarySchema>;

export const metricSchema = z.object({
  code: z.string(),
  label: z.string(),
  value: dec.nullable(),
  unit: z.string(),
  period: z.string(),
  formula: z.string(),
  source_accounts: z.array(z.string()),
  source_batches: z.array(z.string()),
  source_row_count: z.number(),
  assumptions: z.array(z.string()),
  warnings: z.array(z.string()),
  status: z.enum(["computed", "insufficient_data"]),
  reason: z.string().nullable().optional(),
});
export type Metric = z.infer<typeof metricSchema>;

export const analysisSchema = z.object({
  organization_id: z.string(),
  source: z.enum(["journal", "trial_balance"]).nullable(),
  available_sources: z.array(z.string()),
  currency: z.string().nullable(),
  mapping_name: z.string().nullable(),
  mapping_disclaimer: z.string().nullable().optional(),
  periods: z.array(z.string()),
  metrics: z.array(metricSchema),
  series: z.array(
    z.object({
      period: z.string(),
      revenue: dec.nullable(),
      expenses: dec.nullable(),
      result: dec.nullable(),
    }),
  ),
  expense_breakdown: z.array(
    z.object({ key: z.string(), label: z.string(), amount: dec, share_pct: dec.nullable() }),
  ),
  top_accounts: z.array(
    z.object({
      account_code: z.string(),
      account_label: z.string().nullable(),
      kind: z.enum(["revenue", "expense"]),
      amount: dec,
    }),
  ),
  data_quality: z.object({
    batches: z.array(
      z.object({
        batch_id: z.string(),
        original_name: z.string(),
        kind: z.string(),
        row_count: z.number(),
      }),
    ),
    open_anomalies: z.record(z.string(), z.number()),
    notes: z.array(z.string()),
  }),
  no_data: z.boolean(),
  message: z.string().nullable().optional(),
});
export type Analysis = z.infer<typeof analysisSchema>;

export const comparisonSchema = z.object({
  period_a: z.string(),
  period_b: z.string(),
  currency: z.string().nullable(),
  deltas: z.array(
    z.object({
      name: z.string(),
      value_a: dec.nullable(),
      value_b: dec.nullable(),
      delta: dec.nullable(),
      delta_pct: dec.nullable(),
      reason: z.string().nullable().optional(),
    }),
  ),
  account_impacts: z.array(
    z.object({
      account_code: z.string(),
      account_label: z.string().nullable(),
      amount_a: dec,
      amount_b: dec,
      impact_on_result: dec,
    }),
  ),
  formula: z.string(),
});

export const anomalySchema = z.object({
  id: z.string(),
  batch_id: z.string(),
  kind: z.string(),
  severity: z.string(),
  description: z.string(),
  rule: z.string(),
  observed: z.record(z.string(), z.unknown()),
  source_rows: z.array(z.number()),
  status: z.string(),
});
export type Anomaly = z.infer<typeof anomalySchema>;

export const detectionSchema = z.object({
  batches_analyzed: z.number(),
  new_anomalies: z.number(),
  total_detected: z.number(),
});

export const sourceLineSchema = z.record(z.string(), z.unknown());

export const factSchema = z.object({
  id: z.string(),
  label: z.string(),
  value: z.string().nullable(),
  unit: z.string(),
  period: z.string().nullable().optional(),
  status: z.enum(["computed", "insufficient_data"]),
  note: z.string().nullable().optional(),
  source: z.string(),
  account_code: z.string().nullable().optional(),
  account_label: z.string().nullable().optional(),
});
export type Fact = z.infer<typeof factSchema>;

export const askResponseSchema = z.object({
  conversation_id: z.string(),
  question: z.string(),
  intent: z.string(),
  mode: z.enum(["llm", "deterministic"]),
  fallback_reason: z.string().nullable(),
  fallback_message: z.string().nullable(),
  answer: z.object({
    observations: z.array(z.object({ text: z.string(), fact_ids: z.array(z.string()) })),
    interpretations: z.array(z.string()),
    hypotheses: z.array(z.string()),
    checks: z.array(z.string()),
    sources: z.array(factSchema),
  }),
  limits: z.array(z.string()),
  tools_called: z.array(z.object({ name: z.string(), args: z.record(z.string(), z.unknown()) })),
  generated_at: z.string(),
  context: z.object({
    aggregate: z.string().nullable(),
    period_a: z.string().nullable(),
    period_b: z.string().nullable(),
    accounts: z.array(z.string()),
    follow_up: z.boolean(),
    invalidated: z.boolean(),
    open_questions: z.array(z.string()),
  }),
  cache_hit: z.boolean(),
  timings_ms: z.record(z.string(), z.number()),
  llm_server_timings: z.record(z.string(), z.number()).nullable(),
  data_version: z.object({ id: z.string(), number: z.number(), fingerprint: z.string() }).partial().nullable().optional(),
  run_id: z.string().nullable().optional(),
});
export type AskResponse = z.infer<typeof askResponseSchema>;

export const analysisReportSchema = z.object({
  id: z.string(),
  period: z.string(),
  ai_summary_included: z.boolean(),
  created_at: z.string(),
  ai_summary_note: z.string().nullable().optional(),
  data_version_number: z.number().nullable().optional(),
  stale: z.boolean().optional(),
});
export type AnalysisReportMeta = z.infer<typeof analysisReportSchema>;

export const aiStatusSchema = z.object({
  configured_url: z.string(),
  model: z.string(),
  reachable: z.boolean(),
  detail: z.string(),
});

// ---------- Investigations (enquête financière déterministe) ----------
export const rubriqueSchema = z.object({
  key: z.string(),
  label: z.string(),
  label_source: z.string(),
  amount_a: dec,
  amount_b: dec,
  delta: dec,
  share_of_change_pct: dec.nullable(),
  accounts: z.array(z.string()),
});
export const componentSchema = z.object({
  name: z.enum(["revenue", "expenses"]),
  label: z.string(),
  amount_a: dec,
  amount_b: dec,
  delta: dec,
  effect_on_result: dec,
  variation_pct: dec.nullable(),
});
export const investigationSchema = z.object({
  scope: z.object({ aggregate: z.enum(["expenses", "revenue", "result"]), period_a: z.string(), period_b: z.string() }),
  status: z.enum(["completed", "impossible"]),
  impossible_reason: z.string().nullable(),
  currency: z.string().nullable(),
  mapping_name: z.string().nullable(),
  mapping_disclaimer: z.string().nullable(),
  sign_convention: z.string(),
  variation_status: z.enum(["defined", "reference_zero", "period_without_movement", "not_comparable"]).nullable(),
  total_a: dec.nullable(),
  total_b: dec.nullable(),
  total_change: dec.nullable(),
  total_change_pct: dec.nullable(),
  diagnostics: z.array(
    z.object({ period: z.string(), state: z.string(), total: dec.nullable(), line_count: z.number(), notes: z.array(z.string()) }),
  ),
  contributions: z.array(
    z.object({
      account_code: z.string(),
      account_label: z.string().nullable(),
      amount_a: dec,
      amount_b: dec,
      delta: dec,
      share_of_change_pct: dec.nullable(),
      scope: z.enum(["both", "only_a", "only_b"]),
      effect: z.enum(["raises", "lowers", "none"]),
    }),
  ),
  other_accounts_change: dec,
  reconciliation: z
    .object({ total_change: dec, sum_of_contributions: dec, residual: dec, reconciled: z.boolean() })
    .nullable(),
  rubriques: z.array(rubriqueSchema).optional(),
  components: z.array(componentSchema).optional(),
  components_reconciled: z.boolean().nullable().optional(),
  evidence: z.array(
    z.object({
      account_code: z.string(),
      period: z.string(),
      line_count: z.number(),
      truncated: z.boolean(),
      total_effect: dec,
      matches_contribution: z.boolean(),
      lines: z.array(
        z.object({
          batch_id: z.string(),
          source_row: z.number(),
          entry_id: z.string().nullable(),
          entry_date: z.string().nullable(),
          account_label: z.string().nullable(),
          description: z.string().nullable(),
          debit: dec.nullable(),
          credit: dec.nullable(),
          effect: dec,
        }),
      ),
    }),
  ),
  findings: z.array(
    z.object({ id: z.string(), kind: z.string(), severity: z.enum(["info", "attention"]), text: z.string(), accounts: z.array(z.string()) }),
  ),
  hypotheses: z.array(z.object({ id: z.string(), text: z.string(), basis: z.string(), verification: z.string() })),
  missing_information: z.array(z.object({ id: z.string(), text: z.string() })),
  suggested_checks: z.array(z.string()),
  related_anomalies: z.array(
    z.object({ id: z.string(), kind: z.string(), severity: z.string(), description: z.string(), reason: z.string(), source_rows: z.array(z.number()) }),
  ),
  assumptions: z.array(z.string()),
  data_basis: z.array(z.object({ batch_id: z.string(), original_name: z.string(), sha256: z.string(), kind: z.string() })),
  generated_at: z.string(),
  data_version: z.object({ id: z.string(), number: z.number(), fingerprint: z.string() }).partial().nullable().optional(),
  run_id: z.string().nullable().optional(),
});
export type Investigation = z.infer<typeof investigationSchema>;

// ---------- Dossiers, versions de données, analyses enregistrées ----------
export const versionRefSchema = z.object({
  id: z.string(),
  number: z.number(),
  fingerprint: z.string(),
  created_at: z.string().optional(),
});
export type VersionRef = z.infer<typeof versionRefSchema>;

export const dataVersionSchema = z.object({
  id: z.string(),
  number: z.number(),
  fingerprint: z.string(),
  rules_version: z.string(),
  chart_of_accounts: z.string().nullable(),
  parent_version_id: z.string().nullable(),
  action: z.string(),
  change: z.record(z.string(), z.unknown()),
  batches: z.array(
    z.object({
      batch_id: z.string(),
      original_name: z.string(),
      sha256: z.string(),
      kind: z.string(),
      mode: z.string().optional(),
      periods: z.array(z.string()),
      row_count: z.number(),
    }),
  ),
  periods: z.array(z.string()),
  currencies: z.array(z.string()),
  created_at: z.string(),
  is_current: z.boolean(),
  reproducible: z.boolean(),
  missing_data: z.array(z.string()),
});
export type DataVersion = z.infer<typeof dataVersionSchema>;

export const RUN_STATUSES = ["current", "partially_impacted", "obsolete", "non_reproducible"] as const;
export const runSchema = z.object({
  id: z.string(),
  kind: z.string(),
  title: z.string(),
  params: z.record(z.string(), z.unknown()),
  created_at: z.string(),
  engine_version: z.string(),
  previous_run_id: z.string().nullable(),
  conversation_id: z.string().nullable(),
  data_version: versionRefSchema,
  status: z.enum(RUN_STATUSES),
  reason: z.string(),
  current_version: versionRefSchema,
  changed_imports: z.array(z.object({ batch_id: z.string(), original_name: z.string(), periods: z.array(z.string()) })),
});
export type Run = z.infer<typeof runSchema>;

export const dossierSchema = z.object({
  organization: orgSchema,
  current_version: dataVersionSchema.nullable(),
  periods: z.array(z.string()),
  currencies: z.array(z.string()),
  imports: z.array(batchSummarySchema),
  versions: z.array(dataVersionSchema),
  runs: z.array(runSchema),
  status_counts: z.record(z.string(), z.number()),
  needs_refresh: z.boolean(),
});
export type Dossier = z.infer<typeof dossierSchema>;

export const versionDiffSchema = z.object({
  from_version: versionRefSchema,
  to_version: versionRefSchema,
  added_imports: z.array(z.object({ batch_id: z.string(), original_name: z.string(), periods: z.array(z.string()), mode: z.string() })),
  removed_imports: z.array(z.object({ batch_id: z.string(), original_name: z.string(), periods: z.array(z.string()), mode: z.string() })),
  periods_added: z.array(z.string()),
  periods_removed: z.array(z.string()),
  rules_changed: z.boolean(),
  rules_changes: z.array(z.string()),
  identical: z.boolean(),
});
export type VersionDiff = z.infer<typeof versionDiffSchema>;

// ---------- Rapport éditable (Lot 5) ----------
const blockSchema = z.discriminatedUnion("type", [
  z.object({ type: z.literal("text"), text: z.string(), style: z.string() }),
  z.object({ type: z.literal("bullets"), items: z.array(z.string()) }),
  z.object({ type: z.literal("table"), header: z.array(z.string()), rows: z.array(z.array(z.string())), widths: z.array(z.number()) }),
  z.object({ type: z.literal("chart"), categories: z.array(z.string()), series: z.array(z.object({ name: z.string(), values: z.array(z.string()) })) }),
]);
export type ReportBlock = z.infer<typeof blockSchema>;

export const reportSectionSchema = z.object({
  key: z.string(),
  kind: z.string(),
  title: z.string(),
  origin: z.enum(["engine", "user"]),
  included: z.boolean(),
  required: z.boolean(),
  blocks: z.array(blockSchema),
  commentary: z.string(),
  run_id: z.string().nullable(),
});
export type ReportSection = z.infer<typeof reportSectionSchema>;

export const reportDraftSchema = z.object({
  id: z.string(),
  title: z.string(),
  status: z.enum(["draft", "finalized"]),
  revision: z.number(),
  data_version: z.object({ id: z.string(), number: z.number(), fingerprint: z.string() }).passthrough(),
  current_version: z.object({ id: z.string(), number: z.number(), fingerprint: z.string() }).passthrough().nullable(),
  stale: z.boolean(),
  sections: z.array(reportSectionSchema),
  params: z.record(z.string(), z.unknown()),
  previous_draft_id: z.string().nullable(),
  report_id: z.string().nullable(),
  finalized_at: z.string().nullable(),
  stale_at_finalization: z.boolean(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type ReportDraft = z.infer<typeof reportDraftSchema>;

// ---------- Diagnostic financier (Phase 8, tranche performance) ----------
export const DIM_STATUSES = ["favorable", "watch", "degradation", "insufficient", "not_evaluated"] as const;
const contributionSchema = z.object({
  account_code: z.string(),
  account_label: z.string().nullable(),
  amount_a: dec,
  amount_b: dec,
  delta: dec,
  share_of_change_pct: dec.nullable(),
  scope: z.enum(["both", "only_a", "only_b"]),
});
const measureDeltaSchema = z.object({
  name: z.enum(["revenue", "expenses", "result"]),
  label: z.string(),
  value_a: dec.nullable(),
  value_b: dec.nullable(),
  delta: dec.nullable(),
  pct: dec.nullable(),
  status: z.enum(["defined", "reference_zero", "period_without_movement", "insufficient_data"]),
  adverse: z.boolean().nullable(),
  notable: z.boolean(),
  reason: z.string().nullable().optional(),
});
const balanceIndicatorSchema = z.object({
  code: z.string(),
  dimension: z.string(),
  label: z.string(),
  value: dec.nullable(),
  unit: z.string(),
  formula: z.string(),
  status: z.enum(["computed", "insufficient_data"]),
  reason: z.string().nullable().optional(),
});
const fundsFlowSchema = z.object({
  period_a: z.string(),
  period_b: z.string(),
  consecutive: z.boolean(),
  lines: z.array(
    z.object({
      key: z.string(), label: z.string(), group: z.string(), value_a: dec, value_b: dec, delta: dec,
      kind: z.enum(["use", "resource", "neutral"]), amount: dec,
    }),
  ),
  total_uses: dec.nullable(),
  total_resources: dec.nullable(),
  reconciled: z.boolean().nullable(),
  shares_a: z.record(z.string(), dec).nullable(),
  shares_b: z.record(z.string(), dec).nullable(),
  notes: z.array(z.string()),
  limits: z.string(),
});
const balanceSectionSchema = z.object({
  status: z.enum(["not_provided", "incomplete", "declared"]),
  classification: z.record(z.string(), z.unknown()).nullable().optional(),
  classification_fingerprint: z.string().nullable().optional(),
  missing_categories: z.array(z.string()),
  funds: z.array(fundsFlowSchema).default([]),
  periods: z.array(
    z.object({
      period: z.string(),
      usable: z.boolean(),
      reasons: z.array(z.string()),
      indicators: z.array(balanceIndicatorSchema),
      identity_gap: dec.nullable().optional(),
      unclassified: z.array(z.object({ account_code: z.string(), account_label: z.string().nullable(), balance: dec })),
      sign_warnings: z.array(z.string()),
      assumptions: z.array(z.string()),
    }),
  ),
  notes: z.array(z.string()),
});
export const diagnosticSchema = z.object({
  scope: z.object({ periods: z.array(z.string()).nullable().optional(), rupture_threshold_pct: dec }).passthrough(),
  status: z.enum(["completed", "impossible"]),
  impossible_reason: z.string().nullable(),
  currency: z.string().nullable(),
  mapping_disclaimer: z.string().nullable(),
  global_statement: z.string(),
  comparability: z
    .object({ granularity: z.string(), periods: z.array(z.string()), gaps: z.array(z.string()), equivalent_periods_available: z.boolean(), notes: z.array(z.string()) })
    .nullable(),
  readings: z.array(
    z.object({ period: z.string(), state: z.enum(["ok", "no_movement", "incomplete"]), line_count: z.number(), revenue: dec.nullable(), expenses: dec.nullable(), result: dec.nullable(), notes: z.array(z.string()) }),
  ),
  facts: z.array(z.object({ id: z.string(), label: z.string(), period: z.string(), value: dec.nullable(), unit: z.string(), formula: z.string(), status: z.string(), reason: z.string().nullable() })),
  balance: balanceSectionSchema.nullable().optional(),
  steps: z.array(
    z.object({
      id: z.string(),
      kind: z.enum(["sequential", "year_over_year"]),
      period_a: z.string(),
      period_b: z.string(),
      consecutive: z.boolean(),
      measures: z.array(measureDeltaSchema),
      components: z.array(componentSchema),
      components_reconciled: z.boolean().nullable(),
      contributions: z.array(contributionSchema),
      reconciliation: z.object({ total_change: dec, sum_of_contributions: dec, residual: dec, reconciled: z.boolean() }).nullable(),
      rubriques: z.array(rubriqueSchema),
      revenue_up_result_down: z.boolean(),
    }),
  ),
  dimensions: z.array(
    z.object({
      key: z.string(),
      label: z.string(),
      status: z.enum(DIM_STATUSES),
      status_label: z.string(),
      status_basis: z.array(z.string()),
      missing: z.array(z.string()),
      certainty: z.object({ level: z.enum(["limited", "moderate", "insufficient"]), justification: z.array(z.string()) }),
    }),
  ),
  findings: z.array(z.object({ id: z.string(), dimension: z.string(), kind: z.string(), severity: z.enum(["info", "attention"]), text: z.string() })),
  hypotheses: z.array(z.object({ id: z.string(), text: z.string(), basis: z.string(), verification: z.string() })),
  missing_information: z.array(z.object({ id: z.string(), text: z.string() })),
  suggested_checks: z.array(z.string()),
  not_computable: z.array(z.object({ code: z.string(), label: z.string(), reason: z.string(), prerequisite: z.string() })),
  thresholds: z.record(z.string(), z.unknown()),
  data_basis: z.array(z.object({ batch_id: z.string(), original_name: z.string(), sha256: z.string(), kind: z.string() })),
  generated_at: z.string(),
  data_version: z.object({ id: z.string(), number: z.number(), fingerprint: z.string() }).partial().nullable().optional(),
  run_id: z.string().nullable().optional(),
});
export type Diagnostic = z.infer<typeof diagnosticSchema>;

export const noteSchema = z.object({ id: z.string(), run_id: z.string(), data_version_id: z.string(), text: z.string(), created_at: z.string() });
export type AnalysisNote = z.infer<typeof noteSchema>;

// ---------- Classification explicite du bilan ----------
export const classificationSchema = z.object({
  classification: z.record(z.string(), z.unknown()).nullable(),
  declared_at: z.string().nullable(),
  missing: z.array(z.string()),
  categories: z.record(z.string(), z.object({ label: z.string(), side: z.string(), help: z.string() })),
  fingerprint: z.string().nullable(),
  disclaimer: z.string(),
});
export type ClassificationState = z.infer<typeof classificationSchema>;
export const suggestionSchema = z.object({ note: z.string(), categories: z.record(z.string(), z.array(z.string())) });

// ---------- Module d'audit ----------
export const auditEngagementSchema = z.object({
  id: z.string(), title: z.string(), date_from: z.string(), date_to: z.string(), currency: z.string(),
  materiality: z.string(), materiality_basis: z.string(), created_by: z.string(), status: z.string(),
  closed_by: z.string().nullable(), closed_at: z.string().nullable(), created_at: z.string(), disclaimer: z.string(),
  performance_materiality: z.string().nullable().optional(), trivial_threshold: z.string().nullable().optional(),
  conclusion: z.string().nullable().optional(), planned: z.boolean().optional(),
});
export type AuditEngagement = z.infer<typeof auditEngagementSchema>;
export const auditTestInfoSchema = z.object({ code: z.string(), label: z.string(), objective: z.string(), formula: z.string() });
export const auditReviewSchema = z.object({
  id: z.string(), item_ref: z.string().nullable(), status: z.string(), text: z.string(), reviewer: z.string(),
  data_version_id: z.string(), created_at: z.string(),
});
export const auditWorkpaperSchema = z.object({
  id: z.string(), kind: z.string(), code: z.string(), title: z.string(), created_by: z.string(), created_at: z.string(),
  data_version_id: z.string(), stale: z.boolean(), conclusion: z.string().nullable(),
  result: z.record(z.string(), z.unknown()), reviews: z.array(auditReviewSchema),
  // état face à la version courante des données : current | superseded | impacted | unaffected
  impact: z.object({ state: z.string(), reasons: z.array(z.string()), superseded_by: z.string().nullable() }).nullable().optional(),
});
export type AuditWorkpaper = z.infer<typeof auditWorkpaperSchema>;
