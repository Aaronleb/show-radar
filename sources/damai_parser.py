"""大麦列表采集内容的结构化解析。"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup, Tag

BLOCKED_MARKERS = (
    "_____tmd_____/punish",
    "newslidecaptcha",
    "rgv587_flag:sm",
    "FAIL_SYS_USER_VALIDATE",
)

ITEM_PATHS = (
    ("pageData", "resultData"),
    ("data", "resultData"),
    ("data", "list"),
    ("data", "items"),
    ("resultData",),
    ("items",),
)

ID_KEYS = ("projectid", "projectId", "itemId", "itemID", "id")
TITLE_KEYS = ("name", "title", "projectName", "itemName")
ARTIST_KEYS = ("actors", "artist", "artistName", "actor")
CITY_KEYS = ("venuecity", "venueCity", "cityName", "destCity", "city")
VENUE_KEYS = ("venue", "venueName", "siteName")
DATE_KEYS = ("showtime", "showTime", "showDate", "performTime", "showTimeRange")
PRICE_KEYS = ("formattedPriceStr", "priceRange", "priceStr", "price", "priceInfo")
ON_SALE_KEYS = ("sellStartTime", "saleTime", "onSaleTime")
CATEGORY_KEYS = ("categoryName", "category", "ctl", "subCategory", "showType")


class DamaiBlockedError(RuntimeError):
    pass


def is_blocked_content(content: str) -> bool:
    return any(marker in content for marker in BLOCKED_MARKERS)


def _first(item: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = item.get(key)
        if value is not None and value != "":
            return value
    return None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        parts = [_text(part) for part in value]
        joined = "、".join(part for part in parts if part)
        return joined or None
    if isinstance(value, dict):
        for key in ("name", "text", "value", "desc"):
            if item := value.get(key):
                return _text(item)
        return None
    value = str(value).strip()
    if not value:
        return None
    return re.sub(r"^(?:艺人|演员|艺术家)\s*[:：]\s*", "", value)


def _nested_get(payload: dict[str, Any], path: tuple[str, ...]) -> Any:
    current: Any = payload
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def extract_json_items(payload: Any) -> list[dict[str, Any]] | None:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return None
    for path in ITEM_PATHS:
        items = _nested_get(payload, path)
        if isinstance(items, list):
            return [item for item in items if isinstance(item, dict)]
    data = payload.get("data")
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    return None


def project_id_from_url(url: str) -> str | None:
    try:
        query = parse_qs(urlparse(url).query)
    except ValueError:
        return None
    values = query.get("id") or query.get("itemId") or query.get("projectId")
    return values[0] if values else None


def _detail_url(item: dict[str, Any]) -> tuple[str | None, str | None]:
    project_id = _text(_first(item, ID_KEYS))
    if project_id:
        return project_id, f"https://detail.damai.cn/item.htm?id={project_id}"
    candidate = _text(_first(item, ("purchaseUrl", "detailUrl", "url", "link")))
    if candidate and "detail.damai.cn" in candidate:
        if candidate.startswith("//"):
            candidate = "https:" + candidate
        return project_id_from_url(candidate), candidate
    return None, None


def _event_type(item: dict[str, Any], title: str, default_type: str) -> str:
    category = (_text(_first(item, CATEGORY_KEYS)) or "").lower()
    text = f"{category} {title}"
    if "展览" in text:
        return "exhibition"
    if any(word in text for word in ("演唱会", "音乐会", "音乐节", "concert", "vocalconcert")):
        return "concert"
    return default_type


def event_from_json(
    item: dict[str, Any],
    *,
    source_url: str,
    default_type: str = "concert",
) -> dict[str, Any] | None:
    project_id, purchase_url = _detail_url(item)
    title = _text(_first(item, TITLE_KEYS))
    if not title or not purchase_url:
        return None
    return {
        "type": _event_type(item, title, default_type),
        "title": title,
        "artist": _text(_first(item, ARTIST_KEYS)),
        "city": _text(_first(item, CITY_KEYS)),
        "venue": _text(_first(item, VENUE_KEYS)),
        "event_date": _text(_first(item, DATE_KEYS)),
        "on_sale_time": _text(_first(item, ON_SALE_KEYS)),
        "price_info": _text(_first(item, PRICE_KEYS)),
        "purchase_url": purchase_url,
        "source": "damai",
        "source_url": source_url,
        "status": "rumored",
        "_damai_project_id": project_id or project_id_from_url(purchase_url),
    }


def parse_json_page(
    payload: Any,
    *,
    source_url: str,
    default_type: str = "concert",
) -> list[dict[str, Any]] | None:
    items = extract_json_items(payload)
    if items is None:
        return None
    events = [event_from_json(item, source_url=source_url, default_type=default_type) for item in items]
    return [event for event in events if event]


def _clean_label(value: str, label: str) -> str | None:
    value = re.sub(rf"^{re.escape(label)}\s*[:：]?\s*", "", value.strip())
    return value or None


def _node_field(node: Tag, selectors: tuple[str, ...], labels: tuple[str, ...]) -> str | None:
    for selector in selectors:
        selected = node.select_one(selector)
        if selected:
            value = selected.get_text(" ", strip=True)
            for label in labels:
                if value.startswith(label):
                    return _clean_label(value, label)
            if value:
                return value
    for line in node.get_text("\n", strip=True).splitlines():
        line = line.strip()
        for label in labels:
            if line.startswith(label):
                return _clean_label(line, label)
    return None


def _dom_item_type(text: str, default_type: str) -> str:
    if "展览" in text:
        return "exhibition"
    if any(word in text for word in ("演唱会", "音乐会", "音乐节")):
        return "concert"
    return default_type


def event_from_dom(
    node: Tag,
    *,
    source_url: str,
    default_type: str = "concert",
) -> dict[str, Any] | None:
    link = node.select_one('a[href*="detail.damai.cn"]')
    if not link:
        return None
    href = link.get("href", "")
    if href.startswith("//"):
        href = "https:" + href
    elif href.startswith("/"):
        href = "https://detail.damai.cn" + href
    title_node = node.select_one(".item__title, .title, h1, h2, h3") or link
    title = title_node.get_text(" ", strip=True)
    if not title or "detail.damai.cn" not in href:
        return None
    all_text = node.get_text(" ", strip=True)
    return {
        "type": _dom_item_type(all_text, default_type),
        "title": title,
        "artist": _node_field(node, (".item__actor", ".artist", ".actors"), ("艺人", "演员")),
        "city": _node_field(node, (".item__city", ".city"), ("城市",)),
        "venue": _node_field(node, (".item__venue", ".venue"), ("场馆",)),
        "event_date": _node_field(node, (".item__time", ".date", ".show-time"), ("演出时间", "时间")),
        "on_sale_time": _node_field(node, (".on-sale", ".sale-time"), ("开票时间",)),
        "price_info": _node_field(node, (".item__price", ".price"), ("票价", "价格")),
        "purchase_url": href,
        "source": "damai",
        "source_url": source_url,
        "status": "rumored",
        "_damai_project_id": project_id_from_url(href),
    }


def parse_html_page(
    html: str,
    *,
    source_url: str,
    default_type: str = "concert",
) -> list[dict[str, Any]] | None:
    if is_blocked_content(html):
        raise DamaiBlockedError("大麦返回了风控验证页面")
    soup = BeautifulSoup(html, "lxml")
    nodes = soup.select(".search__itemlist .item__main, article.search-item")
    if nodes:
        events = [event_from_dom(node, source_url=source_url, default_type=default_type) for node in nodes]
        return [event for event in events if event]
    if soup.select_one(".search-noresult") or "共0个商品" in soup.get_text(" ", strip=True):
        return []
    return None


def _event_key(event: dict[str, Any]) -> str:
    return event.get("_damai_project_id") or event["purchase_url"]


def _public_event(event: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in event.items() if not key.startswith("_damai_")}


def parse_damai_capture(
    raw: str,
    *,
    source_url: str,
    default_type: str = "concert",
) -> list[dict[str, Any]] | None:
    """解析单页 JSON/HTML 或浏览器分页 envelope；未知结构返回 None。"""
    if is_blocked_content(raw):
        raise DamaiBlockedError("大麦采集内容包含风控验证")

    if raw.lstrip().startswith("<"):
        events = parse_html_page(raw, source_url=source_url, default_type=default_type)
        return None if events is None else [_public_event(event) for event in events]

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None

    pages = payload.get("pages") if isinstance(payload, dict) else None
    if not isinstance(pages, list):
        events = parse_json_page(payload, source_url=source_url, default_type=default_type)
        return None if events is None else [_public_event(event) for event in events]

    recognized = False
    events: list[dict[str, Any]] = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        page_url = str(page.get("url") or source_url)
        content = page.get("content")
        if isinstance(content, str) and is_blocked_content(content):
            raise DamaiBlockedError("大麦分页内容包含风控验证")
        if page.get("kind") == "html" or isinstance(content, str):
            page_events = parse_html_page(str(content or ""), source_url=page_url, default_type=default_type)
        else:
            page_events = parse_json_page(content, source_url=page_url, default_type=default_type)
        if page_events is None:
            continue
        recognized = True
        events.extend(page_events)

    if not recognized:
        return None
    deduped = {_event_key(event): event for event in events}
    return [_public_event(event) for event in deduped.values()]


def capture_event_key(event: dict[str, Any]) -> str:
    return _event_key(event)
