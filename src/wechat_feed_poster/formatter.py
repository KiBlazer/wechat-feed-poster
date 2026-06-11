import os
import re
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright
from wechat_feed_poster.config import AppConfig

def render_poster_html(data: dict, app_config: AppConfig) -> str:
    """从配置的主题模板生成用于截图的完整 HTML 内容"""
    template_file = app_config.template_name
    template_path = app_config.prompt_template_path.parent / template_file
    
    if not template_path.exists():
        # 降级：如果找不到配置的模板文件，则尝试默认 templates 目录下寻找
        print(f"⚠️ 提示: 未找到海报模板 {template_path}，正在尝试寻找默认模板...")
        default_path = Path(__file__).resolve().parent.parent.parent / "templates" / template_file
        if default_path.exists():
            template_path = default_path
        else:
            # 再退回 poster_direct.html
            default_path = Path(__file__).resolve().parent.parent.parent / "templates" / "poster_direct.html"
            if default_path.exists():
                template_path = default_path
            else:
                raise FileNotFoundError(f"找不到海报模板文件：{template_path}")

    print(f"📄 正在读取海报模板: {template_path}")
    with open(template_path, "r", encoding="utf-8") as f:
        html = f.read()

    # 1. 替换基础字段
    html = html.replace("{{title}}", data.get("title", app_config.column_title))
    html = html.replace("{{intro}}", data.get("intro", "").replace("\n", "<br><br>"))
    
    current_date = datetime.now().strftime("%Y年%m月%d日")
    html = html.replace("{{date}}", current_date)

    # 2. 替换 stories 块
    story_pattern = re.compile(r"\{\{#stories\}\}(.*?)\{\{/stories\}\}", re.DOTALL)
    match = story_pattern.search(html)
    if not match:
        raise Exception("无法在海报模板中找到 {{#stories}} 循环块标记")
        
    story_sub_template = match.group(1)
    stories_html = []
    
    for story in data.get("stories", []):
        story_html = story_sub_template
        story_html = story_html.replace("{{rewritten_title}}", story.get("rewritten_title", ""))
        story_html = story_html.replace("{{content}}", story.get("content", "").replace("\n", "<br><br>"))
        stories_html.append(story_html)
        
    all_stories_html = "\n".join(stories_html)
    html = story_pattern.sub(all_stories_html, html)
    
    return html

def generate_poster_image(data: dict, app_config: AppConfig) -> str:
    """使用 Playwright 将 HTML 渲染为 1080x1920 高清海报图片"""
    topic = app_config.topic_name
    print(f"🎨 开始渲染 [{topic}] 主题海报图片...")
    output_html_path = app_config.output_dir / f"poster_render_{topic}.html"
    output_png_path = app_config.output_dir / f"daily_poster_{topic}.png"

    # 1. 渲染临时 HTML 并保存
    rendered_html = render_poster_html(data, app_config)
    with open(output_html_path, "w", encoding="utf-8") as f:
        f.write(rendered_html)

    # 2. 启动 Playwright 截图
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            
            # 使用绝对路径的 file:// 协议打开本地 HTML 文件
            file_url = f"file://{output_html_path.resolve()}"
            page.goto(file_url)
            
            # 延时 2 秒等待 Fonts 加载完毕
            print("⏳ 等待 Web Fonts 加载...")
            page.wait_for_timeout(2000)
            
            # 截取全页面
            page.screenshot(path=str(output_png_path), full_page=False)
            browser.close()
            
        print(f"✅ 海报生成成功，已保存至: {output_png_path.resolve()}")
        return str(output_png_path)
    except Exception as e:
        print(f"❌ Playwright 截图失败: {e}")
        return ""

def generate_wechat_html(data: dict, app_config: AppConfig) -> str:
    """生成用于上传微信公众号草稿箱的 Inline CSS HTML 源码"""
    topic = app_config.topic_name
    print(f"📝 开始生成微信公众号 Inline CSS HTML [{topic}]...")
    
    # 提取渲染配置，支持 accent_color 自定义（默认蓝色 #1a73e8）
    accent_color = app_config.config_data.get("render", {}).get("accent_color", "#1a73e8")
    
    html = f"""<div style="font-family: -apple-system-font, BlinkMacSystemFont, 'Helvetica Neue', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei UI', 'Microsoft YaHei', Arial, sans-serif; padding: 24px; background-color: #ffffff; max-width: 677px; margin: 0 auto; color: #212529; line-height: 1.8;">
    
    <!-- 顶栏大标题 -->
    <h1 style="font-size: 24px; text-align: center; color: {accent_color}; font-weight: bold; border-bottom: 2px solid {accent_color}; padding-bottom: 12px; margin-bottom: 24px; letter-spacing: -0.5px;">
        {data.get('title', app_config.column_title)}
    </h1>
    
    <!-- 今日导言（开场白） -->
    <div style="color: #495057; background-color: #f8f9fa; padding: 18px 22px; border-left: 4px solid {accent_color}; border-radius: 4px; margin-bottom: 35px; font-size: 15px; text-align: justify; box-shadow: 0 2px 8px rgba(0,0,0,0.01);">
        {data.get('intro', '').replace('\n', '<br><br>')}
    </div>
"""

    # 循环遍历渲染所有故事
    for story in data.get("stories", []):
        content_paragraphs = story.get("content", "").split("\n")
        paragraphs_html = ""
        for p in content_paragraphs:
            if p.strip():
                paragraphs_html += f'<p style="font-size: 15px; color: #212529; text-align: justify; text-indent: 2em; line-height: 1.8; margin-bottom: 12px;">{p.strip()}</p>\n'
                
        html += f"""
    <!-- 新闻卡片块 -->
    <div style="margin-bottom: 40px; border-bottom: 1px solid #e9ecef; padding-bottom: 25px;">
        <h2 style="font-size: 18px; font-weight: bold; color: #212529; margin-bottom: 16px; border-left: 3px solid {accent_color}; padding-left: 10px; line-height: 1.4;">
            {story.get('rewritten_title', '')}
        </h2>
        {paragraphs_html}
        
        <!-- 出处小字 -->
        <p style="font-size: 12px; color: #888888; text-align: right; margin-top: 15px;">
            来源：<span style="color: {accent_color}; font-weight: bold;">{story.get('source', '')}</span>
        </p>
    </div>
"""

    # 注入页脚
    html += f"""
    <!-- 页脚 -->
    <div style="border-top: 2px solid {accent_color}; padding-top: 20px; margin-top: 50px; text-align: center; color: #666666; font-size: 13px; line-height: 1.6;">
        <p style="font-weight: bold; color: #212529; font-size: 15px; margin-bottom: 6px;">{app_config.column_title}专栏</p>
        <p>{app_config.column_desc}</p>
        <p style="font-size: 11px; color: #999999; margin-top: 10px;">声明：本专栏内容由大模型进行客观科普总结，仅作科普与信息传播。</p>
    </div>
</div>
"""
    output_html_path = app_config.output_dir / f"wechat_draft_{topic}.html"
    with open(output_html_path, "w", encoding="utf-8") as f:
        f.write(html)
        
    print(f"✅ 微信公众号 HTML 生成成功，已保存至: {output_html_path.resolve()}")
    return html
