# GitHub Integration Guide

## 1. OAuth App Setup

1. Open **GitHub Settings → Developer Settings → OAuth Apps → New OAuth App**.
2. Set **Authorization callback URL** to `http://localhost:5173/auth/github/callback` (or your production domain).
3. Copy **Client ID** and **Client Secret** into `.env`:
   ```env
   GITHUB_CLIENT_ID=your_client_id
   GITHUB_CLIENT_SECRET=your_client_secret
   GITHUB_REDIRECT_URI=http://localhost:5173/auth/github/callback
   ```
4. CodeGuard AI requests minimal scopes: `read:user public_repo` for public workflows, or `read:user repo` when private repository access is explicitly chosen.
5. Alternatively, developers can paste a scoped Personal Access Token in **Settings & GitHub**; tokens are encrypted at rest with Fernet (`app/security/crypto.py`) and never stored inside `.git/config` URLs.

## 2. Webhook Setup

1. In your GitHub repository **Settings → Webhooks → Add webhook**:
   - **Payload URL**: `https://<your-domain>/api/github/webhook`
   - **Content type**: `application/json`
   - **Secret**: matching `GITHUB_WEBHOOK_SECRET` in `.env`
   - **Events**: `push` and `pull_request`
2. Incoming webhook payloads are verified with constant-time HMAC-SHA256 (`X-Hub-Signature-256`).

## 3. Human-in-the-Loop Policy

- CodeGuard AI **never** automatically pushes commits, modifies remote branches, or posts pull request comments.
- Every PR analysis and patch requires explicit user approval via `/api/github/repositories/{repo_id}/pull-requests/{pr_review_id}/approve` or `/api/analysis/repositories/{repo_id}/patches/{patch_id}/decision`.
