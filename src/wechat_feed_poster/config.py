import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Compatibility helper for TOML parsing
if sys.version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomli as tomllib
    except ImportError:
        print("❌ 错误: 未能在 Python 3.11 以下的环境中找到 'tomli' 库。请运行 `pip install tomli`。")
        sys.exit(1)

# 获取项目根目录 (src/wechat_feed_poster/config.py 的上上级)
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# 优先加载当前工作目录和项目根目录下的 .env
load_dotenv(Path.cwd() / ".env")
load_dotenv(BASE_DIR / ".env")

# ── 微信公众号全局配置 ──────────────────────────────────────────────────────────
WECHAT_APP_ID = os.getenv("WECHAT_APP_ID", "")
WECHAT_APP_SECRET = os.getenv("WECHAT_APP_SECRET", "")
WECHAT_COVER_MEDIA_ID = os.getenv("WECHAT_COVER_MEDIA_ID", "")

# ── 大模型全局环境变量配置 ───────────────────────────────────────────────────────
ENV_LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini")
ENV_LLM_API_KEY = os.getenv("LLM_API_KEY", "")
ENV_LLM_API_BASE = os.getenv("LLM_API_BASE", "")
ENV_LLM_MODEL = os.getenv("LLM_MODEL", "")

# ── 路径配置 ───────────────────────────────────────────────────────────────
FONTS_DIR = BASE_DIR / "fonts"
TEMPLATES_DIR = BASE_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "output"

# 确保目录存在
FONTS_DIR.mkdir(exist_ok=True)
TEMPLATES_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

class AppConfig:
    """保存并管理当前加载的题材/主题的 TOML 配置文件"""
    def __init__(self, toml_path: str | Path = None):
        self.toml_path = Path(toml_path) if toml_path else BASE_DIR / "config.toml"
        self.config_data = {}
        
        # ── 题材配置默认值 ───────────────────────────────────────────────────────
        self.topic_name = "tech"
        self.author = "科技好消息"
        self.column_title = "科技好消息"
        self.column_desc = "客观、直白地记录每一项对人类文明延续有益的科技发现。"
        
        # ── RSS 订阅源默认值 ─────────────────────────────────────────────────────
        self.rss_sources = []
        self.limit_per_source = 15
        self.select_count = 3
        
        # ── LLM 配置默认值 ───────────────────────────────────────────────────────
        self.llm_provider = ENV_LLM_PROVIDER
        self.llm_api_key = ENV_LLM_API_KEY
        self.llm_api_base = ENV_LLM_API_BASE
        self.llm_model = ENV_LLM_MODEL
        self.prompt_template_path = TEMPLATES_DIR / "prompt_tech.txt"
        
        # ── 渲染与输出默认值 ──────────────────────────────────────────────────────
        self.template_name = "poster_direct.html"
        self.output_dir = OUTPUT_DIR
        
        self.load()

    def load(self):
        """解析 TOML 配置文件并覆盖默认配置"""
        if not self.toml_path.exists():
            print(f"⚠️ 提示: 配置文件 {self.toml_path} 不存在，将使用系统默认参数运行。")
            return

        try:
            with open(self.toml_path, "rb") as f:
                self.config_data = tomllib.load(f)
                
            # 1. 读取 [topic] 段
            topic = self.config_data.get("topic", {})
            self.topic_name = topic.get("name", self.topic_name)
            self.author = topic.get("author", self.author)
            self.column_title = topic.get("column_title", self.column_title)
            self.column_desc = topic.get("column_desc", self.column_desc)
            
            # 2. 读取 [rss] 段
            rss = self.config_data.get("rss", {})
            self.rss_sources = rss.get("sources", [])
            self.limit_per_source = rss.get("limit_per_source", self.limit_per_source)
            self.select_count = rss.get("select_count", self.select_count)
            
            # 3. 读取 [llm] 段
            llm = self.config_data.get("llm", {})
            # 配置文件中的 LLM 配置若为空，则退回使用 .env 中的配置
            self.llm_provider = llm.get("provider") or ENV_LLM_PROVIDER
            self.llm_api_key = ENV_LLM_API_KEY  # API Key 始终推荐从环境变量获取，确保安全
            self.llm_api_base = llm.get("api_base") or ENV_LLM_API_BASE
            
            # 模型名称逻辑
            model = llm.get("model") or ENV_LLM_MODEL
            if not model:
                if self.llm_provider == "gemini":
                    model = "gemini-1.5-flash"
                else:
                    model = "gpt-4o-mini"
            self.llm_model = model
            
            prompt_path = llm.get("prompt_template_path")
            if prompt_path:
                # 优先当做相对工作目录/项目根目录的路径解析，否则当做绝对路径
                resolved_prompt_path = Path(prompt_path)
                if not resolved_prompt_path.is_absolute():
                    resolved_prompt_path = BASE_DIR / prompt_path
                self.prompt_template_path = resolved_prompt_path
            
            # 4. 读取 [render] 段
            render = self.config_data.get("render", {})
            self.template_name = render.get("template_name", self.template_name)
            
            out_dir = render.get("output_dir")
            if out_dir:
                resolved_out_dir = Path(out_dir)
                if not resolved_out_dir.is_absolute():
                    resolved_out_dir = BASE_DIR / out_dir
                self.output_dir = resolved_out_dir
                self.output_dir.mkdir(exist_ok=True)
                
            print(f"📖 成功加载配置文件: {self.toml_path}")
        except Exception as e:
            print(f"❌ 加载 TOML 配置文件失败: {e}，将使用系统默认配置运行。")

    def validate_wechat(self) -> bool:
        """校验微信 API 配置是否完整"""
        missing = []
        if not WECHAT_APP_ID:
            missing.append("WECHAT_APP_ID")
        if not WECHAT_APP_SECRET:
            missing.append("WECHAT_APP_SECRET")
            
        if missing:
            print(f"⚠️ 警告: 缺少以下微信 API 环境变量: {', '.join(missing)}")
            print("如果需要上传到草稿箱，请在 .env 中进行配置。")
            return False
        return True

    def validate_llm(self) -> bool:
        """校验 LLM 配置"""
        if not self.llm_api_key:
            print("ℹ️ 提示: 未配置 LLM_API_KEY 环境变量，系统将尝试调用本地 `agy` 命令行大模型大脑。")
            return False
        return True
