import sys
import os

# 将项目根目录添加到Python路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

import asyncio
import logging
import json
import time
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
from app.services.crawl.base_crawler import BaseCrawler, max_return

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class HuanQiu_Crawler(BaseCrawler):
    def __init__(self):
        super().__init__(base_url="https://mil.huanqiu.com/")
        # 设置Referer
        self.headers["Referer"] = "https://world.huanqiu.com/"
        # 可以添加其他自定义headers
        self.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        # API端点
        self.api_url = "https://mil.huanqiu.com/api/list2?node=/e3pmh1dm8/e3pmt7hva&offset=0&limit=10"

    def crawl_huanqiu_news(self):
        """爬取环球网新闻"""
        try:
            logger.info("开始爬取环球网新闻")
            
            # 同步调用异步方法
            news_list = asyncio.run(self._async_crawl_news())
            
            logger.info(f"成功爬取 {len(news_list)} 条新闻")
            return news_list
            
        except Exception as e:
            logger.error(f"爬取环球网新闻失败: {e}")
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
        """通过API获取最新新闻链接和基本信息"""
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.set_extra_http_headers(self.headers)
            
            try:
                # 获取API响应
                response = await page.request.get(self.api_url)
                status = response.status
                
                if status != 200:
                    logger.error(f"API请求失败，状态码: {status}")
                    return []
                
                data = await response.json()
                
                if "list" not in data:
                    logger.error("API返回数据中没有'list'字段")
                    return []
                
                news_list = data["list"]
                logger.info(f"从API获取到 {len(news_list)} 条新闻")
                
                # 提取新闻信息
                extracted_news = []
                for news in news_list:
                    if "aid" not in news:
                        continue
                    
                    aid = news["aid"]
                    title = news.get("title", "")
                    summary = news.get("summary", "")
                    ctime = news.get("ctime", 0)

                    # 如果summary为空或者长度小于10，跳过
                    if not summary or len(summary.strip()) < 10:
                        continue

                    # 构建文章URL
                    article_url = f"https://mil.huanqiu.com/article/{aid}"
                    
                    # 转换时间戳
                    time_str = ""
                    if ctime:
                        try:
                            timestamp = int(ctime) // 1000  # 转换为秒
                            time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))
                        except:
                            pass
                    
                    extracted_news.append({
                        "url": article_url,
                        "title": title,
                        "summary": summary,
                        "time": time_str,
                        "aid": aid
                    })
                    
                    # 只获取前max_return条
                    if len(extracted_news) >= max_return:
                        break
                
                logger.info(f"提取到 {len(extracted_news)} 条新闻信息")
                return extracted_news
                
            except Exception as e:
                logger.error(f"获取新闻列表失败: {e}")
                import traceback
                traceback.print_exc()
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
                    title_element = soup.find("h1")
                    if title_element:
                        title = title_element.get_text(strip=True)
                
                # 提取时间（如果列表中没有）
                time = news_info.get('time', '')
                if not time:
                    # 尝试不同的时间选择器
                    time_selectors = [
                        ".time", ".date", "span.time", "span.date",
                        ".time-source", ".publish-time",
                        ".article-info span"
                    ]
                    
                    for selector in time_selectors:
                        time_element = soup.select_one(selector)
                        if time_element:
                            time = time_element.get_text(strip=True)
                            break
                
                # 提取正文第一段作为描述
                description = news_info.get('summary', '')  # 先使用API返回的摘要
                
                # 如果没有摘要，从文章内容中提取第一段
                if not description:
                    # 尝试不同的内容选择器
                    content_selectors = [
                        ".article-content", ".content", ".text",
                        "#content", ".article-body", ".detail",
                        ".l_con.clearfix"
                    ]
                    
                    for selector in content_selectors:
                        content = soup.select_one(selector)
                        if content:
                            # 查找第一个p标签
                            first_p = content.find("p")
                            if first_p:
                                description = first_p.get_text(strip=True)
                            break
                
                # 清洗文本
                title = self.clean_text(title)
                description = self.clean_text(description)
                
                # 如果标题和描述相同则跳过该新闻
                if title and title == description:
                    logger.info(f"跳过标题和描述相同的新闻: {title}")
                    return {}
                
                return {
                    "time": time,
                    "title": title,
                    "description": description
                }
                
            except Exception as e:
                logger.error(f"获取新闻内容失败 ({url}): {e}")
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
    crawler = HuanQiu_Crawler()
    news = crawler.crawl_huanqiu_news()
    print(json.dumps(news, ensure_ascii=False, indent=2))