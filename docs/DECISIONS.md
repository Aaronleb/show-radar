# Decisions — Show Radar

This is the durable decision record for cross-machine continuation. Keep this concise and link to `PRD-演出雷达.md` or `CLAUDE.md` for full context.

## D1 — Discovery Layer, Not Purchase Or Detail Completion

Show Radar helps the user discover events worth attention. Purchase, full detail completion, and anti-bot-heavy detail scraping stay on original platforms.

## D2 — Backend Is The Source Of Truth

The iOS app should not infer business logic that belongs in backend scoring, filtering, subscription, or summary semantics.

## D3 — Daily Summaries Must Be Frozen Snapshots

Daily summary output should persist the event payload as-of summary time instead of rereading mutable event rows later. This preserves the meaning of "today's summary" after rescoring or data changes.

## D4 — Product Surface Is Four Real Tabs

The supported iOS tabs are 当日摘要 / 全部演出 / 偏好管理 / 设置. Do not preserve mockup-only tabs, fake screens, or unsupported Settings controls.

## D5 — No Fake Notification Surface

Do not add push notification toggles or notification UI unless backend and delivery behavior actually exist.

## D6 — Hard Sources Use Assisted Local Capture

Sources with strong anti-bot behavior, especially 大麦, should use assisted-local capture/RPA plus import API rather than the cloud main crawler path.

## D7 — Do Not Fix Bugs By Deleting Features

Preserve existing intended behavior unless the user explicitly asks to remove it. Fix the cause.

## D8 — Damai List Automation Is Local, Structured, And Bounded

Damai nationwide and keyword lists may run in a local visible Chrome profile. Parse list JSON first, DOM second, and LLM only for unknown structures. Reuse one browser context, validate real AJAX page numbers, stop on empty/repeated/last/configured-max pages, and never scrape detail pages or bypass verification. Cloud Damai remains disabled; cloud synchronization uses the import API.

## D9 — Event Ranges Expire At Their End Date

A date range remains active until its normalized end date, not its start date. Collection filters, event queries, counts, and daily summaries share this rule. Empty or unparseable dates such as “待定” remain visible.

## D10 — Web Dashboard Is Static, Same-Origin, And Read-Only

The FastAPI service hosts the Web monitoring dashboard from `web/` using HTML, CSS, and vanilla JavaScript. Do not add a Node build chain for this surface. Reuse existing APIs, keep business data behind existing bearer auth, and do not add collection triggers or subscription/preference mutation controls. Source cards must distinguish configuration/counts from real health checks.

## D11 — Event Discovery Precedes Monitoring And Sorts On The Server

The Web page leads with a semantic ticket information table rather than operational charts. Event and on-sale time sorting uses whitelisted `/api/events` parameters so pagination remains correct. Missing or unparseable sort values stay last in both directions; on-sale sorting falls back to event time. The browser preserves the loaded item count across refreshes, and missing values remain visibly “待定” rather than invented values. Mobile keeps the same table horizontally scrollable with a sticky event column instead of switching to cards.

## D12 — Tickets And Collection Monitoring Are Independent Routes

`/` is the ticket-only homepage; `/monitoring` is the standalone collection overview. They use normal linked tabs and separate HTML documents rather than hiding both views in one page. Shared JavaScript must initialize from `body[data-page]`, and each route only requests its own data. Do not add monitoring hero/metrics to the homepage or ticket-table requests to the monitoring page.
