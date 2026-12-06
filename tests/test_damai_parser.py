import json

import pytest

from sources.damai_parser import (
    DamaiBlockedError,
    capture_event_key,
    is_blocked_content,
    parse_damai_capture,
    parse_html_page,
    parse_json_page,
)


def test_parse_search_json_fields():
    payload = {
        "pageData": {
            "resultData": [
                {
                    "projectid": 123,
                    "name": "示例歌手巡回演唱会上海站",
                    "actors": "艺人：示例歌手",
                    "venuecity": "上海",
                    "venue": "上海体育场",
                    "showtime": "2027.05.20-05.21",
                    "formattedPriceStr": "380-1280",
                }
            ]
        }
    }

    events = parse_json_page(payload, source_url="https://search.damai.cn/search.htm")

    assert events == [
        {
            "type": "concert",
            "title": "示例歌手巡回演唱会上海站",
            "artist": "示例歌手",
            "city": "上海",
            "venue": "上海体育场",
            "event_date": "2027.05.20-05.21",
            "on_sale_time": None,
            "price_info": "380-1280",
            "purchase_url": "https://detail.damai.cn/item.htm?id=123",
            "source": "damai",
            "source_url": "https://search.damai.cn/search.htm",
            "status": "rumored",
            "_damai_project_id": "123",
        }
    ]


def test_parse_api_gateway_data_list_and_event_type():
    payload = {
        "data": [
            {
                "id": "456",
                "title": "现代艺术展",
                "cityName": "北京",
                "venueName": "示例展馆",
                "showTime": "2027-06-01",
                "categoryName": "展览",
            }
        ]
    }

    event = parse_json_page(payload, source_url="https://www.damai.cn/", default_type="activity")[0]

    assert event["type"] == "exhibition"
    assert event["city"] == "北京"
    assert event["_damai_project_id"] == "456"


def test_json_empty_list_is_recognized():
    assert parse_json_page({"pageData": {"resultData": []}}, source_url="https://example.com") == []


def test_json_unknown_shape_needs_fallback():
    assert parse_json_page({"data": {"unexpected": []}}, source_url="https://example.com") is None


def test_parse_rendered_dom_item():
    html = """
    <div class="search__itemlist">
      <div class="item__main">
        <h3 class="item__title"><a href="//detail.damai.cn/item.htm?id=789">未来演唱会</a></h3>
        <div class="item__actor">艺人：测试艺人</div>
        <div class="item__city">城市：广州</div>
        <div class="item__venue">场馆：广州体育馆</div>
        <div class="item__time">演出时间：2027.08.01 19:30</div>
        <div class="item__price">票价：¥380-980</div>
      </div>
    </div>
    """

    events = parse_html_page(html, source_url="https://search.damai.cn/search.htm")

    assert len(events) == 1
    assert events[0]["title"] == "未来演唱会"
    assert events[0]["artist"] == "测试艺人"
    assert events[0]["city"] == "广州"
    assert events[0]["venue"] == "广州体育馆"
    assert events[0]["event_date"] == "2027.08.01 19:30"
    assert events[0]["price_info"] == "¥380-980"
    assert events[0]["purchase_url"] == "https://detail.damai.cn/item.htm?id=789"


def test_parse_fixture_style_dom():
    html = """
    <article class="search-item">
      <h2><a href="https://detail.damai.cn/item.htm?id=999">测试演出</a></h2>
      <span>类型: 演唱会</span><span>城市: 上海</span><span>场馆: 上海体育场</span>
      <div class="date">演出时间: 2027-06-20</div><div class="price">票价: ¥380</div>
    </article>
    """

    event = parse_html_page(html, source_url="fixture://damai")[0]

    assert event["city"] == "上海"
    assert event["venue"] == "上海体育场"
    assert event["event_date"] == "2027-06-20"


def test_html_empty_and_unknown_are_different():
    assert parse_html_page('<div class="search-noresult">没有找到</div>', source_url="x") == []
    assert parse_html_page("<html><body>页面结构已变化</body></html>", source_url="x") is None


def test_blocked_page_is_not_empty_result():
    html = '<script>window.location="searchajax.html/_____tmd_____/punish"</script>'
    assert is_blocked_content(html)
    with pytest.raises(DamaiBlockedError):
        parse_html_page(html, source_url="x")


def test_capture_envelope_deduplicates_pages_and_hides_internal_id():
    first = {
        "projectid": 1,
        "name": "第一场演唱会",
        "showtime": "2027-01-01",
    }
    second = {
        "projectid": 2,
        "name": "第二场演唱会",
        "showtime": "2027-02-01",
    }
    capture = {
        "pages": [
            {"url": "page-1", "kind": "json", "content": {"pageData": {"resultData": [first, second]}}},
            {"url": "page-2", "kind": "json", "content": {"pageData": {"resultData": [second]}}},
        ]
    }

    events = parse_damai_capture(json.dumps(capture), source_url="capture")

    assert [event["title"] for event in events] == ["第一场演唱会", "第二场演唱会"]
    assert all("_damai_project_id" not in event for event in events)


def test_capture_event_key_uses_internal_id_before_public_cleanup():
    payload = {"data": [{"id": 42, "name": "演唱会"}]}
    event = parse_json_page(payload, source_url="x")[0]
    assert capture_event_key(event) == "42"
