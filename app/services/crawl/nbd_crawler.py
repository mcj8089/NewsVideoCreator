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

class NBDCrawler(BaseCrawler):
    def __init__(self):
        super().__init__(base_url="https://live.nbd.com.cn/")
        # 设置Referer
        self.headers["Referer"] = "https://www.nbd.com.cn/"
    
    def parse_news(self, html_content: str) -> List[Dict[str, str]]:
        """
        解析NBD每经网的HTML内容，提取新闻信息
        """
        import re
        from bs4 import BeautifulSoup
        from datetime import datetime
        
        news_list = []
        # 处理编码问题
        if isinstance(html_content, bytes):
            html_content = html_content.decode('utf-8', errors='replace')
        
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # 获取当前日期
        current_date = datetime.now().strftime("%Y-%m-%d")
        
        # 查找所有新闻条目容器
        news_containers = soup.find_all('div', class_='li-text')
        logger.info(f"找到 {len(news_containers)} 个新闻条目容器")
        
        # 遍历每个新闻容器
        for container in news_containers[:30]:  # 只处理前30条新闻
            try:
                # 获取时间（从URL提取或使用当前时间）
                time_str = ""
                
                # 获取标题（从h1元素）
                title = ""
                title_element = container.find('h1')
                if title_element:
                    title = title_element.get_text(strip=True)
                
                # 获取描述（从a.item_content p元素）
                description = ""
                content_element = container.find('a', class_='item_content')
                if content_element:
                    p_element = content_element.find('p')
                    if p_element:
                        description = p_element.get_text(strip=True)
                
                # 尝试从URL提取日期（格式：http://www.nbd.com.cn/articles/2026-01-23/4233386.html）
                url_date = current_date
                if content_element and 'href' in content_element.attrs:
                    url = content_element['href']
                    date_match = re.search(r'articles/(\d{4})-(\d{2})-(\d{2})/', url)
                    if date_match:
                        url_date = f"{date_match.group(1)}-{date_match.group(2)}-{date_match.group(3)}"
                
                # 完整时间（使用URL提取的日期 + 当前时间）
                full_time = f"{url_date} {datetime.now().strftime('%H:%M:%S')}"
                
                # 确保标题不为空
                if not title:
                    continue
                
                # 清洗文本
                title = self.clean_text(title)
                description = self.clean_text(description)
                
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
                logger.error(f"解析NBD每经网新闻项失败: {e}")
                continue
        
        return news_list
    
    def crawl_nbd_news(self) -> List[Dict[str, str]]:
        """
        爬取NBD每经网页面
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
                    page.wait_for_selector('div.li-text, p.title-p', timeout=10000)
                    logger.info("成功等待到NBD每经网新闻元素出现")
                except Exception as e:
                    logger.warning(f"等待NBD每经网新闻元素超时: {e}")
                
                # 获取渲染后的页面内容
                html_content = page.content()
                
                # 关闭浏览器
                browser.close()
            
            # 解析HTML内容获取新闻
            news_list = self.parse_news(html_content)
            
            logger.info(f"成功爬取NBD每经网 {len(news_list)} 条")
            return news_list
            
        except Exception as e:
            logger.error(f"NBD每经网爬取失败: {e}")
            import traceback
            traceback.print_exc()
            return []


if __name__ == "__main__":
    """调试主函数"""
    print("=== 调试 NBDCrawler ===")
    try:
        crawler = NBDCrawler()
        print("初始化成功")
        
        print("\n开始采集NBD每经网新闻...")
        news = crawler.crawl_nbd_news()
        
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