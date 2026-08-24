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

- 模型配置：编辑 `.env`，选择 LLM 供应商
  - `LLM_PROVIDER=ollama`（默认）：本地 Ollama（`OLLAMA_BASE_URL` / `OLLAMA_MODEL`，无需 API key），需先 `ollama pull qwen2.5:7b`
  - `LLM_PROVIDER=openai`：OpenAI 云端（`OPENAI_API_KEY` / `OPENAI_MODEL`），快且稳定，适合词云大量关键词生成
- 数据库配置：编辑 `database.ini`，填入 MySQL 的 `user` / `password`

### 3. 初始化数据库

```bash
mysql -u root -p < scripts/schema.sql
```

### 4. 启动抓包（数据接入）

抓包基于 mitmproxy，需先配置代理让桌面微信的流量经过它。

**① 首次使用：安装并信任根证书**

```bash
.venv/Scripts/mitmdump.exe --version   # 首次运行会在 ~/.mitmproxy 生成 mitmproxy-ca-cert.p12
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

> 分析（规则/LLM）、笔记生成均为**同步执行**（后端请求内直接跑），无需额外 worker 进程。只需 2 个进程：后端 API + 前端。

## 使用流程

1. **抓包入库**：桌面微信小程序浏览商家 → mitmproxy 自动拦截 → `ReviewStore` 直连入库
2. **触发分析**：Web 选择已入库商家 → 触发分析（规则部分）→ 再点「AI 语义分析」（LLM，前端触发）
3. **生成笔记**：选笔记类型（种草/避雷/中立）→ 生成小红书笔记 → 复制发布

> 分析（规则/LLM）与笔记生成均**同步执行**：后端在请求内直接跑完（本地模型约 1-2 分钟），前端等待时显示「约 1-2 分钟，请勿关闭页面」。

## 日志与可观测性

- **日志**：控制台 + 文件双输出，日志文件 `output/logs/app.log`（10MB 轮转 × 5）。
  - 请求访问日志：方法 / 路径 / 状态码 / 耗时
  - 分析日志：语义分析 / 共识提炼耗时
  - LLM 日志：模型 / 耗时 / 重试
  - 入库日志：商家 / 条数
- **错误码**：统一响应 `{ code, message, data }`，业务错误码见 LDD 5.3（如 40401 商家不存在、40402 报告/笔记不存在、40003 需先 AI 语义分析）。

## API 概览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/merchants` | 已入库商家列表 |
| GET | `/api/v1/users` | 用户列表（分页） |
| GET | `/api/v1/merchants/{id}/reviews` | 商家评论（分页） |
| POST | `/api/v1/tasks` | 同步规则分析 `{ merchant_id }` |
| GET | `/api/v1/merchants/{id}/report` | 获取分析报告（含评分） |
| POST | `/api/v1/reports/{id}/analyze` |  LLM 语义分析（约 1-2 分钟） |
| POST | `/api/v1/notes` | 同步生成笔记 `{ report_id, note_type }`（约 1-2 分钟） |
| GET | `/api/v1/reports/{id}/notes` | 获取报告最新笔记 |

## 文档

- 产品需求：`doc/NoLieCritic-PRD.md`
- 概要设计：`doc/NoLieCritic-HLD.md`
- 详细设计：`doc/NoLieCritic-LDD.md`

## 合规声明

本项目仅分析用户本人抓取的公开评论数据，不主动爬取平台接口、不存储用户个人可识别信息（昵称脱敏）。上线前请进行合规审查。
