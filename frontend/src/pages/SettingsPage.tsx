import React, { useEffect, useState } from "react";
import { Github, Settings } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Button, Card } from "../components/ui/primitives";
import { useTheme } from "../context/ThemeContext";
import { api } from "../lib/api";

export function SettingsPage() {
  const { theme, toggleTheme } = useTheme();
  const [ghStatus, setGhStatus] = useState<any>(null);
  const [patToken, setPatToken] = useState("");
  const [languages, setLanguages] = useState<any[]>([]);
  const [message, setMessage] = useState<string | null>(null);

  const load = () => {
    Promise.all([
      api.get("/api/github/status"),
      api.get("/api/repositories/languages"),
    ]).then(([g, l]) => {
      setGhStatus(g.data);
      setLanguages(l.data);
    });
  };

  useEffect(() => {
    load();
  }, []);

  const connectToken = async (e: React.FormEvent) => {
    e.preventDefault();
    setMessage(null);
    try {
      await api.post("/api/github/connect-token", { access_token: patToken });
      setPatToken("");
      setMessage("GitHub token validated and stored encrypted.");
      load();
    } catch (err: any) {
      setMessage(err?.response?.data?.detail || "Failed to validate token");
    }
  };

  const disconnect = async () => {
    await api.delete("/api/github/disconnect");
    load();
  };

  return (
    <AppLayout>
      <div className="max-w-5xl mx-auto space-y-6">
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <Settings className="h-6 w-6 text-primary" />
          Settings &amp; Integrations
        </h1>

        <Card className="p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 font-semibold">
              <Github className="h-5 w-5" />
              GitHub Integration
            </div>
            <span className="text-xs rounded-full border border-border px-2.5 py-0.5">
              {ghStatus?.connected ? `Connected as @${ghStatus.github_username}` : "Not Connected"}
            </span>
          </div>

          {message && <div className="text-xs text-primary">{message}</div>}

          <form onSubmit={connectToken} className="flex flex-wrap gap-2">
            <input
              type="password"
              required
              value={patToken}
              onChange={(e) => setPatToken(e.target.value)}
              placeholder="Paste GitHub Personal Access Token (stored encrypted with Fernet)"
              className="flex-1 min-w-[260px] rounded-lg border border-border bg-background px-3 py-2 text-sm"
            />
            <Button type="submit">Connect Token</Button>
            {ghStatus?.connected && (
              <Button type="button" variant="danger" onClick={disconnect}>
                Disconnect
              </Button>
            )}
          </form>
        </Card>

        <Card className="p-6 flex items-center justify-between">
          <div>
            <div className="font-semibold">Interface Theme</div>
            <div className="text-xs text-muted-foreground">Current mode: {theme}</div>
          </div>
          <Button variant="outline" onClick={toggleTheme}>
            Switch to {theme === "dark" ? "Light" : "Dark"} Mode
          </Button>
        </Card>

        <Card className="p-6 space-y-3">
          <h2 className="font-semibold">Supported Programming Languages &amp; Analysis Matrix</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-border text-left text-muted-foreground">
                  <th className="py-2">Language</th>
                  <th className="py-2">Status</th>
                  <th className="py-2">Parser</th>
                  <th className="py-2">Static Tools</th>
                  <th className="py-2">Tests</th>
                </tr>
              </thead>
              <tbody>
                {languages.map((l) => (
                  <tr key={l.language} className="border-b border-border/40">
                    <td className="py-2 font-semibold">{l.display_name}</td>
                    <td className="py-2 capitalize">{l.status}</td>
                    <td className="py-2">{l.parser_backend}</td>
                    <td className="py-2">{l.static_tools?.join(", ")}</td>
                    <td className="py-2">{l.test_framework}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </AppLayout>
  );
}
