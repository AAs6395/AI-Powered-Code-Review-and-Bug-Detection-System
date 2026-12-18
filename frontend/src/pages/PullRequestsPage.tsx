import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Check, GitPullRequest } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Button, Card, SeverityBadge } from "../components/ui/primitives";
import { api } from "../lib/api";

export function PullRequestsPage() {
  const { id = "" } = useParams();
  const [data, setData] = useState<any>({ live_pull_requests: [], analyzed_reviews: [] });
  const [prNumber, setPrNumber] = useState("1");
  const [prTitle, setPrTitle] = useState("Feature Pull Request");
  const [diffText, setDiffText] = useState("");
  const [loading, setLoading] = useState(false);

  const load = () => {
    api.get(`/api/github/repositories/${id}/pull-requests`).then((res) => setData(res.data));
  };

  useEffect(() => {
    load();
  }, [id]);

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      await api.post(`/api/github/repositories/${id}/pull-requests/analyze`, {
        pr_number: Number(prNumber) || 1,
        pr_title: prTitle,
        head_branch: "feature",
        base_branch: "main",
        diff_text: diffText || undefined,
      });
      load();
    } finally {
      setLoading(false);
    }
  };

  const approveReview = async (reviewId: number, postToGithub: boolean) => {
    await api.post(`/api/github/repositories/${id}/pull-requests/${reviewId}/approve`, {
      approved: true,
      post_to_github: postToGithub,
    });
    load();
  };

  return (
    <AppLayout>
      <div className="max-w-6xl mx-auto space-y-6">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <GitPullRequest className="h-6 w-6 text-primary" />
            Pull Request Review &amp; GitHub Sync
          </h1>
          <p className="text-sm text-muted-foreground">
            Analyze GitHub PRs or unified diffs. Posting comments to GitHub requires explicit human approval.
          </p>
        </div>

        <Card className="p-5">
          <form onSubmit={handleAnalyze} className="space-y-3">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium mb-1">PR Number</label>
                <input
                  type="number"
                  min={1}
                  value={prNumber}
                  onChange={(e) => setPrNumber(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">PR Title</label>
                <input
                  value={prTitle}
                  onChange={(e) => setPrTitle(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">
                Optional Patch / Diff Text (leave empty for live GitHub PR diff)
              </label>
              <textarea
                rows={4}
                value={diffText}
                onChange={(e) => setDiffText(e.target.value)}
                placeholder="+const result = eval(req.body.expr);"
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-xs font-mono"
              />
            </div>
            <Button type="submit" disabled={loading}>
              {loading ? "Analyzing PR..." : "Analyze Pull Request"}
            </Button>
          </form>
        </Card>

        <div className="space-y-4">
          {data.analyzed_reviews?.map((rev: any) => (
            <Card key={rev.id} className="p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-base">
                    PR #{rev.pr_number}: {rev.pr_title}
                  </div>
                  <div className="text-xs text-muted-foreground">
                    Status: <span className="font-semibold">{rev.status}</span>
                  </div>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" onClick={() => approveReview(rev.id, false)}>
                    <Check className="h-3.5 w-3.5" /> Approve Locally
                  </Button>
                  <Button size="sm" onClick={() => approveReview(rev.id, true)}>
                    Approve &amp; Post to GitHub
                  </Button>
                </div>
              </div>
              <p className="text-sm text-muted-foreground">{rev.summary}</p>
              <div className="space-y-2">
                {rev.suggestions?.map((s: any, idx: number) => (
                  <div key={idx} className="rounded-lg border border-border p-3 text-xs space-y-1">
                    <div className="flex items-center gap-2">
                      <SeverityBadge severity={s.severity} />
                      <span className="font-mono">
                        {s.file_path}:{s.line}
                      </span>
                    </div>
                    <div className="font-semibold">{s.title}</div>
                    <div className="text-muted-foreground">{s.recommendation}</div>
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      </div>
    </AppLayout>
  );
}
