"""
大众点评小程序评论爬取工具（基于 mitmproxy）

通过 mitmproxy 抓取桌面微信中「大众点评」小程序发起的评论相关接口请求，
解析 JSON 响应，直连 MySQL 入库（ReviewStore），并可选择导出 JSONL 调试文件。

由于大众点评/美团的接口域名、路径和字段会随版本变动，本脚本采用「可配置 + 启发式」设计：
  - 默认匹配 *.dianping.com / *.meituan.com 主机
  - 默认匹配 URL 路径中包含 review / comment / ugc / evaluate 等关键字的请求
  - 递归扫描响应 JSON，自动识别形如「正文 + 用户/评分/时间」的评论对象

------------------------------------------------------------
依赖安装（抓包需要 mitmproxy；入库需要本项目后端依赖 sqlalchemy 等）:

    pip install mitmproxy          # 抓包
    pip install -e .               # 安装本项目（提供 app 包）

------------------------------------------------------------
使用步骤:

1. 安装 mitmproxy 并生成根证书:

    mitmdump --version
    # 首次运行 mitmdump 会在 ~/.mitmproxy 下生成 mitmproxy-ca-cert.p12 / .pem
    # 双击 mitmproxy-ca-cert.p12 导入「受信任的根证书颁发机构」

2. 让桌面微信走代理:

    Windows 系统代理设置为 127.0.0.1:8080（或通过 Clash/其他工具将微信流量指向该代理）。
    注意: 微信小程序请求是否走系统代理取决于微信客户端版本，
    若抓不到流量，请尝试在微信「设置 → 网络」中配置代理，或使用 Proxifier 强制转发。

3. 启动抓取:

    mitmdump -s app/tools/dianping_review_scraper.py \
        --set dianping_out=reviews.jsonl \
        --set dianping_hosts=".*\\.dianping\\.com|.*\\.meituan\\.com" \
        --set dianping_path_keywords="review|comment|ugc|evaluate"

4. 在微信中打开「大众点评」小程序并浏览某商家的评论页，评论与商家信息会被自动解析并直连 MySQL 入库（按评论 ID 去重）。

------------------------------------------------------------
离线测试（无需运行 mitmproxy，用于验证解析逻辑）:

    # 把某次响应保存为 resp.json，然后:
    python app/tools/dianping_review_scraper.py resp.json

------------------------------------------------------------
mitmproxy 可配置项（--set 传入）:

    dianping_store          是否直连 MySQL 入库，默认 true
    dianping_out            可选 JSONL 调试输出路径，默认空（不写文件）
    dianping_hosts          主机正则（| 分隔），默认 .*\\.dianping\\.com|.*\\.meituan\\.com
    dianping_path_keywords  URL 路径关键字（| 分隔），默认 review|comment|ugc|evaluate|evaluation
    dianping_raw_dir        可选，保存完整原始响应 JSON 的目录（用于排查字段结构）
    dianping_dedup_field    去重字段名（大小写不敏感），默认 id
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional
from urllib.parse import parse_qs, urlparse

try:
    from mitmproxy import ctx, http
except ImportError:  # 允许在未安装 mitmproxy 的环境中 import 以离线测试解析逻辑
    ctx = None
    http = None

# ---------------------------------------------------------------------------
# 入库依赖：确保项目根目录在 sys.path，使 `app` 包可导入
# ---------------------------------------------------------------------------
_ROOT = Path(__file__).resolve().parent
_SYS_ROOT = None
# 脚本可能位于项目根目录或 app/tools/ 下，逐级上溯到含 `app` 包的根目录
for _candidate in (_ROOT, _ROOT.parent, _ROOT.parent.parent):
    if (_candidate / "app").is_dir():
        _SYS_ROOT = str(_candidate)
        break
if _SYS_ROOT and _SYS_ROOT not in sys.path:
    sys.path.insert(0, _SYS_ROOT)

try:
    from app.core.db import get_session_factory
    from app.ingestion.store import RawReview, ReviewStore, ShopContext
    _STORE_AVAILABLE = True
    _IMPORT_ERROR = None
except ImportError as exc:  # 未安装后端依赖（sqlalchemy 等）时，仅保留解析/离线测试能力
    _STORE_AVAILABLE = False
    _IMPORT_ERROR = str(exc)
    get_session_factory = None
    ReviewStore = None
    ShopContext = None
    RawReview = None


# ---------------------------------------------------------------------------
# 默认配置与候选字段
# ---------------------------------------------------------------------------

DEFAULT_HOSTS = [r".*\.dianping\.com", r".*\.meituan\.com"]
DEFAULT_PATH_KEYWORDS = ["review", "comment", "ugc", "evaluate", "evaluation", "shop", "poi", "detail"]

CONTENT_FIELDS = [
    "content", "comment", "reviewcontent", "reviewtext", "text",
    "contenttext", "description", "desc", "contenttexts",
]
USER_FIELDS = [
    "username", "nickname", "user", "membername", "usernickname", "author", "name",
]
RATING_FIELDS = [
    "star", "rating", "score", "reviewscore", "ratingvalue", "starlevel",
    "grade", "mark",
]
TIME_FIELDS = [
    "time", "date", "addtime", "createtime", "commenttime", "reviewtime",
    "publishtime", "updatetime", "timestamp",
]
IMAGE_FIELDS = [
    "pics", "images", "piclist", "imagelist", "imglist", "urls", "photolist",
    "pictures", "thumburls",
]
ID_FIELDS = ["id", "commentid", "reviewid", "ugcid", "uniqueid", "feedid", "mainid", "mixreviewid", "noteid"]

# 商家上下文字段（从查询串或响应中提取）
SHOP_ID_FIELDS = ["shopid", "poiid", "shopuuid", "id", "businessid", "merchantid"]
SHOP_NAME_FIELDS = ["shopname", "poiname", "name", "title", "merchantname"]


def _lower(fields: List[str]) -> List[str]:
    return [f.lower() for f in fields]


_CONTENT = set(_lower(CONTENT_FIELDS))
_USER = set(_lower(USER_FIELDS))
_RATING = set(_lower(RATING_FIELDS))
_TIME = set(_lower(TIME_FIELDS))
_IMAGE = set(_lower(IMAGE_FIELDS))
_ID = set(_lower(ID_FIELDS))
_SHOP_ID = set(_lower(SHOP_ID_FIELDS))
_SHOP_NAME = set(_lower(SHOP_NAME_FIELDS))


# ---------------------------------------------------------------------------
# 提取逻辑（与 mitmproxy 解耦，便于离线测试）
# ---------------------------------------------------------------------------


def _find_value(obj: Dict[str, Any], candidates: set) -> Any:
    """在 dict 中按大小写不敏感方式查找第一个命中的字段值。"""
    for key, value in obj.items():
        if str(key).lower() in candidates:
            return value
    return None


def _looks_like_review(obj: Any) -> bool:
    """判断一个对象是否形如一条评论：有正文，且至少带用户/评分/时间之一。"""
    if not isinstance(obj, dict):
        return False
    body = _find_value(obj, _CONTENT)
    if not isinstance(body, str) or len(body.strip()) < 2:
        return False
    aux = _find_value(obj, _USER | _RATING | _TIME)
    return aux is not None


def iter_reviews(data: Any) -> Iterator[Dict[str, Any]]:
    """递归遍历 JSON，产出所有「形如评论」的 dict。"""
    if isinstance(data, list):
        for item in data:
            yield from iter_reviews(item)
    elif isinstance(data, dict):
        if _looks_like_review(data):
            yield data
            return  # 已识别为评论，不再深入其内部（避免把回复也重复提取）
        for value in data.values():
            yield from iter_reviews(value)


def extract_review(record: Dict[str, Any]) -> Dict[str, Any]:
    """将原始评论 dict 规整为标准字段，保留原字段的副本。

    返回字段: id, user, avatar, rating, time, content, images, raw
    """
    avatar = _find_value(record, {"avatar", "useravatar", "headimg", "headimgurl", "icon", "face"})
    # 用户昵称可能在顶层，也可能在嵌套的 feedUser 对象里（大众点评小程序）
    user = _find_value(record, _USER)
    feed_user = record.get("feedUser")
    if user is None and isinstance(feed_user, dict):
        user = _find_value(feed_user, _USER)
        avatar = avatar or _find_value(feed_user, {"avatar", "useravatar", "headimg", "headimgurl", "icon", "face"})

    # 平台用户 ID（从 feedUser 提取，用于用户画像）
    user_id = None
    user_level = None
    if isinstance(feed_user, dict):
        user_id = feed_user.get("userId") or feed_user.get("lUserId")
        # 用户等级（Lv）：在 feedUser.pendants[0].extraInfo 的 lv 字段（JSON 字符串）
        pendants = feed_user.get("pendants") or []
        if pendants and isinstance(pendants[0], dict):
            ei = pendants[0].get("extraInfo")
            if ei:
                try:
                    d = json.loads(ei) if isinstance(ei, str) else ei
                    lv = d.get("lv")
                    if lv is not None:
                        user_level = int(lv)
                except (ValueError, TypeError):
                    pass

    rating = _find_value(record, _RATING)
    # 大众点评 star 字段为 10 倍表示（45 = 4.5 星），归一为 0-5 星
    if isinstance(rating, (int, float)) and rating > 10:
        rating = rating / 10

    result = {
        "id": _find_value(record, _ID),
        "user": user,
        "user_id": str(user_id) if user_id is not None else None,
        "avatar": avatar,
        "user_level": user_level,
        "rating": rating,
        "time": _find_value(record, _TIME),
        "content": _find_value(record, _CONTENT),
        "images": _find_value(record, _IMAGE),
        "raw": record,
    }
    return result


def extract_review_id(record: Dict[str, Any], dedup_field: str) -> Optional[str]:
    """提取用于去重的标识，找不到则返回 None。"""
    value = _find_value(record, {dedup_field.lower()})
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _find_deep(data: Any, field_lower: str, depth: int = 0) -> Any:
    """递归在嵌套结构中找第一个匹配字段（限制深度与列表长度）。"""
    if depth > 5 or data is None:
        return None
    if isinstance(data, dict):
        for k, v in data.items():
            if str(k).lower() == field_lower:
                return v
        for v in data.values():
            r = _find_deep(v, field_lower, depth + 1)
            if r is not None:
                return r
    elif isinstance(data, list):
        for v in data[:5]:
            r = _find_deep(v, field_lower, depth + 1)
            if r is not None:
                return r
    return None


def extract_shop_context(url: str, data: Any) -> Dict[str, Any]:
    """从请求 URL 查询串和响应 JSON 中尽量提取商家上下文。

    商家唯一键统一用 shopUuid（跨接口稳定），避免同一商家因 shopId/shopUuid
    不一致而被拆成多条记录。
    """
    context: Dict[str, Any] = {}

    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    # URL 查询串：优先 shopUuid 作为 shop_id
    for uuid_key in ("shopUuid", "shopuuid", "shopUUID"):
        if uuid_key in query and query[uuid_key]:
            context["shop_id"] = query[uuid_key][0]
            break
    for key, values in query.items():
        lower = key.lower()
        if lower in _SHOP_ID and values and context.get("shop_id") is None:
            context["shop_id"] = values[0]
        if lower in _SHOP_NAME and values and context.get("shop_name") is None:
            context["shop_name"] = values[0]

    # 响应体：优先顶层 shopUuid，其次其他 shop_id 字段
    if isinstance(data, dict):
        if context.get("shop_id") is None:
            shop_uuid = data.get("shopUuid") or data.get("shopuuid")
            if shop_uuid is not None:
                context["shop_id"] = str(shop_uuid)
        if context.get("shop_id") is None:
            shop_id = _find_value(data, _SHOP_ID)
            if shop_id is not None:
                context["shop_id"] = shop_id if isinstance(shop_id, str) else str(shop_id)

        shop_name = _find_value(data, _SHOP_NAME)
        if context.get("shop_name") is None and shop_name is not None:
            context["shop_name"] = shop_name if isinstance(shop_name, str) else str(shop_name)
        # 兜底：评论列表嵌套里的 share.shopName
        if context.get("shop_name") is None:
            deep_name = _find_deep(data, "shopname")
            if deep_name is not None:
                context["shop_name"] = deep_name if isinstance(deep_name, str) else str(deep_name)

        # 商家详情接口：完整信息在 unifyShop 嵌套对象里
        unify_shop = data.get("unifyShop")
        if isinstance(unify_shop, dict):
            if context.get("shop_id") is None:
                _sid = unify_shop.get("shopUuid") or unify_shop.get("shopuuid") or unify_shop.get("shopIdLong") or unify_shop.get("id")
                if _sid is not None:
                    context["shop_id"] = str(_sid)
            if context.get("shop_name") is None:
                context["shop_name"] = unify_shop.get("name")
            context.setdefault("address", unify_shop.get("address"))
            context.setdefault("business_area", unify_shop.get("regionName"))
            context.setdefault("avg_price", unify_shop.get("avgPrice"))
            context.setdefault("cuisine", unify_shop.get("categoryName"))
            context.setdefault("platform_rating", unify_shop.get("shopPowerRate"))

    return context


def _to_json_serializable(value: Any) -> Any:
    """把非 JSON 原生类型（如 set、bytes）转成可序列化形式，避免写文件失败。"""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, (list, tuple)):
        return [_to_json_serializable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _to_json_serializable(v) for k, v in value.items()}
    return str(value)


# ---------------------------------------------------------------------------
# 入库转换：extract_* 返回的 dict → 入库 dataclass
# ---------------------------------------------------------------------------


def _to_float(value: Any) -> Optional[float]:
    """容错转 float（评分字段可能是字符串）。"""
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _to_shop_context(shop: Dict[str, Any]) -> "ShopContext":
    """将 extract_shop_context 的 dict 转为 ShopContext。"""
    return ShopContext(
        shop_id=shop.get("shop_id"),
        shop_name=shop.get("shop_name"),
        business_area=shop.get("business_area"),
        address=shop.get("address"),
        avg_price=_to_float(shop.get("avg_price")),
        cuisine=shop.get("cuisine"),
        platform_rating=_to_float(shop.get("platform_rating")),
    )


def _to_raw_review(record: Dict[str, Any], source_url: str | None = None) -> "RawReview":
    """将 extract_review 的 dict 转为 RawReview。"""
    time_value = record.get("time")
    return RawReview(
        external_id=record.get("id"),
        username=record.get("user"),
        user_id=record.get("user_id"),
        avatar=record.get("avatar"),
        user_level=record.get("user_level"),
        rating=_to_float(record.get("rating")),
        content=record.get("content"),
        images=record.get("images"),
        posted_at=str(time_value) if time_value is not None else None,
        source_url=source_url,
        raw=record.get("raw") or {},
    )


# ---------------------------------------------------------------------------
# mitmproxy addon
# ---------------------------------------------------------------------------


class DianpingReviewAddon:
    """mitmproxy 插件：拦截并解析大众点评小程序评论接口响应。"""

    def __init__(self):
        self._host_patterns: List[re.Pattern] = []
        self._path_keywords: List[str] = []
        self._out_path: Optional[Path] = None
        self._raw_dir: Optional[Path] = None
        self._dedup_field: str = "id"
        self._seen_ids: set = set()
        self._count = 0
        self._store = None            # ReviewStore（懒加载）
        self._store_enabled = False   # 是否直连入库

    def load(self, loader):
        loader.add_option(
            "dianping_out", str, "",
            "可选 JSONL 调试输出路径（默认空 = 不写文件）",
        )
        loader.add_option(
            "dianping_store", bool, True,
            "是否直连 MySQL 入库（关闭则仅写 JSONL）",
        )
        loader.add_option(
            "dianping_hosts", str, "|".join(DEFAULT_HOSTS),
            "主机正则（| 分隔）",
        )
        loader.add_option(
            "dianping_path_keywords", str, "|".join(DEFAULT_PATH_KEYWORDS),
            "URL 路径关键字（| 分隔）",
        )
        loader.add_option(
            "dianping_raw_dir", str, "",
            "可选，保存完整原始响应 JSON 的目录",
        )
        loader.add_option(
            "dianping_dedup_field", str, "id",
            "去重字段名",
        )

    def configure(self, updated):
        if ctx is None:
            return
        self._host_patterns = [
            re.compile(p, re.IGNORECASE)
            for p in ctx.options.dianping_hosts.split("|") if p.strip()
        ]
        self._path_keywords = [
            k.lower() for k in ctx.options.dianping_path_keywords.split("|") if k.strip()
        ]
        out = ctx.options.dianping_out.strip()
        self._out_path = Path(out) if out else None
        self._dedup_field = ctx.options.dianping_dedup_field.strip() or "id"
        raw_dir = ctx.options.dianping_raw_dir.strip()
        self._raw_dir = Path(raw_dir) if raw_dir else None
        if self._raw_dir:
            self._raw_dir.mkdir(parents=True, exist_ok=True)

        self._store_enabled = bool(getattr(ctx.options, "dianping_store", True))
        self._store = None
        if self._store_enabled:
            if not _STORE_AVAILABLE:
                ctx.log.warn(f"[dianping] 入库依赖不可用: {_IMPORT_ERROR}，回退为仅写 JSONL")
                self._store_enabled = False
            else:
                try:
                    self._store = ReviewStore(get_session_factory())
                except Exception as exc:  # noqa: BLE001
                    ctx.log.warn(f"[dianping] 入库初始化失败，回退为仅写 JSONL: {exc}")
                    self._store_enabled = False

    # -- 辅助 ---------------------------------------------------------------

    def _host_matches(self, host: str) -> bool:
        return any(p.search(host) for p in self._host_patterns)

    def _path_matches(self, path: str) -> bool:
        lower = path.lower()
        return any(k in lower for k in self._path_keywords)

    def _get_text(self, response) -> str:
        """尽量拿到解码后的响应文本。"""
        try:
            return response.get_text(strict=False) or ""
        except Exception:
            try:
                return response.text or ""
            except Exception:
                return ""

    def _dump_raw(self, flow, text: str):
        """可选：把完整响应 JSON 落盘，便于排查字段结构。"""
        if not self._raw_dir:
            return
        try:
            safe = re.sub(r"[^\w\-.]", "_", flow.request.pretty_host)
            path_part = re.sub(r"[^\w\-]", "_", flow.request.path)[:40]
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = self._raw_dir / f"{safe}_{path_part}_{stamp}.json"
            path.write_text(text, encoding="utf-8", errors="replace")
        except Exception as exc:  # 落盘失败不应影响主流程
            ctx.log.warn(f"[dianping] dump raw failed: {exc}")

    # -- mitmproxy 事件 -----------------------------------------------------

    def response(self, flow):
        if ctx is None:
            return
        request = flow.request
        response = flow.response
        if response is None:
            return

        host = request.pretty_host
        if not self._host_matches(host):
            return
        if not self._path_matches(request.path):
            return

        text = self._get_text(response)
        if not text:
            return

        try:
            data = json.loads(text)
        except (ValueError, TypeError):
            return  # 非 JSON 响应（HTML/图片等），跳过

        self._dump_raw(flow, text)

        shop = extract_shop_context(request.url, data)
        reviews: List[Dict[str, Any]] = []
        for record in iter_reviews(data):
            review_id = extract_review_id(record, self._dedup_field)
            if review_id and review_id in self._seen_ids:
                continue
            if review_id:
                self._seen_ids.add(review_id)
            reviews.append(extract_review(record))

        # ① 直连 MySQL 入库：即使无评论，只要有商家信息也先 upsert merchant（详情接口）
        if self._store_enabled and self._store is not None:
            if shop.get("shop_id") or shop.get("shop_name"):
                try:
                    merchant_id = self._store.upsert_merchant(_to_shop_context(shop))
                    if reviews:
                        added = self._store.insert_reviews(
                            merchant_id, [_to_raw_review(r, source_url=request.url) for r in reviews]
                        )
                        self._count += added
                except Exception as exc:  # noqa: BLE001
                    ctx.log.warn(f"[dianping] 入库失败: {exc}")

        if not reviews:
            return

        # ② 可选：写 JSONL 调试文件（dianping_out 为空则跳过）
        if self._out_path is not None:
            for r in reviews:
                item = {
                    "capture_time": datetime.now().isoformat(timespec="seconds"),
                    "url": request.url,
                    "host": host,
                    **shop,
                    "review": r,
                }
                line = json.dumps(_to_json_serializable(item), ensure_ascii=False)
                with self._out_path.open("a", encoding="utf-8") as fp:
                    fp.write(line + "\n")
            self._count += len(reviews)

        if self._count:
            ctx.log.info(f"[dianping] total reviews captured: {self._count}")


addons = [DianpingReviewAddon()]


# ---------------------------------------------------------------------------
# 离线测试入口
# ---------------------------------------------------------------------------


def main(argv: List[str]) -> int:
    """离线测试：python dianping_review_scraper.py <resp.json>

    读取一个已保存的响应 JSON 文件，打印识别出的评论和商家上下文。
    """
    if len(argv) < 2:
        print("用法: python dianping_review_scraper.py <resp.json> [url]")
        return 1

    file_path = Path(argv[1])
    url = argv[2] if len(argv) > 2 else ""
    if not file_path.exists():
        print(f"文件不存在: {file_path}")
        return 1

    data = json.loads(file_path.read_text(encoding="utf-8", errors="replace"))
    shop = extract_shop_context(url, data)
    print(f"商家上下文: {json.dumps(shop, ensure_ascii=False)}")

    reviews = list(iter_reviews(data))
    print(f"识别到 {len(reviews)} 条评论")
    for i, record in enumerate(reviews, 1):
        normalized = extract_review(record)
        print(f"--- 评论 {i} ---")
        print(json.dumps(
            {k: v for k, v in normalized.items() if k != "raw"},
            ensure_ascii=False, indent=2,
        ))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
