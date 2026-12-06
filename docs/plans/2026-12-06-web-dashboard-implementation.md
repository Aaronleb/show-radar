# 只读 Web 监控台实施计划

1. 在 `app/api.py` 增加根页面和 `/static/` 静态资源服务，保持现有 API 路径与鉴权不变。
2. 创建语义化 `web/index.html`：顶部状态、四项指标、运行趋势、来源状态、最近运行、最新演出，以及加载/空态/错误/鉴权区域。
3. 创建 `web/static/styles.css`：Apple 式系统字体、留白、表面、颜色、响应式布局、深色模式、键盘焦点和减少动态效果。
4. 创建 `web/static/app.js`：同源 API 客户端、并行加载、30 秒可见页刷新、指标汇总、SVG 趋势、运行与演出渲染、401 令牌输入及过期数据提示。
5. 新增 `tests/test_web.py`，验证根页面、CSS/JS 资源和现有 API 不受静态路由影响。
6. 运行完整 pytest 和 diff 检查；启动真实本地服务，用浏览器检查桌面与移动视图、刷新、错误和链接。
7. 更新 README、PROJECT_STATE、决策、项目日志和 handoff；保持服务运行并交付 URL。
