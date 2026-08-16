"""下载评论图片到本地。

从 reviews.images 字段提取图片 URL（bigUrl，回退 smallUrl），下载到
output/images/{merchant_id}/{external_id}_{序号}.{ext}。

图片是公开 CDN 地址（qcloud.dpfile.com），下载时需绕过本机代理
（抓包时设置了系统代理 127.0.0.1:8080）。

用法：
    python scripts/download_images.py            # 下载全部商家
    python scripts/download_images.py 1          # 只下载 merchant_id=1
"""
from __future__ import annotations

import configparser
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

import pymysql
import urllib.request

_BASE_DIR = Path(__file__).resolve().parent.parent


def _load_db() -> dict:
    parser = configparser.ConfigParser()
    parser.read(_BASE_DIR / "database.ini", encoding="utf-8")
    return dict(parser.items("mysql"))


def _download(url: str, dest: Path) -> bool:
    """绕过代理下载单张图片，返回是否成功（已存在视为成功）。"""
    if dest.exists():
        return True
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X)",
            "Referer": "https://www.dianping.com/",
        },
    )
    try:
        resp = opener.open(req, timeout=20)
        data = resp.read()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  下载失败 {url[:70]}: {exc}")
        return False


def main(merchant_id: int | None = None) -> int:
    db = _load_db()
    conn = pymysql.connect(
        host=db["host"],
        port=int(db["port"]),
        user=db["user"],
        password=db["password"],
        database=db["database"],
        charset="utf8mb4",
    )
    cur = conn.cursor()
    sql = "SELECT merchant_id, external_id, images FROM reviews WHERE images IS NOT NULL"
    params = []
    if merchant_id:
        sql += " AND merchant_id = %s"
        params.append(merchant_id)
    cur.execute(sql, params)
    rows = cur.fetchall()
    conn.close()

    out_root = _BASE_DIR / "output" / "images"
    total = 0
    ok = 0
    for merchant_id, external_id, images_json in rows:
        try:
            images = json.loads(images_json) if isinstance(images_json, str) else images_json
        except Exception:
            continue
        for i, img in enumerate(images or []):
            url = img.get("bigUrl") or img.get("smallUrl")
            if not url:
                continue
            total += 1
            ext = Path(urlparse(url).path).suffix or ".webp"
            dest = out_root / str(merchant_id) / f"{external_id}_{i}{ext}"
            if _download(url, dest):
                ok += 1

    print(f"完成：成功 {ok}/{total} 张，保存目录 {out_root}")
    return 0


if __name__ == "__main__":
    mid = int(sys.argv[1]) if len(sys.argv) > 1 else None
    sys.exit(main(mid))
