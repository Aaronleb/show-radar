(() => {
  "use strict";

  const REFRESH_INTERVAL = 30_000;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const SOURCES = [
    { id: "damai", name: "大麦", short: "麦", color: "#e0533d", soft: "rgba(224,83,61,.10)" },
    { id: "showstart", name: "秀动", short: "秀", color: "#2f6df0", soft: "rgba(47,109,240,.10)" },
    { id: "motianlun", name: "摩天轮", short: "摩", color: "#16997a", soft: "rgba(22,153,122,.10)" },
  ];
  const RUN_STATUSES = {
    success: "成功",
    partial_success: "部分成功",
    failed: "失败",
    running: "运行中",
    skipped: "已跳过",
  };
  const TRIGGERS = {
    cli: "命令行",
    api: "API 触发",
    validation: "验证运行",
    "local-sync": "本机同步",
    "local-computer-use": "本机辅助",
  };

  const state = {
    data: null,
    loading: false,
    lastAttempt: 0,
    lastSuccess: null,
    token: readToken(),
  };

  const eventBrowser = {
    sort: "event_date",
    order: "asc",
    items: [],
    total: 0,
    loaded: false,
    loading: false,
    requestId: 0,
    pageSize: 12,
  };

  class AuthError extends Error {}

  const $ = (id) => document.getElementById(id);
  const numberFormatter = new Intl.NumberFormat("zh-CN");
  const dateTimeFormatter = new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  const fullTimeFormatter = new Intl.DateTimeFormat("zh-CN", {
    month: "long",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });

  function readToken() {
    try {
      return sessionStorage.getItem("showRadarApiToken") || "";
    } catch {
      return "";
    }
  }

  function saveToken(token) {
    try {
      if (token) sessionStorage.setItem("showRadarApiToken", token);
      else sessionStorage.removeItem("showRadarApiToken");
    } catch {
      // The current session can still use the in-memory token.
    }
  }

  function todayParam() {
    const now = new Date();
    const year = now.getFullYear();
    const month = String(now.getMonth() + 1).padStart(2, "0");
    const day = String(now.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  }

  function parseDate(value) {
    if (!value) return null;
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  }

  function isToday(value) {
    const parsed = parseDate(value);
    if (!parsed) return false;
    const now = new Date();
    return parsed.getFullYear() === now.getFullYear()
      && parsed.getMonth() === now.getMonth()
      && parsed.getDate() === now.getDate();
  }

  function formatDateTime(value) {
    const parsed = parseDate(value);
    return parsed ? dateTimeFormatter.format(parsed).replaceAll("/", ".") : "时间未知";
  }

  function setText(id, value) {
    $(id).textContent = value;
  }

  function makeElement(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function cleanDisplayText(value) {
    return String(value || "")
      .replace(/<[^>]*>/g, "")
      .replaceAll("&amp;", "&")
      .replaceAll("&nbsp;", " ")
      .replaceAll("&lt;", "<")
      .replaceAll("&gt;", ">")
      .replaceAll("&quot;", '"')
      .replaceAll("&#39;", "'")
      .trim();
  }

  function makeSvg(tag, attributes = {}, text) {
    const node = document.createElementNS(SVG_NS, tag);
    Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, String(value)));
    if (text !== undefined) node.textContent = text;
    return node;
  }

  async function request(path) {
    const headers = { Accept: "application/json" };
    if (state.token) headers.Authorization = `Bearer ${state.token}`;
    const response = await fetch(path, { headers, cache: "no-store" });
    if (response.status === 401) throw new AuthError("API 访问令牌无效或已过期");
    if (!response.ok) throw new Error(`HTTP ${response.status} · ${path}`);
    return response.json();
  }

  function showBanner(message, retry = true) {
    const banner = $("system-banner");
    if (!message) {
      banner.hidden = true;
      return;
    }
    setText("system-message", message);
    $("banner-retry").hidden = !retry;
    banner.hidden = false;
  }

  function showAuth(invalid = false) {
    $("auth-error").hidden = !invalid;
    const dialog = $("auth-dialog");
    if (!dialog.open) dialog.showModal();
  }

  function setLoading(loading) {
    state.loading = loading;
    state.lastAttempt = Date.now();
    const button = $("refresh-button");
    button.disabled = loading;
    button.setAttribute("aria-busy", String(loading));
  }

  async function loadDashboard() {
    if (state.loading) return;
    setLoading(true);
    try {
      const requests = [
        request("/health"),
        request(`/api/events?date_from=${todayParam()}&limit=1`),
        request("/api/runs?limit=12"),
        request("/api/subscriptions"),
      ];
      const [health, events, runs, subscription] = await Promise.allSettled(requests);
      const results = { health, events, runs, subscription };
      const failures = Object.values(results).filter((result) => result.status === "rejected");

      if (failures.some((result) => result.reason instanceof AuthError)) {
        showAuth(true);
        if (!state.data) renderOffline("需要有效的 API 访问令牌才能查看监控数据。");
        else showBanner("访问令牌已失效，当前展示的是上一次成功读取的数据。", false);
        return;
      }

      if (failures.length === Object.keys(results).length) {
        if (state.data) showBanner("无法连接服务，当前展示的数据可能已过期。");
        else renderOffline("无法连接本地服务。请确认 FastAPI 已启动后重试。");
        return;
      }

      const data = {
        health: health.status === "fulfilled" ? health.value : null,
        events: events.status === "fulfilled" ? events.value : null,
        runs: runs.status === "fulfilled" ? runs.value.items || [] : null,
        subscription: subscription.status === "fulfilled" ? subscription.value : null,
        sourceCounts: {},
        sourceErrors: {},
      };

      if (data.subscription) {
        const configs = data.subscription.sources || {};
        await Promise.all(SOURCES.map(async (source) => {
          if (!configs[source.id]?.enabled) return;
          try {
            const response = await request(`/api/events?source=${source.id}&date_from=${todayParam()}&limit=1`);
            data.sourceCounts[source.id] = response.total || 0;
          } catch (error) {
            data.sourceErrors[source.id] = error.message;
          }
        }));
      }

      state.data = data;
      state.lastSuccess = new Date();
      render(data);
      if (failures.length || Object.keys(data.sourceErrors).length) {
        showBanner("部分数据暂时不可用；页面已保留可读取的内容，并将在下次刷新时重试。");
      } else {
        showBanner(null);
      }
    } catch (error) {
      if (state.data) showBanner(`刷新失败：${error.message}`);
      else renderOffline(`读取监控数据失败：${error.message}`);
    } finally {
      document.body.classList.remove("is-loading");
      setLoading(false);
    }
  }

  function renderOffline(message) {
    setText("hero-title", "暂时无法读取状态。");
    setText("hero-summary", message);
    setText("nav-status", "服务未连接");
    $("nav-dot").className = "status-dot error";
    setText("service-health", "服务连接失败");
    showBanner(message);
    ["metric-events", "metric-new", "metric-success", "metric-sources"].forEach((id) => setText(id, "—"));
    $("run-chart").hidden = true;
    $("chart-empty").hidden = false;
    $("chart-empty").querySelector("p").textContent = "暂无可展示的运行数据。";
    setText("last-updated", "更新失败");
  }

  function render(data) {
    renderHero(data);
    renderMetrics(data);
    renderSources(data);
    renderChart(data.runs);
    renderRuns(data.runs);
    setText("service-health", data.health?.status === "ok" ? "服务运行正常" : "健康状态未知");
    setText("last-updated", `更新于 ${fullTimeFormatter.format(state.lastSuccess)}`);
  }

  function renderHero(data) {
    const runs = data.runs || [];
    const latest = runs[0];
    const dot = $("nav-dot");
    let title = "还没有采集记录。";
    let summary = "启动一次采集后，运行趋势和结果会显示在这里。";
    let status = "等待采集";
    let dotClass = "status-dot";

    if (latest) {
      if (latest.status === "running") {
        title = "采集正在进行。";
        summary = "新数据正在汇总，页面会自动刷新。你可以继续查看最近已完成的运行。";
        status = "正在采集";
        dotClass = "status-dot warning";
      } else if (latest.status === "failed") {
        title = "最近一次运行需要关注。";
        summary = latest.error_summary || "最近一次采集失败，请查看运行记录中的异常信息。";
        status = "需要关注";
        dotClass = "status-dot error";
      } else if (latest.status === "partial_success") {
        title = "采集完成，部分异常。";
        summary = `已抽取 ${latest.total_extracted_events || 0} 场演出，部分来源返回异常。`;
        status = "部分异常";
        dotClass = "status-dot warning";
      } else {
        title = "采集运行正常。";
        summary = `最近运行抽取 ${latest.total_extracted_events || 0} 场演出，其中 ${latest.new_events || 0} 场为新发现。页面每 30 秒自动更新。`;
        status = "运行正常";
        dotClass = "status-dot success";
      }
    }

    $("hero-title").textContent = title;
    setText("hero-summary", summary);
    setText("nav-status", status);
    dot.className = dotClass;
    const total = data.events?.total;
    setText("radar-value", Number.isFinite(total) ? numberFormatter.format(total) : "—");
  }

  function renderMetrics(data) {
    const runs = data.runs || [];
    const eventTotal = data.events?.total;
    setText("metric-events", Number.isFinite(eventTotal) ? numberFormatter.format(eventTotal) : "—");
    setText("metric-events-note", data.events ? "全部来源 · 未过期演出" : "演出接口不可用");

    if (data.runs) {
      const todayNew = runs.filter((run) => isToday(run.started_at)).reduce((sum, run) => sum + (run.new_events || 0), 0);
      setText("metric-new", numberFormatter.format(todayNew));
      const todayRuns = runs.filter((run) => isToday(run.started_at)).length;
      setText("metric-new-note", `最近记录中 ${todayRuns} 次今日运行`);
      const completed = runs.filter((run) => ["success", "partial_success", "failed"].includes(run.status));
      const successes = completed.filter((run) => run.status === "success").length;
      setText("metric-success", completed.length ? `${Math.round(successes / completed.length * 100)}%` : "—");
      setText("metric-success-note", completed.length ? `${successes} / ${completed.length} 次完全成功` : "暂无已完成运行");
    } else {
      setText("metric-new", "—");
      setText("metric-success", "—");
    }

    const configs = data.subscription?.sources;
    if (configs) {
      const enabled = Object.entries(configs).filter(([, config]) => config?.enabled);
      setText("metric-sources", `${enabled.length} / ${Object.keys(configs).length}`);
      const names = SOURCES.filter((source) => configs[source.id]?.enabled).map((source) => source.name);
      setText("metric-sources-note", names.join(" · ") || "没有启用来源");
    } else {
      setText("metric-sources", "—");
      setText("metric-sources-note", "订阅配置不可用");
    }
  }

  function renderSources(data) {
    const container = $("source-list");
    container.replaceChildren();
    const configs = data.subscription?.sources;
    SOURCES.forEach((source) => {
      const enabled = Boolean(configs?.[source.id]?.enabled);
      const row = makeElement("div", "source-row");
      const icon = makeElement("span", "source-icon", source.short);
      icon.style.setProperty("--source-color", source.color);
      icon.style.setProperty("--source-soft", source.soft);
      const info = makeElement("div", "source-info");
      info.append(
        makeElement("span", "source-name", source.name),
        makeElement("span", `source-status${enabled ? " enabled" : ""}`),
      );
      const status = info.querySelector(".source-status");
      status.append(makeElement("i"), document.createTextNode(configs ? (enabled ? "已启用" : "未启用") : "状态未知"));
      const count = makeElement("div", "source-count");
      let value = "—";
      let note = "未来演出";
      if (!enabled) note = configs ? "未计入采集" : "配置不可用";
      else if (source.id in data.sourceCounts) value = numberFormatter.format(data.sourceCounts[source.id]);
      else if (data.sourceErrors[source.id]) note = "暂时不可用";
      count.append(makeElement("strong", "", value), makeElement("small", "", note));
      row.append(icon, info, count);
      container.append(row);
    });
  }

  function renderChart(runs) {
    const svg = $("run-chart");
    svg.replaceChildren();
    const items = (runs || []).filter((run) => !["running", "skipped"].includes(run.status)).slice(0, 10).reverse();
    svg.hidden = !items.length;
    $("chart-empty").hidden = Boolean(items.length);
    setText("trend-meta", items.length ? `最近 ${items.length} 次完成运行` : "暂无运行");
    if (!items.length) return;

    const width = 720;
    const height = 260;
    const margin = { top: 22, right: 18, bottom: 42, left: 42 };
    const innerWidth = width - margin.left - margin.right;
    const innerHeight = height - margin.top - margin.bottom;
    const baseline = margin.top + innerHeight;
    const maxValue = Math.max(5, ...items.map((run) => run.total_extracted_events || 0));
    const roundedMax = Math.ceil(maxValue / 10) * 10 || 5;
    const xAt = (index) => margin.left + (items.length === 1 ? innerWidth / 2 : index * innerWidth / (items.length - 1));
    const yAt = (value) => baseline - (value / roundedMax) * innerHeight;

    const defs = makeSvg("defs");
    const gradient = makeSvg("linearGradient", { id: "area-gradient", x1: 0, y1: 0, x2: 0, y2: 1 });
    gradient.append(
      makeSvg("stop", { offset: "0%", "stop-color": "var(--blue)", "stop-opacity": 0.18 }),
      makeSvg("stop", { offset: "100%", "stop-color": "var(--blue)", "stop-opacity": 0 }),
    );
    defs.append(gradient);
    svg.append(defs);

    for (let index = 0; index <= 4; index += 1) {
      const y = margin.top + index * innerHeight / 4;
      svg.append(makeSvg("line", { x1: margin.left, y1: y, x2: width - margin.right, y2: y, class: "chart-grid" }));
      const value = Math.round(roundedMax * (4 - index) / 4);
      svg.append(makeSvg("text", { x: margin.left - 10, y: y + 3, "text-anchor": "end", class: "chart-axis-label" }, value));
    }

    const barWidth = Math.min(14, innerWidth / Math.max(items.length * 4, 1));
    items.forEach((run, index) => {
      const value = run.new_events || 0;
      const x = xAt(index) - barWidth / 2;
      const y = yAt(value);
      const barHeight = Math.max(value === 0 ? 2 : 3, baseline - y);
      svg.append(makeSvg("rect", {
        x,
        y: value === 0 ? baseline - 2 : y,
        width: barWidth,
        height: barHeight,
        rx: Math.min(4, barWidth / 2),
        class: value === 0 ? "chart-bar-zero" : "chart-bar",
      }));
    });

    const points = items.map((run, index) => [xAt(index), yAt(run.total_extracted_events || 0)]);
    const linePath = points.map(([x, y], index) => `${index ? "L" : "M"}${x.toFixed(2)},${y.toFixed(2)}`).join(" ");
    const areaPath = `${linePath} L${points.at(-1)[0]},${baseline} L${points[0][0]},${baseline} Z`;
    svg.append(makeSvg("path", { d: areaPath, class: "chart-area" }));
    svg.append(makeSvg("path", { d: linePath, class: "chart-line" }));
    points.forEach(([x, y]) => svg.append(makeSvg("circle", { cx: x, cy: y, r: 4, class: "chart-point" })));

    items.forEach((run, index) => {
      if (![0, Math.floor((items.length - 1) / 2), items.length - 1].includes(index)) return;
      svg.append(makeSvg("text", {
        x: xAt(index),
        y: height - 12,
        "text-anchor": index === 0 ? "start" : index === items.length - 1 ? "end" : "middle",
        class: "chart-axis-label",
      }, formatDateTime(run.started_at)));
    });
  }

  function renderRuns(runs) {
    const body = $("runs-body");
    body.replaceChildren();
    setText("runs-meta", runs ? `${runs.length} 次记录` : "接口不可用");
    if (!runs?.length) {
      const row = makeElement("tr");
      const cell = makeElement("td", "table-placeholder", runs ? "暂无运行记录" : "运行记录暂时不可用");
      cell.colSpan = 5;
      row.append(cell);
      body.append(row);
      return;
    }

    runs.slice(0, 8).forEach((run) => {
      const row = makeElement("tr");
      row.append(makeElement("td", "run-time", formatDateTime(run.started_at)));
      const statusCell = makeElement("td");
      statusCell.append(makeElement("span", `status-badge ${run.status}`, RUN_STATUSES[run.status] || run.status));
      row.append(statusCell);
      row.append(makeElement("td", "", numberFormatter.format(run.total_extracted_events || 0)));
      row.append(makeElement("td", "", numberFormatter.format(run.new_events || 0)));
      const hasError = Boolean(run.error_summary);
      const detail = hasError ? run.error_summary.split("\n")[0] : (TRIGGERS[run.trigger] || run.trigger || "—");
      const detailCell = makeElement("td");
      const detailText = makeElement("span", `run-detail${hasError ? " error" : ""}`, detail);
      if (hasError) detailText.title = run.error_summary;
      detailCell.append(detailText);
      row.append(detailCell);
      body.append(row);
    });
  }

  function safeExternalUrl(value) {
    if (!value) return null;
    try {
      const url = new URL(value);
      return ["https:", "http:"].includes(url.protocol) ? url.href : null;
    } catch {
      return null;
    }
  }

  function renderEventSkeletons() {
    const container = $("event-list");
    container.replaceChildren();
    for (let index = 0; index < 6; index += 1) {
      const row = makeElement("tr", "ticket-skeleton-row");
      const cell = makeElement("td");
      cell.colSpan = 8;
      cell.append(makeElement("div", "ticket-row-skeleton"));
      row.append(cell);
      container.append(row);
    }
  }

  function updateEventBrowser() {
    document.querySelectorAll(".sort-segment button").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.sort === eventBrowser.sort));
      button.disabled = eventBrowser.loading;
    });
    const orderButton = $("sort-order");
    orderButton.dataset.order = eventBrowser.order;
    orderButton.disabled = eventBrowser.loading;
    orderButton.setAttribute("aria-label", eventBrowser.order === "asc" ? "当前升序，切换为降序" : "当前降序，切换为升序");
    setText("sort-order-label", eventBrowser.sort === "on_sale_time"
      ? (eventBrowser.order === "asc" ? "最早开票" : "最晚开票")
      : (eventBrowser.order === "asc" ? "从早到晚" : "从晚到早"));
    setText("sort-note", eventBrowser.sort === "on_sale_time"
      ? "未知开票时间始终置底 · 同组按演出时间排列"
      : "未知演出时间置底");

    setText("events-heading-count", eventBrowser.loaded ? numberFormatter.format(eventBrowser.total) : "—");
    const ariaDirection = eventBrowser.order === "asc" ? "ascending" : "descending";
    $("ticket-event-date-header").setAttribute("aria-sort", eventBrowser.sort === "event_date" ? ariaDirection : "none");
    $("ticket-on-sale-header").setAttribute("aria-sort", eventBrowser.sort === "on_sale_time" ? ariaDirection : "none");
    $("ticket-table").hidden = eventBrowser.loaded && eventBrowser.total === 0;
    setText("events-meta", eventBrowser.loaded
      ? `已展示 ${eventBrowser.items.length} / ${eventBrowser.total} 场`
      : "正在读取演出…");
    $("events-empty").hidden = !(eventBrowser.loaded && eventBrowser.total === 0);
    const loadMore = $("load-more");
    const remaining = Math.max(0, eventBrowser.total - eventBrowser.items.length);
    loadMore.hidden = !eventBrowser.loaded || remaining === 0;
    loadMore.disabled = eventBrowser.loading;
    loadMore.textContent = eventBrowser.loading && eventBrowser.items.length
      ? "正在加载…"
      : `加载更多${remaining ? ` · 还有 ${remaining} 场` : ""}`;
  }

  async function loadEvents(reset = false, append = false) {
    if (eventBrowser.loading) return;
    eventBrowser.loading = true;
    state.lastAttempt = Date.now();
    const requestId = ++eventBrowser.requestId;
    const sort = eventBrowser.sort;
    const order = eventBrowser.order;
    const offset = append ? eventBrowser.items.length : 0;
    const limit = append ? eventBrowser.pageSize : (reset ? eventBrowser.pageSize : Math.max(eventBrowser.pageSize, eventBrowser.items.length));
    $("event-error").hidden = true;
    if (reset) {
      eventBrowser.items = [];
      eventBrowser.total = 0;
      eventBrowser.loaded = false;
      renderEventSkeletons();
    }
    updateEventBrowser();

    try {
      const payload = await request(`/api/events?date_from=${todayParam()}&sort=${sort}&order=${order}&limit=${limit}&offset=${offset}`);
      if (requestId !== eventBrowser.requestId) return;
      eventBrowser.items = append ? [...eventBrowser.items, ...(payload.items || [])] : (payload.items || []);
      eventBrowser.total = payload.total || 0;
      eventBrowser.loaded = true;
      renderTicketRows();
    } catch (error) {
      if (requestId !== eventBrowser.requestId) return;
      if (error instanceof AuthError) showAuth(true);
      if (reset) $("event-list").replaceChildren();
      setText("event-error-message", error instanceof AuthError ? "需要有效的访问令牌才能读取演出。" : `演出列表加载失败：${error.message}`);
      $("event-error").hidden = false;
    } finally {
      if (requestId === eventBrowser.requestId) {
        eventBrowser.loading = false;
        updateEventBrowser();
      }
    }
  }

  function formatEventTime(value, fallback) {
    const text = cleanDisplayText(value);
    if (!text) return fallback;
    return text.replace("T", " ").replaceAll(" ~ ", " — ");
  }

  function formatPrice(value) {
    const text = cleanDisplayText(value).replaceAll("￥", "¥");
    if (!text) return "票价待定";
    if (/^¥/.test(text)) return text;
    const number = /^\d+(?:\.\d+)?$/;
    if (number.test(text)) return `¥${text.replace(/\.0+$/, "")}`;
    const range = text.match(/^(\d+(?:\.\d+)?)\s*[-~—]\s*(\d+(?:\.\d+)?)$/);
    if (range) return `¥${range[1].replace(/\.0+$/, "")}-${range[2].replace(/\.0+$/, "")}`;
    return text;
  }

  function renderTicketRows() {
    const container = $("event-list");
    container.replaceChildren();
    const fragment = document.createDocumentFragment();
    eventBrowser.items.forEach((event) => {
      const href = safeExternalUrl(event.purchase_url);
      const title = cleanDisplayText(event.title) || "未命名演出";
      const source = SOURCES.find((item) => item.id === event.source);
      const row = makeElement("tr", "ticket-row");

      const eventCell = makeElement("td");
      eventCell.append(
        makeElement("span", "ticket-event-title", title),
        makeElement("span", "ticket-artist", cleanDisplayText(event.artist) || "艺人信息待定"),
      );
      row.append(eventCell);

      const eventDateCell = makeElement("td");
      eventDateCell.append(makeElement("span", `ticket-time${event.event_date ? "" : " is-tbd"}`, formatEventTime(event.event_date, "演出时间待定")));
      row.append(eventDateCell);

      const onSaleText = cleanDisplayText(event.on_sale_time);
      const hasOnSale = /\d{4}-\d{1,2}-\d{1,2}/.test(onSaleText);
      const onSaleCell = makeElement("td");
      onSaleCell.append(makeElement("span", `ticket-time${hasOnSale ? "" : " is-tbd"}`, hasOnSale ? formatEventTime(onSaleText, "") : "开票时间待定"));
      row.append(onSaleCell);

      const city = cleanDisplayText(event.city);
      const cityCell = makeElement("td", city ? "ticket-city" : "ticket-tbd", city || "待定");
      row.append(cityCell);

      const venue = cleanDisplayText(event.venue);
      const venueCell = makeElement("td");
      venueCell.append(makeElement("span", venue ? "ticket-venue" : "ticket-tbd", venue || "场馆待定"));
      row.append(venueCell);

      const priceInfo = cleanDisplayText(event.price_info);
      const priceCell = makeElement("td");
      priceCell.append(makeElement("span", priceInfo ? "ticket-price" : "ticket-tbd", formatPrice(priceInfo)));
      row.append(priceCell);

      const sourceCell = makeElement("td");
      const sourceBadge = makeElement("span", "ticket-source");
      sourceBadge.style.setProperty("--source-color", source?.color || "var(--text-tertiary)");
      sourceBadge.append(makeElement("i"), document.createTextNode(source?.name || event.source || "未知"));
      sourceCell.append(sourceBadge);
      row.append(sourceCell);

      const linkCell = makeElement("td");
      if (href) {
        const link = makeElement("a", "ticket-details-link", "查看 ↗");
        link.href = href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.setAttribute("aria-label", `${title}，打开官方详情页`);
        linkCell.append(link);
      } else {
        linkCell.append(makeElement("span", "ticket-tbd", "—"));
      }
      row.append(linkCell);
      fragment.append(row);
    });
    container.append(fragment);
  }

  const pageType = document.body.dataset.page;

  function refreshCurrentPage() {
    if (pageType === "events") loadEvents(false);
    else loadDashboard();
  }

  if (pageType === "monitoring") {
    $("refresh-button").addEventListener("click", loadDashboard);
    $("banner-retry").addEventListener("click", loadDashboard);
  } else {
    document.querySelectorAll(".sort-segment button").forEach((button) => {
      button.addEventListener("click", () => {
        if (eventBrowser.sort === button.dataset.sort) return;
        eventBrowser.sort = button.dataset.sort;
        loadEvents(true);
      });
    });
    $("sort-order").addEventListener("click", () => {
      eventBrowser.order = eventBrowser.order === "asc" ? "desc" : "asc";
      loadEvents(true);
    });
    $("load-more").addEventListener("click", () => loadEvents(false, true));
    $("events-retry").addEventListener("click", () => loadEvents(!eventBrowser.loaded));
  }

  $("auth-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const token = $("auth-token").value.trim();
    if (!token) return;
    state.token = token;
    saveToken(token);
    $("auth-token").value = "";
    $("auth-error").hidden = true;
    $("auth-dialog").close();
    refreshCurrentPage();
  });
  $("auth-cancel").addEventListener("click", () => $("auth-dialog").close());
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && Date.now() - state.lastAttempt >= REFRESH_INTERVAL) refreshCurrentPage();
  });
  window.addEventListener("online", refreshCurrentPage);
  window.setInterval(() => {
    if (!document.hidden) refreshCurrentPage();
  }, REFRESH_INTERVAL);

  if (pageType === "events") {
    loadEvents(true).finally(() => document.body.classList.remove("is-loading"));
  } else {
    loadDashboard();
  }
})();
