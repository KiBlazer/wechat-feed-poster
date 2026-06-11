import argparse
import sys
import json
import os
from datetime import datetime
from pathlib import Path

from wechat_feed_poster.config import AppConfig
from wechat_feed_poster.fetcher import get_all_raw_news, extract_og_image, download_image
from wechat_feed_poster.processor import process_news_with_llm
from wechat_feed_poster.formatter import generate_wechat_html, generate_poster_image
from wechat_feed_poster.publisher import WeChatPublisher

def filter_duplicate_news(raw_news: list[dict], history_file: Path) -> list[dict]:
    """过滤掉历史上已经发布过的新闻 URL"""
    if not history_file.exists():
        return raw_news
    try:
        with open(history_file, "r", encoding="utf-8") as f:
            history = json.load(f)
        published_urls = {item.get("url") for item in history if item.get("url")}
        filtered_news = [story for story in raw_news if story.get("url") not in published_urls]
        print(f"🧹 历史过滤：从 {len(raw_news)} 条中排除了 {len(raw_news) - len(filtered_news)} 条已发布过的新闻，剩余 {len(filtered_news)} 条。")
        return filtered_news
    except Exception as e:
        print(f"⚠️ 读取发布历史记录失败: {e}，跳过去重。")
        return raw_news

def record_published_news(stories: list[dict], history_file: Path):
    """记录成功发布的新闻 URL 到历史库，并限制最大保留数量为 150 条"""
    history = []
    if history_file.exists():
        try:
            with open(history_file, "r", encoding="utf-8") as f:
                history = json.load(f)
        except Exception:
            pass
            
    today_str = datetime.now().strftime("%Y-%m-%d")
    for story in stories:
        if story.get("url"):
            history.append({
                "url": story["url"],
                "title": story.get("rewritten_title", story.get("title", "")),
                "date": today_str
            })
            
    # 限制历史库大小，防止无限增长
    if len(history) > 150:
        history = history[-150:]
        
    try:
        with open(history_file, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
        print(f"💾 已成功将今日发布的 {len(stories)} 条文章记录到历史库。")
    except Exception as e:
        print(f"⚠️ 记录发布历史失败: {e}")

def run_pipeline(app_config: AppConfig, preview_only: bool = False, json_path: str = None):
    topic = app_config.topic_name
    print(f"🚀 开始运行 wechat-feed-poster [{topic}] 流水线...")
    
    history_file = app_config.output_dir / f"history_{topic}.json"
    news_data = {}
    
    # 如果指定了本地 JSON 数据源，直接加载
    if json_path:
        print(f"📁 检测到指定了本地数据源: {json_path}，正在加载...")
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                news_data = json.load(f)
            print("✅ 本地 JSON 数据加载成功。")
        except Exception as e:
            print(f"❌ 加载本地 JSON 数据失败: {e}")
            sys.exit(1)
    else:
        # 1. 抓取原始新闻
        raw_news = get_all_raw_news(app_config)
        if not raw_news:
            print("❌ 未抓取到任何新闻，流水线终止。")
            sys.exit(1)
            
        # 写入一份本地 raw_news.json 方便排查/调试
        raw_news_path = app_config.output_dir / f"raw_news_{topic}.json"
        try:
            with open(raw_news_path, "w", encoding="utf-8") as f:
                json.dump(raw_news, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
            
        # 去重：过滤历史上已发布过的新闻 URL
        raw_news = filter_duplicate_news(raw_news, history_file)
        if not raw_news:
            print("⚠️ 去重后无可用的新资讯，流程安全退出。")
            sys.exit(0)
            
        # 2. 调用 LLM 进行重写与筛选
        news_data = process_news_with_llm(raw_news, app_config)
        
    if not news_data or "stories" not in news_data:
        print("❌ 大模型数据缺失，流水线终止。")
        sys.exit(1)
        
    # 3. 渲染本地预览 HTML 与海报图片
    # 生成微信 HTML
    wechat_html = generate_wechat_html(news_data, app_config)
    # 生成高分辨率海报 (Playwright 截图)
    poster_path = generate_poster_image(news_data, app_config)
    
    # 🔍 确定微信封面图 (cover_image_path)
    cover_image_path = ""
    stories = news_data.get("stories", [])
    if stories:
        first_story = stories[0]
        first_url = first_story.get("url", "")
        
        # 1. 尝试在 raw_news 中寻找匹配的原始新闻，以获取可能已提取的 image_url
        img_url = ""
        raw_list = []
        raw_news_path = app_config.output_dir / f"raw_news_{topic}.json"
        if raw_news_path.exists():
            try:
                with open(raw_news_path, "r", encoding="utf-8") as f:
                    raw_list = json.load(f)
            except Exception:
                pass
                    
        for r_news in raw_list:
            if r_news.get("url") == first_url:
                img_url = r_news.get("image_url", "")
                break
            
        # 2. 如果原始新闻中没有提取到图片，但有 url，尝试从网页中抓取 og:image
        if not img_url and first_url:
            print(f"🔍 尝试从网页抓取首条新闻的 og:image: {first_url}")
            img_url = extract_og_image(first_url)
            
        # 3. 下载图片
        if img_url:
            ext = ".jpg"
            if ".png" in img_url.lower():
                ext = ".png"
            elif ".webp" in img_url.lower():
                ext = ".jpg"
            elif ".gif" in img_url.lower():
                ext = ".gif"
                
            local_cover_path = app_config.output_dir / f"cover_image_{topic}{ext}"
            if download_image(img_url, str(local_cover_path)):
                cover_image_path = str(local_cover_path)
                
    # 4. 如果没能成功下载到相关封面图，使用默认兜底图
    if not cover_image_path:
        default_cover = app_config.prompt_template_path.parent / "default_cover.png"
        if not default_cover.exists():
            # 尝试在项目自带的默认 template 目录下找
            default_cover = Path(__file__).resolve().parent.parent.parent / "templates" / "default_cover.png"
            
        if default_cover.exists():
            print("💡 使用默认封面图兜底。")
            cover_image_path = str(default_cover)
        else:
            print("⚠️ 未找到默认封面图，退回使用海报图片作为封面。")
            cover_image_path = poster_path

    print("\n--- 本地预览文件已准备就绪 ---")
    print(f"📄 微信 HTML 预览: {app_config.output_dir / f'wechat_draft_{topic}.html'}")
    print(f"🎨 1080x1920 海报: {app_config.output_dir / f'daily_poster_{topic}.png'}")
    print(f"🖼️ 微信封面图: {cover_image_path}")
    print("-----------------------------\n")
    
    # 4. 判断是否仅为预览模式
    if preview_only:
        print("💡 当前为预览模式，已跳过同步微信公众号草稿箱。")
        print("你可以双击打开本地 HTML 或查看 PNG 海报，核对排版质量。")
        return
        
    # 5. 上传至微信公众号草稿箱
    print("🔒 准备上传至微信公众号草稿箱...")
    if not app_config.validate_wechat():
        print("❌ 微信配置校验不通过，无法上传。请在本地 output/ 目录下查看生成的文件。")
        sys.exit(1)
        
    try:
        publisher = WeChatPublisher()
        # 提取导言的一部分作为微信的摘要
        digest = news_data.get("intro", "")[:100]
        title = news_data.get("title", f"{app_config.column_title}：前沿发现汇总 ({datetime.now().strftime('%m-%d')})")
        
        # 提取第一个故事的链接作为微信“阅读原文”的落地链接
        source_url = stories[0].get("url", "") if stories else ""
        
        # 推送（会自动检测并上传封面图素材）
        article_id = publisher.push_draft_to_wechat(
            title=title,
            html_content=wechat_html,
            digest=digest,
            cover_image_path=cover_image_path,
            author=app_config.author,
            source_url=source_url
        )
        print(f"\n🎉 恭喜！今日内容已成功上传至草稿箱。")
        print(f"👉 草稿 ID: {article_id}")
        print("请用手机登录“订阅号助手”或电脑后台，扫码确认发布即可！")
        
        # 记录已发布的新闻，避免未来重复选择
        record_published_news(stories, history_file)
    except Exception as e:
        print(f"❌ 上传微信失败: {e}")
        sys.exit(1)

def main():
    parser = argparse.ArgumentParser(description="wechat-feed-poster 自动推送系统 CLI")
    parser.add_argument(
        "--config", "-c",
        type=str,
        default=None,
        help="指定 TOML 配置文件路径，默认为根目录下的 config.toml"
    )
    parser.add_argument(
        "--preview", "-p",
        action="store_true",
        help="仅生成本地预览 HTML 与 PNG 海报卡片，不上传微信草稿箱"
    )
    parser.add_argument(
        "--json", "-j",
        type=str,
        default=None,
        help="指定本地生成的 JSON 数据文件路径，绕过大模型 API 调用"
    )
    
    args = parser.parse_args()
    
    # 实例化配置
    app_config = AppConfig(toml_path=args.config)
    
    # 执行流水线
    run_pipeline(app_config, preview_only=args.preview, json_path=args.json)

if __name__ == "__main__":
    main()
