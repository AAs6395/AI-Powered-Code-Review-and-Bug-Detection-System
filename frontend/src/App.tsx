import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { AuthPage } from "./pages/AuthPage";
import { ChatbotPage } from "./pages/ChatbotPage";
import { CodeViewerPage } from "./pages/CodeViewerPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ExplorerPage } from "./pages/ExplorerPage";
import { HistoryPage } from "./pages/HistoryPage";
import { ImportRepoPage } from "./pages/ImportRepoPage";
import { IssuesPage } from "./pages/IssuesPage";
import { LandingPage } from "./pages/LandingPage";
import { PullRequestsPage } from "./pages/PullRequestsPage";
import { ReviewWorkspacePage } from "./pages/ReviewWorkspacePage";
import { SecurityPage } from "./pages/SecurityPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TestsWorkspacePage } from "./pages/TestsWorkspacePage";

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { token, loading } = useAuth();
  if (loading) {
    return <div className="p-8 text-sm text-muted-foreground">Loading session...</div>;
  }
  if (!token) {
    return <Navigate to="/auth" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/auth" element={<AuthPage />} />
            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <DashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/import"
              element={
                <ProtectedRoute>
                  <ImportRepoPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/repositories/:id/explorer"
              element={
                <ProtectedRoute>
                  <ExplorerPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/repositories/:id/viewer"
              element={
                <ProtectedRoute>
                  <CodeViewerPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/repositories/:id/review"
              element={
                <ProtectedRoute>
                  <ReviewWorkspacePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/repositories/:id/issues"
              element={
                <ProtectedRoute>
                  <IssuesPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/repositories/:id/security"
              element={
                <ProtectedRoute>
                  <SecurityPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/repositories/:id/chat"
              element={
                <ProtectedRoute>
                  <ChatbotPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/repositories/:id/tests"
              element={
                <ProtectedRoute>
                  <TestsWorkspacePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/repositories/:id/pull-requests"
              element={
                <ProtectedRoute>
                  <PullRequestsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/repositories/:id/analytics"
              element={
                <ProtectedRoute>
                  <AnalyticsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/history"
              element={
                <ProtectedRoute>
                  <HistoryPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/settings"
              element={
                <ProtectedRoute>
                  <SettingsPage />
                </ProtectedRoute>
              }
            />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
