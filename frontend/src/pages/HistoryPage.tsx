import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { History } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Card } from "../components/ui/primitives";
import { api, ReviewSessionItem } from "../lib/api";

export function HistoryPage() {
  const [sessions, setSessions] = useState<ReviewSessionItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);

  useEffect(() => {
    Promise.all([
      api.get<ReviewSessionItem[]>("/api/analysis/sessions/all"),
      api.get("/api/analytics/audit-logs"),
    ]).then(([sRes, aRes]) => {
      setSessions(sRes.data);
      setAuditLogs(aRes.data);
    });
  }, []);

  return (
    <AppLayout>
      <div className="max-w-6xl mx-auto space-y-6">
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <History className="h-6 w-6 text-primary" />
          Review History &amp; Security Audit Trail
        </h1>

        <Card className="p-5 space-y-3">
          <h2 className="font-semibold text-base">Completed Review Sessions</h2>
          {sessions.length === 0 ? (
            <p className="text-sm text-muted-foreground">No review sessions yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-muted-foreground">
                    <th className="py-2">Session</th>
                    <th className="py-2">Repo ID</th>
                    <th className="py-2">Branch</th>
                    <th className="py-2">Provider</th>
                    <th className="py-2">Score</th>
                    <th className="py-2">Issues</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {sessions.map((s) => (
                    <tr key={s.id} className="border-b border-border/50">
                      <td className="py-2.5 font-mono">#{s.id}</td>
                      <td className="py-2.5">Repo #{s.repository_id}</td>
                      <td className="py-2.5">{s.branch_name}</td>
                      <td className="py-2.5">{s.llm_provider}</td>
                      <td className="py-2.5 font-semibold">{s.quality_score}/100</td>
                      <td className="py-2.5">{s.total_issues}</td>
                      <td className="py-2.5">
                        <Link
                          to={`/repositories/${s.repository_id}/review`}
                          className="text-primary hover:underline text-xs"
                        >
                          Open Workspace
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="p-5 space-y-3">
          <h2 className="font-semibold text-base">Recent Audit Events</h2>
          <div className="space-y-2 text-xs">
            {auditLogs.map((l) => (
              <div key={l.id} className="flex items-center justify-between border-b border-border/40 py-2">
                <span className="font-mono font-semibold">{l.action}</span>
                <span className="text-muted-foreground">
                  {l.resource_type} {l.resource_id ? `#${l.resource_id}` : ""}
                </span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </AppLayout>
  );
}
