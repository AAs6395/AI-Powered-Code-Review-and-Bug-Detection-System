import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { ThemeProvider } from "../context/ThemeContext";
import { MethodBadge, SeverityBadge } from "../components/ui/primitives";
import { LandingPage } from "../pages/LandingPage";

describe("CodeGuard AI UI Components", () => {
  it("renders landing page headline and CTA", () => {
    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter>
            <LandingPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>
    );
    expect(screen.getByText(/Intelligent Code Review, Bug Detection/i)).toBeInTheDocument();
    expect(screen.getByText(/Analyze a Repository/i)).toBeInTheDocument();
  });

  it("renders SeverityBadge and MethodBadge accurately", () => {
    render(
      <div>
        <SeverityBadge severity="Critical" />
        <MethodBadge method="static_analysis" tool="Bandit" />
        <MethodBadge method="ai_review" tool="SecurityReviewAgent" />
      </div>
    );
    expect(screen.getByText("Critical")).toBeInTheDocument();
    expect(screen.getByText(/Confirmed Static • Bandit/i)).toBeInTheDocument();
    expect(screen.getByText(/AI Verified • SecurityReviewAgent/i)).toBeInTheDocument();
  });
});
