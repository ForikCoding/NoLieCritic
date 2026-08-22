-- ============================================================================
-- 「真探」(NoLieCritic) 数据库建表脚本
-- 目标数据库：MySQL 9.1.0
-- 对应文档：doc/NoLieCritic-HLD.md · 第 4 章 数据设计（4.2 核心数据模型）
--
-- 执行方式：
--   mysql -u root -p < scripts/schema.sql
--
-- 约定说明：
--   1. 统一 utf8mb4 字符集，支持中文与 emoji（🍜🛋️🤝 等）。
--   2. reviews.external_id 为抓包得到的「原始评论 ID」，与 merchant_id 组成
--      唯一索引，用于数据接入层的幂等去重（对应文档「按 review_id 去重」）。
--   3. 半结构化字段（共识、关键词热力图、分页内容、评分拆解等）使用 JSON 类型。
--   4. 字段命名对照文档：reviews.user → username（避免与保留关键字混淆）；
--      analysis_tasks.merchant_ref → merchant_id（统一为商家外键）。
-- ============================================================================

CREATE DATABASE IF NOT EXISTS noliecritic
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;

USE noliecritic;

-- ----------------------------------------------------------------------------
-- 1. merchants（商家）
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS merchants (
  id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  shop_id         VARCHAR(64)     NULL                    COMMENT '平台商家唯一 ID',
  name            VARCHAR(255)    NOT NULL                COMMENT '店名',
  business_area   VARCHAR(255)    NULL                    COMMENT '商圈',
  address         VARCHAR(512)    NULL                    COMMENT '地址',
  avg_price       DECIMAL(10,2)   NULL                    COMMENT '人均（元）',
  wait_time       VARCHAR(64)     NULL                    COMMENT '等位时间（文本，如「约20分钟」）',
  cuisine         VARCHAR(64)     NULL                    COMMENT '菜系（如 湘菜/川菜/火锅）',
  platform_rating DECIMAL(3,1)    NULL                    COMMENT '平台评分（如 4.8）',
  source_url      VARCHAR(512)    NULL                    COMMENT '来源链接',
  source_platform VARCHAR(32)     NULL                    COMMENT '来源平台（dianping/meituan）',
  listing_months  INT UNSIGNED    NULL                    COMMENT '收录时长（月）',
  created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_merchants_shop_id (shop_id),
  KEY idx_merchants_name (name),
  KEY idx_merchants_platform (source_platform)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '商家';

-- ----------------------------------------------------------------------------
-- 2. users（用户信息）
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
  id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  external_id     VARCHAR(64)     NULL                    COMMENT '平台用户 ID',
  nickname        VARCHAR(128)    NULL                    COMMENT '昵称（脱敏）',
  avatar          VARCHAR(512)    NULL                    COMMENT '头像 URL',
  user_level      INT UNSIGNED    NULL                    COMMENT '用户等级（Lv）',
  profile         JSON            NULL                    COMMENT '用户画像（平均评分/好评占比/评论长度/评论商家数等）',
  abnormal_flags  JSON            NULL                    COMMENT '异常行为标记（模板化/集中好评/高相似度/新账号/时间爆发等）',
  is_fake_account TINYINT(1)      NOT NULL DEFAULT 0      COMMENT '是否刷评论账号（0/1）',
  created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_users_external_id (external_id),
  KEY idx_users_fake (is_fake_account)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '用户信息';

-- ----------------------------------------------------------------------------
-- 3. reviews（评论）
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reviews (
  id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  merchant_id       BIGINT UNSIGNED NOT NULL                COMMENT '商家 ID（外键 → merchants.id）',
  user_id           BIGINT UNSIGNED NULL                    COMMENT '用户 ID（外键 → users.id）',
  external_id       VARCHAR(64)     NULL                    COMMENT '原始评论 ID（抓包数据，用于幂等去重）',
  username          VARCHAR(128)    NULL                    COMMENT '评论者昵称（脱敏，文档字段 user）',
  rating            DECIMAL(2,1)    NULL                    COMMENT '评分（如 4.5）',
  content           TEXT            NULL                    COMMENT '评论内容',
  images            JSON            NULL                    COMMENT '图片列表（JSON 数组）',
  posted_at         DATETIME        NULL                    COMMENT '评论发布时间',
  raw               JSON            NULL                    COMMENT '原始响应数据（完整保留，便于字段结构排查）',
  capture_time      DATETIME        NULL                    COMMENT '接入时间（抓包写入时间）',
  source_url        VARCHAR(512)    NULL                    COMMENT '来源接口 URL',
  is_suspected      TINYINT(1)      NOT NULL DEFAULT 0      COMMENT '是否疑似虚假评论（0/1）',
  credibility_level ENUM('HIGH','MEDIUM','LOW') NULL        COMMENT '可信度标识（HIGH 高/ MEDIUM 中/ LOW 低）',
  features          JSON            NULL                    COMMENT '评论行为特征（时间/相似度/账号模式等）',
  created_at        DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_reviews_merchant_external (merchant_id, external_id),
  KEY idx_reviews_merchant (merchant_id),
  KEY idx_reviews_user (user_id),
  KEY idx_reviews_credibility (credibility_level),
  KEY idx_reviews_suspected (is_suspected),
  CONSTRAINT fk_reviews_merchant FOREIGN KEY (merchant_id) REFERENCES merchants (id) ON DELETE CASCADE,
  CONSTRAINT fk_reviews_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '评论';

-- ----------------------------------------------------------------------------
-- 4. authenticity_scores（真实性评分）
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS authenticity_scores (
  id                    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  merchant_id           BIGINT UNSIGNED NOT NULL                COMMENT '商家 ID（外键 → merchants.id）',
  total_score           DECIMAL(5,2)    NOT NULL                COMMENT '真实性评分总分（0-100）',
  dim_behavior          DECIMAL(5,2)    NULL                    COMMENT '评论者行为异常度得分',
  dim_content_quality   DECIMAL(5,2)    NULL                    COMMENT '评论内容质量得分',
  dim_time_distribution DECIMAL(5,2)    NULL                    COMMENT '时间分布合理性得分',
  dim_ratio             DECIMAL(5,2)    NULL                    COMMENT '差评与好评比例得分',
  dim_repurchase        DECIMAL(5,2)    NULL                    COMMENT '用户复购关联得分',
  dim_listing_months    DECIMAL(5,2)    NULL                    COMMENT '收录时长得分',
  weights               JSON            NULL                    COMMENT '各维度权重（如 {"behavior":0.25}）',
  analyzed_count        INT UNSIGNED    NULL                    COMMENT '分析评论总数',
  filtered_count        INT UNSIGNED    NULL                    COMMENT '剔除的疑似虚假评论数',
  conclusion            VARCHAR(255)    NULL                    COMMENT '结论（如 评论可信度高/谨慎推荐）',
  created_at            DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (id),
  KEY idx_scores_merchant (merchant_id),
  CONSTRAINT fk_scores_merchant FOREIGN KEY (merchant_id) REFERENCES merchants (id) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '真实性评分';

-- ----------------------------------------------------------------------------
-- 5. analysis_reports（分析报告）
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS analysis_reports (
  id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  merchant_id        BIGINT UNSIGNED NOT NULL                COMMENT '商家 ID（外键 → merchants.id）',
  score_id           BIGINT UNSIGNED NULL                    COMMENT '真实性评分 ID（外键 → authenticity_scores.id）',
  dimensions         JSON            NULL                    COMMENT '各维度口碑（口味/环境/服务/性价比）',
  positive_consensus JSON            NULL                    COMMENT '好评共识',
  negative_consensus JSON            NULL                    COMMENT '负面共识',
  controversy        JSON            NULL                    COMMENT '争议点',
  keywords           JSON            NULL                    COMMENT '关键词/热力图数据',
  top_dishes         JSON            NULL                    COMMENT '高分菜品榜单',
  created_at         DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (id),
  KEY idx_reports_merchant (merchant_id),
  KEY idx_reports_score (score_id),
  CONSTRAINT fk_reports_merchant FOREIGN KEY (merchant_id) REFERENCES merchants (id) ON DELETE CASCADE,
  CONSTRAINT fk_reports_score FOREIGN KEY (score_id) REFERENCES authenticity_scores (id) ON DELETE SET NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '分析报告';

-- ----------------------------------------------------------------------------
-- 6. notes（小红书笔记）
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notes (
  id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  report_id          BIGINT UNSIGNED NOT NULL                COMMENT '分析报告 ID（外键 → analysis_reports.id）',
  note_type          VARCHAR(32)     NULL                    COMMENT '笔记类型（种草/避雷/中立/对比）',
  style              VARCHAR(32)     NULL                    COMMENT '风格（口语化/文艺/简短直接）',
  length             VARCHAR(32)     NULL                    COMMENT '篇幅（短篇/长篇）',
  title              VARCHAR(512)    NULL                    COMMENT '标题',
  titles_alt         JSON            NULL                    COMMENT '备选标题（JSON 数组）',
  cover_suggestion   JSON            NULL                    COMMENT '封面建议',
  pages              JSON            NULL                    COMMENT '分页内容（4 页图片文案）',
  body               TEXT            NULL                    COMMENT '正文文案',
  hashtags           JSON            NULL                    COMMENT '话题标签（JSON 数组，含菜系标签）',
  publish_suggestion JSON            NULL                    COMMENT '发布建议',
  created_at         DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (id),
  KEY idx_notes_report (report_id),
  CONSTRAINT fk_notes_report FOREIGN KEY (report_id) REFERENCES analysis_reports (id) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '小红书笔记';

-- ----------------------------------------------------------------------------
-- 7. analysis_tasks（分析任务）
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS analysis_tasks (
  id          BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT COMMENT '主键',
  merchant_id BIGINT UNSIGNED  NOT NULL                COMMENT '商家 ID（文档字段 merchant_ref，外键 → merchants.id）',
  report_id   BIGINT UNSIGNED  NULL                    COMMENT 'LLM 分析任务目标报告 ID（空 = 规则分析任务，外键 → analysis_reports.id）',
  note_type   VARCHAR(32)      NULL                    COMMENT '笔记类型（非空 = 笔记生成任务：种草/避雷/中立/对比）',
  status      VARCHAR(32)      NOT NULL DEFAULT 'PENDING' COMMENT '状态（PENDING/ANALYZING/GENERATING/SUCCESS/FAILED）',
  progress    TINYINT UNSIGNED NOT NULL DEFAULT 0      COMMENT '进度（0-100）',
  error       TEXT             NULL                    COMMENT '错误信息',
  heartbeat   DATETIME         NULL                    COMMENT '心跳（worker 处理时定期更新，前端据此判断任务是否活跃）',
  created_at  DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  finished_at DATETIME         NULL                    COMMENT '完成时间',
  PRIMARY KEY (id),
  KEY idx_tasks_merchant (merchant_id),
  KEY idx_tasks_status (status),
  CONSTRAINT fk_tasks_merchant FOREIGN KEY (merchant_id) REFERENCES merchants (id) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '分析任务';
