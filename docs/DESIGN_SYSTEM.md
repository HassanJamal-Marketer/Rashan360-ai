# Rashan360 AI — Design System

## 1. Brand Identity
- **Application**: Rashan360 AI (`Team: Agents of Change`)
- **Tagline**: *Every Rupee Matters. Every Household Counts.*
- **SVG Mark**: Original basket + 360-degree circular lifecycle motif (`frontend/public/favicon.svg`, `frontend/src/components/shared/Brand.tsx`).

## 2. Color Tokens (`frontend/src/index.css`)
| Token | Hex | Role |
| :--- | :--- | :--- |
| `--color-brand-primary` | `#14532D` | Primary actions, active nav, financial highlights |
| `--color-brand-accent` | `#16A34A` | Focus rings, positive progress, hover borders |
| `--color-brand-soft` | `#DCFCE7` | Soft green surfaces, icon badges, positive banners |
| `--color-surface-bg` | `#F8FAFC` | Application page background |
| `--color-surface-card` | `#FFFFFF` | Card and modal surfaces |
| `--color-ink-main` | `#0F172A` | Primary headings and values |
| `--color-ink-muted` | `#64748B` | Secondary labels and helper text |
| `--color-border-subtle` | `#E2E8F0` | 1px card and input borders |
| `--color-status-warning` | `#D97706` | Warnings, discrepancies, pending feeds |
| `--color-status-danger` | `#DC2626` | Overspent budget, destructive actions, errors |
| `--color-status-info` | `#2563EB` | Informational notices, phase-pending disclosures |

## 3. Typography & Localization
- **English**: `Inter` with system UI sans-serif fallback.
- **Urdu (RTL)**: `Noto Sans Arabic` activated automatically when `html[dir="rtl"]`.
- **Financial Numerals**: `.tabular-nums` (`font-variant-numeric: tabular-nums`) on all PKR figures, quantities, and dates.

## 4. Accessibility & Interaction Rules
- Minimum `44px` (`min-h-11` / `h-11 w-11`) touch targets on buttons, links, and form controls.
- High-contrast `:focus-visible` outlines (`2px solid #16A34A`).
- Status communicated with icons + text labels, never color alone.
- `@media (prefers-reduced-motion: reduce)` disables transitions and animations.
- Logical spacing (`ms-*`, `me-*`, `ps-*`, `pe-*`, `border-e`) for clean LTR and Urdu RTL mirroring.
