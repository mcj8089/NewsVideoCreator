import sys
import os
import asyncio

# 适配Windows asyncio事件循环（关键修复）
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

# 将项目根目录添加到Python路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from typing import List, Dict
from app.services.crawl.base_crawler import BaseCrawler, max_return
from playwright.sync_api import sync_playwright
import logging

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class SinaCrawler(BaseCrawler):
    def __init__(self):
        super().__init__(base_url="https://finance.sina.com.cn/7x24/")  # 修复原代码此处的括号语法错误
        # 设置Referer
        self.headers["Referer"] = "https://finance.sina.com.cn/"

    def parse_news(self, html_content: str) -> List[Dict[str, str]]:
        """
        解析新浪财经HTML内容获取新闻
        返回格式: [{"time": "2023-06-15 14:30", "title": "新闻标题", "description": "新闻描述"}]
        """
        try:
            from bs4 import BeautifulSoup
            import re
            from datetime import datetime

            soup = BeautifulSoup(html_content, 'html.parser')
            news_list = []

            # 查找新闻列表容器
            news_container = soup.find('div', class_='bd_list')
            if not news_container:
                logger.warning("没有找到新闻列表容器 div.bd_list")
                return news_list

            # 获取所有新闻条目
            news_items = news_container.find_all('div', class_='bd_i')
            logger.info(f"找到 {len(news_items)} 条新闻条目")

            for item in news_items:
                try:
                    # 获取日期信息（从data-time属性获取）
                    data_time = item.get('data-time')

                    # 获取时间信息
                    time_element = item.find('p', class_='bd_i_time_c')
                    time_str = time_element.get_text(strip=True) if time_element else ""

                    # 获取新闻标题和描述
                    text_element = item.find('p', class_='bd_i_txt_c')
                    if not text_element:
                        continue

                    # 获取链接元素
                    link_element = text_element.find('a')
                    if link_element:
                        # 新闻内容（同时作为标题和描述）
                        content = link_element.get_text(strip=True)

                        # 组合完整时间
                        if data_time and time_str:
                            # 日期格式：20260123
                            date_str = f"{data_time[:4]}-{data_time[4:6]}-{data_time[6:8]}"
                            full_time = f"{date_str} {time_str}"
                        else:
                            # 如果没有日期或时间信息，使用当前时间
                            full_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                        # 创建新闻条目
                        news_item = {
                            "time": full_time,
                            "title": content[:100],  # 取前100字符作为标题
                            "description": content
                        }

                        news_list.append(news_item)

                        # 只获取前10条
                        if len(news_list) >= max_return:
                            break

                except Exception as e:
                    logger.error(f"解析单条新闻失败: {e}")
                    continue

            return news_list

        except Exception as e:
            logger.error(f"解析新浪财经新闻失败: {e}")
            import traceback
            traceback.print_exc()
            return []

    def crawl_sina_finance(self) -> List[Dict[str, str]]:
        """
        爬取新浪财经页面
        返回格式: [{"time": "2023-06-15 14:30", "title": "新闻标题", "description": "新闻描述"}]
        """
        try:
            # 获取代理
            self.get_proxy()

            # 使用 Playwright 渲染页面
            with sync_playwright() as p:
                # 选择浏览器，使用 chromium
                launch_options = {
                    "headless": True,  # 无头模式
                    "args": [
                        "--no-sandbox",  # 解决Windows权限问题
                        "--disable-gpu",  # 禁用GPU加速（Windows兼容）
                        "--disable-dev-shm-usage"  # 解决内存不足问题
                    ]
                }

                # 仅在有代理时设置代理参数
                if self.proxy and "http" in self.proxy:
                    launch_options["proxy"] = {
                        "server": self.proxy["http"]  # 直接使用代理URL
                    }

                # 显式指定chromium路径（可选，若自动查找失败）
                # launch_options["executable_path"] = "C:\\Users\\你的用户名\\AppData\\Local\\ms-playwright\\chromium-xxx\\chrome.exe"

                browser = p.chromium.launch(**launch_options)
                page = browser.new_page()

                # 设置请求头
                page.set_extra_http_headers(self.headers)

                # 导航到目标页面（增加超时容错）
                page.goto(self.base_url, timeout=60000)

                # 等待页面渲染完成
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(3000)  # 延长等待时间，确保内容加载

                # 等待新闻列表元素出现
                try:
                    page.wait_for_selector('div.bd_list', timeout=15000)
                    logger.info("成功等待到新浪财经新闻元素出现")
                except Exception as e:
                    logger.warning(f"等待新浪财经新闻元素超时: {e}")

                # 获取渲染后的页面内容
                html_content = page.content()

                # 关闭浏览器
                browser.close()

            # 解析HTML内容获取新闻
            news_list = self.parse_news(html_content)

            logger.info(f"成功爬取新浪财经 {len(news_list)} 条")
            return news_list

        except Exception as e:
            logger.error(f"新浪财经爬取失败: {e}")
            import traceback
            traceback.print_exc()
            return []


if __name__ == "__main__":
    """调试主函数"""
    print("=== 调试 SinaCrawler ===")
    try:
        crawler = SinaCrawler()
        print("初始化成功")

        print("\n开始采集新浪财经新闻...")
        news = crawler.crawl_sina_finance()

        print(f"\n采集完成，共获取 {len(news)} 条新闻：")
        for i, item in enumerate(news[:5]):  # 显示前5条
            print(f"{i+1}. {item['time']} - {item['title']}")
            if 'description' in item and item['description']:
                print(f"   {item['description'][:100]}...")
            print()

    except Exception as e:
        print(f"发生错误：{e}")
        import traceback
        traceback.print_exc()