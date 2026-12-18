import React from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import {
  Activity,
  Bot,
  Bug,
  Code2,
  FolderTree,
  GitPullRequest,
  History,
  LayoutDashboard,
  LogOut,
  Moon,
  PlusCircle,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Sun,
  TestTube2,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { cn } from "./ui/primitives";

export function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();
  const { id } = useParams();

  const repoId = id || localStorage.getItem("codeguard_active_repo_id") || "";

  const globalLinks = [
    { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
    { to: "/import", label: "Import Repo", icon: PlusCircle },
    { to: "/history", label: "Review History", icon: History },
    { to: "/settings", label: "Settings & GitHub", icon: Settings },
  ];

  const repoLinks = repoId
    ? [
        { to: `/repositories/${repoId}/explorer`, label: "Explorer", icon: FolderTree },
        { to: `/repositories/${repoId}/viewer`, label: "Code Viewer", icon: Code2 },
        { to: `/repositories/${repoId}/review`, label: "Review Workspace", icon: Sparkles },
        { to: `/repositories/${repoId}/issues`, label: "Bug & Issues", icon: Bug },
        { to: `/repositories/${repoId}/security`, label: "Security", icon: ShieldAlert },
        { to: `/repositories/${repoId}/chat`, label: "AI Codebase Chat", icon: Bot },
        { to: `/repositories/${repoId}/tests`, label: "Test Generator", icon: TestTube2 },
        { to: `/repositories/${repoId}/pull-requests`, label: "Pull Requests", icon: GitPullRequest },
        { to: `/repositories/${repoId}/analytics`, label: "Quality Analytics", icon: Activity },
      ]
    : [];

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* IDE-inspired Left Sidebar */}
      <aside className="w-64 shrink-0 border-r border-border bg-card flex flex-col justify-between">
        <div>
          <Link to="/" className="flex items-center gap-2.5 px-5 py-4 border-b border-border">
            <ShieldCheck className="h-6 w-6 text-primary" />
            <div>
              <div className="font-bold text-sm tracking-tight">CodeGuard AI</div>
              <div className="text-[11px] text-muted-foreground">Static + Agentic Review</div>
            </div>
          </Link>

          <div className="p-3 space-y-5">
            <div>
              <div className="px-2 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                Workspace
              </div>
              <nav className="space-y-1">
                {globalLinks.map((item) => {
                  const Icon = item.icon;
                  const active = location.pathname === item.to;
                  return (
                    <Link
                      key={item.to}
                      to={item.to}
                      className={cn(
                        "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition",
                        active
                          ? "bg-primary/15 text-primary font-medium"
                          : "text-muted-foreground hover:bg-muted hover:text-foreground"
                      )}
                    >
                      <Icon className="h-4 w-4" />
                      {item.label}
                    </Link>
                  );
                })}
              </nav>
            </div>

            {repoLinks.length > 0 && (
              <div>
                <div className="px-2 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  Active Repository #{repoId}
                </div>
                <nav className="space-y-1">
                  {repoLinks.map((item) => {
                    const Icon = item.icon;
                    const active = location.pathname === item.to;
                    return (
                      <Link
                        key={item.to}
                        to={item.to}
                        className={cn(
                          "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition",
                          active
                            ? "bg-primary/15 text-primary font-medium"
                            : "text-muted-foreground hover:bg-muted hover:text-foreground"
                        )}
                      >
                        <Icon className="h-4 w-4" />
                        {item.label}
                      </Link>
                    );
                  })}
                </nav>
              </div>
            )}
          </div>
        </div>

        <div className="p-3 border-t border-border space-y-2">
          <div className="flex items-center justify-between px-2 py-1">
            <span className="text-xs text-muted-foreground truncate">
              {user ? `@${user.username}` : "Guest"}
            </span>
            <button
              onClick={toggleTheme}
              className="rounded-md p-1.5 hover:bg-muted text-muted-foreground"
              title="Toggle dark/light mode"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
          {user && (
            <button
              onClick={() => {
                logout();
                navigate("/auth");
              }}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </button>
          )}
        </div>
      </aside>

      <main className="flex-1 min-w-0 overflow-y-auto p-6">{children}</main>
    </div>
  );
}
