# G-AI — Comprehensive Health Coaching Ecosystem with Real-Time AI Companion

> Multi-agent guidelines, engineering conventions, and project configuration for G-AI.

---

## Agent skills

### Issue tracker

Issues and specs live as GitHub Issues for `mh4ns/G-AI`. Use the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Canonical 5-role triage vocabulary mapped directly to GitHub labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout with root `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.

### Sprint team

The team focuses on Frontend and CI/CD development with four specialized agents:
- **UI/UX Agent** (`ui-ux`): Frontend visual design, components, micro-interactions, responsive layout, motion (`apps/web`, `apps/site`, `apps/hub`, `packages/ui`).
- **CI/CD Agent** (`devops`): Build pipelines, Next.js proxy, testing automation (Playwright e2e), Docker/Vercel deployments, dependencies and environment configurations.
- **Code Reviewer Agent** (`code-reviewer`): Code-level review (standards, TypeScript type safety, linting, error handling, unit test coverage, and spec compliance).
- **Codebase Reviewer Agent** (`codebase-reviewer`): Architectural and system-level review (pipeline integrity, module deepening, security audits including OWASP/RLS/zero secrets, performance, and cross-package consistency).

Read `docs/agents/team.md` before starting sprint work. Subagents are in `.claude/agents/`.

### Mandatory Repo Grilling Protocol

Before implementing or modifying **ANYTHING** in the project:
1. **Never implement silently**: Do not edit or create code before reaching a shared understanding with the user.
2. **Always invoke Grilling (`.agents/skills/grilling`)**: Formulate questions in structured rounds (`❓ Q<n> - <title>`, `➡️ <recommended answer>`), mapping out the decision tree and exploring the frontier of choices.
3. **Educate on the pipeline**: Every grill round must explicitly explain the end-to-end pipeline involved (Client ↔ Next.js Proxy ↔ FastAPI ↔ PostgreSQL/Supabase Storage ↔ CI/CD) so the user understands how the feature forms and interacts with the overall architecture.
4. **Wait for user confirmation**: Only proceed to implementation after the user confirms the recommended answers or provides adjustments.

### Motion, transitions and 3D

CSS and SVG for UI motion. Real-time 3D (`three.js`) and Remotion video are deferred until a shipped feature requires them. See `docs/agents/motion-media.md` before adding animation, video or 3D.

---

## Architecture & Monorepo Layout

- **`apps/hub`**: Main website. Product cards link to each product site.
- **`apps/site`**: Brand website (landing page + Movement Goods store). Next.js 15, deployed as its own Vercel project.
- **`apps/web`**: Coaching app (quiz, prediction, Today, nutrition, live workout, login). Next.js 15 (App Router), React 19, Tailwind CSS, Lucide icons, Canvas Confetti, `@mediapipe/tasks-vision` (browser PoseLandmarker). Proxies `/api/v1/*` to the backend (see ADR-0001).
- **`packages/ui`** (`@g-ai/ui`): Shared design foundation for both sites: Tailwind preset (`bg-canvas`, `bg-canvas-dark`, `brand` colours), base CSS, `BrandLogo`, `BackLink`, and `hubUrl()` / `appUrl()` / `siteUrl()` / `homeUrl()` for cross-site links. Change the shared background here, not in pages.
- **`apps/backend`**: Python FastAPI, Uvicorn, async SQLAlchemy 2.0 (`aiosqlite`/PostgreSQL), Pydantic v2 schemas, Alembic migrations, JWT cookie sessions.
- **`packages/shared-types`**: Shared types and `fixtures/plan-vectors.json`, the parity fixture both apps' plan maths is tested against.
- **`docs/`**: Technical specs, use case breakdown (`USECASE_BREAKDOWN.md`), architecture designs, sequence diagrams, and agent configs (`docs/agents/`).

---

## Navigation rules

- **Logo**: on every page the logo goes to the brand site's home page. In `apps/web` and `apps/hub` use `homeUrl()`; in `apps/site` use `/`.
- **Back button**: use `BackLink` from `@g-ai/ui`. It returns to the page the visitor came from, including a page on another site, and falls back to its `fallbackHref` when nothing is behind the page (bookmark, new tab). Do not hard-code a back destination.
- Both rules are covered by `e2e/navigation.spec.ts`.

## Commands (run before pushing)

- Backend (`apps/backend`): `pip install -r requirements.txt`, `python -m pytest -q`, `alembic check` after model changes.
- Web (npm workspaces, install from the repo root): `npm ci`, then in `apps/hub`, `apps/site` and `apps/web`: `npm run typecheck`, `npm run lint`, `npm test` (web), `npm run build`.
- CI (`.github/workflows/ci.yml`) runs all of the above.

## Engineering Guidelines & Cybersecurity Rules

1. **Security Mindset & Proactive Audits**:
   - Actively reference and apply secure patterns (OWASP Top 10, CWE mitigation, API security).
   - Never commit or hardcode secrets, API keys, credentials, or private tokens. Always read from `.env` or sanitized environment configurations.
   - Enforce robust input validation, output encoding, and parameterized database queries (SQLAlchemy ORM/parameterized queries).
   - Validate authentication, authorization checks, and session lifecycle management.
   - Follow the principle of least privilege, zero-trust network boundaries, and secure logging without leaking sensitive personal health data (PHI/BIA biometrics).

2. **Frontend Standards (`apps/web`)**:
   - 60 FPS silky micro-interactions with hardware-accelerated CSS/SVG rather than heavy blocking 3D assets. 3D and video are lazy-loaded enhancements under `docs/agents/motion-media.md`.
   - Dynamic responsiveness across mobile, tablet, and widescreen viewports.
   - Strict TypeScript safety with zero build errors (`npm run build`).

3. **Backend Standards (`apps/backend`)**:
   - Async-first Python design (`async def` with SQLAlchemy `AsyncSession`).
   - Strong schema validation with Pydantic schemas separating Request models from Response models.
