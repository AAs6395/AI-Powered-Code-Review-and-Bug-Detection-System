import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Lock, ShieldAlert } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Card, MethodBadge, SeverityBadge } from "../components/ui/primitives";
import { api } from "../lib/api";

export function SecurityPage() {
  const { id = "" } = useParams();
  const [findings, setFindings] = useState<any[]>([]);

  useEffect(() => {
    api.get(`/api/analysis/repositories/${id}/security`).then((res) => setFindings(res.data));
  }, [id]);

  return (
    <AppLayout>
      <div className="max-w-6xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2">
              <ShieldAlert className="h-6 w-6 text-red-400" />
              Security Analysis Dashboard
            </h1>
            <p className="text-sm text-muted-foreground">
              OWASP &amp; CWE weaknesses detected via Bandit, Semgrep rules, and Secret Redactor.
            </p>
          </div>
          <div className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs text-emerald-400">
            <Lock className="h-3.5 w-3.5" />
            Secret Redaction Active
          </div>
        </div>

        {findings.length === 0 ? (
          <Card className="p-8 text-center text-sm text-muted-foreground">
            No security findings recorded for this repository yet. Run a review in Review Workspace.
          </Card>
        ) : (
          <div className="space-y-3">
            {findings.map((f) => (
              <Card key={f.id} className="p-4 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <SeverityBadge severity={f.severity} />
                    <MethodBadge method={f.detection_method} tool={f.tool_name} />
                    {f.cwe_id && (
                      <span className="rounded bg-red-500/10 px-2 py-0.5 text-xs text-red-400 font-mono">
                        {f.cwe_id}
                      </span>
                    )}
                    {f.is_secret_leak && (
                      <span className="rounded bg-amber-500/15 px-2 py-0.5 text-xs text-amber-400">
                        Secret Redacted
                      </span>
                    )}
                  </div>
                  <span className="text-xs text-muted-foreground">{f.owasp_category}</span>
                </div>

                <div className="font-semibold text-base">{f.title}</div>
                <div className="font-mono text-xs text-muted-foreground">
                  {f.file_path}:{f.line_number}
                </div>
                {f.redacted_snippet && (
                  <pre className="rounded-lg bg-muted p-2.5 text-xs overflow-x-auto">
                    {f.redacted_snippet}
                  </pre>
                )}
                <p className="text-xs text-muted-foreground">
                  <span className="font-semibold text-foreground">Remediation: </span>
                  {f.remediation}
                </p>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppLayout>
  );
}
