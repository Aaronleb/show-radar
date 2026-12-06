# 本机辅助采集流程

稳定源已经交给云端 ECS：

- 秀动
- 摩天轮

本机不跑秀动、摩天轮等稳定源，避免和 ECS 重复。本机负责困难源：

- 小红书：日常 Chrome / Computer Use / 插件 / 人工接管
- 大麦：项目独立 profile 的可见 Chrome 自动采集列表，验证由人工完成
- 其他云端抓取失败的平台：辅助采集后手动同步

## 当前原则

1. 本机不直接写云端数据库。
2. 本机不跑稳定源，避免和 ECS 重复。
3. 大麦本机 worker 可写本机 SQLite；需要同步云端的困难源事件必须整理成标准 JSON。
4. 每次云端同步都走 `POST /api/events/import`，复用云端去重逻辑。

## 目录

本机辅助采集产物放在：

```text
data/local_inbox/
```

JSON 文件不进 Git。可以用日期和平台命名：

```text
data/local_inbox/2026-06-03-xiaohongshu.json
data/local_inbox/2026-06-03-damai.json
```

## JSON 格式

```json
{
  "trigger": "local-computer-use",
  "notify": false,
  "events": [
    {
      "type": "concert",
      "title": "示例演出",
      "artist": "周杰伦",
      "city": "上海",
      "venue": "示例场馆",
      "event_date": "2026-08-08",
      "on_sale_time": null,
      "price_info": "待确认",
      "purchase_url": "https://example.com",
      "source": "xiaohongshu",
      "source_url": "https://www.xiaohongshu.com",
      "raw_ref": "local://xiaohongshu/2026-06-03",
      "discovered_via": "小红书 · 本机 Chrome 搜索",
      "status": "rumored"
    }
  ]
}
```

必填字段：

- `type`: `concert` / `exhibition` / `activity`
- `title`
- `source`

建议尽量填写：

- `city`
- `venue`
- `event_date`
- `purchase_url`
- `discovered_via`

`discovered_via` 很重要，它保留“在哪看到”，方便之后回原平台人工确认。

## 同步到云端

本机 `.env` 需要包含：

```env
SHOW_TRACE_API_BASE_URL=http://<server-ip>
SHOW_TRACE_CLOUD_API_TOKEN=<cloud-api-token>
```

同步：

```bash
./venv/bin/python scripts/sync_local_events.py data/local_inbox/2026-06-03-xiaohongshu.json
```

导入后立即触发云端摘要 / 通知：

```bash
./venv/bin/python scripts/sync_local_events.py data/local_inbox/2026-06-03-xiaohongshu.json --notify
```

默认不通知，避免调试时打扰。稳定后可以决定是否让困难源同步后自动通知。

## 大麦自动列表采集

大麦满足本机自动化的三个前提：单次任务有总超时、失败不会阻塞其他来源、原始分页和结构化事件可重放。配置位于 `config.yaml`：

```yaml
sources:
  damai:
    enabled: true
    discover_concerts: true
    max_pages: 20
    page_size: 30
    page_interval_range: [6, 12]
    manual_timeout_seconds: 300
    task_timeout_seconds: 1800
```

运行：

```bash
./venv/bin/python main.py
```

行为边界：

1. 只使用可见 Chrome 和项目目录里的 `.browser-profile/`，不使用 headless，不接管日常浏览器。
2. 全国演唱会、艺人和城市关键词共用浏览器会话；只抓列表，不抓详情页。
3. 优先解析列表 JSON，其次 DOM，未知结构才走 LLM。
4. 后续分页在页面上下文请求真实 `searchajax`，并校验 `currentPage`；修改 SPA 地址参数不能代替真实分页请求。
5. 出现登录或滑块时，在 Chrome 里人工完成；程序不识别或绕过验证。
6. 原始分页写入 `data/raw/`，结构化事件写本机 SQLite；云端同步仍使用下面的导入 API。
7. 入库前过滤已结束演出，区间按结束日判断，待定日期保留。

自动流程不可用时，仍可按前文 JSON 格式手动整理 `data/local_inbox/`，再调用 `scripts/sync_local_events.py`。
