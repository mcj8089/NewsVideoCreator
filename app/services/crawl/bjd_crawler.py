import sys
import os

# 将项目根目录添加到Python路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

import asyncio
import logging
import json
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
from app.services.crawl.base_crawler import BaseCrawler, max_return

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class BJD_Crawler(BaseCrawler):
    def __init__(self):
        super().__init__(base_url="https://www.bjd.com.cn/app/rdjh/tianxia/")
        # 设置Referer
        self.headers["Referer"] = "https://www.bjd.com.cn/"
        # 可以添加其他自定义headers
        self.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

    def crawl_bjd_news(self):
        """爬取北京日报天下新闻"""
        try:
            logger.info("开始爬取北京日报天下新闻")
            
            # 同步调用异步方法
            import asyncio
            news_list = asyncio.run(self._async_crawl_news())
            
            logger.info(f"成功爬取 {len(news_list)} 条新闻")
            return news_list
            
        except Exception as e:
            logger.error(f"爬取北京日报天下新闻失败: {e}")
            import traceback
            traceback.print_exc()
            return []

    async def _async_crawl_news(self):
        """异步爬取新闻内容"""
        # 获取新闻列表
        news_links_with_info = await self._get_news_list()
        if not news_links_with_info:
            return []
        
        # 使用asyncio.gather并行获取新闻内容
        tasks = [self._get_article_content(news) for news in news_links_with_info]
        news_contents = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 过滤掉失败的任务结果
        successful_news = []
        for news in news_contents:
            if isinstance(news, dict) and news.get('title') and news.get('description'):
                successful_news.append(news)
            
        return successful_news

    async def _get_news_list(self):
        """获取最新10条新闻链接和基本信息"""
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.set_extra_http_headers(self.headers)
            
            try:
                await page.goto(self.base_url, timeout=30000)
                await page.wait_for_load_state("networkidle")
                
                # 获取页面内容
                html_content = await page.content()
                soup = BeautifulSoup(html_content, "html.parser")
                
                # 查找新闻列表项
                news_items = soup.find_all("div", class_="list-item mobile-news")
                logger.info(f"找到 {len(news_items)} 条新闻")
                
                # 提取新闻链接和基本信息
                news_list = []
                for item in news_items:
                    a_tag = item.find("a")
                    if a_tag and "href" in a_tag.attrs:
                        href = a_tag["href"]
                        # 确保链接是完整的
                        if href.startswith("//"):
                            href = "https:" + href
                        elif not href.startswith("http"):
                            href = self.base_url + href
                        
                        # 提取标题
                        title = a_tag.get_text(strip=True)
                        
                        # 提取时间
                        time_element = item.find("span", class_="time")
                        time = time_element.get_text(strip=True) if time_element else ""
                        
                        news_list.append({
                            "url": href,
                            "title": title,
                            "time": time
                        })
                        
                        # 只获取前10条
                        if len(news_list) >= max_return:
                            break
                
                logger.info(f"提取到 {len(news_list)} 条新闻信息")
                return news_list
                
            except Exception as e:
                logger.error(f"获取新闻列表失败: {e}")
                return []
            finally:
                await browser.close()

    async def _get_article_content(self, news_info):
        """获取单篇新闻的详细内容"""
        url = news_info.get('url', '')
        if not url:
            return {}
            
        async with async_playwright() as p:
            # 选择浏览器，使用 chromium
            launch_options = {
                "headless": True,  # 无头模式
                "args": [
                    "--no-sandbox",  # 解决Windows权限问题
                    "--disable-gpu",  # 禁用GPU加速（Windows兼容）
                    "--disable-dev-shm-usage"  # 解决内存不足问题
                ]
            }
            browser = await p.chromium.launch(**launch_options)
            page = await browser.new_page()
            await page.set_extra_http_headers(self.headers)
            
            try:
                await page.goto(url, timeout=30000)
                await page.wait_for_load_state("networkidle")
                
                # 获取页面内容
                html_content = await page.content()
                soup = BeautifulSoup(html_content, "html.parser")
                
                # 提取标题（如果列表中没有）
                title = news_info.get('title', '')
                if not title:
                    title_element = soup.find("div", class_="article-title")
                    if title_element:
                        title = title_element.get_text(strip=True)
                
                # 提取时间（如果列表中没有）
                time = news_info.get('time', '')
                if not time:
                    time_element = soup.find("div", class_="date")
                    if time_element:
                        time = time_element.get_text(strip=True)
                
                # 提取正文第一段作为描述
                description = ""
                
                # 尝试直接查找所有段落
                paragraphs = soup.find_all("p")
                meaningful_paragraphs = [
                    p.get_text(strip=True) for p in paragraphs 
                    if len(p.get_text(strip=True)) > 50
                ]
                
                if meaningful_paragraphs:
                    description = meaningful_paragraphs[0]
                else:
                    # 尝试查找article标签
                    article_tag = soup.find("article")
                    if article_tag:
                        article_paragraphs = article_tag.find_all("p")
                        if article_paragraphs:
                            description = article_paragraphs[0].get_text(strip=True)
                
                # 如果没有找到描述，使用标题作为描述
                if not description:
                    description = title
                
                # 清洗文本
                title = self.clean_text(title)
                description = self.clean_text(description)
                
                # 如果标题和描述相同则跳过该新闻
                if title == description:
                    logger.info(f"跳过标题和描述相同的新闻: {title}")
                    return {}
                
                return {
                    "time": time,
                    "title": title,
                    "description": description
                }
                
            except Exception as e:
                logger.error(f"获取新闻内容失败: {e}")
                return {}
            finally:
                await browser.close()

    def clean_text(self, text):
        """清洗文本，去除多余的空白和特殊字符"""
        if not text:
            return ""
        # 去除多余的空白
        text = ' '.join(text.split())
        # 去除可能的特殊字符
        text = text.replace('\xa0', ' ').replace('\u3000', ' ')
        return text

# 测试代码
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    crawler = BJD_Crawler()
    news = crawler.crawl_bjd_news()
    print(json.dumps(news, ensure_ascii=False, indent=2))