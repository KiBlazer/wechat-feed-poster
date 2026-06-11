import json
import requests
import re
import subprocess
from pathlib import Path
from wechat_feed_poster.config import AppConfig

def load_prompt_template(app_config: AppConfig, raw_news: list[dict]) -> str:
    """从配置文件指定的路径加载 Prompt 模板，并插值渲染"""
    template_path = app_config.prompt_template_path
    
    if not template_path.exists():
        # 降级：如果找不到配置的外部 prompt 文件，则尝试在默认 templates 目录下寻找
        print(f"⚠️ 提示: 未找到 Prompt 模板文件 {template_path}，正在尝试使用系统默认模版。")
        default_path = Path(__file__).resolve().parent.parent.parent / "templates" / "prompt_tech.txt"
        if default_path.exists():
            template_path = default_path
        else:
            raise FileNotFoundError(f"找不到任何 Prompt 模板文件：{template_path} 且无默认备份。")

    with open(template_path, "r", encoding="utf-8") as f:
        prompt = f.read()

    # 插值替换
    news_json_str = json.dumps(raw_news, ensure_ascii=False, indent=2)
    replacements = {
        "column_title": app_config.column_title,
        "column_desc": app_config.column_desc,
        "author": app_config.author,
        "select_count": str(app_config.select_count),
        "news_json_str": news_json_str
    }
    
    for key, value in replacements.items():
        placeholder = f"{{{{{key}}}}}"  # 匹配 {{key}}
        prompt = prompt.replace(placeholder, value)
        
    return prompt

def call_gemini(prompt: str, app_config: AppConfig) -> dict:
    """调用 Google Gemini API 获取结构化 JSON 结果"""
    # 微信公众号草稿箱推荐使用 json 格式，API 参数需要配置
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{app_config.llm_model}:generateContent?key={app_config.llm_api_key}"
    headers = {"Content-Type": "application/json"}
    
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.7
        }
    }
    
    if app_config.llm_api_base:
        base_url = app_config.llm_api_base.rstrip("/")
        url = f"{base_url}/models/{app_config.llm_model}:generateContent?key={app_config.llm_api_key}"
        
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=90)
        if response.status_code != 200:
            print(f"❌ Gemini API 响应错误，HTTP 状态码: {response.status_code}, 内容: {response.text}")
            return {}
        
        result = response.json()
        text_content = result['candidates'][0]['content']['parts'][0]['text']
        return json.loads(text_content)
    except Exception as e:
        print(f"❌ 调用 Gemini API 异常: {e}")
        return {}

def call_openai(prompt: str, app_config: AppConfig) -> dict:
    """调用 OpenAI-compatible API 获取结构化 JSON 结果"""
    url = "https://api.openai.com/v1/chat/completions"
    if app_config.llm_api_base:
        url = f"{app_config.llm_api_base.rstrip('/')}/chat/completions"
        
    headers = {
        "Authorization": f"Bearer {app_config.llm_api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": app_config.llm_model,
        "messages": [
            {"role": "system", "content": f"你是一位专业的专栏主编。专栏名称：{app_config.column_title}"},
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.7
    }
    
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=90)
        if response.status_code != 200:
            print(f"❌ OpenAI API 响应错误，HTTP 状态码: {response.status_code}, 内容: {response.text}")
            return {}
            
        result = response.json()
        text_content = result['choices'][0]['message']['content']
        return json.loads(text_content)
    except Exception as e:
        print(f"❌ 调用 OpenAI API 异常: {e}")
        return {}

def call_agy(prompt: str) -> dict:
    """通过本地 agy 命令行调用大模型，免去配置个人 API Key"""
    print("🤖 正在通过本地 agy 命令行调用大模型大脑...")
    try:
        result = subprocess.run(
            ["agy", "--print", prompt],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180
        )
        if result.returncode != 0:
            print(f"❌ agy 命令行运行失败 (Exit Code {result.returncode}): {result.stderr}")
            return {}
            
        output = result.stdout.strip()
        
        json_match = re.search(r"(\{.*\})", output, re.DOTALL)
        if json_match:
            json_str = json_match.group(1)
            return json.loads(json_str)
        else:
            return json.loads(output)
    except Exception as e:
        print(f"❌ 调用 agy 命令行异常: {e}")
        return {}

def get_mock_data(app_config: AppConfig) -> dict:
    """提供本地测试与未配置 API Key 且 agy 调用失败时的 Mock 降级数据"""
    title = f"{app_config.column_title}：今日前沿资讯分享"
    intro = f"今日为您分享来自各个订阅源的科技突破与重要热点。我们旨在客观、直白地记录每一项对人类文明延续有益的发现。"
    
    # 模拟数据
    stories = [
        {
            "original_title": "Mitigating Space Debris with Magnetic ADRAS-J Capture",
            "rewritten_title": "清理太空垃圾：新型磁力清道夫成功捕获火箭残骸",
            "content": "利用磁力场捕获废弃的火箭残骸并拖拽其共同进入地球大气层烧毁。这项突破解决了近地轨道太空垃圾密集的痛点，确保了未来航天任务的安全。",
            "url": "https://www.space.com/active-debris-removal-astrascale",
            "source": "Space.com"
        },
        {
            "original_title": "MIT CFS High-Temperature Superconducting Magnet Reaches 20 Tesla",
            "rewritten_title": "商业核聚变迈进：超强高温超导磁体产生20特斯拉稳定磁场",
            "content": "研制成功的高温超导磁体产生了20特斯拉的超强磁场，足以约束核聚变反应堆。这一进展解决了磁体易退导的痛点，有助于实现未来廉价的核聚变清洁能源。",
            "url": "https://www.sciencedaily.com/releases/2026/mit-nuclear-fusion",
            "source": "ScienceDaily"
        }
    ]
    
    # 匹配 select_count
    stories = stories[:app_config.select_count]
    
    return {
        "title": title,
        "intro": intro,
        "stories": stories
    }

def process_news_with_llm(raw_news: list[dict], app_config: AppConfig) -> dict:
    """大模型过滤与改写主入口"""
    if not raw_news:
        print("⚠️ 原始新闻列表为空，跳过 LLM 处理")
        return {}
        
    result = {}
    prompt = load_prompt_template(app_config, raw_news)
    
    # 若未配置个人 API Key，优先使用本地 agy 命令行
    if not app_config.llm_api_key:
        print("⚠️ 未检测到个人 API_KEY，正在尝试通过本地 agy 命令行调用大模型...")
        result = call_agy(prompt)
        if result and "stories" in result:
            print("✅ 通过 agy 命令行成功生成结构化内容！")
            return result
        else:
            print("⚠️ 通过 agy 命令行调用大模型失败，自动进入内置 Mock 降级备用数据...")
            return get_mock_data(app_config)
        
    # 如果配置了个人 API Key，按常规逻辑调用
    print(f"🧠 开始调用个人 LLM API 进行筛选和改写，模型: {app_config.llm_model}...")
    
    if app_config.llm_provider == "gemini":
        result = call_gemini(prompt, app_config)
    else:
        result = call_openai(prompt, app_config)
        
    if result and "stories" in result:
        print("✅ 个人 LLM API 改写成功！已生成结构化内容。")
        return result
    else:
        print("⚠️ 个人 LLM API 调用失败，尝试使用本地 agy 命令行补救...")
        result = call_agy(prompt)
        if result and "stories" in result:
            print("✅ 通过 agy 命令行补救成功！")
            return result
        else:
            print("⚠️ 补救失败，自动使用内置 Mock 数据作为备用预览...")
            return get_mock_data(app_config)
