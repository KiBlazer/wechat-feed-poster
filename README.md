# wechat-feed-poster：可定制订阅源与海报推送器

`wechat-feed-poster` 是一个专为微信公众号设计的高度定制化、自动化图文及海报生成与推送系统。它可以自动从多个 RSS 订阅源（如 ScienceDaily、Space.com、Hacker News 等）抓取最新资讯，调用大语言模型（如 Gemini 或 OpenAI）进行客观、直白地科普改写，并通过 Playwright 渲染出高清精美的海报卡片，最后自动同步至微信公众号草稿箱。

该系统非常适合独立开发者、技术自媒体运营者以及需要将长文资讯提炼成朋友圈海报和公众号图文进行双轨宣发的团队。

---

## ✨ 核心特性

- 🌐 **多题材多订阅源支持**：支持通过 TOML 配置文件定制不同的 RSS 源、大模型重写风格和排版模板，支持多题材并行运行。
- 🤖 **大模型智能改写与筛选**：支持标准 Gemini API 和 OpenAI API，支持外部 Prompt 模板，同时支持本地 `agy` 命令行降级调用。
- 🎨 **高颜值海报排版**：利用 Playwright 渲染 HTML 并截取高分辨率无头 Chromium 截图，支持自定义网页字体和 CSS。
- 🔒 **密钥隔离与安全合规**：微信 Secret、API Key 统一由 `.env` 文件隔离，不带入任何代码和公开仓库中。
- 💾 **无数据库去重**：使用本地 JSON 文件自动记录已发布文章的 URL，不同题材去重独立隔离。
- 🐳 **容器化一键部署**：预置 `Dockerfile`，彻底解决 Linux 无头服务器下 Playwright 依赖缺少的报错痛点。

---

## 📂 目录结构

```text
wechat-feed-poster/
├── .gitignore             # 忽略敏感凭证、token 缓存及运行时输出
├── .env.example           # 微信和大模型 API 密钥配置模版
├── LICENSE                # MIT 开源协议
├── README.md              # 项目主文档
├── pyproject.toml         # 标准 Python 模块配置文件 (setuptools)
├── requirements.txt       # Python 运行依赖包
├── config.toml            # 默认题材配置文件（可自定义多个）
├── Dockerfile             # 容器部署配置文件
├── src/
│   └── wechat_feed_poster/ # 核心模块封装包
│       ├── __init__.py
│       ├── config.py      # 读取 .env 与 config.toml 整合配置
│       ├── fetcher.py     # 动态 RSS 抓取与 og:image 智能 Pillow 转换
│       ├── processor.py   # 调用 LLM 过滤与外部提示词插值改写
│       ├── formatter.py   # 生成 Inline CSS HTML 和 Playwright 海报截图
│       ├── publisher.py   # 微信公众号草稿箱接口集成
│       └── main.py        # 流水线主入口（支持配置参数和去重）
├── fonts/                 # 内置字体目录（如需海报字体一致，可放入中文字体）
└── templates/             # 预置 HTML 模板、默认封面图及 Prompt 文本
    ├── default_cover.png  # 默认微信图文封面图
    ├── prompt_tech.txt    # 默认的科技科普 Prompt 模板
    └── poster_direct.html # 默认的极简海报排版 HTML
```

---

## 🛠️ 快速开始

### 1. 克隆并安装依赖

```bash
# 进入项目目录
cd wechat-feed-poster

# 安装运行所需的依赖包
pip install -r requirements.txt

# 安装 Playwright 浏览器内核及其系统级依赖
playwright install chromium
playwright install-deps
```

### 2. 配置环境变量

复制 `.env.example` 并重命名为 `.env`：

```bash
cp .env.example .env
```

在 `.env` 中填入你的密钥配置：

```ini
# ── 微信公众号配置 ──────────────────────────────────────────────────────────
WECHAT_APP_ID=your_wechat_app_id
WECHAT_APP_SECRET=your_wechat_app_secret

# 微信公众号后台永久封面图的 media_id (若留空，系统将自动使用新闻配图或本地默认的科技兜底图并动态上传)
WECHAT_COVER_MEDIA_ID=

# ── 大模型 API 配置 ─────────────────────────────────────────────────────────
LLM_PROVIDER=gemini # 或者是 openai
LLM_API_KEY=your_llm_api_key
LLM_API_BASE= # 可选，自定义 API 代理地址
LLM_MODEL= # 可选，Gemini 默认 gemini-1.5-flash，OpenAI 默认 gpt-4o-mini
```

> 💡 **提示**：如果未配置 `LLM_API_KEY`，系统将默认调用本地 `agy` 命令行作为大模型驱动。

### 3. 配置题材参数 (`config.toml`)

你可以通过 `config.toml` 配置不同的 RSS 抓取源和排版模板：

```toml
[topic]
name = "tech"            # 用于隔离去重历史文件 history_tech.json
author = "科技好消息"
column_title = "科技好消息"
column_desc = "客观、直白地记录每一项对人类文明延续有益的科技发现。"

[rss]
sources = [
    { name = "ScienceDaily", url = "https://www.sciencedaily.com/rss/all.xml" },
    { name = "Space.com", url = "https://www.space.com/feeds/all" },
    { name = "Hacker News", url = "https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=15" }
]
limit_per_source = 15
select_count = 3          # 从抓取到的新闻中筛选几篇

[llm]
provider = ""            # 留空时从 .env 读取，若需指定特定模型可在此覆盖
model = ""
prompt_template_path = "templates/prompt_tech.txt" # 外部提示词文件路径

[render]
template_name = "poster_direct.html"
accent_color = "#1a73e8" # 主题强调色，用于微信排版样式
output_dir = "output"
```

### 4. 运行流水线

```bash
# 1. 仅生成本地预览 HTML 与 PNG 海报卡片（不上传微信，适合调试）
python3 -m wechat_feed_poster.main --preview

# 2. 完全运行，并将内容推送到微信公众号草稿箱
python3 -m wechat_feed_poster.main

# 3. 指定特定的题材配置文件运行（多题材分发）
python3 -m wechat_feed_poster.main --config config_finance.toml
```

---

## 🐳 Docker 容器部署

利用 Docker 部署可以完美避开在 Linux headless 环境下安装 Chromium 及其系统依赖包的繁琐步骤：

```bash
# 1. 构建镜像
docker build -t wechat-feed-poster .

# 2. 挂载本地 .env 和 config.toml 并运行预览模式
docker run --rm -v $(pwd)/.env:/app/.env -v $(pwd)/config.toml:/app/config.toml wechat-feed-poster

# 3. 正式运行同步至微信草稿箱
docker run --rm -v $(pwd)/.env:/app/.env -v $(pwd)/config.toml:/app/config.toml wechat-feed-poster python3 -m wechat_feed_poster.main
```

---

## ⚠️ 常见报错与避坑指南

### 1. 微信接口返回错误 40164 (invalid ip)

- **原因**：微信公众号接口强制要求请求 IP 必须在公众号后台的“IP 白名单”中。
- **解决**：
  1. 获取你服务器或调试电脑的外网公网 IP（可以通过 `curl ifconfig.me` 或访问 ip.3322.net 快速获取）。
  2. 登录微信公众平台，进入“设置与开发 -> 基本配置 -> IP白名单”，将该 IP 添加进去。
  3. 注意：如果你使用的是家庭宽带，IP 可能会变动，每次变动均需去后台重新添加，因此强烈建议将此程序部署在具有固定 IP 的云服务器上。

### 2. Playwright 报错：缺少动态链接库 (.so)

- **原因**：在 Linux 无 GUI 服务器上运行时，Chromium 缺失系统渲染依赖。
- **解决**：运行命令 `playwright install-deps` 安装系统补丁，或者直接使用本项目预置的 Dockerfile 容器化运行。

### 3. 海报文字显示不全或中文乱码

- **原因**：Linux 系统上缺少中文字体支持，导致截图时渲染失败。
- **解决**：下载常用中文字体（如黑体 `simhei.ttf`、微软雅黑 `msyh.ttc` 或思源黑体）文件，放入项目的 `fonts/` 目录下，并确保 CSS 模板中引用了该字体。

---

## 📄 开源协议

本项目基于 **MIT** 协议开源，允许自由修改和商用，作者对使用本工具产生的行为不承担任何法律责任。
