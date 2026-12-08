# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Vietnamese adults training at home who want realistic 28-day body recomposition (fat loss, strength, or Pilates core/posture alignment) without guesswork or gym dependency.

## Product Purpose

G-AI Coach (`apps/web`) turns a 2-minute body and goal quiz into a personalized 28-day calorie and workout plan, visualizes plausible 28-day posture and physique progression (Digital Twin), and guides daily execution on `/today` with nutrition/habit tracking and real-time browser camera form coaching (AI Live PT Studio).

## Positioning

Combines realistic, safety-floored Vietnamese coaching math (BMI ≥ 18.5 target floor, shared parity fixture with FastAPI), privacy-first Digital Twin visualization (explicit opt-in consent, short-lived signed image URLs), and client-side MediaPipe Pose live rep/form feedback in one browser app—working both in guest mode (`localStorage`) and authenticated sync mode.

## Operating Context

- Core routes: `/quiz` (onboarding & Day 0 photo), `/prediction` (Digital Twin 28-day timeline & telemetry), `/today` (daily dashboard, meal logger, water/fasting/habits, AI Live PT Studio), `/login` (email/password auth).
- Runs alongside `apps/site` (brand landing + Movement Goods store) and `apps/hub` (product ecosystem hub), linked via `@g-ai/ui` URL helpers (`homeUrl`, `siteUrl`, `hubUrl`, `appUrl`).
- Mobile-first usage during workouts and daily logging, plus desktop widescreen usage for reviewing the 28-day prediction timeline.

## Capabilities and Constraints

- Primary language: Vietnamese (`lang="vi"`).
- Frontend: Next.js 15 App Router, React 19, Tailwind CSS with `@g-ai/ui` preset, Lucide icons.
- Backend proxy: `/api/v1/*` rewritten to FastAPI (`apps/backend`); `/api/prediction/*` currently served by Next.js route handlers.
- Privacy & safety: Day 0 photos require explicit revocable consent; prediction images are never publicly exposed; disclaimers clarify simulations are illustrative.
- Navigation invariants: logo links to `homeUrl()`, back navigation uses `BackLink` from `@g-ai/ui`.

## Brand Commitments

- Brand name: G-AI / G-AI Coach.
- Tone: Clear, supportive, grounded Vietnamese coaching—never overpromising unrealistic transformations.

## Product Principles

1. Honest, grounded progression over hype: realistic 28-day deltas, safe BMI floors, and clear disclaimers.
2. Frictionless daily execution: guest mode works immediately; authenticated mode syncs seamlessly.
3. Privacy by default for body imagery and biometric inputs.
4. Consistent design foundation across `apps/web`, `apps/site`, and `apps/hub` via `@g-ai/ui`.
