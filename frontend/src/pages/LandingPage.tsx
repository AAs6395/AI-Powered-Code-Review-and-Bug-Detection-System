import { Link } from "react-router-dom";
import {
  Bot,
  Code2,
  GitBranch,
  Layers,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
  TestTube2,
} from "lucide-react";
import { Button, Card } from "../components/ui/primitives";
import { useTheme } from "../context/ThemeContext";
import { useAuth } from "../context/AuthContext";

export function LandingPage() {
  const { theme, toggleTheme } = useTheme();
  const { user } = useAuth();

  const features = [
    {
      icon: Layers,
      title: "Hybrid Static + Agentic AI",
      desc: "Combines Python AST, Tree-sitter, Ruff, Bandit, Radon, and ESLint with a 10-agent LangGraph verification workflow.",
    },
    {
      icon: Bot,
      title: "Repository-Level Hybrid RAG",
      desc: "Code-aware function/class chunking indexed in Qdrant + BM25 + call-graph expansion with exact file and line citations.",
    },
    {
      icon: ShieldCheck,
      title: "Defensive Security & Secret Redaction",
      desc: "Automatically masks leaked credentials from logs and AI prompts while guarding against prompt injection and ZIP-slip.",
    },
    {
      icon: Code2,
      title: "Monaco Side-by-Side Diffs",
      desc: "Review proposed unified diffs in Monaco Editor with explicit human approval required before applying changes.",
    },
    {
      icon: TestTube2,
      title: "Automated Unit Test Generator",
      desc: "Generates Pytest and Vitest suites covering positive, negative, boundary, exception, and mock cases with isolated execution.",
    },
    {
      icon: GitBranch,
      title: "GitHub OAuth & PR Reviews",
      desc: "Import public/private repos, select branches, compare commits, and analyze pull requests with approval-gated comments.",
    },
  ];

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border px-6 py-4 flex items-center justify-between max-w-7xl mx-auto">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="h-7 w-7 text-primary" />
          <span className="font-bold text-lg">CodeGuard AI</span>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={toggleTheme}
            className="rounded-lg p-2 border border-border hover:bg-muted"
            aria-label="Toggle theme"
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
          <Link to={user ? "/dashboard" : "/auth"}>
            <Button>{user ? "Open Dashboard" : "Sign In / Get Started"}</Button>
          </Link>
        </div>
      </header>

      <section className="max-w-7xl mx-auto px-6 py-20 text-center space-y-6">
        <div className="inline-flex items-center gap-2 rounded-full border border-primary/30 bg-primary/10 px-4 py-1.5 text-xs font-semibold text-primary">
          <Sparkles className="h-3.5 w-3.5" />
          Static Compiler Analysis + LangGraph Multi-Agent Reasoning
        </div>
        <h1 className="text-4xl md:text-6xl font-extrabold tracking-tight max-w-4xl mx-auto">
          Intelligent Code Review, Bug Detection &amp; Codebase RAG
        </h1>
        <p className="text-lg text-muted-foreground max-w-2xl mx-auto">
          Connect GitHub repositories or upload source archives. CodeGuard AI parses ASTs, runs
          deterministic security and complexity scanners, and pairs verified findings with
          patch diffs and unit tests.
        </p>
        <div className="flex items-center justify-center gap-4 pt-2">
          <Link to={user ? "/import" : "/auth"}>
            <Button size="lg">Analyze a Repository</Button>
          </Link>
          <Link to="/dashboard">
            <Button variant="outline" size="lg">
              Developer Workspace
            </Button>
          </Link>
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-6 pb-20 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {features.map((f) => {
          const Icon = f.icon;
          return (
            <Card key={f.title} className="p-6 space-y-3">
              <Icon className="h-6 w-6 text-primary" />
              <h3 className="font-semibold text-base">{f.title}</h3>
              <p className="text-sm text-muted-foreground leading-relaxed">{f.desc}</p>
            </Card>
          );
        })}
      </section>
    </div>
  );
}
