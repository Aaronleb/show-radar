# 独立采集概览页实施计划

1. 精简 `web/index.html` 为演出表格主页，添加当前页 Tab；创建 `web/monitoring.html` 承载 hero、指标、趋势、来源和运行记录。
2. 在 FastAPI 增加 `/monitoring` FileResponse，保留现有根页面和 API。
3. 为两页添加 `data-page`，重构 `app.js` 底部初始化与定时/事件监听：演出页只跑表格，概览页只跑监控；从 `loadDashboard` 移除演出列表加载。
4. 添加独立路由 Tab 样式和首页顶部间距，保留手机表格与导航。
5. 扩展静态测试，验证两个页面内容隔离、资源和 health；运行完整测试及 JS/diff 检查。
6. 浏览器验证两个路由、Tab、前进后退、排序分页、监控刷新、手机和控制台，更新截图。
7. 更新项目文档与状态，保持服务运行。
