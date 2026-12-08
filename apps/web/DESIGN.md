---
name: G-AI Coach
description: Warm editorial Vietnamese health coaching app with coral-orange accents, dual light/dark semantic surfaces, and tabular telemetry.
colors:
  page-light: "#FAF8F5"
  surface-light: "#FFFFFF"
  sunken-light: "#F3EFE9"
  ink-light: "#1C1917"
  ink-muted-light: "#57534E"
  ink-faint-light: "#736C65"
  line-light: "#E5DFD6"
  page-dark: "#0A0908"
  surface-dark: "#151311"
  sunken-dark: "#1F1C19"
  ink-dark: "#F5F2EC"
  ink-muted-dark: "#B5AEA5"
  ink-faint-dark: "#8F877D"
  line-dark: "#2C2824"
  brand: "#FF5A36"
  brand-soft: "#FF6B4A"
  brand-deep: "#E04825"
  brand-contrast: "#1F0F0A"
  brand-text-light: "#C4401C"
  brand-text-dark: "#FF7A5C"
  brand-action: "#C93E1A"
  brand-action-hover: "#AE3A1C"
  positive-light: "#187A50"
  positive-dark: "#5FD39A"
  danger-light: "#B42318"
  danger-dark: "#FF8A7A"
typography:
  display:
    fontFamily: "Archivo, Inter, system-ui, sans-serif"
    fontSize: "2.25rem"
    fontWeight: 800
    lineHeight: 1.15
    letterSpacing: "-0.025em"
  heading:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.02em"
  body:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: "0em"
  label:
    fontFamily: "Inter, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "0.01em"
rounded:
  md: "0.75rem"
  xl: "1rem"
  2xl: "1.25rem"
  3xl: "1.75rem"
  full: "9999px"
spacing:
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.brand}"
    textColor: "{colors.brand-contrast}"
    rounded: "{rounded.full}"
    padding: "12px 24px"
  button-primary-hover:
    backgroundColor: "{colors.brand-deep}"
  card-surface:
    backgroundColor: "{colors.surface-light}"
    textColor: "{colors.ink-light}"
    rounded: "{rounded.3xl}"
    padding: "20px"
  card-surface-dark:
    backgroundColor: "{colors.surface-dark}"
    textColor: "{colors.ink-dark}"
    rounded: "{rounded.3xl}"
    padding: "20px"
---

## Overview

G-AI Coach (`apps/web`) shares the `@g-ai/ui` design foundation with `apps/site` and `apps/hub`. It pairs a warm off-white editorial canvas (`#FAF8F5`) and espresso-black dark mode (`#0A0908`) with a single coral-orange signal accent (`#FF5A36`) and Vietnamese-ready `Archivo` + `Inter` typography.

## Colors

- **Semantic tokens (`packages/ui/src/styles.css`, `packages/ui/tailwind-preset.js`)**: `bg-page`, `bg-surface`, `bg-sunken`, `text-ink`, `text-ink-muted`, `text-ink-faint`, `border-line`, `text-brand-text`, `positive`, `danger`. All switch automatically under `[data-theme="dark"]`.
- **Brand fills**: Use `bg-brand` (`#FF5A36`) with `text-brand-contrast` (`#1F0F0A`, 5.5:1 contrast) for primary actions. Legacy `bg-brand-action` (`#C93E1A`) with white text (5.0:1) still exists on older screens.
- **Known drift**: `/prediction`, `/quiz`, `/login`, and `workout` still contain hardcoded `stone-*` and `bg-canvas-dark` classes; new and refactored UI should converge on `@g-ai/ui` semantic tokens.

## Typography

- **Body (`font-sans`)**: `Inter` (Latin + Vietnamese), `font-variant-numeric: tabular-nums` globally for aligned weight, calorie, and rep metrics.
- **Display (`font-display`)**: `Archivo` with condensed width axis (`"wdth" 78`), opt-in for one hero headline per screen in the app.
- **Headings**: `text-wrap: balance` on `h1`, `h2`, `h3`.

## Layout

- Centered `max-w-7xl` containers on desktop (`px-4 sm:px-6 lg:px-8`), single-column mobile-first flow with sticky top header (`h-16`) and sticky bottom controls on mobile where needed (e.g., `/prediction` timeline scrubber).
- Touch targets maintain `min-h-11` (`44px`) on interactive controls.

## Elevation & Depth

- Flat layered surfaces (`bg-page` → `bg-surface` → `bg-sunken`) separated by `1px` `border-line` hairlines rather than heavy drop shadows.
- Subtle utility shadows (`shadow-card`, `shadow-soft`, `shadow-glow`) reserved for floating overlays, sticky bars, and modals.

## Shapes

- Soft, organic rounding: `rounded-xl` / `rounded-2xl` for controls and list cards, `rounded-3xl` (`1.75rem`) for primary containers and modals, `rounded-full` for primary CTAs and pills.

## Components

- Shared `@g-ai/ui` primitives: `BrandLogo`, `BackLink`, `SlidingTabs`, `NotFoundPage`, plus CSS motion classes (`.t-dropdown`, `.t-modal`, `.t-tabs`, `.t-backdrop`, `.t-page-slide`) respecting `prefers-reduced-motion`.
- App feature surfaces: `MorphingAvatar`, `TimelineScrubber`, `TelemetryHud`, `HotspotsFilter`, `WeeklyRoadmapAccordion`, `PlanSummaryCard`, `BodyCalibrationModal`, `MealLoggerSection`, `LiveWorkoutStudio`.

## Do's and Don'ts

- **Do** use `@g-ai/ui` semantic tokens (`bg-page`, `bg-surface`, `text-ink`, `border-line`, `bg-brand` + `text-brand-contrast`) so light and dark themes stay synchronized.
- **Do** keep one primary CTA per header/view and preserve `min-h-11` touch targets.
- **Don't** introduce legacy named palettes (`cream`, `peach`, `sage`, `ecru`) or raw hex dark backgrounds in new UI.
- **Don't** hardcode back links or logo destinations; always use `BackLink` and `homeUrl()` from `@g-ai/ui`.
