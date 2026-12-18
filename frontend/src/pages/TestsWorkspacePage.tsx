import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import Editor from "@monaco-editor/react";
import { Play, TestTube2 } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Button, Card } from "../components/ui/primitives";
import { useTheme } from "../context/ThemeContext";
import { api } from "../lib/api";

export function TestsWorkspacePage() {
  const { id = "" } = useParams();
  const { theme } = useTheme();
  const [files, setFiles] = useState<any[]>([]);
  const [selectedFile, setSelectedFile] = useState("");
  const [tests, setTests] = useState<any[]>([]);
  const [activeTest, setActiveTest] = useState<any>(null);
  const [approvedRun, setApprovedRun] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [executing, setExecuting] = useState(false);

  const load = async () => {
    const [fRes, tRes] = await Promise.all([
      api.get(`/api/repositories/${id}/files`),
      api.get(`/api/tests/repositories/${id}`),
    ]);
    setFiles(fRes.data);
    if (!selectedFile && fRes.data.length > 0) setSelectedFile(fRes.data[0].file_path);
    setTests(tRes.data);
    if (tRes.data.length > 0) setActiveTest(tRes.data[0]);
  };

  useEffect(() => {
    load();
  }, [id]);

  const handleGenerate = async () => {
    if (!selectedFile) return;
    setGenerating(true);
    try {
      await api.post(`/api/tests/repositories/${id}/generate`, { file_path: selectedFile });
      await load();
    } finally {
      setGenerating(false);
    }
  };

  const handleExecute = async (testCaseId: number) => {
    if (!approvedRun) return;
    setExecuting(true);
    try {
      await api.post(`/api/tests/repositories/${id}/execute`, {
        test_case_id: testCaseId,
        user_approved_execution: true,
      });
      await load();
    } finally {
      setExecuting(false);
    }
  };

  return (
    <AppLayout>
      <div className="max-w-7xl mx-auto space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2">
              <TestTube2 className="h-6 w-6 text-primary" />
              Automated Unit Test Generation Workspace
            </h1>
            <p className="text-sm text-muted-foreground">
              Generates Pytest (Python) and Vitest (JS/TS) suites. Generated tests are clearly
              distinguished from executed results.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={selectedFile}
              onChange={(e) => setSelectedFile(e.target.value)}
              className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
            >
              {files.map((f) => (
                <option key={f.id} value={f.file_path}>
                  {f.file_path}
                </option>
              ))}
            </select>
            <Button onClick={handleGenerate} disabled={generating || !selectedFile}>
              {generating ? "Generating..." : "Generate Unit Tests"}
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <Card className="lg:col-span-4 p-4 space-y-2 max-h-[600px] overflow-y-auto">
            <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Generated Test Suites ({tests.length})
            </div>
            {tests.map((tc) => (
              <button
                key={tc.id}
                onClick={() => setActiveTest(tc)}
                className={`w-full text-left rounded-lg border p-3 text-xs space-y-1 ${
                  activeTest?.id === tc.id ? "border-primary bg-primary/10" : "border-border hover:bg-muted"
                }`}
              >
                <div className="font-semibold">{tc.test_file_path}</div>
                <div className="text-muted-foreground">
                  {tc.framework} • Status: {tc.latest_execution ? `Executed (${tc.latest_execution.status})` : "Generated (Not Executed)"}
                </div>
              </button>
            ))}
          </Card>

          <Card className="lg:col-span-8 overflow-hidden flex flex-col">
            {activeTest ? (
              <>
                <div className="p-3 border-b border-border flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-mono font-semibold">{activeTest.test_file_path}</span>
                  <div className="flex items-center gap-3">
                    <label className="flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={approvedRun}
                        onChange={(e) => setApprovedRun(e.target.checked)}
                      />
                      Approve isolated sandbox execution
                    </label>
                    <Button
                      size="sm"
                      disabled={!approvedRun || executing}
                      onClick={() => handleExecute(activeTest.id)}
                    >
                      <Play className="h-3.5 w-3.5" />
                      {executing ? "Running..." : "Run in Sandbox"}
                    </Button>
                  </div>
                </div>
                <Editor
                  height="380px"
                  language={activeTest.framework === "pytest" ? "python" : "typescript"}
                  value={activeTest.test_code}
                  theme={theme === "dark" ? "vs-dark" : "light"}
                  options={{ readOnly: true, minimap: { enabled: false }, fontSize: 13 }}
                />
                {activeTest.latest_execution && (
                  <div className="p-4 border-t border-border bg-muted/40 text-xs space-y-1.5">
                    <div className="font-semibold">
                      Execution Result: {activeTest.latest_execution.status.toUpperCase()} • Mode:{" "}
                      {activeTest.latest_execution.execution_mode} • Passed:{" "}
                      {activeTest.latest_execution.passed_count} / Failed:{" "}
                      {activeTest.latest_execution.failed_count} ({activeTest.latest_execution.duration_ms}ms)
                    </div>
                    <pre className="rounded bg-background p-2 overflow-x-auto max-h-40">
                      {activeTest.latest_execution.stdout || activeTest.latest_execution.stderr || "(no output)"}
                    </pre>
                  </div>
                )}
              </>
            ) : (
              <div className="p-8 text-sm text-muted-foreground">
                Select a file above and click Generate Unit Tests.
              </div>
            )}
          </Card>
        </div>
      </div>
    </AppLayout>
  );
}
