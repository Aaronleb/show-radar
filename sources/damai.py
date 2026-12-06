"""大麦列表抓取器：本机可见 Chrome、分页采集和结构化解析。"""

from __future__ import annotations

import json
import random
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from patchright.sync_api import sync_playwright

from db import is_expired_event
from sources.base import Source
from sources.damai_parser import (
    DamaiBlockedError,
    capture_event_key,
    is_blocked_content,
    parse_damai_capture,
    parse_html_page,
    parse_json_page,
)

PROFILE_DIR = Path(__file__).resolve().parent.parent / ".browser-profile"


class DamaiSource(Source):
    name = "damai"
    fetch_interval_range = (6.0, 12.0)

    SEARCH_URL = "https://search.damai.cn/search.htm"
    DISCOVERY_QUERY = "演唱会"

    def __init__(self, headless: bool = False, config: dict | None = None):
        super().__init__()
        self.headless = headless
        config = config or {}
        self.max_pages = max(1, int(config.get("max_pages", 20)))
        self.page_size = min(100, max(1, int(config.get("page_size", 30))))
        self.manual_timeout_seconds = max(1, int(config.get("manual_timeout_seconds", 300)))
        self.task_timeout_seconds = max(30, int(config.get("task_timeout_seconds", 1800)))
        interval = config.get("page_interval_range") or [6, 12]
        self.page_interval_range = (float(interval[0]), float(interval[1]))
        self._playwright = None
        self._ctx = None

    def discovered_via(self, query: str, city: str | None) -> str:
        if self._is_discovery(query, city):
            return "大麦 App · 全国演唱会列表"
        city_part = f"（{city}）" if city else "（全国）"
        return f"大麦 App · 搜「{query}」{city_part}"

    def _is_discovery(self, query: str, city: str | None) -> bool:
        return query == self.DISCOVERY_QUERY and city is None

    def _build_url(self, query: str, city: str | None = None, page: int = 1) -> str:
        params: dict[str, str | int] = {
            "pageSize": self.page_size,
            "currPage": page,
        }
        if self._is_discovery(query, city):
            params.update({"ctl": "演唱会", "tsg": 0, "order": 1})
        else:
            params["keyword"] = query
            if city:
                params["cty"] = city
        return f"{self.SEARCH_URL}?{urlencode(params)}"

    def _launch(self, p):
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        return p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            channel="chrome",
            headless=False,
            viewport={"width": 1280, "height": 800},
            locale="zh-CN",
        )

    def _ensure_context(self):
        if self.headless:
            raise RuntimeError(
                "DamaiSource no longer supports headless mode; use visible assisted browsing."
            )
        if self._ctx is not None:
            return self._ctx
        self._playwright = sync_playwright().start()
        try:
            self._ctx = self._launch(self._playwright)
        except Exception:
            self._playwright.stop()
            self._playwright = None
            raise
        return self._ctx

    def close(self) -> None:
        try:
            if self._ctx is not None:
                self._ctx.close()
        finally:
            self._ctx = None
            if self._playwright is not None:
                self._playwright.stop()
                self._playwright = None

    def _wait_for_list(self, page) -> None:
        try:
            page.wait_for_selector(
                ".search__itemlist .item__main, .search-noresult",
                timeout=15_000,
            )
        except Exception:
            pass
        try:
            page.wait_for_load_state("networkidle", timeout=8_000)
        except Exception:
            pass
        page.wait_for_timeout(1500)

    @staticmethod
    def _page_is_blocked(page, html: str) -> bool:
        return "_____tmd_____/punish" in page.url or is_blocked_content(html)

    def _wait_for_human(self, page) -> None:
        print(
            "\n[damai] 检测到登录或滑块验证。请在已打开的 Chrome 中完成；"
            f"最多等待 {self.manual_timeout_seconds} 秒，不会自动绕过验证。",
            flush=True,
        )
        deadline = time.monotonic() + self.manual_timeout_seconds
        while time.monotonic() < deadline:
            page.wait_for_timeout(2000)
            html = page.content()
            if not self._page_is_blocked(page, html):
                self._wait_for_list(page)
                return
        raise DamaiBlockedError("等待人工完成大麦验证超时")

    def _capture_page(self, page, url: str, responses: list[dict]) -> tuple[dict, list[dict] | None]:
        start = time.monotonic()
        response_start = len(responses)
        page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        self._wait_for_list(page)
        html = page.content()
        if self._page_is_blocked(page, html):
            self._wait_for_human(page)
            html = page.content()
            if self._page_is_blocked(page, html):
                raise DamaiBlockedError("大麦仍处于风控验证页面")

        page_payloads = responses[response_start:]
        for payload in reversed(page_payloads):
            events = parse_json_page(payload["content"], source_url=payload["url"])
            if events is not None:
                return {"url": payload["url"], "kind": "json", "content": payload["content"]}, events

        events = parse_html_page(html, source_url=page.url)
        record = {"url": page.url, "kind": "html", "content": html}
        print(f"[damai] 页面采集 {time.monotonic() - start:.1f}s: {page.url}")
        return record, events

    def _capture_ajax_page(self, page, response_url: str, page_number: int) -> tuple[dict, list[dict] | None]:
        result = page.evaluate(
            """async ({url, pageNumber}) => {
                const target = new URL(url);
                target.searchParams.set('currPage', String(pageNumber));
                const response = await fetch(target.toString(), {credentials: 'include'});
                return {
                    url: target.toString(),
                    status: response.status,
                    text: await response.text(),
                };
            }""",
            {"url": response_url, "pageNumber": page_number},
        )
        if result["status"] != 200:
            raise RuntimeError(f"大麦第 {page_number} 页返回 HTTP {result['status']}")
        if is_blocked_content(result["text"]):
            raise DamaiBlockedError(f"大麦第 {page_number} 页触发风控验证")
        try:
            payload = json.loads(result["text"])
        except json.JSONDecodeError as e:
            raise RuntimeError(f"大麦第 {page_number} 页没有返回 JSON") from e
        page_data = payload.get("pageData") if isinstance(payload, dict) else None
        if isinstance(page_data, dict) and page_data.get("currentPage") is not None:
            actual_page = int(page_data["currentPage"])
            if actual_page != page_number:
                raise RuntimeError(
                    f"大麦分页页码不一致：请求第 {page_number} 页，实际返回第 {actual_page} 页"
                )
        record = {"url": result["url"], "kind": "json", "content": payload}
        events = parse_json_page(payload, source_url=result["url"])
        print(f"[damai] AJAX 第 {page_number} 页采集完成: {result['url']}")
        return record, events

    @staticmethod
    def _has_next_page(record: dict) -> bool:
        content = record.get("content")
        page_data = content.get("pageData") if isinstance(content, dict) else None
        if not isinstance(page_data, dict):
            return True
        current = page_data.get("currentPage")
        following = page_data.get("nextPage")
        if current is None or following is None:
            return True
        return int(current) != int(following)

    def fetch_raw(self, query: str, city: str | None = None) -> tuple[str, str]:
        ctx = self._ensure_context()
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        responses: list[dict] = []

        def on_response(resp) -> None:
            if "_____tmd_____/punish" not in resp.url and not (
                "searchajax.html" in resp.url or "api-gw.damai.cn/search" in resp.url
            ):
                return
            try:
                payload = resp.json()
            except Exception:
                return
            responses.append({"url": resp.url, "content": payload})

        page.on("response", on_response)
        pages: list[dict] = []
        seen: set[str] = set()
        deadline = time.monotonic() + self.task_timeout_seconds
        response_url: str | None = None
        try:
            for page_number in range(1, self.max_pages + 1):
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"大麦任务超过 {self.task_timeout_seconds} 秒总超时")
                if page_number == 1 or response_url is None:
                    url = self._build_url(query, city, page_number)
                    record, events = self._capture_page(page, url, responses)
                else:
                    record, events = self._capture_ajax_page(page, response_url, page_number)
                pages.append(record)
                response_url = record["url"] if record.get("kind") == "json" else None
                if events is None:
                    print(f"[damai] 第 {page_number} 页结构未知，停止分页并保留原始内容供 LLM 兜底")
                    break
                if not events:
                    print(f"[damai] 第 {page_number} 页为正常空结果，结束分页")
                    break
                keys = {capture_event_key(event) for event in events}
                if seen and not (keys - seen):
                    print(f"[damai] 第 {page_number} 页项目均重复，结束分页")
                    break
                seen.update(keys)
                print(f"[damai] 第 {page_number} 页解析 {len(events)} 个项目，累计 {len(seen)} 个")
                if not self._has_next_page(record):
                    print(f"[damai] 第 {page_number} 页已是最后一页")
                    break
                if page_number < self.max_pages:
                    page.wait_for_timeout(int(random.uniform(*self.page_interval_range) * 1000))
        finally:
            page.remove_listener("response", on_response)

        default_type = "concert" if self._is_discovery(query, city) else self._query_type(query)
        capture = {
            "version": 1,
            "query": query,
            "city": city,
            "discovery": self._is_discovery(query, city),
            "default_type": default_type,
            "pages": pages,
        }
        return self._build_url(query, city), json.dumps(capture, ensure_ascii=False)

    @staticmethod
    def _query_type(query: str) -> str:
        if "展览" in query:
            return "exhibition"
        if any(word in query for word in ("演唱会", "音乐会", "音乐节")):
            return "concert"
        return "activity"

    def filter_events(self, events: list[dict], *, today=None) -> list[dict]:
        filtered = [event for event in events if not is_expired_event(event.get("event_date"), today=today)]
        if len(filtered) != len(events):
            print(f"[damai] 过滤 {len(events) - len(filtered)} 条已结束演出")
        return filtered

    def parse_events(
        self,
        raw: str,
        *,
        description: str,
        source_url: str,
    ) -> list[dict] | None:
        default_type = "concert"
        try:
            envelope = json.loads(raw)
            if isinstance(envelope, dict):
                default_type = envelope.get("default_type") or default_type
        except json.JSONDecodeError:
            pass
        return parse_damai_capture(raw, source_url=source_url, default_type=default_type)

    def raw_path(self, raw_dir: Path, query: str, fetched_at: datetime) -> Path:
        stamp = fetched_at.strftime("%Y%m%dT%H%M")
        safe_query = query.replace("/", "_").replace(" ", "_")
        return raw_dir / f"{self.name}_{stamp}_{safe_query}.json"

    def init_profile(self, query: str = "周杰伦") -> None:
        ctx = self._ensure_context()
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(self._build_url(query), wait_until="domcontentloaded", timeout=30_000)
            print("\n[init-profile] 请在 Chrome 中登录大麦并自然浏览；遇到验证可人工完成。")
            input("\n  >> 完成后按 Enter 关闭浏览器并保存 profile: ")
        finally:
            self.close()
        print(f"\n[init-profile] Profile 已保存到 {PROFILE_DIR}")
