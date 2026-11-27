"use client";

import { useState } from "react";
import { OrgGate } from "@/components/org-gate";
import { PageHeader } from "@/components/ui/card";
import type { Staged } from "@/lib/schemas";
import { ImportHistory } from "./import-history";
import { MappingForm, type ValidatedImport } from "./mapping-form";
import { ReportView } from "./report-view";
import { UploadForm } from "./upload-form";

export function ImportWizard() {
  const [staged, setStaged] = useState<Staged | null>(null);
  const [validated, setValidated] = useState<ValidatedImport | null>(null);
  const reset = () => {
    setStaged(null);
    setValidated(null);
  };
  return (
    <div className="space-y-4">
      <PageHeader
        title="Imports"
        subtitle="Journal ou balance au format CSV/XLSX : correspondance des colonnes, validation, puis import après votre accord."
      />
      <OrgGate>
        {(org) => (
          <>
            {!staged && <UploadForm orgId={org.id} onStaged={setStaged} />}
            {staged && !validated && (
              <MappingForm
                key={staged.batch_id}
                orgId={org.id}
                staged={staged}
                orgCurrency={org.default_currency}
                onValidated={setValidated}
                onCancel={reset}
              />
            )}
            {staged && validated && (
              <ReportView
                orgId={org.id}
                staged={staged}
                validated={validated}
                onBack={() => setValidated(null)}
                onReset={reset}
              />
            )}
            <ImportHistory orgId={org.id} />
          </>
        )}
      </OrgGate>
    </div>
  );
}
