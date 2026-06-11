import os
import json
import time
import requests
from wechat_feed_poster import config

TOKEN_CACHE_FILE = config.BASE_DIR / "token_cache.json"

class WeChatPublisher:
    def __init__(self):
        self.app_id = config.WECHAT_APP_ID
        self.app_secret = config.WECHAT_APP_SECRET
        self.access_token = None
        self.token_expiry = 0

    def load_cached_token(self):
        """从本地文件加载缓存的 Token"""
        if TOKEN_CACHE_FILE.exists():
            try:
                with open(TOKEN_CACHE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.access_token = data.get("access_token")
                    self.token_expiry = data.get("token_expiry", 0)
            except Exception as e:
                print(f"⚠️  读取 Token 缓存失败: {e}")

    def save_token_cache(self):
        """将 Token 缓存到本地"""
        try:
            with open(TOKEN_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "access_token": self.access_token,
                    "token_expiry": self.token_expiry
                }, f)
        except Exception as e:
            print(f"⚠️  写入 Token 缓存失败: {e}")

    def get_access_token(self) -> str:
        """获取有效的 Access Token（若缓存未过期则使用缓存，否则重新获取）"""
        self.load_cached_token()
        
        # 提前 5 分钟刷新 Token
        current_time = time.time()
        if self.access_token and self.token_expiry > current_time + 300:
            return self.access_token

        if not self.app_id or not self.app_secret:
            raise Exception("❌ 微信配置缺失: 未检测到有效的 WECHAT_APP_ID 或 WECHAT_APP_SECRET")

        print("🔄 Token 已过期，正在向微信服务器获取新的 Access Token...")
        url = f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={self.app_id}&secret={self.app_secret}"
        try:
            response = requests.get(url, timeout=10)
            data = response.json()
            if "access_token" in data:
                self.access_token = data["access_token"]
                self.token_expiry = current_time + data.get("expires_in", 7200)
                self.save_token_cache()
                print("✅ Access Token 获取成功。")
                return self.access_token
            else:
                raise Exception(f"接口返回错误: {data}")
        except Exception as e:
            raise Exception(f"❌ 微信获取 Access Token 失败: {e}")

    def upload_image_material(self, file_path: str) -> str:
        """上传图片素材（用于封面图或正文），返回 media_id"""
        token = self.get_access_token()
        # 使用永久素材接口
        url = f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={token}&type=image"
        
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"找不到需要上传的图片文件: {file_path}")

        print(f"📤 正在上传图片素材到微信后台: {file_path}...")
        try:
            with open(file_path, "rb") as f:
                files = {"media": f}
                # 微信公众号永久素材上传
                response = requests.post(url, files=files, timeout=30)
                data = response.json()
                
            if "media_id" in data:
                print(f"✅ 图片上传成功，media_id: {data['media_id']}")
                return data["media_id"]
            else:
                raise Exception(f"接口返回错误: {data}")
        except Exception as e:
            raise Exception(f"❌ 微信上传图片素材失败: {e}")

    def add_draft(self, title: str, html_content: str, digest: str, thumb_media_id: str, author: str = "作者", source_url: str = "") -> str:
        """在草稿箱创建一篇新文章，返回 article_id"""
        token = self.get_access_token()
        url = f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={token}"
        
        article = {
            "title": title,
            "author": author,
            "digest": digest,
            "content": html_content,
            "content_source_url": source_url, # 原文来源链接
            "thumb_media_id": thumb_media_id,
            "show_cover_pic": 1, # 1为在正文中也显示该封面图
            "need_open_comment": 0,
            "only_fans_can_comment": 0
        }
        
        body = {
            "articles": [article]
        }
        
        headers = {'Content-Type': 'application/json; charset=utf-8'}
        try:
            # 必须使用 utf-8 字节流编码 json，防止中文乱码
            response = requests.post(
                url, 
                data=json.dumps(body, ensure_ascii=False).encode('utf-8'), 
                headers=headers, 
                timeout=20
            )
            data = response.json()
            if "media_id" in data:
                print(f"🎉 成功同步至微信草稿箱！草稿ID (media_id): {data['media_id']}")
                return data["media_id"]
            else:
                raise Exception(f"接口返回错误: {data}")
        except Exception as e:
            raise Exception(f"❌ 同步微信草稿箱失败: {e}")
            
    def push_draft_to_wechat(self, title: str, html_content: str, digest: str, cover_image_path: str = "", author: str = "作者", source_url: str = "") -> str:
        """一键推送流程：获取封面 ID -> 创建草稿"""
        # 1. 优先使用配置中的封面 ID
        thumb_media_id = config.WECHAT_COVER_MEDIA_ID
        
        # 2. 若配置为空且提供了本地图片路径，则动态上传
        if not thumb_media_id and cover_image_path:
            try:
                thumb_media_id = self.upload_image_material(cover_image_path)
            except Exception as e:
                print(f"⚠️  动态上传封面失败: {e}，将尝试在无封面状态下推送...")
                
        # 3. 如果依然没有封面，则抛出错误引导配置
        if not thumb_media_id:
            raise Exception("❌ 推送失败: 请在 .env 中配置 WECHAT_COVER_MEDIA_ID 永久封面图 ID，或提供可用的封面图片文件进行自动上传。")
            
        return self.add_draft(title, html_content, digest, thumb_media_id, author, source_url)

if __name__ == "__main__":
    # 联调测试
    if config.WECHAT_APP_ID and config.WECHAT_APP_SECRET:
        print("微信 API 接口联调测试...")
        try:
            pub = WeChatPublisher()
            token = pub.get_access_token()
            print(f"测试获取 Token 成功: {token[:10]}...")
        except Exception as e:
            print(e)
    else:
        print("未配置微信 AppID & Secret，跳过测试。")
