import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, FlaskConical } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Button, Card } from "../components/ui/primitives";
import { api } from "../lib/api";

export function AnalyticsPage() {
  const { id = "" } = useParams();
  const [analytics, setAnalytics] = useState<any>(null);
  const [evalRes, setEvalRes] = useState<any>(null);
  const [runningEval, setRunningEval] = useState(false);

  useEffect(() => {
    api.get(`/api/analytics/repositories/${id}`).then((res) => setAnalytics(res.data));
    api.get("/api/evaluation/results").then((res) => {
      if (res.data.length > 0) setEvalRes(res.data[0]);
    });
  }, [id]);

  const downloadJson = async () => {
    const res = await api.get(`/api/analytics/repositories/${id}/export/json`);
    const blob = new Blob([JSON.stringify(res.data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `codeguard-report-${id}.json`;
    a.click();
  };

  const downloadPdf = async () => {
    const res = await api.get(`/api/analytics/repositories/${id}/export/pdf`, {
      responseType: "blob",
    });
    const url = URL.createObjectURL(res.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = `codeguard-report-${id}.pdf`;
    a.click();
  };

  const runBenchmarkEval = async () => {
    setRunningEval(true);
    try {
      const res = await api.post("/api/evaluation/run?llm_provider=local_heuristic");
      setEvalRes(res.data);
    } finally {
      setRunningEval(false);
    }
  };

  const severityData = analytics
    ? Object.entries(analytics.issues_by_severity).map(([name, count]) => ({ name, count }))
    : [];

  return (
    <AppLayout>
      <div className="max-w-7xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold">Code Quality Analytics &amp; Evaluation</h1>
            <p className="text-xs text-muted-foreground">
              {analytics?.quality_score_details?.disclaimer}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={downloadJson}>
              <Download className="h-4 w-4" /> Export JSON
            </Button>
            <Button variant="outline" size="sm" onClick={downloadPdf}>
              <Download className="h-4 w-4" /> Export PDF
            </Button>
            <Button size="sm" onClick={runBenchmarkEval} disabled={runningEval}>
              <FlaskConical className="h-4 w-4" />
              {runningEval ? "Evaluating..." : "Run Controlled Benchmark"}
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
          <Card className="p-4">
            <div className="text-xs text-muted-foreground">Quality Score</div>
            <div className="text-2xl font-bold mt-1">{analytics?.quality_score ?? 100}/100</div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-muted-foreground">Total Files / LOC</div>
            <div className="text-2xl font-bold mt-1">
              {analytics?.repository?.file_count ?? 0} / {analytics?.repository?.total_loc ?? 0}
            </div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-muted-foreground">Avg Complexity</div>
            <div className="text-2xl font-bold mt-1">{analytics?.avg_complexity ?? 1}</div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-muted-foreground">Maintainability</div>
            <div className="text-2xl font-bold mt-1">{analytics?.maintainability_index ?? 85}</div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-muted-foreground">Security Findings</div>
            <div className="text-2xl font-bold mt-1">{analytics?.security_findings_count ?? 0}</div>
          </Card>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card className="p-5">
            <h2 className="font-semibold text-sm mb-4">Issues by Severity</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={severityData}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="name" fontSize={12} />
                  <YAxis allowDecimals={false} fontSize={12} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#3b82f6" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card className="p-5">
            <h2 className="font-semibold text-sm mb-4">Quality Score Trend</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={analytics?.trends || []}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="date" fontSize={11} />
                  <YAxis domain={[0, 100]} fontSize={12} />
                  <Tooltip />
                  <Line type="monotone" dataKey="quality_score" stroke="#10b981" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>

        {evalRes && (
          <Card className="p-5 space-y-3">
            <h2 className="font-semibold text-base">
              Controlled Benchmark Evaluation ({evalRes.benchmark_name})
            </h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
              <div className="rounded-lg bg-muted p-3">
                <div className="text-muted-foreground">Precision / Recall</div>
                <div className="text-lg font-bold">
                  {(evalRes.precision * 100).toFixed(1)}% / {(evalRes.recall * 100).toFixed(1)}%
                </div>
              </div>
              <div className="rounded-lg bg-muted p-3">
                <div className="text-muted-foreground">F1 / False Positive Rate</div>
                <div className="text-lg font-bold">
                  {(evalRes.f1_score * 100).toFixed(1)}% / {(evalRes.false_positive_rate * 100).toFixed(1)}%
                </div>
              </div>
              <div className="rounded-lg bg-muted p-3">
                <div className="text-muted-foreground">RAG Retrieval / Citations</div>
                <div className="text-lg font-bold">
                  {(evalRes.retrieval_accuracy * 100).toFixed(1)}% / {(evalRes.citation_correctness * 100).toFixed(1)}%
                </div>
              </div>
              <div className="rounded-lg bg-muted p-3">
                <div className="text-muted-foreground">Patch Valid / Test Pass</div>
                <div className="text-lg font-bold">
                  {(evalRes.patch_validity_rate * 100).toFixed(1)}% / {(evalRes.test_pass_rate * 100).toFixed(1)}%
                </div>
              </div>
            </div>
          </Card>
        )}
      </div>
    </AppLayout>
  );
}
