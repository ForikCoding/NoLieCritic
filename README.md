# 真探（NoLieCritic）

基于美团/大众点评商家评论数据，通过 AI 分析引擎识别虚假评价、提取真实口碑，一键生成可发布到小红书的探店笔记（种草 / 避雷 / 中立 / 对比）。

> 核心价值主张：**不看刷出来的高分，只看吃出来的真相。**

## 核心功能

- **真实性评分**：0–100 分，6 维加权（评论者行为异常度 / 内容质量 / 时间分布 / 好差评比例 / 复购关联 / 收录时长）
- **AI 智能摘要**：口味/环境/服务/性价比四维口碑与提及率统计、好评/负面共识、争议点
- **评论可信度标识**：单条评论 🟢高/🟡中/🔴低 三档分级
- **小红书笔记生成**：标题、正文、4 页图片文案、话题标签，所有数据可追溯、不编造

## 架构

数据由桌面微信小程序经 mitmproxy 代理自动接入，自上而下按数据流分为 6 层：

```
桌面微信小程序 → 数据接入层 → 数据存储层(MySQL) → 分析引擎层/内容生成层 → 应用服务层 → 展示层(Web)
```

| 层 | 职责 |
| --- | --- |
| 数据接入层 | mitmproxy 抓包并直连 MySQL 入库 |
| 数据存储层 | MySQL 9.1.0（商家/评论/评分/报告/笔记/任务） |
| 分析引擎层 | 虚假识别、真实性评分、语义分析、摘要/共识、可信度标识 |
| 内容生成层 | 小红书笔记生成（本地 Ollama 小模型） |
| 应用服务层 | 任务编排、异步 worker |
| 展示层 | Web 工具页（商家列表 / 报告 / 笔记） |

## 技术栈

Python 3.11+ · FastAPI · SQLAlchemy · MySQL 9.1.0 · Ollama（本地 qwen2.5:7b）· mitmproxy · cachetools

## 项目结构

```
NoLieCritic/
├── app/                        # 后端（Python / FastAPI）
│   ├── api/                    #   FastAPI 路由（商家/评论/任务/笔记）
│   ├── core/                   #   配置、LLM 封装、日志、错误码、数据库连接
│   ├── engine/                 #   分析引擎层（评分/虚假识别/语义/共识/可信度）
│   ├── generator/              #   内容生成层（笔记/标题）
│   ├── ingestion/              #   数据接入层（抓包数据入库）
│   ├── models/                 #   SQLAlchemy 数据模型
│   ├── schemas/                #   Pydantic 契约
│   ├── services/               #   应用服务层（编排/笔记服务）
│   ├── tasks/                  #   任务 worker（轮询 MySQL 任务表）
│   ├── tools/                  #   mitmproxy 抓包插件
│   └── main.py                 #   FastAPI 入口
├── web/                        # 前端（Vue 3 + Vite）
│   ├── src/
│   │   ├── api/                #   axios 接口封装
│   │   ├── router/             #   路由
│   │   ├── views/              #   商家列表 / 商家详情页
│   │   ├── App.vue             #   全局布局
│   │   └── main.js
│   ├── index.html
│   ├── package.json
│   └── vite.config.js          #   开发代理（/api → 后端）
├── scripts/
│   ├── schema.sql              # 数据库建表脚本
│   └── download_images.py      # 评论图片下载到本地
├── doc/                        # PRD / HLD / LDD 文档
├── .env                        # 模型配置（不提交）
├── .env.example                # 模型配置示例
├── database.ini                # 数据库配置（不提交）
├── database.ini.example        # 数据库配置示例
├── requirements.txt            # 后端依赖清单
└── pyproject.toml              # 项目元数据
```

## 快速开始

### 1. 创建虚拟环境并安装依赖

```bash
# 创建虚拟环境（Python 3.10+）
python -m venv .venv

# 激活虚拟环境（Windows）
.venv\Scripts\activate

# 安装后端依赖
pip install -r requirements.txt
```

> 建议始终在 `.venv` 虚拟环境中运行，避免依赖污染系统 Python 与版本冲突。

### 2. 配置

- 模型配置：编辑 `.env`（本地 Ollama：`OLLAMA_BASE_URL` / `OLLAMA_MODEL`，无需 API key）
- 数据库配置：编辑 `database.ini`，填入 MySQL 的 `user` / `password`

> LLM 使用本地 Ollama 小模型（默认 `qwen2.5:7b`），需先安装 Ollama 并 `ollama pull qwen2.5:7b`。

### 3. 初始化数据库

```bash
mysql -u root -p < scripts/schema.sql
```

### 4. 启动抓包（数据接入）

抓包基于 mitmproxy，需先配置代理让桌面微信的流量经过它。

**① 首次使用：安装并信任根证书**

```bash
mitmdump --version   # 首次运行会在 ~/.mitmproxy 生成 mitmproxy-ca-cert.p12
```

双击 `mitmproxy-ca-cert.p12` 导入「受信任的根证书颁发机构」，否则 HTTPS 流量无法解密。

**② 配置代理**

mitmproxy 默认监听 `127.0.0.1:8080`。将桌面微信的流量指向该代理：

- 方式一：Windows 系统代理设置为 `127.0.0.1:8080`
- 方式二：微信「设置 → 网络」中配置代理
- 方式三：使用 Proxifier 强制转发微信流量（小程序可能不走系统代理，抓不到流量时用此方式）

**③ 启动抓包**

```bash
.venv/Scripts/mitmdump.exe -s app/tools/dianping_review_scraper.py --set dianping_raw_dir=output\raw
```

随后在桌面微信中打开「大众点评」小程序浏览商家评论页，评论与商家信息会被自动解析并直连 MySQL 入库（按评论 ID 去重）。

### 5. 启动前后端服务

#### 5.1 启动后端 API

```bash
# 激活虚拟环境
.venv\Scripts\activate
# 启动 API（用 .venv 的 python，避免走系统 Python）
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

后端默认运行在 `http://127.0.0.1:8000`。

#### 5.2 启动前端（Vue）

```bash
cd web
npm install    # 首次运行需安装前端依赖
npm run dev    # 启动开发服务器
```

前端默认运行在 `http://localhost:5173`，浏览器打开即可查看商家列表与评论详情。

> 前端通过 Vite 代理把 `/api` 转发到 `http://127.0.0.1:8000`，无需额外跨域配置。

#### 5.3 启动任务 worker（分析 + 生成笔记）

```bash
.venv\Scripts\python.exe -m app.tasks.worker
```

worker 轮询分析任务，执行真实性评分、语义分析、笔记生成。**worker 需长期运行**，否则前端触发的分析/笔记任务会卡住（前端通过心跳判断任务是否活跃）。

> ⚠️ 三个进程需同时运行：后端 API + worker + 前端。worker 无 `--reload`，改代码后需重启。

## 使用流程

1. **抓包入库**：桌面微信小程序浏览商家 → mitmproxy 自动拦截 → `ReviewStore` 直连入库
2. **触发分析**：Web 选择已入库商家 → 触发分析（规则部分）→ 再点「AI 语义分析」（LLM，前端触发）
3. **生成笔记**：选笔记类型（种草/避雷/中立）→ 生成小红书笔记 → 复制发布

> 规则分析与 LLM 分析、笔记生成均走异步任务，前端轮询进度（含心跳，判断任务活跃性）。

## 日志与可观测性

- **日志**：控制台 + 文件双输出，日志文件 `output/logs/app.log`（10MB 轮转 × 5）。
  - 请求访问日志：方法 / 路径 / 状态码 / 耗时
  - 任务日志：task_id / 商家 / 类型 / 耗时 / 失败堆栈
  - LLM 日志：模型 / 耗时 / 重试
  - 入库日志：商家 / 条数
- **错误码**：统一响应 `{ code, message, data }`，业务错误码见 LDD 5.3（如 40401 商家不存在、40901 任务冲突）。
- **心跳机制**：worker 处理任务时更新 `heartbeat`，前端据此区分「任务执行中」与「worker 中断」（心跳超 5 分钟提示）。

## API 概览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/merchants` | 已入库商家列表 |
| GET | `/api/v1/users` | 用户列表（分页） |
| GET | `/api/v1/merchants/{id}/reviews` | 商家评论（分页） |
| POST | `/api/v1/tasks` | 创建规则分析任务 `{ merchant_id }` |
| GET | `/api/v1/tasks/{task_id}` | 查询任务状态/进度 |
| GET | `/api/v1/merchants/{id}/report` | 获取分析报告（含评分） |
| POST | `/api/v1/reports/{id}/analyze` | 触发 LLM 语义分析（异步） |
| POST | `/api/v1/notes` | 生成笔记（异步）`{ report_id, note_type }` |
| GET | `/api/v1/reports/{id}/notes` | 获取报告最新笔记 |

## 文档

- 产品需求：`doc/NoLieCritic-PRD.md`
- 概要设计：`doc/NoLieCritic-HLD.md`
- 详细设计：`doc/NoLieCritic-LDD.md`

## 合规声明

本项目仅分析用户本人抓取的公开评论数据，不主动爬取平台接口、不存储用户个人可识别信息（昵称脱敏）。上线前请进行合规审查。
