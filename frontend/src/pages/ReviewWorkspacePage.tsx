import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { DiffEditor } from "@monaco-editor/react";
import { CheckCircle2, Play, Sparkles, XCircle } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Button, Card, MethodBadge, SeverityBadge } from "../components/ui/primitives";
import { useTheme } from "../context/ThemeContext";
import { api, CodeIssueItem, ReviewSessionItem, SuggestedPatchItem } from "../lib/api";

export function ReviewWorkspacePage() {
  const { id = "" } = useParams();
  const { theme } = useTheme();

  const [sessions, setSessions] = useState<ReviewSessionItem[]>([]);
  const [issues, setIssues] = useState<CodeIssueItem[]>([]);
  const [patches, setPatches] = useState<SuggestedPatchItem[]>([]);
  const [agentLogs, setAgentLogs] = useState<any[]>([]);
  const [selectedPatch, setSelectedPatch] = useState<SuggestedPatchItem | null>(null);
  const [provider, setProvider] = useState("auto");
  const [running, setRunning] = useState(false);

  const loadData = async () => {
    const [sessRes, issRes, patRes] = await Promise.all([
      api.get<ReviewSessionItem[]>(`/api/analysis/repositories/${id}/sessions`),
      api.get<CodeIssueItem[]>(`/api/analysis/repositories/${id}/issues`),
      api.get<SuggestedPatchItem[]>(`/api/analysis/repositories/${id}/patches`),
    ]);
    setSessions(sessRes.data);
    setIssues(issRes.data);
    setPatches(patRes.data);
    if (patRes.data.length > 0 && !selectedPatch) {
      setSelectedPatch(patRes.data[0]);
    }
    if (sessRes.data.length > 0) {
      const logsRes = await api.get(
        `/api/analysis/repositories/${id}/sessions/${sessRes.data[0].id}/agents`
      );
      setAgentLogs(logsRes.data);
    }
  };

  useEffect(() => {
    loadData();
  }, [id]);

  const handleRunReview = async () => {
    setRunning(true);
    try {
      await api.post(`/api/analysis/repositories/${id}/review`, {
        llm_provider: provider,
        include_ai_review: true,
        generate_patches: true,
        generate_tests: false,
      });
      await loadData();
    } finally {
      setRunning(false);
    }
  };

  const handlePatchDecision = async (
    patchId: number,
    decision: "approved" | "rejected",
    applyToWorkspace: boolean
  ) => {
    const res = await api.post<SuggestedPatchItem>(
      `/api/analysis/repositories/${id}/patches/${patchId}/decision`,
      { decision, apply_to_workspace: applyToWorkspace }
    );
    setPatches((prev) => prev.map((p) => (p.id === patchId ? res.data : p)));
    if (selectedPatch?.id === patchId) setSelectedPatch(res.data);
  };

  const latest = sessions[0];

  return (
    <AppLayout>
      <div className="space-y-5 max-w-[1600px] mx-auto">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold">Code Review Workspace</h1>
            <p className="text-xs text-muted-foreground">
              {latest
                ? `Latest Review #${latest.id} • Score ${latest.quality_score}/100 • Provider: ${latest.llm_provider}`
                : "Run Static + Multi-Agent Review to inspect findings and unified diffs."}
            </p>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
            >
              <option value="auto">Auto Provider (Gemini/OpenAI/Local)</option>
              <option value="gemini">Gemini API</option>
              <option value="openai">OpenAI API</option>
              <option value="ollama">Ollama (Local)</option>
              <option value="local_heuristic">Deterministic Local Engine</option>
            </select>
            <Button onClick={handleRunReview} disabled={running}>
              <Play className="h-4 w-4" />
              {running ? "Running 10 Agents..." : "Run Multi-Agent Review"}
            </Button>
          </div>
        </div>

        {/* 3-Pane IDE Layout: Issues | Monaco DiffEditor | Patches & Agent Trace */}
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
          {/* Left Pane: Issues */}
          <Card className="xl:col-span-4 p-4 max-h-[680px] overflow-y-auto space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Detected Issues ({issues.length})</h2>
              <span className="text-[11px] text-muted-foreground">Static vs AI</span>
            </div>
            {issues.length === 0 ? (
              <p className="text-xs text-muted-foreground">No issues yet. Run a review above.</p>
            ) : (
              issues.map((iss) => (
                <div key={iss.id} className="rounded-lg border border-border p-3 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <SeverityBadge severity={iss.severity} />
                    <MethodBadge method={iss.detection_method} tool={iss.tool_name} />
                  </div>
                  <div className="font-semibold text-sm">{iss.title}</div>
                  <div className="font-mono text-[11px] text-muted-foreground">
                    {iss.file_path}:{iss.line_number} • Confidence {Math.round(iss.confidence * 100)}%
                  </div>
                  <p className="text-muted-foreground">{iss.explanation}</p>
                  <div className="rounded bg-muted/60 p-2 text-[11px]">
                    <span className="font-semibold">Fix: </span>
                    {iss.recommended_solution}
                  </div>
                </div>
              ))
            )}
          </Card>

          {/* Center Pane: Side-by-Side Monaco DiffEditor */}
          <Card className="xl:col-span-5 flex flex-col overflow-hidden min-h-[600px]">
            <div className="px-4 py-3 border-b border-border flex items-center justify-between">
              <div>
                <div className="text-sm font-semibold">
                  {selectedPatch ? selectedPatch.title : "Side-by-Side Patch Comparison"}
                </div>
                <div className="text-xs text-muted-foreground font-mono">
                  {selectedPatch?.file_path || "Select a proposed patch on the right"}
                </div>
              </div>
              {selectedPatch && (
                <span className="text-xs rounded-full border border-border px-2.5 py-0.5 capitalize">
                  {selectedPatch.approval_status}
                </span>
              )}
            </div>

            <div className="flex-1 min-h-[420px]">
              <DiffEditor
                height="440px"
                language="python"
                original={selectedPatch?.original_code || "# Select a patch to preview diff"}
                modified={selectedPatch?.patched_code || "# Select a patch to preview diff"}
                theme={theme === "dark" ? "vs-dark" : "light"}
                options={{ readOnly: true, renderSideBySide: true, minimap: { enabled: false } }}
              />
            </div>

            {selectedPatch && (
              <div className="p-3 border-t border-border flex flex-wrap items-center justify-between gap-2 bg-muted/30">
                <span className="text-xs text-muted-foreground">
                  Human approval is required before modifying repository files.
                </span>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => handlePatchDecision(selectedPatch.id, "rejected", false)}
                  >
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => handlePatchDecision(selectedPatch.id, "approved", false)}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Approve Only
                  </Button>
                  <Button
                    size="sm"
                    onClick={() => handlePatchDecision(selectedPatch.id, "approved", true)}
                  >
                    <Sparkles className="h-3.5 w-3.5" /> Approve &amp; Apply
                  </Button>
                </div>
              </div>
            )}
          </Card>

          {/* Right Pane: Patch Queue & 10-Agent LangGraph Trace */}
          <Card className="xl:col-span-3 p-4 max-h-[680px] overflow-y-auto space-y-4">
            <div className="space-y-2">
              <h2 className="text-sm font-semibold">Proposed Patches ({patches.length})</h2>
              {patches.map((p) => (
                <button
                  key={p.id}
                  onClick={() => setSelectedPatch(p)}
                  className={`w-full text-left rounded-lg border p-2.5 text-xs transition ${
                    selectedPatch?.id === p.id
                      ? "border-primary bg-primary/10"
                      : "border-border hover:bg-muted"
                  }`}
                >
                  <div className="font-semibold truncate">{p.title}</div>
                  <div className="flex items-center justify-between text-muted-foreground mt-1">
                    <span className="font-mono truncate">{p.file_path}</span>
                    <span className="capitalize">{p.approval_status}</span>
                  </div>
                </button>
              ))}
            </div>

            <div className="space-y-2 pt-2 border-t border-border">
              <h2 className="text-sm font-semibold">LangGraph Agent Trace ({agentLogs.length})</h2>
              {agentLogs.map((log) => (
                <div key={log.id} className="rounded-lg border border-border p-2.5 text-xs space-y-1">
                  <div className="flex items-center justify-between font-medium">
                    <span>{log.agent_name}</span>
                    <span className="text-[11px] text-muted-foreground">{log.duration_ms}ms</span>
                  </div>
                  <p className="text-[11px] text-muted-foreground">{log.output_summary}</p>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </AppLayout>
  );
}
