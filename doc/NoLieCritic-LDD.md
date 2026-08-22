# 「真探」详细设计文档（Detailed Design）

| 项 | 内容 |
| --- | --- |
| 文档名称 | 「真探」详细设计文档 |
| 文档状态 | 初稿 |
| 编写日期 | 2026-08-15 |
| 关联文档 | `doc/NoLieCritic-PRD.md`（需求）、`doc/NoLieCritic-HLD.md`（概要设计） |
| 数据库脚本 | `scripts/schema.sql` |

---

## 1. 引言

### 1.1 编写目的

本文档在概要设计（HLD）基础上，将每个模块的实现细化到**类/函数签名、处理逻辑、数据结构、关键算法、LLM 提示词、接口契约与流程时序**级别，作为编码实现与单元测试的直接依据。

### 1.2 范围

覆盖「真探」MVP 的全部模块：数据接入、虚假评论识别、真实性评分、语义分析、摘要/共识、可信度标识、笔记生成、任务编排、Web 应用，以及数据库、接口、流程、异常、配置与测试。

### 1.3 术语

| 术语 | 说明 |
| --- | --- |
| 真实性评分 | 0–100 分，6 维加权求和 |
| 可信度标识 | 单条评论 🟢高/🟡中/🔴低 三档分级 |
| 提及率 | 某关键词/维度在真实评论中的占比 |
| 共识 | 好评共识 / 负面共识 / 争议点 |
| LLM | 本地 Ollama 小模型（如 qwen2.5:7b），负责语义分析与文案生成 |

### 1.4 参考

- `NoLieCritic-PRD.md` 第 2 章（功能）、第 3 章（技术方案）
- `NoLieCritic-HLD.md` 第 3 章（模块）、第 4 章（数据）、第 5 章（接口）、第 6 章（流程）
- `scripts/schema.sql`（建表脚本）

---

## 2. 总体设计回顾

### 2.1 架构分层（自上而下按数据流）

```
桌面微信小程序 → 数据接入层 → 数据存储层(MySQL) → 分析引擎层/内容生成层 → 应用服务层 → 展示层
```

### 2.2 模块与目录映射

| 模块 | 目录 / 文件 | 层 |
| --- | --- | --- |
| 数据接入模块 | `app/ingestion/store.py`、`app/tools/dianping_review_scraper.py` | 数据接入层 |
| 虚假评论识别模块 | `app/engine/fake_detection.py` | 分析引擎层 |
| 真实性评分模块 | `app/engine/scoring.py` | 分析引擎层 |
| 语义分析模块 | `app/engine/sentiment.py` | 分析引擎层 |
| 摘要/共识模块 | `app/engine/summary.py` | 分析引擎层 |
| 可信度标识模块 | `app/engine/credibility.py` | 分析引擎层 |
| 笔记生成模块 | `app/generator/note.py`、`app/generator/title.py` | 内容生成层 |
| 任务编排模块 | `app/services/`、`app/tasks/` | 应用服务层 |
| Web 应用模块 | `app/api/`、`web/` | 展示层 |

### 2.3 技术栈

Python 3.11+ / FastAPI / SQLAlchemy / MySQL 9.1.0 / Ollama（本地 qwen2.5:7b）/ mitmproxy / 进程内缓存（cachetools）/ Docker Compose。

---

## 3. 模块详细设计

### 3.1 数据接入模块（Ingestion）

#### 3.1.1 职责

拦截桌面微信小程序（大众点评/美团）的评论接口响应，解析评论与商家上下文，去重后直接写入 MySQL。不直接请求平台接口，数据不经 Web 层。

#### 3.1.2 类与函数

```python
# app/ingestion/store.py
class ReviewStore:
    """抓包数据的 MySQL 直写器。"""
    def upsert_merchant(self, ctx: ShopContext) -> int:
        """商家信息 upsert，返回 merchant_id。"""

    def _upsert_user(self, session, user_id, nickname) -> int | None:
        """用户信息 upsert，返回 user.id（无 user_id 返回 None）。"""

    def insert_reviews(self, merchant_id: int, items: list[RawReview]) -> int:
        """批量写入评论：先 upsert 用户，再写评论并关联 user_id。"""

# app/tools/dianping_review_scraper.py（现有代码，改造点）
class DianpingReviewAddon:
    def response(self, flow):
        # 1. host/path 匹配（沿用现有启发式）
        # 2. json.loads(text)
        # 3. extract_shop_context(url, data) -> ShopContext
        # 4. iter_reviews(data) -> 逐条 extract_review()（含 feedUser 用户信息提取）
        # 5. 调 ReviewStore.insert_reviews(...) 直连 MySQL（替换 JSONL 输出）
```

#### 3.1.3 处理逻辑

```
response 事件
  ├─ host/path 不匹配 → 跳过
  ├─ 响应非 JSON → 跳过
  ├─ extract_shop_context：优先从 URL 查询串取 shop_id/shop_name，其次从响应体顶层取
  ├─ iter_reviews：递归扫描，命中「正文 + 用户/评分/时间之一」即视为一条评论
  ├─ extract_review：规整为 {external_id, username, user_id, rating, content, images, posted_at, raw}
  │     └─ 从 feedUser 提取 userId/lUserId、nickname、avatar、userLevel、postReviewCountTitle
  └─ ReviewStore：
       merchant_id = upsert_merchant(shop)
       insert_reviews(merchant_id, items)
         └─ 每条评论：user_id = _upsert_user(评论的 user_id, username)
              └─ 更新 users 基础字段 + 增量更新 profile
```

#### 3.1.4 去重与幂等

- 唯一索引 `uk_reviews_merchant_external (merchant_id, external_id)`。
- 写入使用 `INSERT ... ON DUPLICATE KEY UPDATE content=VALUES(content), ...`，重复抓取覆盖而非报错。
- `external_id` 为空时跳过入库（无法去重的脏数据不落库），并记录 debug 日志。

#### 3.1.5 数据结构

```python
@dataclass
class ShopContext:
    shop_id: str | None
    shop_name: str | None
    business_area: str | None
    address: str | None
    avg_price: float | None
    wait_time: str | None
    cuisine: str | None
    platform_rating: float | None

@dataclass
class RawReview:
    external_id: str | None
    username: str | None      # 脱敏昵称
    user_id: str | None       # 平台用户 ID（feedUser.userId）
    rating: float | None
    content: str | None
    images: list | None
    posted_at: str | None
    source_url: str | None
    raw: dict
```

#### 3.1.6 用户信息与画像更新

数据接入层从评论的 `feedUser` 提取用户信息，并维护 `users` 表。

**基础信息提取**（`extract_review`）：

| 字段 | 来源 |
| --- | --- |
| `user_id` | `feedUser.userId` / `lUserId` |
| `nickname` | `feedUser.userName`（脱敏） |
| `avatar` | `feedUser.avatar` |
| `user_level` | `feedUser.pendants[0].extraInfo.lv`（JSON 字符串，解析后转 int） |

**upsert 用户**（`_upsert_user`）：

- 按 `external_id` 幂等 upsert，无 `user_id` 时跳过（匿名用户不入库）。

**增量更新用户画像（`users.profile`）**：

每次接入评论，增量更新该用户的基础画像：

| 字段 | 更新方式 |
| --- | --- |
| `review_count` | +1 |
| `avg_rating` | 加权平均 |
| `positive_ratio` | 好评占比重算 |
| `merchant_count` | 商家去重计数 |
| `avg_content_length` | 平均长度 |
| `image_ratio` | 带图占比 |

> 复杂的用户画像（`max_self_similarity` 自相似度）与异常行为判定（`abnormal_flags` / `is_fake_account`）在分析阶段（3.2.9）计算，数据接入层只做基础统计。

---

### 3.2 虚假评论识别模块（fake_detection）

#### 3.2.1 职责

对单条评论计算「可疑分」（0~1），≥ 阈值标记 `is_suspected=1`，并把特征明细写入 `reviews.features`，供真实性评分与可信度标识模块复用。

#### 3.2.2 特征体系（7 个特征）

| # | 特征 | 方向 | 计算方式 | 可疑分 |
| --- | --- | --- | --- | --- |
| 1 | `text_similarity` | 越高越可疑 | 字符 3-gram Jaccard，与同店其他评论的**最大**相似度 | ≥0.80 → +0.30 |
| 2 | `template_match` | 命中即可疑 | 命中套话库（闭眼冲/宝藏店铺/强烈推荐…） | 命中 → +0.15 |
| 3 | `specific_terms` | 越少越可疑 | 命中实体词（菜名/价格/时长/位置）数量 | =0 → +0.10 |
| 4 | `rating_extreme` | 异常即可疑 | 满分且偏离店铺均值 >1 | 触发 → +0.10 |
| 5 | `content_length` | 越短越可疑 | 正文字符数 | <10 字 → +0.10 |
| 6 | `has_image` | 无图可疑 | 是否含图 | 无图且好评 → +0.05 |
| 7 | `positive_only` | 配合 has_image | 是否仅发好评（rating ≥ 4） | — |

> 阈值 **≥ 0.50** 判定为疑似虚假。

> **设计说明**（暂禁用的特征）：
> - `time_cluster`（时间集中度）暂禁用——`posted_at` 由相对时间近似解析、缺年份、不可靠。
> - `has_proof`（消费凭证）暂禁用——`raw.consumeInfo`/`consumeTips` 评论接口不返回。
> - `account_fresh`（新账号）已移到用户级识别（3.2.9 的 `new_account` 异常标记）。

#### 3.2.3 特征计算细节

**text_similarity（核心，识别模板化刷评）**

```python
def _ngram_jaccard(a: str, b: str, n=3) -> float:
    sa = {a[i:i+n] for i in range(len(a)-n+1)}
    sb = {b[i:i+n] for i in range(len(b)-n+1)}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)
```

对每条评论，计算与同店其他评论的最大相似度。优化：只与长度相近（±30%）的评论比较，避免 O(n²) 全量两两比对。

**specific_terms（实体词库）**

用正则命中菜名/价格/时长/位置实体：价格（`¥`/`元`/`人均`）、时长（`分钟`/`小时`/`排队`/`等位`）、位置（`楼`/`层`/`店`/`号`）、菜品（商家菜系动态生成 + 常见词）。

#### 3.2.4 识别算法（规则打分）

```python
def detect_fake(reviews: list[Review], threshold: float = 0.5) -> int:
    for r in reviews:
        f = build_features(r, reviews)
        r.features = f
        score = 0.0
        if f["text_similarity"] >= 0.80: score += 0.30
        if f["template_match"]:           score += 0.15
        if f["specific_terms"] == 0:      score += 0.10
        if f["rating_extreme"]:           score += 0.10
        if f["content_length"] < 10:      score += 0.10
        if not f["has_image"] and f["positive_only"]: score += 0.05
        r.is_suspected = score >= threshold
    return count
```

#### 3.2.5 features JSON 结构

```json
{
  "text_similarity": 0.83,
  "template_match": false,
  "specific_terms": 3,
  "content_length": 104,
  "has_image": true,
  "positive_only": true,
  "rating": 4.5,
  "suspect_score": 0.15
}
```

#### 3.2.6 配置项

```python
suspect_threshold: float = 0.5        # 可疑分阈值
similarity_threshold: float = 0.80    # 文本相似度阈值
template_patterns: list[str] = [...]  # 套话库
```

#### 3.2.7 测试方案

- 单元测试：`text_similarity` 相似度、模板命中、实体词提取、raw 字段提取。
- 集成测试：对真实评论跑 `detect_fake`，按可疑分排序，人工抽检 top 样本的准确率。

#### 3.2.8 模型层（V1 后迭代）

##### 动机

规则层是手写 if-else（8 特征 + 手拍权重 + 手拍阈值），可解释、可快速上线，但阈值/权重缺乏数据依据，且学不会复杂特征组合。模型层用机器学习从数据里自动学习最优权重、阈值与特征组合。

##### 演进三阶段

```
V1（当前）           V1 后（迭代）          V2+（成熟）
纯规则层  ──────▶  规则 + 模型融合  ──────▶  模型为主
手写规则           标注数据训练分类器        端到端模型
```

**阶段 1：纯规则层（V1）**

即 3.2.4 的规则打分，先跑通，能标记明显可疑的评论。

**阶段 2：规则 + 模型融合（核心）**

- **第 1 步 产出标注数据**：跑 `detect_fake()` 得到每条评论可疑分，按可疑分排序，人工抽检 top N（高分可疑）与 bottom N（低分可信）样本，打标签 `0=真实 / 1=刷评`，得到 `{特征向量 + 人工标签}` 数据集。规则层在此的作用是「缩小人工标注范围」。
- **第 2 步 训练分类器**：输入 8 个特征向量，输出 `fake_prob`（0~1）。模型选择：逻辑回归（可解释、输出概率、轻量，MVP 首选）或梯度提升 LightGBM/XGBoost（准确率高、可组合特征、可解释性差）。
- **第 3 步 加权融合**：

```python
final_score = α × rule_score + (1 - α) × fake_prob
is_suspected = final_score >= threshold
```

`α` 从 1.0（纯规则）起，随模型准确率提升逐步降到 0.5 甚至 0.3，平滑过渡。

**阶段 3：模型为主（V2+）**

可加入原始文本特征（TF-IDF/词向量），不再依赖手工特征；时间数据可靠后补回 `time_cluster`；甚至端到端输入评论文本直接输出刷评概率。

##### 评估指标

- **精确率 Precision**：标记虚假中真虚假的比例（本项目优先，宁可少杀不可错杀——错杀真实好评会污染笔记素材）
- **召回率 Recall**：真虚假中识别出的比例
- 迭代闭环：标注 → 训练 → 预测 → 人工校验误判 → 补充标注 → 再训练

##### 注意事项

冷启动（模型依赖规则层产数据）、数据漂移（刷评手段变化需定期重训）、可解释性（逻辑回归权重比梯度提升好解释）。

#### 3.2.9 用户画像 + 刷评论账号判定（用户级识别）

##### 职责

在单条评论识别之外，**聚合同一用户的评论形成用户画像**，识别刷评论账号，并把账号判定结果反哺单条评论的可疑度。核心价值：跨商家聚合——同一账号在多家店集中刷好评，单条评论看不出，聚合到用户维度就暴露。

##### 用户画像（`users.profile` JSON）

| 字段 | 计算 | 说明 |
| --- | --- | --- |
| `avg_rating` | 该用户所有评论的平均评分 | 越高越像「专职刷好评」 |
| `positive_ratio` | 评分 ≥4 的评论占比 | 好评占比 |
| `review_count` | 该用户评论总数 | 评论量 |
| `avg_content_length` | 平均评论长度 | 模板化刷评通常较短 |
| `image_ratio` | 带图评论占比 | 刷评常盗图/无图 |
| `merchant_count` | 评论过的不同商家数 | 跨商家广度 |
| `max_self_similarity` | 该用户自己评论间的最大相似度 | 复用自己话术的刷评 |

##### 异常行为标记（`users.abnormal_flags` JSON）

| 标记 | 判定条件 |
| --- | --- |
| `concentrated_rating` | `positive_ratio ≥ 0.9` 且 `review_count ≥ 5`（几乎全好评） |
| `template_text` | 该用户命中模板句式的评论占比 ≥ 0.5 |
| `high_self_similarity` | `max_self_similarity ≥ 0.7`（自己评论高度雷同） |
| `new_account` | `user_level` ≤ 1（Lv1 是新账号；等级缺失时不判定，保守避免误判） |
| `cross_merchant_spam` | `merchant_count ≥ 3` 且 `positive_ratio ≥ 0.9`（跨店集中刷好评） |
| `burst_review` | 评论时间集中爆发（**暂禁用**，依赖不可靠的时间数据） |

##### 刷评论账号判定

```
异常命中数 = sum(abnormal_flags 为 true 的项)
is_fake_account = 异常命中数 >= 2
```

命中 ≥2 个异常 → 判定为刷评论账号（写回 `users.is_fake_account` 与 `abnormal_flags`）。

##### 反哺单条评论

刷评论账号的判定结果回写单条评论：

```python
# 单条评论可疑分 = 规则分 + 用户级加分
r.suspect_score = rule_score + (0.20 if user.is_fake_account else 0)
r.is_suspected = r.suspect_score >= threshold
```

即：若评论作者是刷评论账号，该评论可疑分 +0.20。

##### 算法伪代码

```python
def detect_fake(reviews, all_user_reviews):
    # ① 单条评论特征 + 规则打分
    for r in reviews:
        r.features = build_features(r, reviews)
        r.suspect_score = rule_score(r.features)

    # ② 按用户聚合画像（跨商家）
    for user, user_reviews in group_by_user(all_user_reviews):
        profile = build_user_profile(user_reviews)
        user.profile = profile
        user.abnormal_flags = detect_abnormal(profile)

        # ③ 刷评论账号判定
        user.is_fake_account = sum(user.abnormal_flags.values()) >= 2

    # ④ 反哺单条评论
    for r in reviews:
        if r.user_id and user_is_fake(r.user_id):
            r.suspect_score += 0.20
        r.is_suspected = r.suspect_score >= threshold
```

##### 执行时机与数据依赖

- 在单条评论识别（3.2.4）之后执行，作为虚假识别的「用户级增强」。
- 数据依赖 `users` 表 + `reviews.user_id` 关联，跨商家聚合需查询该用户在所有商家的评论。
- `burst_review`（时间爆发）暂禁用，待时间数据可靠后启用。

---

### 3.3 真实性评分模块（scoring）

#### 3.3.1 定位

商家级别的评分，回答「这家店的整体评论有多少可信」。虚假识别是「单条评论」打假，真实性评分是「整个商家」算总账——把虚假识别的结果汇总成商家 0~100 分。

#### 3.3.2 评分公式

```
总分 = Σ(维度得分 × 权重)，维度得分 ∈ [0, 100]，越高越「正常/可信」
```

| 维度 | 权重 | 核心问题 |
| --- | --- | --- |
| 评论者行为异常度 | 25% | 有没有刷评行为（模板化、集中好评）？ |
| 评论内容质量 | 25% | 真实评论写得具体吗、有图吗？ |
| 时间分布合理性 | 15% | 好评是自然分布还是集中爆发？ |
| 差评与好评比例 | 15% | 好差评比例正常吗（还是全好评）？ |
| 用户复购关联 | 10% | 评论者是真消费过，还是白嫖刷的？ |
| 收录时长 | 10% | 商家开了多久（老店更稳）？ |

#### 3.3.3 维度详解

**维度 1：评论者行为异常度（25%）**

```
behavior = 100 - (avg_text_similarity × 60 + avg_time_burst × 40)
```

相似度越高、时间越集中 → 扣分越多。举例：800 条评论里 600 条都是「这家店真的绝了，闭眼冲」，相似度极高 → 行为异常度得分低。

**维度 2：评论内容质量（25%）**

```
quality = avg(specific_terms × 5 + has_image × 20 + min(content_length/100, 1) × 60)
```

只统计 `real`（非疑似虚假）评论，避免刷评拉低质量分。三项满分 20/20/60，合计 100。

**维度 3：时间分布合理性（15%）**

```
time_dist = 100 - avg_time_burst × 100
```

> ⚠️ 依赖 `time_cluster`，当前该特征暂禁用（`posted_at` 由相对时间近似解析、缺年份、不可靠），故此维度暂恒为满分；待时间数据可靠后启用。

**维度 4：差评与好评比例（15%）**

```
neg_rate = 差评数(<3分) / 真实评论总数
ratio = 100 - |neg_rate - 0.15| / 0.3 × 100
```

差评率 = 15% → 满分；0% 或 30% → 50 分。好评过多本身是刷分嫌疑信号。

**维度 5：用户复购关联（10%）**

```
repurchase = (有消费凭证评论数 / 真实评论总数) × 100
```

> ⚠️ 依赖 `features.has_proof`，当前该特征暂禁用（`raw.consumeInfo`/`consumeTips` 评论接口不返回），故此维度暂恒为 0 分；待抓到用户主页/消费记录接口后启用。

**维度 6：收录时长（10%）**

```
listing = min(listing_months / 36, 1) × 100
```

依赖 `merchant.listing_months`，收录 36 个月以上满分。

#### 3.3.4 算法伪代码

```python
def score_merchant(merchant, reviews) -> AuthenticityScore:
    real = [r for r in reviews if not r.is_suspected]     # 剔除疑似虚假
    pos  = [r for r in real if (r.rating or 0) >= 4]

    behavior = 100 - clamp(avg_similarity(reviews) * 60 + time_burst(reviews) * 40)
    quality  = avg(r.features["specific_terms"] * 5
                   + (1 if r.features["has_image"] else 0) * 20
                   + min(r.features["content_length"] / 100, 1) * 60 for r in real)
    time_dist = 100 - time_burst(pos) * 100
    neg_rate = len([r for r in real if (r.rating or 5) < 3]) / max(len(real), 1)
    ratio = 100 - clamp(abs(neg_rate - 0.15) / 0.3) * 100  # 经验差评率 ~15%
    repurchase = 0  # has_proof 暂禁用，暂按 0 分（TODO: 数据源支持后启用）
    listing = min(merchant.listing_months / 36, 1) * 100

    dims = {behavior, quality, time_dist, ratio, repurchase, listing}
    total = 0.25*behavior + 0.25*quality + 0.15*time_dist + 0.15*ratio + 0.10*repurchase + 0.10*listing
    conclusion = "可信度高" if total >= 80 else ("基本可信" if total >= 60 else "谨慎推荐")
```

#### 3.3.5 结论映射

```
total >= 80       → "可信度高"（推荐种草）
60 <= total < 80  → "基本可信"（可参考）
total < 60        → "谨慎推荐"（建议生成避雷笔记）
```

PRD 规则：评分 < 60 → 提示「评论可信度较低，建议谨慎推荐」，引导生成避雷笔记。

#### 3.3.6 完整例子（PRD 92 分商家）

| 维度 | 权重 | 维度得分 | 加权 |
| --- | --- | --- | --- |
| 行为异常度 | 25% | 90 | 22.5 |
| 内容质量 | 25% | 94 | 23.5 |
| 时间分布 | 15% | 88 | 13.2 |
| 好差评比例 | 15% | 92 | 13.8 |
| 复购关联 | 10% | 96 | 9.6 |
| 收录时长 | 10% | 94 | 9.4 |
| 合计 | | | 92 |

#### 3.3.7 输出

写入 `authenticity_scores`：`total_score`、6 个 `dim_*`、`weights`、`analyzed_count`、`filtered_count`、`conclusion`。`filtered_count`（剔除疑似评论数）会显示在笔记数据卡，是「数据可追溯」的关键数字。

#### 3.3.8 前后衔接

虚假识别(3.2) → 评分(3.3) → 报告/笔记。输入 `is_suspected` + `features` + `listing_months`，输出评分对象。

---

### 3.4 语义分析模块（sentiment）

#### 3.4.1 职责

对真实评论做口味/环境/服务/性价比四维情感标注与关键词抽取，统计提及率。调用本地 Ollama 小模型结构化输出。

#### 3.4.2 输入输出

- 输入：真实评论列表（脱敏后文本，剔除 🔴 低可信）。
- 输出：`dimensions`（四维 + 提及率 + 关键词）、`keywords`（分维度高频词 + 提及率）。

#### 3.4.3 LLM 提示词模板（维度抽取）

```
你是一名餐饮评论分析专家。以下是一家餐厅的真实评论（已剔除疑似刷评）。
请从口味、环境、服务、性价比四个维度分析，并返回 JSON（不要输出 JSON 以外的内容）。

要求：
1. 每个维度给出：mention_rate（提及率，0-1 小数，保留两位）、sentiment（positive/negative/mixed）、keywords（前 3 个关键词）。
2. mention_rate 必须是「提及该维度的评论数 / 评论总数」，不得估算。
3. 只基于给定评论，不得编造评论中不存在的细节。

评论（共 {N} 条）：
{reviews_text}

输出 JSON 结构：
{
  "dimensions": {
    "taste": {"mention_rate": 0.0, "sentiment": "", "keywords": []},
    "environment": {...},
    "service": {...},
    "value": {...}
  },
  "keywords": {"taste": [], "environment": [], "service": [], "dish": []}
}
```

---

### 3.5 摘要/共识模块（summary）

#### 3.5.1 职责

基于语义分析结果与真实评论，提炼「好评共识 / 负面共识 / 争议点」，每条共识必须带提及率。

#### 3.5.2 输出结构（写入 `analysis_reports`）

```json
{
  "positive_consensus": [
    {"text": "红烧肉软糯入味", "mention_rate": 0.78, "dimension": "taste"}
  ],
  "negative_consensus": [
    {"text": "等位时间长", "mention_rate": 0.52, "dimension": "service"}
  ],
  "controversy": [
    {"text": "价格偏高", "positive_view": "值", "negative_view": "贵", "mention_rate": 0.31}
  ],
  "top_dishes": [
    {"name": "红烧肉", "mention_rate": 0.78, "praise": "软糯入味、肥而不腻"}
  ]
}
```

#### 3.5.3 规则

- 提及率 ≥ 30% 且同向情感一致 → 共识；好差评分歧 → 争议点。
- 每条共识/争议点均需 `mention_rate`，作为笔记数据可追溯的依据。

---

### 3.6 可信度标识模块（credibility）

#### 3.6.1 分级规则

| 等级 | 存储值 | 判定 |
| --- | --- | --- |
| 🟢 高可信 | HIGH | 内容具体（specific_terms ≥ 2）+ 含图 |
| 🟡 中可信 | MEDIUM | 其余 |
| 🔴 低可信 | LOW | 模板化 / 账号异常 / 疑似刷评 |

#### 3.6.2 判定逻辑

```python
def label(r) -> str:
    f = r.features
    if r.is_suspected or f.template_match or f.text_similarity > 0.85:
        return "LOW"
    if f.has_image and f.specific_terms >= 2:
        return "HIGH"
    return "MEDIUM"
```

- 结果回写 `reviews.credibility_level`，笔记生成时优先引用 HIGH、参考 MEDIUM、剔除 LOW。

---

### 3.7 笔记生成模块（generator）

#### 3.7.1 职责

将分析报告转化为小红书笔记（标题、正文、4 页分页、话题标签、发布建议）。**硬约束：所有数字直接引用报告，禁止编造。**

#### 3.7.2 输出结构（写入 `notes`）

| 字段 | 内容 |
| --- | --- |
| note_type | 种草/避雷/中立/对比 |
| style / length | 风格 / 篇幅 |
| title | 主标题 |
| titles_alt | 备选标题数组 |
| cover_suggestion | 封面照片/构图/封面文字建议 |
| pages | 4 页图片文案（封面/热力图/环境照片/高分菜品） |
| body | 正文文案（含互动引导） |
| hashtags | 话题标签数组（含菜系标签） |
| publish_suggestion | 建议发布时间等 |

#### 3.7.3 分页结构

| 页 | 内容 | 笔记类型差异 |
| --- | --- | --- |
| 第 1 页 | 标题 + 一句话结论 + 真探数据卡（评分/样本量/剔除数/评分拆解） | 语气随类型调整 |
| 第 2 页 | 评论关键字热力图（维度 + 提及率） | 对比笔记为两店对比 |
| 第 3 页 | 店铺环境照片 + 基础信息（店名/商圈/地址/人均/等位） | 通用 |
| 第 4 页 | 高分菜品榜单 | 仅种草笔记 |

#### 3.7.4 LLM 提示词模板（笔记生成）

```
你是一名小红书爆款笔记写手。根据下面的真探分析报告，生成一篇{note_type}笔记。

【数据引用硬约束（必须遵守）】
1. 所有数字（真实性评分、样本量、剔除疑似评论数、各维度提及率、共识提及率）
   必须与分析报告完全一致，禁止改写、夸大或编造。
2. 禁止编造报告中不存在的评论原文、菜品、价格、地址。
3. 每个数据点附带统计口径（如「847 条评论中提及率 78%」）。

【笔记语气】{note_hint}
【风格】{style}　【篇幅】{length}

【输出要求】极其精炼，总输出 150 字以内：
- title：15 字内爆款标题（带 emoji）
- titles_alt：仅 1 个备选
- body：50-80 字正文（简短口语化，引用评分/提及率等真实数据，结尾互动）
- hashtags：3-5 个

【分析报告】
{report_json}

输出 JSON（不要输出其他内容）：
{
  "title": "",
  "titles_alt": [],
  "body": "",
  "hashtags": []
}
```

#### 3.7.5 生成策略与性能约束

- **LLM 只生成文案**（标题/正文/标签）；**4 页分页由规则组装**（`_build_pages`，数据全部来自报告/评分，保证可追溯 + 减少本地模型负担）。
- **封面页**（第 1 页）含：标题、💡一句话结论、📊数据卡（评分/样本量/剔除数/评分拆解）、分维度口碑（口味/环境/服务/性价比提及率+关键词）、👎负面共识、⚠️争议点——全部来自报告数据。
- **热力图**（第 2 页）：关键词 + 提及率（`{word, mention_rate}`），由 `_word_rates` 规则统计（非 LLM 估算）。
- 封面建议/发布建议用规则默认值（基于标题与商家信息），不占 LLM 输出。
- **本地模型性能约束**：qwen2.5:7b CPU 约 3-4 token/秒，限制 `num_predict=280`、正文 50-80 字，单次生成 ~60-120s。
- 笔记生成走**异步任务**（worker 后台执行），前端轮询进度，不阻塞请求。

---

### 3.8 任务编排模块（services / tasks）

#### 3.8.1 状态机

```
PENDING → ANALYZING → GENERATING → SUCCESS
   └─────────────→ FAILED（任一阶段异常）
```

#### 3.8.2 无 Redis 的任务队列实现要点

- `analysis_tasks` 表即队列；worker 进程轮询 `status='PENDING'`。
- 取任务用 `SELECT ... WHERE status='PENDING' ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED`，防止多 worker 并发重复消费。
- 阶段推进幂等：分析完成写 `analysis_reports` 后再更新状态，任务重试时先查已存在的报告/评分，避免重复生成。
- 进度字段 `progress` 0→100，前端轮询或 SSE 读取。

#### 3.8.2.1 心跳机制（区分「任务执行中」与「任务中断」）

本地模型推理慢（数十秒~2 分钟），前端**一直等待**（不超时结束）。为区分「模型正在跑（正常等待）」与「worker 挂了/任务中断（还在傻等）」，采用**心跳机制**：

- `analysis_tasks.heartbeat`：worker 处理任务时定期更新（认领任务、analyze_llm 各阶段 30%/70%/95%、笔记生成阶段）。
- 前端轮询 `GET /tasks/{id}` 拿到 `heartbeat`，对比 `now - heartbeat`：
  - **< 5 分钟**：任务活跃，正常显示进度与阶段文本。
  - **≥ 5 分钟**：心跳超时，提示「⚠️ 任务长时间无心跳，worker 可能未运行」，但**继续等待**（模型可能仍在跑）。
- 网络错误不中断轮询，提示重试。
- 前端用 `status` 判断完成（SUCCESS/FAILED）才结束轮询。

**心跳阈值**：5 分钟（覆盖单次 LLM 调用最长 ~2 分钟 + 余量）。

#### 3.8.2.2 LLM 分析由前端触发（本地模型）

本地 Ollama 模型推理慢（CPU 上数十秒），因此 **LLM 调用（语义分析 3.4 / 共识提炼 3.5）不由分析流程触发，由前端页面显式触发**：

- `run_analysis`（分析任务流程）**只做规则部分**：虚假识别 / 可信度 / 评分 / 创建报告骨架（LLM 字段留空）。
- **前端触发** `POST /api/v1/reports/{report_id}/analyze` → 创建 `analysis_tasks`（带 `report_id`），**立即返回 task_id**（异步）。
- worker 后台执行 `analyze_llm()`（语义分析 + 共识提炼），回填报告；前端轮询 `GET /tasks/{task_id}` 获取进度。
- `analysis_tasks.report_id` 区分任务类型：**非空 = LLM 分析任务**（执行 `analyze_llm`），**空 = 规则分析任务**（执行 `run_analysis`）。
- LLM 结果随报告存入 `analysis_reports`（dimensions / keywords / consensus / top_dishes）。
- 笔记生成（3.7）也由前端触发，结果存 `notes`。
- 幂等：`run_analysis` 开头查该商家是否已有报告，已有则直接返回，不重复分析。

**流程分工**：

| 动作 | 触发方 | 执行 | 是否阻塞前端 |
| --- | --- | --- | --- |
| 规则分析 | `POST /tasks` → worker | 虚假识别 / 可信度 / 评分 / 报告骨架 | 异步，前端轮询 |
| LLM 语义分析 | `POST /reports/{id}/analyze` → worker | 四维语义 + 共识提炼 → 回填报告 | 异步，前端轮询 |
| 笔记生成 | `POST /notes` → worker | LLM 生成文案 + 规则组装分页 → 存 notes | 异步，前端轮询 |

任务类型由 `analysis_tasks` 字段区分：
- `report_id` 为空 → 规则分析（`run_analysis`）
- `report_id` 非空 + `note_type` 为空 → LLM 语义分析（`analyze_llm`）
- `report_id` 非空 + `note_type` 非空 → 笔记生成（`create_note`）

---

### 3.9 Web 应用模块（api / web）

- 单页工具：商家列表 → 选择商家触发分析 → 查看报告 → 生成笔记 → 复制。
- **商家详情页**提供：🚀 触发分析、🤖 AI 语义分析、📝 生成笔记（含类型选择：种草/避雷/中立）、📋 复制笔记。
- 任务进度轮询 `GET /tasks/{id}`（间隔 2s）：AI 分析 / 笔记生成均异步，显示进度条与阶段文本；通过 `heartbeat` 判断任务活跃性（正常执行 vs 可能中断，见 3.8.2.1）。
- 笔记展示：标题、正文、话题标签、4 页分页 JSON，一键复制到剪贴板。

---

## 4. 数据库详细设计

建表 DDL 见 `scripts/schema.sql`。本节补充 JSON 字段结构定义。

### 4.1 表与字段（摘要）

| 表 | 关键字段 | 主键/唯一/索引 |
| --- | --- | --- |
| merchants | name, business_area, address, avg_price, wait_time, cuisine, platform_rating, source_url, source_platform, listing_months | PK id；idx(name)(source_platform) |
| reviews | merchant_id, external_id, username, rating, content, images, posted_at, raw, capture_time, source_url, is_suspected, credibility_level, features | UK(merchant_id,external_id)；idx(merchant_id)(credibility)(suspected) |
| authenticity_scores | merchant_id, total_score, dim_behavior, dim_content_quality, dim_time_distribution, dim_ratio, dim_repurchase, dim_listing_months, weights, analyzed_count, filtered_count, conclusion | PK id；idx(merchant_id) |
| analysis_reports | merchant_id, score_id, dimensions, positive_consensus, negative_consensus, controversy, keywords, top_dishes | PK id；idx(merchant_id)(score_id) |
| notes | report_id, note_type, style, length, title, titles_alt, cover_suggestion, pages, body, hashtags, publish_suggestion | PK id；idx(report_id) |
| analysis_tasks | merchant_id, report_id, note_type, status, progress, error, heartbeat, created_at, finished_at | PK id；idx(merchant_id)(status) |

### 4.2 JSON 字段结构

#### reviews.features

见 3.2.2。

#### authenticity_scores.weights

```json
{"behavior":0.25,"content_quality":0.25,"time_distribution":0.15,
 "ratio":0.15,"repurchase":0.10,"listing_months":0.10}
```

#### analysis_reports.dimensions / keywords

见 3.4.3 输出结构；共识/争议/菜品见 3.5.2。

#### notes.pages（4 页）

```json
[
  {"page":1,"type":"cover",
   "content":{
     "title":"","conclusion":"","conclusion_text":"💡一句话结论",
     "score_card":{"score":92,"analyzed":847,"filtered":231,"breakdown":[{"name":"","weight":0,"score":0}]},
     "dimensions":[{"key":"taste","label":"口味","emoji":"🍜","mention_rate":0.78,"keywords":["红烧肉"]}],
     "negative_consensus":[],"controversy":[]
   }},
  {"page":2,"type":"heatmap",
   "content":{"taste":[{"word":"红烧肉","mention_rate":0.78}],"environment":[],"service":[],"dish":[]}},
  {"page":3,"type":"merchant",
   "content":{"name":"","business_area":"","address":"","avg_price":0,"wait_time":""}},
  {"page":4,"type":"top_dishes","content":[{"name":"","praise":"","mention_rate":0}]}
]
```

> 第 1 页封面含：标题、一句话结论、数据卡（评分/样本量/剔除数/评分拆解）、分维度口碑（口味/环境/服务/性价比提及率）、负面共识、争议点。
> 第 2 页热力图：关键词 + 提及率（由 `_word_rates` 规则统计，非 LLM 估算）。

### 4.3 ER 关系

```
merchants 1 ── n reviews
merchants 1 ── n authenticity_scores
merchants 1 ── n analysis_reports ── 1 authenticity_scores(score_id)
analysis_reports 1 ── n notes
merchants 1 ── n analysis_tasks
```

---

## 5. 接口详细设计

### 5.1 统一约定

- 响应结构：`{"code": 0, "message": "ok", "data": {...}}`
- 时间格式：ISO 8601；请求/响应均为 `application/json`。

### 5.2 API 明细

#### ① GET /api/v1/merchants

查询已入库商家列表。

```
响应 data:
{ "items": [ {"id":1,"name":"×××","business_area":"国贸CBD","address":"...",
  "avg_price":85,"cuisine":"湘菜","platform_rating":4.8,"listing_months":36} ] }
```

#### ①-2 GET /api/v1/users

查询用户列表（分页，含用户画像与刷评账号标记）。

```
入参: page=1, page_size=20
响应 data:
{ "items": [ {"id":1,"external_id":"...","nickname":"×××","avatar":"...","user_level":7,
   "is_fake_account":false,"review_count":18,"positive_ratio":1.0,"merchant_count":1,
   "abnormal_flags":{...}} ],
  "total": 2130, "page": 1, "page_size": 20 }
```

#### ①-3 GET /api/v1/merchants/{id}/reviews

查询商家评论（分页，评论关联用户信息）。

```
入参: page=1, page_size=20
响应 data:
{ "items": [ {"id":1,"username":"×××","rating":4.5,"content":"...","images":[...],
   "user":{"avatar":"...","user_level":7,"is_fake_account":false,"review_count":18},
   "is_suspected":false,"credibility_level":"HIGH"} ],
  "total": 1400, "page": 1, "page_size": 20 }
```

#### ② POST /api/v1/tasks

对已入库商家创建分析任务。

```
请求: { "merchant_id": 1 }
响应 data: { "task_id": 123 }
```

#### ③ GET /api/v1/tasks/{task_id}

查询任务状态（含心跳，前端据此判断任务活跃性）。

```
响应 data: { "status": "ANALYZING", "progress": 30, "report_id": null, "error": null, "heartbeat": "2026-08-22T10:00:00" }
```

#### ④ GET /api/v1/merchants/{id}/report

获取分析报告（含评分 + 共识 + 关键词 + 菜品）。

#### ⑤ POST /api/v1/notes

生成笔记。

```
请求: { "report_id": 456, "note_type": "种草", "style": "口语化", "length": "长篇" }
响应 data: { "task_id": 789 }（异步任务，前端轮询 GET /tasks/{id}）
```

#### ⑥ GET /api/v1/reports/{report_id}/notes

获取报告最新生成的笔记。

```
响应 data: { "note_id": 789, "title": "...", "body": "...", "pages": [...], "hashtags": [...] }
```

### 5.3 错误码

| code | 含义 | HTTP 状态 |
| --- | --- | --- |
| 0 | 成功 | 200 |
| 40001 | 参数错误 | 400 |
| 40401 | 商家不存在 | 404 |
| 40402 | 报告/笔记/任务不存在 | 404 |
| 40901 | 任务已存在/进行中 | 409 |
| 50001 | 分析失败 | 500 |
| 50002 | 生成失败 | 500 |
| 42901 | 限流 | 429 |

**实现**（`app/core/errors.py` + `app/main.py` 异常处理器）：
- 业务异常用 `BusinessError(code, message)` 抛出，异常处理器统一返回 `{ code, message, data }`。
- HTTPException / 参数校验错误（RequestValidationError）也归一为同一响应结构。
- 错误码 → HTTP 状态码映射见 `ERROR_HTTP_STATUS`。
- `POST /tasks` 检查同商家是否已有 PENDING/ANALYZING 任务，有则返回 40901（防重复提交）。

### 5.4 模块间内部接口

| 函数 | 提供方 | 说明 |
| --- | --- | --- |
| `upsert_merchant(ctx) -> int` | ingestion.store | 返回 merchant_id |
| `insert_reviews(merchant_id, items) -> int` | ingestion.store | 去重入库 |
| `detect_fake(reviews) -> None` | fake_detection | 回写 is_suspected/features |
| `score_merchant(merchant, reviews) -> score` | scoring | 返回评分对象 |
| `analyze_sentiment(reviews) -> dimensions` | sentiment | LLM 结构化输出 |
| `build_report(merchant, score, dims) -> report` | summary | 组装报告 |
| `label(r) -> HIGH/MEDIUM/LOW` | credibility | 可信度分级 |
| `generate_note(report, score, merchant, opts) -> note` | generator | LLM 文案 + 规则分页 |

---

## 6. 关键流程时序

### 6.1 数据接入时序

```
桌面微信小程序 ──评论接口请求──▶ 美团/大众点评
        ▲                        │
        │ mitmproxy 代理（透明拦截）│ 响应 JSON
        └────────────────────────┘
                   │
        DianpingReviewAddon.response()
                   │ extract_shop_context / iter_reviews / extract_review
                   ▼
        ReviewStore.insert_reviews() ──▶ MySQL (reviews / merchants)
```

### 6.2 分析任务时序

```
Web ──POST /tasks {merchant_id}──▶ API ──创建 analysis_tasks(PENDING)──▶ MySQL
                                        │
                              worker 轮询（FOR UPDATE SKIP LOCKED）
                                        │
        ① detect_fake → ② score_merchant → ③ analyze_sentiment(LLM)
                                        │
        ④ build_report → 写 authenticity_scores + analysis_reports
                                        │
        ⑤ generate_note(LLM) → 写 notes
                                        │
        status=SUCCESS ──▶ Web 轮询到完成 ──▶ 展示报告/笔记
```

### 6.3 笔记生成时序

```
Web ──POST /notes {report_id, type, style, length}──▶ API
    ──读 analysis_reports（真实数据源）──▶ generator.generate_note(LLM)
    ──写 notes ──▶ 返回 note_id ──▶ Web 预览/复制
```

---

## 7. 关键算法与提示词

### 7.1 真实性评分算法

见 3.3.2 伪代码。关键点：

- 所有维度先归一到 0–100，再加权。
- `analyzed_count` 与 `filtered_count` 用于笔记「数据卡」展示（样本量、剔除刷评数），必须与报告一致。

### 7.2 虚假评论识别特征

见 3.2.2 / 3.2.3。

### 7.3 可信度判定

见 3.6.2。

### 7.4 LLM 提示词汇总

- 语义维度抽取：3.4.3
- 笔记生成：3.7.4

**通用约束（所有提示词）**：
1. 只基于给定输入，不得编造不存在的细节。
2. 结构化输出，返回 JSON，不要输出 JSON 以外的文字。
3. 提及率等数字必须是可计算的统计值，禁止估算。

---

## 8. 异常处理与日志

### 8.1 异常处理

| 场景 | 处理 |
| --- | --- |
| 抓包响应非 JSON | 静默跳过，debug 日志 |
| 评论缺 external_id | 跳过入库，debug 日志 |
| LLM 调用超时/失败 | 重试 2 次，仍失败任务置 FAILED，error 落库 |
| 任务重复消费 | `FOR UPDATE SKIP LOCKED` + 状态机幂等 |
| 数据库写入冲突 | `INSERT ... ON DUPLICATE KEY UPDATE` 覆盖更新（`insert_reviews` 用 MySQL 方言实现，唯一索引 `uk_reviews_merchant_external` 触发时覆盖而非报错） |

### 8.2 日志

- 任务 ID 贯穿分析→生成全链路。
- 接入层单独记录入库条数、去重命中数、跳过数。
- 关键指标埋点：评分耗时、LLM 耗时、生成耗时，支撑 KPI。

---

## 9. 配置设计

| 配置项 | 说明 | 默认值 |
| --- | --- | --- |
| DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME | MySQL 连接（database.ini） | 127.0.0.1:3306 |
| OLLAMA_BASE_URL | Ollama 本地地址 | http://127.0.0.1:11434 |
| OLLAMA_MODEL | 本地模型 ID | qwen2.5:7b |
| SCORE_WEIGHTS | 6 维权重 JSON | 见 4.2 |
| SUSPECT_THRESHOLD | 虚假判定阈值 | 0.5 |
| WORKER_POLL_INTERVAL | 任务轮询间隔 | 2s |
| LLM_TIMEOUT | LLM 超时（本地模型较慢） | 180s |
| LLM_MAX_RETRIES | LLM 重试次数 | 2 |

敏感配置（DB 密码）走 database.ini（不提交）；模型配置走 .env（不提交）。

---

## 10. 测试方案

| 层次 | 内容 |
| --- | --- |
| 单元测试 | 评分算法、可信度判定、JSON 字段解析、去重逻辑 |
| 集成测试 | 抓包样本 → 入库 → 分析 → 报告 → 笔记全链路 |
| 数据一致性测试 | 笔记中每个数字与报告比对，零偏差 |
| 离线样本测试 | 用 `dianping_review_scraper.py <resp.json>` 验证解析逻辑 |

**核心验收点**：笔记生成的所有评分/样本量/提及率数字，必须能从 `analysis_reports` 逐项追溯到原始评论统计，且无编造。

---

## 11. 部署与运行

- `docker-compose.yml`：MySQL 9.1.0 + API + worker（+ mitmproxy 由用户本机运行）。
- 初始化：`mysql < scripts/schema.sql`。
- 运行：API 服务 + 1 个 worker 进程（MVP 单 worker 即可，多 worker 时靠 `SKIP LOCKED` 保证并发安全）。
