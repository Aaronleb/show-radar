# Project Log — Show Radar

Keep this as a concise milestone log for cross-machine continuation. Detailed session memories may live in Codex memory or the user's KB, but this repo should carry enough context to resume safely.

## 2026-12-06 — Separate Ticket And Monitoring Routes

- Split the Web UI into `/` (ticket table only) and `/monitoring` (run hero, metrics, trends, sources, and recent runs), connected by linked page tabs.
- Added the static monitoring route and separate HTML documents with `body[data-page]` initialization; each page requests only its own data.
- Preserved table sorting/pagination/mobile scrolling and monitoring refresh with native browser navigation history.
- Validation: 86 tests passed; route DOM isolation, page-specific API requests, tabs, direct URLs, back/forward, both page functions, mobile layouts, screenshots, and console were verified.
- Design and implementation notes: `docs/plans/2026-12-06-separate-monitoring-page-design.md` and `docs/plans/2026-12-06-separate-monitoring-page-implementation.md`.

## 2026-12-06 — Ticket-First Homepage Table

- Replaced the primary event cards with an eight-column semantic ticket table containing title/artist, performance time, on-sale time, city, venue, formatted price, source, and official link.
- Preserved both time sorts, directions, unknown-last behavior, 12-item loading, load-more, refresh preservation, and list errors without changing the API.
- Kept mobile on the same table with horizontal container scrolling and a sticky event column; no page-level overflow.
- Validation: 85 tests passed; browser checks covered real prices/venues, 12-to-24 loading, sorts/directions, links, desktop/mobile light/dark layouts, mobile scrolling/sticky column, and console.
- Design and implementation notes: `docs/plans/2026-12-06-ticket-table-web-design.md` and `docs/plans/2026-12-06-ticket-table-web-implementation.md`.

## 2026-12-06 — Event-First Web Browser And Time Sorting

- Made upcoming shows the primary Web surface with responsive cards containing performance time, on-sale time, artist, venue, source, and official links.
- Added whitelisted server-side event/on-sale sorting, both directions, unknown-last behavior, and 12-item pagination with load-more.
- Preserved loaded counts across refresh and added independent list loading/error states; missing on-sale values display TBD without changing collection scope.
- Validation: 85 tests passed; real browser checks covered 12-to-24 loading, refresh preservation, both sorts/directions, offline retry, desktop/mobile light/dark layouts, links, and console.
- Design and implementation notes: `docs/plans/2026-12-06-event-first-web-design.md` and `docs/plans/2026-12-06-event-first-web-implementation.md`.

## 2026-12-06 — Read-Only Web Monitoring Dashboard

- Added an Apple-style responsive dashboard served by FastAPI with no Node dependencies or new business APIs.
- Added real metrics, SVG run trends, source configuration/counts, recent runs, upcoming events, automatic refresh, session-scoped bearer auth, and stale/offline states.
- Validation: 80 backend tests passed; desktop/mobile light/dark browser checks, refresh, offline recovery, event links, and console checks passed.
- Design and implementation notes: `docs/plans/2026-12-06-web-dashboard-design.md` and `docs/plans/2026-12-06-web-dashboard-implementation.md`.

## 2026-12-06 — Damai Nationwide Concert Discovery

- Added local visible-browser nationwide concert discovery while preserving artist/city keyword tasks and the cloud-disabled boundary.
- Added structured list JSON/DOM parsing with LLM fallback, browser reuse, bounded real AJAX pagination, raw capture envelopes, and explicit anti-bot/error states.
- Added pre-upsert expired-event filtering and aligned API/count/summary range semantics to use the range end date.
- Validation: 77 backend tests passed; real pages `[1, 2]` produced 60 events, the `周杰伦` keyword produced 4, same-capture replay inserted no duplicates, and the real events API returned future Damai events.
- Design and implementation notes: `docs/plans/2026-12-06-damai-concert-discovery-design.md` and `docs/plans/2026-12-06-damai-concert-discovery-implementation.md`.

## 2026-06-28 — Cross-Machine Context Files

- Added `PROJECT_STATE.md`, `docs/DECISIONS.md`, `docs/PROJECT_LOG.md`, and `docs/HANDOFF.md`.
- Purpose: make the repo self-describing for Codex/Claude on different machines without relying on prior chat history.

## Existing Context To Preserve

- `CLAUDE.md` is the detailed project working agreement.
- `AGENTS.md` is the Codex-facing mirror of key rules.
- `PRD-演出雷达.md` is the product/build spec and should outrank older UI memory.
