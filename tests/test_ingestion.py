"""数据接入层测试：相对时间解析（3.1）。"""
from __future__ import annotations

from datetime import datetime, timedelta

from app.ingestion.store import _parse_posted_at


class TestParsePostedAt:
    def test_hours_ago(self):
        dt = _parse_posted_at("13小时前")
        assert dt is not None
        assert abs((datetime.now() - dt).total_seconds() - 13 * 3600) < 3600

    def test_days_ago(self):
        dt = _parse_posted_at("3天前")
        assert dt is not None
        assert abs((datetime.now() - dt).total_seconds() - 3 * 86400) < 3600

    def test_yesterday(self):
        dt = _parse_posted_at("昨天")
        assert dt is not None
        assert (datetime.now() - dt).days == 1

    def test_day_before_yesterday(self):
        dt = _parse_posted_at("前天")
        assert dt is not None
        assert (datetime.now() - dt).days == 2

    def test_just_now(self):
        dt = _parse_posted_at("刚刚")
        assert dt is not None
        assert abs((datetime.now() - dt).total_seconds()) < 60

    def test_month_day(self):
        dt = _parse_posted_at("8月1日")
        assert dt is not None
        assert dt.month == 8 and dt.day == 1

    def test_none_input(self):
        assert _parse_posted_at(None) is None

    def test_unknown_format(self):
        assert _parse_posted_at("未知格式") is None
