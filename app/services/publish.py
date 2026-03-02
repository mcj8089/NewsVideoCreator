import os
import sys
import json
import time
import platform
import webbrowser
from pathlib import Path

from loguru import logger

from app.config import config
from app.utils import utils

class PlatformPublisher:
    def __init__(self):
        self.platform_configs = {
            "kuaishou": {
                "name": "快手",
                "url": "https://cp.kuaishou.com/article/publish/video",
                "video_input": "input[type='file'][accept*='video']",
                "title_input": "textarea[placeholder*='添加作品描述']",
                "publish_button": "button:has-text('发布')"
            },
            "douyin": {
                "name": "抖音",
                "url": "https://creator.douyin.com/creator-micro/home",
                "video_input": "input[type='file'][accept*='video']",
                "title_input": "textarea[placeholder*='添加标题和话题']",
                "publish_button": "button:has-text('发布')"
            },
            "weixin": {
                "name": "视频号",
                "url": "https://channels.weixin.qq.com/platform/home",
                "video_input": "input[type='file'][accept*='video']",
                "title_input": "textarea[placeholder*='添加描述']",
                "publish_button": "button:has-text('发表')"
            },
            "toutiao": {
                "name": "头条号",
                "url": "https://mp.toutiao.com/profile_v4/index",
                "video_input": "input[type='file'][accept*='video']",
                "title_input": "input[placeholder*='请输入标题']",
                "description_input": "textarea[placeholder*='添加描述']",
                "publish_button": "button:has-text('发布')"
            },
            "bilibili": {
                "name": "B站",
                "url": "https://member.bilibili.com/platform/upload/video/frame",
                "video_input": "input[type='file'][accept*='video']",
                "title_input": "input[placeholder*='请输入视频标题']",
                "description_input": "textarea[placeholder*='添加视频简介']",
                "publish_button": "button:has-text('立即投稿')"
            }
        }
    
    def initialize_playwright(self):
        """初始化Playwright"""
        try:
            from playwright.sync_api import sync_playwright
            self.playwright = sync_playwright().start()
            logger.success("初始化Playwright成功")
            return True
        except ImportError:
            logger.error("未安装Playwright，请先安装：pip install playwright && playwright install")
            return False
        except Exception as e:
            logger.error(f"初始化Playwright失败: {e}")
            return False
    
    def create_browser(self, browser_type="chromium"):
        """创建浏览器实例"""
        try:
            if browser_type == "chromium":
                self.browser = self.playwright.chromium.launch(headless=False, args=["--start-maximized"])
            elif browser_type == "firefox":
                self.browser = self.playwright.firefox.launch(headless=False)
            elif browser_type == "webkit":
                self.browser = self.playwright.webkit.launch(headless=False)
            else:
                self.browser = self.playwright.chromium.launch(headless=False, args=["--start-maximized"])
            
            self.context = self.browser.new_context(viewport={'width': 1920, 'height': 1080})
            self.page = self.context.new_page()
            logger.success(f"创建{browser_type}浏览器实例成功")
            return True
        except Exception as e:
            logger.error(f"创建浏览器实例失败: {e}")
            return False
    
    def open_platform(self, platform_name):
        """打开指定平台的发布页面"""
        if platform_name not in self.platform_configs:
            logger.error(f"不支持的平台: {platform_name}")
            return False
        
        config = self.platform_configs[platform_name]
        try:
            logger.info(f"打开{config['name']}发布页面: {config['url']}")
            self.page.goto(config['url'], wait_until="domcontentloaded")
            time.sleep(5)  # 等待页面加载完成
            return True
        except Exception as e:
            logger.error(f"打开{config['name']}失败: {e}")
            return False
    
    def upload_video(self, platform_name, video_path, cover_path, title, description=""):
        """上传视频到指定平台"""
        if platform_name not in self.platform_configs:
            logger.error(f"不支持的平台: {platform_name}")
            return False
        
        config = self.platform_configs[platform_name]
        
        try:
            # 上传视频
            logger.info(f"上传视频到{config['name']}")
            with self.page.expect_file_chooser() as file_chooser_info:
                self.page.click(config['video_input'])
            file_chooser = file_chooser_info.value
            file_chooser.set_files(video_path)
            
            # 等待视频上传完成
            logger.info(f"正在上传视频到{config['name']}，请稍候...")
            time.sleep(15)  # 等待时间根据视频大小调整
            
            # 设置标题
            logger.info(f"设置{config['name']}视频标题")
            self.page.fill(config['title_input'], title)
            
            # 设置描述（如果有）
            if "description_input" in config and description:
                logger.info(f"设置{config['name']}视频描述")
                self.page.fill(config['description_input'], description)
            
            # 设置封面（如果需要）
            # 注意：很多平台的封面上传需要更复杂的处理，这里简化处理
            
            logger.info(f"视频上传到{config['name']}完成，请手动检查并发布")
            return True
        except Exception as e:
            logger.error(f"上传视频到{config['name']}失败: {e}")
            return False
    
    def publish_to_single_platform(self, platform_name, video_path, cover_path, title, description=""):
        """发布到单个平台"""
        if not self.open_platform(platform_name):
            return False
        
        return self.upload_video(platform_name, video_path, cover_path, title, description)
    
    def publish_to_multiple_platforms(self, platforms, video_path, cover_path, title, description=""):
        """发布到多个平台"""
        results = {}
        
        for i, platform in enumerate(platforms):
            logger.info(f"开始发布到{self.platform_configs.get(platform, {'name': platform})['name']}")
            try:
                if i > 0:
                    # 为每个新平台创建新标签页
                    self.page = self.context.new_page()
                
                success = self.publish_to_single_platform(platform, video_path, cover_path, title, description)
                results[platform] = success
                if success:
                    logger.success(f"发布到{self.platform_configs[platform]['name']}成功")
                else:
                    logger.error(f"发布到{self.platform_configs[platform]['name']}失败")
            except Exception as e:
                logger.error(f"发布到{self.platform_configs.get(platform, {'name': platform})['name']}时发生异常: {e}")
                results[platform] = False
        
        return results
    
    def simple_open_platforms(self, platforms):
        """简单打开多个平台的发布页面（不使用Playwright）"""
        for platform in platforms:
            if platform not in self.platform_configs:
                logger.error(f"不支持的平台: {platform}")
                continue
            
            config = self.platform_configs[platform]
            logger.info(f"打开{config['name']}发布页面: {config['url']}")
            webbrowser.open_new_tab(config['url'])
    
    def close_browser(self):
        """关闭浏览器"""
        try:
            if hasattr(self, 'browser') and self.browser:
                self.browser.close()
            if hasattr(self, 'playwright') and self.playwright:
                self.playwright.stop()
            logger.info("浏览器已关闭")
        except Exception as e:
            logger.error(f"关闭浏览器失败: {e}")


def publish_videos(task_id, publish_result, platforms=[], use_playwright=False):
    """发布视频到指定平台"""
    logger.info(f"开始发布视频任务: {task_id}")
    
    # 获取视频相关信息
    task_dir = utils.task_dir(task_id)
    video_path = os.path.join(task_dir, "final-total-video.mp4")
    cover_path_h = os.path.join(task_dir, "cover-h.png")
    cover_path_v = os.path.join(task_dir, "cover-v.png")
    script_file = os.path.join(task_dir, "script.json")
    
    # 检查文件是否存在
    if not os.path.exists(video_path):
        logger.error(f"视频文件不存在: {video_path}")
        return False
    
    # 读取视频脚本和介绍
    title = ""
    description = ""
    try:
        with open(script_file, "r", encoding="utf-8") as f:
            script_data = json.load(f)
            title = script_data.get("params", {}).get("video_subject", "").replace("\n", " ")
            description = script_data.get("script", "")
    except Exception as e:
        logger.error(f"读取脚本文件失败: {e}")
    
    # 选择合适的封面（优先使用纵向封面）
    cover_path = cover_path_v if os.path.exists(cover_path_v) else cover_path_h
    if not os.path.exists(cover_path):
        logger.warning(f"封面文件不存在，将使用平台默认封面")
        cover_path = ""
    
    logger.info(f"发布信息: 标题={title}, 视频={video_path}, 封面={cover_path}")
    
    publisher = PlatformPublisher()
    
    try:
        if use_playwright and platforms:
            # 使用Playwright自动发布
            if not publisher.initialize_playwright():
                logger.warning("Playwright初始化失败，将使用简单模式")
                publisher.simple_open_platforms(platforms)
                return True
            
            if not publisher.create_browser():
                logger.warning("浏览器创建失败，将使用简单模式")
                publisher.close_browser()
                publisher.simple_open_platforms(platforms)
                return True
            
            results = publisher.publish_to_multiple_platforms(platforms, video_path, cover_path, title, description)
            logger.info(f"发布结果: {results}")
            
            # 等待用户手动完成发布
            logger.info("浏览器已打开，请手动检查并完成发布。按Enter键关闭浏览器...")
            input()
        else:
            # 简单打开多个平台的发布页面
            logger.info("使用简单模式打开发布页面")
            publisher.simple_open_platforms(platforms)
    except Exception as e:
        logger.error(f"发布过程中发生异常: {e}")
        return False
    finally:
        publisher.close_browser()
    
    logger.success("视频发布任务完成")
    return True


if __name__ == "__main__":
    publish_videos("test", {
        "videos": ["D:\\Source\\Python_Work\\MoneyPrinterTurbo\\storage\\tasks\\test\\final-total-video.mp4"],
        "combined_videos": [],
        "total_video": [],
        "script": [],
        "terms": [],
        "audio_file": None,
        "audio_duration": None,
        "total_audio_file": None,
        "total_audio_duration": None,
        "subtitle_path": None,
        "subtitle_paths": [],
        "materials": [],
    }, platforms=["bilibili"], use_playwright=True)
