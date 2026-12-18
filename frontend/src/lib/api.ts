import axios from "axios";

const API_BASE = import.meta.env.VITE_API_URL || "";

export const api = axios.create({
  baseURL: API_BASE,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("codeguard_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export interface UserProfile {
  id: number;
  email: string;
  username: string;
  full_name?: string | null;
  role: string;
  dark_mode: boolean;
  created_at: string;
}

export interface RepositoryItem {
  id: number;
  name: string;
  full_name: string;
  description?: string | null;
  source_type: string;
  github_url?: string | null;
  is_private: boolean;
  default_branch: string;
  selected_branch: string;
  status: string;
  file_count: number;
  total_loc: number;
  last_commit_sha?: string | null;
  last_indexed_at?: string | null;
  created_at: string;
}

export interface CodeIssueItem {
  id: number;
  review_session_id: number;
  repository_id: number;
  file_path: string;
  line_number: number;
  end_line: number;
  title: string;
  description: string;
  severity: "Critical" | "High" | "Medium" | "Low" | "Informational";
  category: string;
  detection_method: "static_analysis" | "ai_review";
  tool_name: string;
  rule_id?: string | null;
  confidence: number;
  explanation: string;
  recommended_solution: string;
  suggested_code_change?: string | null;
  is_verified_by_agent: boolean;
  status: "open" | "resolved" | "ignored";
  created_at: string;
}

export interface SuggestedPatchItem {
  id: number;
  review_session_id: number;
  repository_id: number;
  issue_id?: number | null;
  file_path: string;
  title: string;
  description: string;
  original_code: string;
  patched_code: string;
  unified_diff: string;
  approval_status: "pending" | "approved" | "rejected" | "applied";
  approved_at?: string | null;
  applied_at?: string | null;
  created_at: string;
}

export interface ReviewSessionItem {
  id: number;
  repository_id: number;
  branch_name: string;
  commit_sha?: string | null;
  trigger_source: string;
  status: string;
  llm_provider: string;
  quality_score: number;
  total_files_analyzed: number;
  total_issues: number;
  critical_count: number;
  high_count: number;
  medium_count: number;
  low_count: number;
  info_count: number;
  avg_complexity: number;
  maintainability_index: number;
  summary?: string | null;
  created_at: string;
}
