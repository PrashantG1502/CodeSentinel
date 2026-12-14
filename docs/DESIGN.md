# CodeSentinel — DESIGN.md

> **Status:** Draft — Direction agreed, detailed specs not finalized. Designed in **Stitch**. See [docs/DECISIONS.md](DECISIONS.md).

---

## 1. Design Direction (Agreed)

| Aspect | Direction |
|---|---|
| **Visual theme** | Hybrid (light/dark) — system preference + manual toggle |
| **Information density** | Balanced — not cramped, not sparse |
| **Entry screen** | Dashboard (first authenticated screen) |
| **Design tool** | **Stitch** — all UI/UX exploration and design happens here |
| **Implementation** | Antigravity implements from Stitch designs |

---

## 2. Design Principles

| Principle | Description |
|---|---|
| **Developer-first** | Optimize for developers reading findings, not marketing |
| **Actionable clarity** | Every finding shows: what, where, severity, suggested action |
| **Trust transparency** | Show runner status, isolation level, what was checked |
| **Low friction** | Minimal clicks from code submit → findings review |
| **Responsive by default** | Works on laptop, desktop, tablet (mobile post-MVP) |
| **Accessible** | WCAG 2.1 AA target — semantic HTML, focus states, contrast |

---

## 3. Layout & Responsive Behavior

### 3.1 Page Structure (Proposed)

```mermaid
flowchart TB
    subgraph Layout["Page Layout"]
        Header["Header\nLogo | User Menu | Theme Toggle"]
        Sidebar["Sidebar (Collapsible)\nNavigation | Recent Runs"]
        Main["Main Content\nDashboard / Findings / Settings"]
        Footer["Footer\nLinks | Version"]
    end

    Header --> Main
    Sidebar --> Main
    Main --> Footer
```

### 3.2 Breakpoints (Proposed)

| Breakpoint | Width | Behavior |
|---|---|---|
| Mobile | < 640px | Sidebar → drawer; stacked cards |
| Tablet | 640–1024px | Sidebar collapsible; 2-col findings grid |
| Desktop | ≥ 1024px | Full sidebar; 3-col findings grid |
| Wide | ≥ 1440px | Max-width container; centered |

---

## 4. Navigation Model (Proposed)

| Route | Purpose | Auth |
|---|---|---|
| `/` | Landing (signed out) / Dashboard (signed in) | Optional |
| `/signin` | Google / GitHub sign-in | Public |
| `/run/new` | Create verification run | Required |
| `/run/:id` | Findings detail + actions | Required |
| `/settings` | Account, MFA, connected accounts | Required |
| `/settings/theme` | Theme preference | Required |

---

## 5. Component Conventions (Proposed)

| Component | States | Notes |
|---|---|---|
| **Button** | Default, Hover, Active, Disabled, Loading | Primary, Secondary, Ghost variants |
| **Card** | Default, Hover, Selected, Loading | Findings cards, run summary cards |
| **Badge** | Success, Warning, Error, Info, Neutral | Severity, status, MFA method |
| **Input** | Default, Focus, Error, Disabled | Code input, search, forms |
| **Dropdown/Select** | Default, Open, Focus, Disabled | Language select, action menus |
| **Table** | Default, Sorting, Loading, Empty | Findings list, run history |
| **Modal/Dialog** | Open, Closing, Confirm | Destructive actions, MFA enrollment |
| **Toast/Notification** | Success, Error, Warning, Info | Async action feedback |
| **Skeleton/Placeholder** | Pulse, Wave | Loading states for cards, tables |
| **Empty State** | Illustrated, Actionable | No runs, no findings, no connected repos |

---

## 6. Component States (Required for All)

| State | Visual Treatment |
|---|---|
| **Loading** | Skeleton screens or spinner in context |
| **Empty** | Illustration + helpful copy + primary action |
| **Error** | Inline error (forms) / toast + retry action |
| **Success** | Toast confirmation + updated UI |
| **Disabled** | Reduced opacity, not-interactive cursor |
| **Focus** | Visible focus ring (WCAG 2.1 AA) |

---

## 7. Hybrid Theme Specification (Proposed)

### 7.1 Color Tokens (Semantic)

| Token | Light | Dark | Usage |
|---|---|---|---|
| `--bg-primary` | `#ffffff` | `#0f1115` | Page background |
| `--bg-secondary` | `#f6f7f9` | `#181a1f` | Card, sidebar |
| `--bg-tertiary` | `#edeff3` | `#23262d` | Hover, input bg |
| `--text-primary` | `#111315` | `#eaeef4` | Headings, body |
| `--text-secondary` | `#4b5159` | `#9aa3ad` | Subtext, labels |
| `--border-subtle` | `#dfe2e8` | `#2d3139` | Dividers, card borders |
| `--border-focus` | `#3b82f6` | `#60a5fa` | Focus rings |
| `--accent-primary` | `#2563eb` | `#3b82f6` | Primary actions, links |
| `--accent-success` | `#059669` | `#10b981` | Success, passed |
| `--accent-warning` | `#d97706` | `#f59e0b` | Warning, medium severity |
| `--accent-error` | `#dc2626` | `#ef4444` | Error, high severity |
| `--accent-info` | `#0891b2` | `#06b6d4` | Info, low severity |

### 7.2 Theme Toggle
- **Default:** System preference (`prefers-color-scheme`)
- **Manual override:** Persisted in localStorage / user settings
- **Transition:** Smooth (150ms) on toggle

---

## 8. Dashboard — First Screen (Agreed)

### 8.1 Layout (Proposed)
```
┌─────────────────────────────────────────────────────────────┐
│ Header: CodeSentinel  |  Theme  |  User Menu                │
├──────────────┬──────────────────────────────────────────────┤
│              │                                            │
│  Sidebar     │  Main:                                     │
│  ────────    │  ┌──────────────────────────────────────┐  │
│  Dashboard ● │  │  Welcome back, [name]                │  │
│  Runs        │  │  [New Verification Run]  ← Primary   │  │
│  Settings    │  ├──────────────────────────────────────┤  │
│              │  │  Recent Runs (cards/table)           │  │
│              │  │  ┌─────┐ ┌─────┐ ┌─────┐            │  │
│              │  │  │Run 1│ │Run 2│ │Run 3│  ...       │  │
│              │  │  └─────┘ └─────┘ └─────┘            │  │
│              │  └──────────────────────────────────────┘  │
└──────────────┴──────────────────────────────────────────────┘
```

### 8.2 Dashboard Cards (Proposed)
- **New Run CTA** — prominent, above fold
- **Recent Runs** — last 5, status badge, timestamp, one-click to findings
- **Quick Stats (Optional)** — total runs, passed/failed, avg duration

---

## 9. Findings Review Screen (Proposed)

### 9.1 Layout
```
┌─────────────────────────────────────────────────────────────┐
│ Header                                                      │
├──────────────┬──────────────────────────────────────────────┤
│ Sidebar      │  Findings Toolbar:                           │
│              │  [Filter: Severity ▼] [Search...] [Sort ▼]   │
├──────────────┼──────────────────────────────────────────────┤
│              │  Findings List (cards or table):             │
│              │  ┌────────────────────────────────────────┐  │
│              │  │ 🔴 HIGH  │ unused-variable  │ main.ts  │  │
│              │  │          │ Line 42          │ [Fix]    │  │
│              │  ├────────────────────────────────────────┤  │
│              │  │ 🟡 MED   │ missing-await    │ api.ts   │  │
│              │  │          │ Line 17          │ [View]   │  │
│              │  └────────────────────────────────────────┘  │
└──────────────┴──────────────────────────────────────────────┘
```

### 9.2 Finding Detail Modal (Proposed)
- **Header:** Severity badge, rule name, file:line
- **Code snippet:** Syntax highlighted, issue highlighted
- **Description:** What, why, impact
- **Suggested fix:** Code diff or explanation
- **Actions:** [Accept Fix] [Dismiss] [View Rule Docs]

---

## 10. Accessibility (WCAG 2.1 AA Target)

| Requirement | Implementation |
|---|---|
| **Color contrast** | ≥ 4.5:1 text, ≥ 3:1 UI components |
| **Focus indicators** | Visible ring on all interactive elements |
| **Keyboard navigation** | All actions reachable, logical tab order |
| **Semantic HTML** | `<button>`, `<nav>`, `<main>`, `<section>`, headings |
| **ARIA labels** | Icon-only buttons, dynamic regions |
| **Live regions** | Toast notifications, loading state changes |
| **Reduced motion** | Respect `prefers-reduced-motion` |
| **Zoom** | Functional at 200% browser zoom |

---

## 11. Stitch Workflow (Agreed)

```mermaid
flowchart LR
    A[Stitch: Explore & Design] --> B[Stitch: Prototype Screens]
    B --> C[Team Review in Stitch]
    C --> D{Approved?}
    D -->|No| B
    D -->|Yes| E[Export Design Specs]
    E --> F[Antigravity: Implement]
    F --> G[Visual Regression Check]
```

**Handoff artifacts from Stitch:**
- Screen designs (Figma/Stitch links)
- Component library (if created in Stitch)
- Color tokens, spacing scale, typography
- Interaction prototypes (transitions, modals, toasts)
- Responsive behavior specs

---

## 12. Placeholders for Approved Design Links

| Screen | Stitch Link | Status |
|---|---|---|
| Dashboard | `[TBD]` | ⏳ Not started |
| Sign-in | `[TBD]` | ⏳ Not started |
| New Run | `[TBD]` | ⏳ Not started |
| Findings List | `[TBD]` | ⏳ Not started |
| Finding Detail | `[TBD]` | ⏳ Not started |
| Settings | `[TBD]` | ⏳ Not started |

> [!NOTE]
> **Do not fabricate final screen specifications.** All designs must come from Stitch and be approved before implementation.

---

## 13. Related Documents

- [README.md](../README.md)
- [docs/PRODUCT.md](PRODUCT.md) — User journey
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Component boundaries
- [docs/DECISIONS.md](DECISIONS.md) — Design decisions
- [docs/DEVELOPMENT.md](DEVELOPMENT.md) — Implementation workflow

---

*Last updated: Phase 0 documentation. Designs are explored in Stitch; this document captures agreed direction only.*
