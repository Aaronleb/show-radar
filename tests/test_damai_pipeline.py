import json

import pytest

from app import pipeline
from sources.base import Source
from sources.damai import DamaiSource


def _fixture_source(monkeypatch, tmp_path, source, raw="<html></html>"):
    fixture_dir = tmp_path / "fixtures"
    fixture_dir.mkdir()
    (fixture_dir / "damai_测试.html").write_text(raw, encoding="utf-8")
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(pipeline, "FIXTURE_DIR", fixture_dir)
    return source


class StructuredSource(Source):
    name = "damai"

    def fetch_raw(self, query, city=None):
        return "fixture://damai", "raw"

    def parse_events(self, raw, *, description, source_url):
        return [
            {"type": "concert", "title": "未来演唱会"},
            {"type": "exhibition", "title": "展览"},
        ]


class FallbackSource(StructuredSource):
    def parse_events(self, raw, *, description, source_url):
        return None


def test_discovery_task_is_damai_only_and_existing_tasks_remain():
    tasks = pipeline._build_tasks(
        ["测试歌手"],
        "上海",
        ["展览"],
        sources_cfg={"damai": {"enabled": True, "discover_concerts": True}},
    )

    assert tasks[0]["source"] == "damai"
    assert tasks[0]["only_concerts"] is True
    assert [task["query"] for task in tasks] == ["演唱会", "测试歌手", "展览"]
    assert "source" not in tasks[1]
    assert "source" not in tasks[2]


def test_discovery_task_can_be_disabled():
    tasks = pipeline._build_tasks([], None, [], sources_cfg={"damai": {"enabled": True}})
    assert tasks == []


def test_run_one_prefers_structured_parser_and_applies_concert_filter(monkeypatch, tmp_path):
    source = _fixture_source(monkeypatch, tmp_path, StructuredSource())

    def unexpected_llm(*args, **kwargs):
        raise AssertionError("structured parser should not call LLM")

    monkeypatch.setattr(pipeline, "extract_events", unexpected_llm)
    events, captured, error = pipeline._run_one(
        source,
        query="测试",
        city=None,
        description="测试",
        label="测试",
        only_concerts=True,
        use_fixture=True,
    )

    assert captured is True
    assert error is None
    assert [event["title"] for event in events] == ["未来演唱会"]
    assert events[0]["discovered_via"] == "damai · 搜「测试」（全国）"


def test_run_one_retains_llm_fallback(monkeypatch, tmp_path):
    source = _fixture_source(monkeypatch, tmp_path, FallbackSource())
    monkeypatch.setattr(
        pipeline,
        "extract_events",
        lambda *args, **kwargs: [{"type": "concert", "title": "LLM 演出"}],
    )

    events, captured, error = pipeline._run_one(
        source,
        query="测试",
        city=None,
        description="测试",
        label="测试",
        only_concerts=False,
        use_fixture=True,
    )

    assert captured is True
    assert error is None
    assert events[0]["title"] == "LLM 演出"


def test_damai_receives_source_config_without_starting_browser():
    sources = pipeline._init_sources(
        {
            "damai": {
                "enabled": True,
                "max_pages": 2,
                "page_size": 10,
                "page_interval_range": [0, 0],
            }
        }
    )

    assert len(sources) == 1
    assert isinstance(sources[0], DamaiSource)
    assert sources[0].max_pages == 2
    assert sources[0].page_size == 10
    assert sources[0]._ctx is None


def test_damai_filter_uses_range_end_and_keeps_undated():
    source = DamaiSource()
    events = [
        {"title": "已结束", "event_date": "2026-01-01"},
        {"title": "进行中", "event_date": "2026-01-01 ~ 2026-12-31"},
        {"title": "未来", "event_date": "2027-01-01"},
        {"title": "待定", "event_date": "待定"},
    ]

    filtered = source.filter_events(events, today="2026-06-01")

    assert [event["title"] for event in filtered] == ["进行中", "未来", "待定"]


class FakePage:
    def __init__(self):
        self.url = "about:blank"
        self.listeners = []

    def on(self, event, listener):
        self.listeners.append(listener)

    def remove_listener(self, event, listener):
        self.listeners.remove(listener)

    def goto(self, url, **kwargs):
        self.url = url

    def wait_for_selector(self, *args, **kwargs):
        return None

    def wait_for_load_state(self, *args, **kwargs):
        return None

    def wait_for_timeout(self, *args, **kwargs):
        return None

    def content(self):
        return """
        <div class="search__itemlist"><div class="item__main">
          <h3 class="item__title"><a href="//detail.damai.cn/item.htm?id=1">重复演唱会</a></h3>
          <div class="item__time">2027-01-01</div>
        </div></div>
        """


class FakeContext:
    def __init__(self):
        self.pages = [FakePage()]
        self.closed = False

    def close(self):
        self.closed = True


class FakePlaywright:
    def __init__(self):
        self.stopped = False

    def stop(self):
        self.stopped = True


def test_damai_stops_on_repeated_page_and_releases_browser():
    source = DamaiSource(config={"max_pages": 5, "page_interval_range": [0, 0]})
    context = FakeContext()
    playwright = FakePlaywright()
    source._ctx = context
    source._playwright = playwright

    _, raw = source.fetch_raw("演唱会")
    capture = json.loads(raw)
    events = source.parse_events(raw, description="测试", source_url="capture")
    source.close()

    assert len(capture["pages"]) == 2
    assert len(events) == 1
    assert context.closed is True
    assert playwright.stopped is True
    assert source._ctx is None


def test_damai_ajax_rejects_mismatched_response_page():
    class Page:
        def evaluate(self, *args):
            return {
                "status": 200,
                "url": "https://search.damai.cn/searchajax.html?currPage=2",
                "text": json.dumps({"pageData": {"currentPage": 1, "resultData": []}}),
            }

    source = DamaiSource()
    with pytest.raises(RuntimeError, match="分页页码不一致"):
        source._capture_ajax_page(Page(), "https://search.damai.cn/searchajax.html?currPage=1", 2)


def test_damai_parses_capture_envelope_through_source_hook():
    source = DamaiSource(config={"page_interval_range": [0, 0]})
    raw = json.dumps(
        {
            "default_type": "concert",
            "pages": [
                {
                    "url": "https://search.damai.cn/page-1",
                    "kind": "json",
                    "content": {"data": [{"id": 1, "name": "测试演唱会"}]},
                }
            ],
        }
    )

    events = source.parse_events(raw, description="测试", source_url="capture")

    assert events[0]["title"] == "测试演唱会"
    assert events[0]["purchase_url"].endswith("id=1")
