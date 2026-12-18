import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, FileCode, FolderGit2, Plus, ShieldAlert, Sparkles } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Button, Card } from "../components/ui/primitives";
import { api, RepositoryItem } from "../lib/api";

export function DashboardPage() {
  const [overview, setOverview] = useState<any>(null);
  const [repos, setRepos] = useState<RepositoryItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([api.get("/api/analytics/overview"), api.get<RepositoryItem[]>("/api/repositories")])
      .then(([ovRes, repoRes]) => {
        setOverview(ovRes.data);
        setRepos(repoRes.data);
        if (repoRes.data.length > 0 && !localStorage.getItem("codeguard_active_repo_id")) {
          localStorage.setItem("codeguard_active_repo_id", String(repoRes.data[0].id));
        }
      })
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppLayout>
      <div className="space-y-6 max-w-7xl mx-auto">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold">Developer Dashboard</h1>
            <p className="text-sm text-muted-foreground">
              Repository portfolio, static + AI findings, and quality telemetry.
            </p>
          </div>
          <Link to="/import">
            <Button>
              <Plus className="h-4 w-4" />
              Import Repository
            </Button>
          </Link>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Card className="p-5">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Repositories</span>
              <FolderGit2 className="h-4 w-4 text-primary" />
            </div>
            <div className="text-2xl font-bold mt-2">{overview?.total_repositories ?? 0}</div>
            <div className="text-xs text-muted-foreground mt-1">
              {overview?.total_files ?? 0} indexed files
            </div>
          </Card>

          <Card className="p-5">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Lines of Code</span>
              <FileCode className="h-4 w-4 text-primary" />
            </div>
            <div className="text-2xl font-bold mt-2">{overview?.total_loc ?? 0}</div>
            <div className="text-xs text-muted-foreground mt-1">AST &amp; Tree-sitter parsed</div>
          </Card>

          <Card className="p-5">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Open Issues</span>
              <AlertTriangle className="h-4 w-4 text-amber-400" />
            </div>
            <div className="text-2xl font-bold mt-2">{overview?.total_issues ?? 0}</div>
            <div className="text-xs text-muted-foreground mt-1">
              {overview?.total_security_findings ?? 0} security findings
            </div>
          </Card>

          <Card className="p-5">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Avg Quality Score</span>
              <ShieldAlert className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="text-2xl font-bold mt-2">{overview?.avg_quality_score ?? 100}/100</div>
            <div className="text-[11px] text-muted-foreground mt-1">Internal project metric</div>
          </Card>
        </div>

        <Card className="p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-base">Imported Repositories</h2>
            <span className="text-xs text-muted-foreground">{repos.length} total</span>
          </div>

          {loading ? (
            <div className="text-sm text-muted-foreground">Loading repositories...</div>
          ) : repos.length === 0 ? (
            <div className="text-center py-10 space-y-3">
              <p className="text-sm text-muted-foreground">
                No repositories imported yet. Connect a GitHub repo or upload a ZIP archive.
              </p>
              <Link to="/import">
                <Button>Import First Repository</Button>
              </Link>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {repos.map((r) => (
                <Card key={r.id} className="p-4 flex flex-col justify-between gap-3 bg-background/50">
                  <div>
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-sm">{r.full_name}</span>
                      <span className="text-xs rounded-md bg-muted px-2 py-0.5">{r.source_type}</span>
                    </div>
                    <p className="text-xs text-muted-foreground mt-1">
                      {r.description || "No description"}
                    </p>
                    <div className="flex gap-4 text-xs text-muted-foreground mt-2">
                      <span>Branch: {r.selected_branch}</span>
                      <span>{r.file_count} files</span>
                      <span>{r.total_loc} LOC</span>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <Link
                      to={`/repositories/${r.id}/review`}
                      onClick={() => localStorage.setItem("codeguard_active_repo_id", String(r.id))}
                    >
                      <Button size="sm">
                        <Sparkles className="h-3.5 w-3.5" />
                        Review Workspace
                      </Button>
                    </Link>
                    <Link
                      to={`/repositories/${r.id}/chat`}
                      onClick={() => localStorage.setItem("codeguard_active_repo_id", String(r.id))}
                    >
                      <Button size="sm" variant="outline">
                        AI Chat
                      </Button>
                    </Link>
                    <Link
                      to={`/repositories/${r.id}/analytics`}
                      onClick={() => localStorage.setItem("codeguard_active_repo_id", String(r.id))}
                    >
                      <Button size="sm" variant="outline">
                        Analytics
                      </Button>
                    </Link>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </Card>
      </div>
    </AppLayout>
  );
}
