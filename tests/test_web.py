from fastapi.testclient import TestClient

from app.api import app


client = TestClient(app)


def test_dashboard_is_served_at_root():
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Show Radar · 近期演出" in response.text
    assert 'src="/static/app.js"' in response.text
    assert 'data-sort="on_sale_time"' in response.text
    assert 'id="load-more"' in response.text
    assert 'class="ticket-table"' in response.text
    assert "<th scope=\"col\">票价</th>" in response.text
    assert 'data-page="events"' in response.text
    assert 'id="monitoring"' not in response.text
    assert 'id="overview"' not in response.text


def test_monitoring_is_a_separate_page_without_ticket_table():
    response = client.get("/monitoring")

    assert response.status_code == 200
    assert "Show Radar · 采集概览" in response.text
    assert 'data-page="monitoring"' in response.text
    assert 'id="monitoring"' in response.text
    assert 'id="run-chart"' in response.text
    assert 'class="ticket-table"' not in response.text
    assert 'href="/" aria-current="page"' not in response.text


def test_dashboard_static_assets_are_served():
    css = client.get("/static/styles.css")
    javascript = client.get("/static/app.js")

    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    assert "--blue: #0071e3" in css.text
    assert javascript.status_code == 200
    assert "javascript" in javascript.headers["content-type"]
    assert 'request("/api/runs?limit=12")' in javascript.text


def test_static_routes_do_not_replace_health_api():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
