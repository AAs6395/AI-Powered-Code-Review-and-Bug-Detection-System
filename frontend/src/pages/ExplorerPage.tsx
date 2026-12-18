import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { FileCode, Folder, RefreshCw } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Button, Card } from "../components/ui/primitives";
import { api } from "../lib/api";

function TreeNode({ node, repoId }: { node: any; repoId: string }) {
  const [open, setOpen] = useState(true);
  if (node.type === "directory") {
    return (
      <div className="ml-3">
        <button
          onClick={() => setOpen(!open)}
          className="flex items-center gap-2 py-1 text-sm font-medium hover:text-primary"
        >
          <Folder className="h-4 w-4 text-amber-400" />
          {node.name}
        </button>
        {open && (
          <div className="border-l border-border pl-2">
            {node.children?.map((child: any) => (
              <TreeNode key={child.path} node={child} repoId={repoId} />
            ))}
          </div>
        )}
      </div>
    );
  }
  return (
    <Link
      to={`/repositories/${repoId}/viewer?file=${encodeURIComponent(node.path)}`}
      className="ml-4 flex items-center justify-between rounded-md px-2 py-1.5 text-sm hover:bg-muted"
    >
      <span className="flex items-center gap-2">
        <FileCode className="h-4 w-4 text-sky-400" />
        {node.name}
      </span>
      <span className="text-xs text-muted-foreground">
        {node.language} • {node.loc} LOC
      </span>
    </Link>
  );
}

export function ExplorerPage() {
  const { id = "" } = useParams();
  const [repo, setRepo] = useState<any>(null);
  const [tree, setTree] = useState<any[]>([]);
  const [branches, setBranches] = useState<any[]>([]);
  const [syncing, setSyncing] = useState(false);

  const load = () => {
    Promise.all([
      api.get(`/api/repositories/${id}`),
      api.get(`/api/repositories/${id}/tree`),
      api.get(`/api/repositories/${id}/branches`),
    ]).then(([r, t, b]) => {
      setRepo(r.data);
      setTree(t.data);
      setBranches(b.data);
    });
  };

  useEffect(() => {
    load();
  }, [id]);

  const handleSync = async (branchName?: string) => {
    setSyncing(true);
    try {
      await api.post(`/api/repositories/${id}/sync`, branchName ? { branch_name: branchName } : {});
      load();
    } finally {
      setSyncing(false);
    }
  };

  return (
    <AppLayout>
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold">{repo?.full_name || "Repository Explorer"}</h1>
            <p className="text-sm text-muted-foreground">
              Branch: {repo?.selected_branch} • {repo?.file_count ?? 0} files • {repo?.total_loc ?? 0} LOC
            </p>
          </div>
          <div className="flex items-center gap-2">
            {branches.length > 0 && (
              <select
                value={repo?.selected_branch || ""}
                onChange={(e) => handleSync(e.target.value)}
                className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
              >
                {branches.map((b) => (
                  <option key={b.name} value={b.name}>
                    {b.name}
                  </option>
                ))}
              </select>
            )}
            <Button onClick={() => handleSync()} disabled={syncing} variant="outline">
              <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} />
              {syncing ? "Syncing..." : "Incremental Re-Index"}
            </Button>
          </div>
        </div>

        <Card className="p-5">
          {tree.length === 0 ? (
            <div className="text-sm text-muted-foreground">No indexed source files.</div>
          ) : (
            tree.map((node) => <TreeNode key={node.path} node={node} repoId={id} />)
          )}
        </Card>
      </div>
    </AppLayout>
  );
}
