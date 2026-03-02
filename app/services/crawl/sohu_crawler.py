import sys
import os

# 将项目根目录添加到Python路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from typing import List, Dict
from app.services.crawl.base_crawler import BaseCrawler, max_return
from playwright.sync_api import sync_playwright
import logging

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class SohuCrawler(BaseCrawler):
    def __init__(self):
        super().__init__(base_url="https://q.stock.sohu.com/cn/hotnews.html"
    )
        # 设置Referer
        self.headers["Referer"] = "https://business.sohu.com/"
    
    def parse_news(self, html_content: str) -> List[Dict[str, str]]:
        """
        解析搜狐财经HTML内容获取新闻
        返回格式: [{"time": "2023-06-15 14:30", "title": "新闻标题", "description": "新闻描述"}]
        """
        try:
            from bs4 import BeautifulSoup
            import re
            from datetime import datetime
            
            soup = BeautifulSoup(html_content, 'html.parser')
            news_list = []
            
            # 查找所有新闻条目
            news_items = soup.select('div[class*="item"]')
            logger.info(f"找到 {len(news_items)} 条新闻条目")
            
            for item in news_items:
                try:
                    # 获取时间信息
                    time_element = item.select_one('div.time')
                    time_str = time_element.get_text(strip=True) if time_element else ""
                    
                    # 获取新闻内容
                    content_element = item.select_one('div.content')
                    if not content_element:
                        continue
                    
                    # 获取标题
                    title = ""
                    
                    # 尝试从h5获取标题
                    title_element = content_element.select_one('h5')
                    if title_element:
                        # 先尝试直接从h5获取
                        title = title_element.get_text(strip=True)
                        # 移除可能的特殊字符
                        title = title.replace('銆�', '').replace('銆�', '')
                        
                        # 如果h5内容为空，尝试从span中获取
                        if not title:
                            span_element = title_element.select_one('span')
                            if span_element:
                                title = span_element.get_text(strip=True)
                    
                    # 如果标题仍然为空，尝试从其他位置获取
                    if not title:
                        title = content_element.get_text(strip=True)[:50]  # 取内容的前50个字符作为标题
                    
                    # 获取描述
                    desc_element = content_element.select_one('div.view-text')
                    description = desc_element.get_text(strip=True) if desc_element else title
                    
                    # 清洗文本（去掉末尾括号内容）
                    title = self.clean_text(title)
                    description = self.clean_text(description)
                    
                    # 组合完整时间
                    if time_str:
                        # 如果只有时间没有日期，使用当前日期
                        date_str = datetime.now().strftime("%Y-%m-%d")
                        full_time = f"{date_str} {time_str}"
                    else:
                        # 如果没有时间信息，使用当前时间
                        full_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    
                    # 添加到新闻列表
                    news_list.append({
                        "time": full_time,
                        "title": title,
                        "description": description
                    })

                    # 只获取前10条
                    if len(news_list) >= max_return:
                        break
                    
                except Exception as e:
                    logger.error(f"解析单条新闻失败: {e}")
                    continue
            
            return news_list
            
        except Exception as e:
            logger.error(f"解析搜狐财经新闻失败: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def crawl_sohu_finance(self) -> List[Dict[str, str]]:
        """
        爬取搜狐财经页面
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
                
                browser = p.chromium.launch(**launch_options)
                page = browser.new_page()
                
                # 设置请求头
                page.set_extra_http_headers(self.headers)
                
                # 导航到目标页面
                page.goto(self.base_url, timeout=30000)
                
                # 等待页面渲染完成
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(2000)
                
                # 等待新闻列表元素出现
                try:
                    page.wait_for_selector('div[class*="item"]', timeout=10000)
                    logger.info("成功等待到搜狐财经新闻元素出现")
                except Exception as e:
                    logger.warning(f"等待搜狐财经新闻元素超时: {e}")
                
                # 获取渲染后的页面内容
                html_content = page.content()
                
                # 关闭浏览器
                browser.close()
            
            # 解析HTML内容获取新闻
            news_list = self.parse_news(html_content)
            
            logger.info(f"成功爬取搜狐财经 {len(news_list)} 条")
            return news_list
            
        except Exception as e:
            logger.error(f"搜狐财经爬取失败: {e}")
            import traceback
            traceback.print_exc()
            return []


if __name__ == "__main__":
    """调试主函数"""
    print("=== 调试 SohuCrawler ===")
    try:
        crawler = SohuCrawler()
        print("初始化成功")
        
        print("\n开始采集搜狐财经新闻...")
        news = crawler.crawl_sohu_finance()
        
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