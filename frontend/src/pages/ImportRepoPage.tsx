import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FileUp, FolderArchive, Github } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Button, Card } from "../components/ui/primitives";
import { api } from "../lib/api";

export function ImportRepoPage() {
  const [tab, setTab] = useState<"github" | "zip" | "files">("github");
  const [githubUrl, setGithubUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [isPrivate, setIsPrivate] = useState(false);
  const [ghRepos, setGhRepos] = useState<any[]>([]);
  const [name, setName] = useState("");
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [codeFiles, setCodeFiles] = useState<FileList | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    api
      .get("/api/github/repositories")
      .then((res) => setGhRepos(res.data))
      .catch(() => setGhRepos([]));
  }, []);

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      let res;
      if (tab === "github") {
        res = await api.post("/api/repositories/import/github", {
          repo_url: githubUrl,
          branch: branch || undefined,
          is_private: isPrivate,
        });
      } else if (tab === "zip") {
        if (!zipFile) throw new Error("Select a .zip archive");
        const fd = new FormData();
        fd.append("name", name || zipFile.name.replace(/\.zip$/i, ""));
        fd.append("file", zipFile);
        res = await api.post("/api/repositories/import/zip", fd, {
          headers: { "Content-Type": "multipart/form-data" },
        });
      } else {
        if (!codeFiles || codeFiles.length === 0) throw new Error("Select at least one code file");
        const fd = new FormData();
        fd.append("name", name || "uploaded-snippet");
        Array.from(codeFiles).forEach((f) => fd.append("files", f));
        res = await api.post("/api/repositories/import/files", fd, {
          headers: { "Content-Type": "multipart/form-data" },
        });
      }
      localStorage.setItem("codeguard_active_repo_id", String(res.data.id));
      navigate(`/repositories/${res.data.id}/review`);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err.message || "Import failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppLayout>
      <div className="max-w-3xl mx-auto space-y-6">
        <div>
          <h1 className="text-2xl font-bold">Import Repository or Source Code</h1>
          <p className="text-sm text-muted-foreground">
            Automatically excludes node_modules, .git, virtualenvs, binaries, and secret configs.
          </p>
        </div>

        <div className="grid grid-cols-3 gap-2 rounded-xl bg-muted p-1">
          <button
            type="button"
            onClick={() => setTab("github")}
            className={`flex items-center justify-center gap-2 rounded-lg py-2 text-sm font-medium ${
              tab === "github" ? "bg-card shadow" : "text-muted-foreground"
            }`}
          >
            <Github className="h-4 w-4" /> GitHub Repo
          </button>
          <button
            type="button"
            onClick={() => setTab("zip")}
            className={`flex items-center justify-center gap-2 rounded-lg py-2 text-sm font-medium ${
              tab === "zip" ? "bg-card shadow" : "text-muted-foreground"
            }`}
          >
            <FolderArchive className="h-4 w-4" /> ZIP Archive
          </button>
          <button
            type="button"
            onClick={() => setTab("files")}
            className={`flex items-center justify-center gap-2 rounded-lg py-2 text-sm font-medium ${
              tab === "files" ? "bg-card shadow" : "text-muted-foreground"
            }`}
          >
            <FileUp className="h-4 w-4" /> Code Files
          </button>
        </div>

        <Card className="p-6">
          {error && (
            <div className="mb-4 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-400">
              {error}
            </div>
          )}

          <form onSubmit={handleImport} className="space-y-4">
            {tab === "github" && (
              <>
                {ghRepos.length > 0 && (
                  <div>
                    <label className="block text-xs font-medium mb-1">
                      Quick-select from your connected GitHub repositories
                    </label>
                    <select
                      onChange={(e) => {
                        const selected = ghRepos.find((r) => r.full_name === e.target.value);
                        if (selected) {
                          setGithubUrl(selected.html_url);
                          setBranch(selected.default_branch);
                          setIsPrivate(selected.private);
                        }
                      }}
                      className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                    >
                      <option value="">-- Select GitHub repository --</option>
                      {ghRepos.map((r) => (
                        <option key={r.id} value={r.full_name}>
                          {r.full_name} ({r.private ? "Private" : "Public"})
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div>
                  <label className="block text-xs font-medium mb-1">
                    GitHub Repository URL or owner/repo
                  </label>
                  <input
                    required
                    value={githubUrl}
                    onChange={(e) => setGithubUrl(e.target.value)}
                    placeholder="https://github.com/owner/repo"
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                  />
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-medium mb-1">Branch (optional)</label>
                    <input
                      value={branch}
                      onChange={(e) => setBranch(e.target.value)}
                      placeholder="main"
                      className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="flex items-end pb-2">
                    <label className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={isPrivate}
                        onChange={(e) => setIsPrivate(e.target.checked)}
                      />
                      Private repository (uses connected token)
                    </label>
                  </div>
                </div>
              </>
            )}

            {tab === "zip" && (
              <>
                <div>
                  <label className="block text-xs font-medium mb-1">Project Name</label>
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="my-python-service"
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1">ZIP Archive (.zip)</label>
                  <input
                    type="file"
                    accept=".zip"
                    onChange={(e) => setZipFile(e.target.files?.[0] || null)}
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                  />
                </div>
              </>
            )}

            {tab === "files" && (
              <>
                <div>
                  <label className="block text-xs font-medium mb-1">Project Name</label>
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="auth-module"
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1">
                    Source Files (.py, .js, .jsx, .ts, .tsx)
                  </label>
                  <input
                    type="file"
                    multiple
                    accept=".py,.js,.jsx,.ts,.tsx"
                    onChange={(e) => setCodeFiles(e.target.files)}
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                  />
                </div>
              </>
            )}

            <Button type="submit" disabled={loading}>
              {loading ? "Importing & Indexing AST/RAG..." : "Import & Index Repository"}
            </Button>
          </form>
        </Card>
      </div>
    </AppLayout>
  );
}
