# Handoff — Show Radar

Start here after `AGENTS.md`.

## Read First

1. `CLAUDE.md`
2. `PROJECT_STATE.md`
3. `PRD-演出雷达.md`
4. `docs/DECISIONS.md`
5. Current `git status -sb` and diff

## Before Editing

- Reconcile the request with the current PRD and actual code.
- If a design handoff conflicts with implemented capability, prefer the PRD and real product boundary.
- Keep changes narrow; do not invent endpoints, tabs, or unsupported UI.

## Verification

- Backend: `./venv/bin/pytest`
- iOS: backend tests are not enough. Use an Xcode/iOS build when Swift changes are made, or state clearly if the user will build manually.

## Web Dashboard

- `app/api.py` serves `web/index.html` at `/`, `web/monitoring.html` at `/monitoring`, and assets from `/static/`; no Node build is required. The homepage must remain ticket-only.
- `web/static/app.js` initializes from `body[data-page]`: events loads only `eventBrowser`; monitoring loads only health/metrics/runs/subscriptions. Do not initialize both page flows on either route.
- `eventBrowser` owns 12-item pagination, sorting, load-more, and loaded-count preservation; `renderTicketRows` safely renders the eight-column table. Shared code also handles SVG, auth, refresh, and offline states.
- `web/static/app.js` owns same-origin API reads, SVG rendering, visible-page refresh, session-scoped auth, and stale/offline states. Its independent `eventBrowser` state owns 12-item pagination, sorting, load-more, and loaded-count preservation; `renderTicketRows` safely renders the eight-column ticket table.
- Mobile ticket data stays in the horizontally scrollable `.ticket-table-wrap`, with the first column sticky. Do not add page-level horizontal overflow or replace it with a separate card UI.
- `/api/events` accepts only whitelisted `sort=event_date|on_sale_time` and `order=asc|desc`; keep unknown values last in both directions.
- Keep the dashboard read-only and do not infer per-source health from aggregate run results.
- Browser validation screenshots are under `docs/web-dashboard-*.png` and `docs/web-monitoring.png`; local URLs are `http://127.0.0.1:8000/` and `/monitoring` when Uvicorn is running.

## Damai Local Collection

- Configuration and usage: `README.md` and `LOCAL_AUTOMATION.md`; architecture: `ARCHITECTURE.md`.
- `sources/damai.py` owns visible-browser lifecycle and real AJAX pagination; `sources/damai_parser.py` is the pure JSON/DOM parser.
- Do not revert to changing only `currPage` in the SPA navigation URL: that returns page 1 again. Subsequent pages must use the captured `searchajax` URL and validate `pageData.currentPage`.
- Keep `sources.damai.enabled: false` in cloud config. Human verification is allowed locally; headless or verification bypass is not.
- Runtime validation data lives under ignored `data/`; do not commit the local DB, raw captures, browser profile, or generated summaries.

## Closeout

When the user asks to wrap up:

1. Update `PROJECT_STATE.md`.
2. Record new decisions in `docs/DECISIONS.md`.
3. Record milestones in `docs/PROJECT_LOG.md`.
4. Commit and push if requested.
5. Deploy/update server only when the request includes that scope.
