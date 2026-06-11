import xml.etree.ElementTree as ET
import requests
import json
import re
import os
import shutil
from pathlib import Path
from PIL import Image
from wechat_feed_poster.config import AppConfig

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def clean_html(text: str) -> str:
    """去除 XML 字段中的 HTML 标签并清理多余空白"""
    if not text:
        return ""
    # 去除 HTML 标签
    text = re.sub(r'<[^>]+>', '', text)
    # 去除多余的换行和空格
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def fetch_rss_feed(url: str, source_name: str, limit: int = 15) -> list[dict]:
    """通用的 RSS 抓取与 XML 解析器"""
    stories = []
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        if response.status_code != 200:
            print(f"❌ 抓取 {source_name} 失败，HTTP 状态码: {response.status_code}")
            return []
        
        # 解析 XML
        root = ET.fromstring(response.content)
        channel = root.find("channel")
        if channel is None:
            print(f"❌ 无法解析 {source_name} 的 XML 格式")
            return []
            
        items = channel.findall("item")[:limit]
        for item in items:
            title = item.find("title")
            link = item.find("link")
            desc = item.find("description")
            
            title_text = title.text.strip() if title is not None and title.text else ""
            link_text = link.text.strip() if link is not None and link.text else ""
            desc_text = clean_html(desc.text) if desc is not None and desc.text else ""
            
            # 提取图片 URL
            image_url = ""
            enclosure = item.find("enclosure")
            if enclosure is not None and enclosure.get("url"):
                image_url = enclosure.get("url")
            
            if not image_url:
                media_content = item.find("{http://search.yahoo.com/mrss/}content")
                if media_content is not None and media_content.get("url"):
                    image_url = media_content.get("url")
                    
            if not image_url:
                media_thumbnail = item.find("{http://search.yahoo.com/mrss/}thumbnail")
                if media_thumbnail is not None and media_thumbnail.get("url"):
                    image_url = media_thumbnail.get("url")

            if title_text and link_text:
                stories.append({
                    "title": title_text,
                    "url": link_text,
                    "description": desc_text,
                    "source": source_name,
                    "image_url": image_url
                })
        print(f"✅ 从 {source_name} 抓取了 {len(stories)} 条文章")
    except Exception as e:
        print(f"❌ 抓取/解析 {source_name} 时发生异常: {e}")
    return stories

def fetch_hacker_news(limit: int = 15) -> list[dict]:
    """通过 Algolia API 抓取 HN 首页热门帖子"""
    stories = []
    # front_page tags 代表首页热门
    url = f"https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage={limit}"
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        if response.status_code != 200:
            print(f"❌ 抓取 Hacker News 失败，HTTP 状态码: {response.status_code}")
            return []
            
        data = response.json()
        for hit in data.get("hits", []):
            title = hit.get("title", "")
            story_url = hit.get("url", "")
            # 若帖子没有外部链接（如 Ask HN / Show HN 讨论），使用 HN 讨论链接
            if not story_url:
                story_url = f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
            
            if title:
                stories.append({
                    "title": title,
                    "url": story_url,
                    "description": f"Hacker News 热门项目，获得了 {hit.get('points', 0)} 点赞，{hit.get('num_comments', 0)} 条评论。",
                    "source": "Hacker News",
                    "image_url": ""
                })
        print(f"✅ 从 Hacker News 抓取了 {len(stories)} 条文章")
    except Exception as e:
        print(f"❌ 抓取 Hacker News 发生异常: {e}")
    return stories

def get_all_raw_news(app_config: AppConfig) -> list[dict]:
    """汇总配置文件中所有数据源的最新资讯"""
    all_news = []
    
    if not app_config.rss_sources:
        print("⚠️ 未配置任何订阅源，请检查 config.toml")
        return []
        
    for source in app_config.rss_sources:
        name = source.get("name", "Unknown Source")
        url = source.get("url", "")
        if not url:
            continue
            
        # 特殊源处理
        if name.lower() == "hacker news" or "hn.algolia.com" in url:
            all_news.extend(fetch_hacker_news(limit=app_config.limit_per_source))
        else:
            all_news.extend(fetch_rss_feed(url, name, limit=app_config.limit_per_source))
            
    return all_news

def extract_og_image(url: str) -> str:
    """从网页提取 og:image 元标签中的图片 URL"""
    if not url:
        return ""
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        if response.status_code != 200:
            return ""
        # 兼容单双引号及 property/content 顺序
        pattern = r'<meta[^>]*property=["\']og:image["\'][^>]*content=["\']([^"\']+)["\']'
        match = re.search(pattern, response.text)
        if not match:
            pattern_alt = r'<meta[^>]*content=["\']([^"\']+)["\'][^>]*property=["\']og:image["\']'
            match = re.search(pattern_alt, response.text)
        if match:
            return match.group(1).strip()
    except Exception as e:
        print(f"⚠️ 提取 og:image 失败 ({url}): {e}")
    return ""

def download_image(url: str, output_path: str) -> bool:
    """下载图片并保存到本地，如果格式是 webp，则自动转换为 jpg"""
    if not url:
        return False
    try:
        response = requests.get(url, headers=HEADERS, timeout=15, stream=True)
        if response.status_code != 200:
            print(f"⚠️ 下载图片失败，HTTP 状态码: {response.status_code}")
            return False
            
        # 先保存到临时文件
        temp_path = output_path + ".tmp"
        with open(temp_path, 'wb') as f:
            for chunk in response.iter_content(1024):
                f.write(chunk)
                
        # 尝试使用 Pillow 打开并验证/转换格式
        try:
            with Image.open(temp_path) as img:
                is_webp = img.format == 'WEBP' or url.lower().endswith('.webp') or '.webp' in url.lower()
                is_jpg = output_path.lower().endswith('.jpg') or output_path.lower().endswith('.jpeg')
                
                if is_webp or is_jpg:
                    # JPEG 不支持透明度 (RGBA)，转成 RGB
                    if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
                        img = img.convert('RGB')
                    elif img.mode != 'RGB':
                        img = img.convert('RGB')
                    img.save(output_path, 'JPEG', quality=95)
                    print(f"✅ 成功下载并转换图片为 JPEG: {url} -> {output_path}")
                else:
                    shutil.copyfile(temp_path, output_path)
                    print(f"✅ 成功下载封面图: {url} -> {output_path}")
            
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return True
        except Exception as PIL_err:
            print(f"⚠️ Pillow 处理下载的图片失败: {PIL_err}，尝试直接保存...")
            shutil.copyfile(temp_path, output_path)
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return True
            
    except Exception as e:
        print(f"⚠️ 下载图片异常: {e}")
    return False
