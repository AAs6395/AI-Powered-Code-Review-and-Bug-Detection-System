import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { AppLayout } from "../components/Layout";
import { Button, Card, MethodBadge, SeverityBadge } from "../components/ui/primitives";
import { api, CodeIssueItem } from "../lib/api";

export function IssuesPage() {
  const { id = "" } = useParams();
  const [issues, setIssues] = useState<CodeIssueItem[]>([]);
  const [severity, setSeverity] = useState("");
  const [method, setMethod] = useState("");

  const load = () => {
    api
      .get<CodeIssueItem[]>(`/api/analysis/repositories/${id}/issues`, {
        params: {
          severity: severity || undefined,
          detection_method: method || undefined,
        },
      })
      .then((res) => setIssues(res.data));
  };

  useEffect(() => {
    load();
  }, [id, severity, method]);

  const setStatus = async (issueId: number, status: "open" | "resolved" | "ignored") => {
    const res = await api.patch<CodeIssueItem>(
      `/api/analysis/repositories/${id}/issues/${issueId}`,
      { status }
    );
    setIssues((prev) => prev.map((i) => (i.id === issueId ? res.data : i)));
  };

  return (
    <AppLayout>
      <div className="max-w-6xl mx-auto space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold">Bug &amp; Issue Management</h1>
            <p className="text-sm text-muted-foreground">
              Filter confirmed static analysis issues and verified AI review findings.
            </p>
          </div>
          <div className="flex gap-2">
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
            >
              <option value="">All Severities</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
              <option value="Informational">Informational</option>
            </select>
            <select
              value={method}
              onChange={(e) => setMethod(e.target.value)}
              className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
            >
              <option value="">All Methods</option>
              <option value="static_analysis">Static Analysis Only</option>
              <option value="ai_review">AI Review Only</option>
            </select>
          </div>
        </div>

        <div className="space-y-3">
          {issues.map((iss) => (
            <Card key={iss.id} className="p-4 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <SeverityBadge severity={iss.severity} />
                  <MethodBadge method={iss.detection_method} tool={iss.tool_name} />
                  <span className="text-xs rounded bg-muted px-2 py-0.5">{iss.category}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs uppercase font-semibold text-muted-foreground">
                    {iss.status}
                  </span>
                  {iss.status !== "resolved" && (
                    <Button size="sm" variant="outline" onClick={() => setStatus(iss.id, "resolved")}>
                      Mark Resolved
                    </Button>
                  )}
                  {iss.status !== "ignored" && (
                    <Button size="sm" variant="ghost" onClick={() => setStatus(iss.id, "ignored")}>
                      Ignore
                    </Button>
                  )}
                </div>
              </div>
              <div className="font-semibold text-base">{iss.title}</div>
              <div className="font-mono text-xs text-muted-foreground">
                {iss.file_path}:{iss.line_number}–{iss.end_line}
              </div>
              <p className="text-sm text-muted-foreground">{iss.description}</p>
              <p className="text-xs bg-muted/50 rounded-lg p-2.5">
                <span className="font-semibold">Recommended Solution: </span>
                {iss.recommended_solution}
              </p>
            </Card>
          ))}
        </div>
      </div>
    </AppLayout>
  );
}
