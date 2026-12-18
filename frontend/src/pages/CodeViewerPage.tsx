import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import Editor from "@monaco-editor/react";
import { AppLayout } from "../components/Layout";
import { Card } from "../components/ui/primitives";
import { api } from "../lib/api";
import { useTheme } from "../context/ThemeContext";

export function CodeViewerPage() {
  const { id = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const { theme } = useTheme();
  const [files, setFiles] = useState<any[]>([]);
  const [detail, setDetail] = useState<any>(null);

  const selectedFile = searchParams.get("file") || files[0]?.file_path || "";

  useEffect(() => {
    api.get(`/api/repositories/${id}/files`).then((res) => setFiles(res.data));
  }, [id]);

  useEffect(() => {
    if (!selectedFile) return;
    api
      .get(`/api/repositories/${id}/files/content`, { params: { file_path: selectedFile } })
      .then((res) => setDetail(res.data));
  }, [id, selectedFile]);

  return (
    <AppLayout>
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 h-[calc(100vh-3rem)]">
        <Card className="lg:col-span-3 p-3 overflow-y-auto space-y-1">
          <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground px-2 pb-2">
            Source Files
          </div>
          {files.map((f) => (
            <button
              key={f.id}
              onClick={() => setSearchParams({ file: f.file_path })}
              className={`w-full text-left rounded-md px-2.5 py-1.5 text-xs truncate ${
                selectedFile === f.file_path ? "bg-primary/15 text-primary font-medium" : "hover:bg-muted"
              }`}
            >
              {f.file_path}
            </button>
          ))}
        </Card>

        <Card className="lg:col-span-6 overflow-hidden flex flex-col">
          <div className="px-4 py-2.5 border-b border-border flex items-center justify-between text-xs">
            <span className="font-mono font-semibold">{detail?.file_path || "Select a file"}</span>
            <span className="text-muted-foreground">{detail?.language} • {detail?.loc ?? 0} lines</span>
          </div>
          <div className="flex-1 min-h-[420px]">
            <Editor
              height="100%"
              language={detail?.language || "python"}
              value={detail?.content || ""}
              theme={theme === "dark" ? "vs-dark" : "light"}
              options={{ readOnly: true, minimap: { enabled: false }, fontSize: 13 }}
            />
          </div>
        </Card>

        <Card className="lg:col-span-3 p-4 overflow-y-auto space-y-3">
          <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            AST / Tree-sitter Symbols
          </div>
          {detail?.chunks?.map((c: any) => (
            <div key={c.id} className="rounded-lg border border-border p-2.5 space-y-1 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-mono font-semibold text-primary">{c.symbol_name}</span>
                <span className="rounded bg-muted px-1.5 py-0.5 text-[10px]">{c.symbol_type}</span>
              </div>
              <div className="text-muted-foreground">
                Lines {c.start_line}–{c.end_line}
              </div>
              {c.calls?.length > 0 && (
                <div className="text-[11px] text-muted-foreground truncate">
                  Calls: {c.calls.join(", ")}
                </div>
              )}
            </div>
          ))}
        </Card>
      </div>
    </AppLayout>
  );
}
