# Project State — Show Radar

Last updated: 2026-12-06

## Current Status

Show Radar is a single-user live-event discovery product. The backend collects and normalizes events, scores them against the user's preferences, freezes daily summaries, and serves a SwiftUI iOS app plus a read-only Web monitoring dashboard.

The Web UI is served by FastAPI from `web/` with no Node runtime and two independent routes: `/` contains only the ticket table and its controls, while `/monitoring` contains the run-status hero, collection metrics, SVG trends, sources, and recent runs. Shared JavaScript initializes by `body[data-page]`, so each route requests only its own data. The ticket table keeps performance/on-sale times, venue, formatted price, source, sorting, 12-item pagination, and mobile horizontal scrolling with a sticky event column.

Damai now supports local visible-browser collection for nationwide concerts and existing artist/city keyword searches. It uses list JSON/DOM parsing before LLM fallback, validates real AJAX pagination, filters expired events, and keeps the browser/profile out of the cloud worker.

The product is intentionally a discovery layer. Event purchase and detail completion remain on source platforms.

## Source Of Truth

- Agent working agreement: `CLAUDE.md`
- Codex entrypoint: `AGENTS.md`
- Product/build spec: `PRD-演出雷达.md`
- Architecture: `ARCHITECTURE.md`
- Deployment: `DEPLOYMENT.md`
- Long-term decisions: `docs/DECISIONS.md`
- Milestone log: `docs/PROJECT_LOG.md`
- Next-agent handoff: `docs/HANDOFF.md`

## Current Product Boundaries

- Backend is the single source of truth.
- iOS has exactly four tabs: 当日摘要 / 全部演出 / 偏好管理 / 设置.
- Web is a read-only monitoring surface; it must not add collection triggers, subscription editing, or other mutation controls.
- No fake UI for unsupported features.
- No detail-page scraping; cards link back to source platforms.
- No push-notification UI unless a real backend exists.
- Hard sources such as 大麦 stay local. Damai may automate visible-browser list capture with human verification; cloud sync still uses the import API and the cloud worker keeps Damai disabled.

## Next-Step Protocol

Before any code changes:

1. Read `AGENTS.md`, `CLAUDE.md`, and `PRD-演出雷达.md`.
2. Check `git status -sb` and current diff.
3. If backend behavior is involved, verify code paths and tests before documenting TODOs.
4. If iOS behavior is involved, remember backend tests do not validate Swift.

## Validation State

- Backend: `86 passed` on 2026-12-06.
- Web browser: `/` contains no monitoring DOM and requests only event data; `/monitoring` contains no ticket table and requests health/run/subscription/count data. Tab navigation, direct URLs, browser back/forward, monitoring refresh, both table sorts, 12 rows, desktop/mobile light/dark layouts, mobile scrolling/sticky column, and console were verified. Screenshots: `docs/web-dashboard-desktop.png`, `docs/web-dashboard-desktop-light.png`, `docs/web-dashboard-mobile.png`, and `docs/web-monitoring.png`.
- Real Damai nationwide run: validated response pages `[1, 2]`, extracted 60 future events with no run errors.
- Real Damai artist run: `周杰伦` extracted 4 events with no run errors.
- Replaying the same captured payload twice inserted zero duplicate events. A separate live repeat legitimately observed one project enter and one leave the changing list.
- Real `GET /api/events?source=damai&date_from=2026-12-06` returned structured future events.
- No iOS files changed, so no iOS build was required.
