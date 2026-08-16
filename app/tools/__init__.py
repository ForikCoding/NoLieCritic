"""抓包工具（mitmproxy 代理插件）。

现有 `dianping_review_scraper.py` 位于项目根目录。MVP 改造点：
在 response 事件中解析出评论后，调用 `app.ingestion.store.ReviewStore`
直接写入 MySQL，替换当前的 JSONL 文件输出。
"""
