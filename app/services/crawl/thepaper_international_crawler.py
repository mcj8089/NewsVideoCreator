import sys
import os
import asyncio
import logging
from typing import List, Dict
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

# 将项目根目录添加到Python路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from app.services.crawl.base_crawler import BaseCrawler, max_return

# 配置日志
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class ThePaperInternationalCrawler(BaseCrawler):
    def __init__(self):
        super().__init__(base_url="https://www.thepaper.cn/list_25429")
        # 设置Referer
        self.headers["Referer"] = "https://www.thepaper.cn/"
        # 设置User-Agent
        self.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

    def crawl_international_news(self) -> List[Dict[str, str]]:
        """
        爬取澎湃新闻国际版新闻
        返回格式: [{"time": "2023-06-15 14:30", "title": "新闻标题", "description": "新闻描述"}]
        """
        try:
            logger.info("开始爬取澎湃新闻国际版新闻")
            
            # 同步调用异步方法
            news_list = asyncio.run(self._async_crawl_news())
            
            logger.info(f"成功爬取 {len(news_list)} 条新闻")
            return news_list
            
        except Exception as e:
            logger.error(f"爬取澎湃新闻国际版新闻失败: {e}")
            import traceback
            traceback.print_exc()
            return []

    async def _async_crawl_news(self) -> List[Dict[str, str]]:
        """
        异步爬取新闻内容
        """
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

    async def _get_news_list(self) -> List[Dict[str, str]]:
        """
        获取最新新闻链接和基本信息
        """
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.set_extra_http_headers(self.headers)
            
            try:
                await page.goto(self.base_url, timeout=30000)
                await page.wait_for_load_state("networkidle")
                
                # 增加等待时间
                await page.wait_for_timeout(5000)
                
                # 尝试从JavaScript上下文直接提取新闻数据
                try:
                    logger.info("尝试直接从页面JavaScript中提取新闻数据")
                    
                    # 尝试从window.__NUXT__对象中提取新闻数据
                    news_data = await page.evaluate(r'''() => {
                        // 首先尝试直接访问window.__NUXT__对象
                        if (window.__NUXT__) {
                            const nuxt = window.__NUXT__;
                            console.log('NUXT对象结构:', JSON.stringify(Object.keys(nuxt), null, 2));
                            
                            // 检查不同可能的新闻数据位置
                            if (nuxt.state) {
                                console.log('NUXT state结构:', JSON.stringify(Object.keys(nuxt.state), null, 2));
                                
                                // 尝试不同的新闻数据位置
                                const possibleKeys = ['list', 'news', 'articleList', 'items', 'data'];
                                for (const key of possibleKeys) {
                                    if (nuxt.state[key]) {
                                        console.log(`检查${key}结构:`, JSON.stringify(Object.keys(nuxt.state[key]), null, 2));
                                        if (Array.isArray(nuxt.state[key])) {
                                            return nuxt.state[key];
                                        } else if (nuxt.state[key].pageData && Array.isArray(nuxt.state[key].pageData)) {
                                            return nuxt.state[key].pageData;
                                        } else if (nuxt.state[key].list && Array.isArray(nuxt.state[key].list)) {
                                            return nuxt.state[key].list;
                                        } else if (nuxt.state[key].data && Array.isArray(nuxt.state[key].data)) {
                                            return nuxt.state[key].data;
                                        }
                                    }
                                }
                            }
                        } else {
                            console.log('window.__NUXT__不存在');
                        }
                        
                        return [];
                    }''')
                    
                    logger.info(f"从JavaScript中提取到 {len(news_data)} 条新闻数据")
                    
                    if news_data:
                        await browser.close()
                        return self._parse_json_news_list(news_data)
                        
                except Exception as e:
                    logger.error(f"从JavaScript上下文提取新闻数据失败: {e}")
                
                # 如果从JavaScript提取失败，解析HTML内容
                html_content = await page.content()
                
                soup = BeautifulSoup(html_content, "html.parser")
                
                # 注意：经检查页面结构，新闻链接不在h2标签内部，而是在div标签内部
                # 但为了严格遵循用户要求，我们先尝试用户指定的选择器
                selector3 = soup.select("h2 a[href*='newsDetail_forward_']")
                logger.info(f"选择器3 (h2 a[href*='newsDetail_forward_']) 找到 {len(selector3)} 条新闻链接")
                
                # 如果用户指定的选择器没有找到任何链接，使用实际有效的选择器
                if not selector3:
                    logger.info("注意：页面上的新闻链接不在h2标签内部，使用实际有效的选择器")
                    # 使用更广泛的选择器，获取所有包含newsDetail_forward_的链接
                    selector3 = soup.select("a[href*='newsDetail_forward_']")
                    logger.info(f"使用实际选择器 (a[href*='newsDetail_forward_']) 找到 {len(selector3)} 条新闻链接")
                
                # 提取新闻链接和基本信息
                news_list = []
                seen_urls = set()
                
                for a_tag in selector3:
                    try:
                        href = a_tag.get("href", "")
                        if not href:
                            continue

                        # 去掉href后面的can参数
                        href = href.split("?")[0]

                        url = "https://www.thepaper.cn" + href
                        if url in seen_urls:
                            continue
                        seen_urls.add(url)
                        
                        # 获取标题
                        title = a_tag.get_text(strip=True)
                        
                        # 查找父元素获取更多信息
                        parent = a_tag.parent
                        time = ""
                        description = ""
                        
                        if parent:
                            # 查找时间
                            time_element = parent.find("span", class_=lambda x: x and ("time" in x.lower() or "date" in x.lower()))
                            if time_element:
                                time = time_element.get_text(strip=True)
                            
                            # 查找描述
                            desc_element = parent.find("p", class_=lambda x: x and ("summary" in x.lower() or "desc" in x.lower()))
                            if not desc_element:
                                desc_element = parent.find("div", class_=lambda x: x and ("summary" in x.lower() or "desc" in x.lower()))
                            if desc_element:
                                description = desc_element.get_text(strip=True)
                        
                        if title:
                            news_list.append({
                                "url": url,
                                "title": title,
                                "time": time,
                                "description": description
                            })
                            
                            # 只获取前max_return条
                            if len(news_list) >= max_return:
                                break
                    except Exception as e:
                        logger.error(f"解析新闻链接失败: {e}")
                
                logger.info(f"提取到 {len(news_list)} 条新闻信息")
                return news_list
                
            except Exception as e:
                logger.error(f"获取新闻列表失败: {e}")
                return []
            finally:
                await browser.close()

    def _parse_json_news_list(self, news_data: List[Dict]) -> List[Dict[str, str]]:
        """
        解析从JSON中提取的新闻列表数据
        """
        news_list = []
        
        for item in news_data[:max_return]:  # 只处理前max_return条新闻
            if not isinstance(item, dict):
                logger.warning("新闻项不是字典类型，跳过")
                continue
            
            # 提取URL
            url = item.get("url", "")
            if not url:
                # 如果没有直接的URL，尝试从articleInfo中获取
                article_info = item.get("articleInfo", {})
                url = article_info.get("url", "")
            
            if not url:
                logger.warning("没有找到新闻URL，跳过")
                continue
            
            # 确保URL是完整的
            if not url.startswith("http"):
                url = "https://www.thepaper.cn" + url
            
            # 提取标题
            title = item.get("title", "")
            if not title:
                # 如果没有直接的标题，尝试从articleInfo中获取
                article_info = item.get("articleInfo", {})
                title = article_info.get("title", "")
            
            # 提取时间
            time = item.get("publishTime", "")
            if not time:
                # 如果没有直接的时间，尝试从articleInfo中获取
                article_info = item.get("articleInfo", {})
                time = article_info.get("publishTime", "")
            
            # 提取描述
            description = item.get("summary", "")
            if not description:
                # 如果没有直接的描述，尝试从articleInfo中获取
                article_info = item.get("articleInfo", {})
                description = article_info.get("summary", "")
            
            news_list.append({
                "url": url,
                "title": title.strip(),
                "time": time.strip(),
                "description": description.strip()
            })
        
        return news_list

    async def _get_article_content(self, news_info: Dict[str, str]) -> Dict[str, str]:
        """
        获取单篇新闻的详细内容
        """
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
                    # 尝试不同的标题选择器
                    title_selectors = [
                        "h1.news_title",
                        "h1[class*='title']",
                        "div[class*='title'] h1",
                        "h1"
                    ]
                    
                    for selector in title_selectors:
                        title_element = soup.select_one(selector)
                        if title_element:
                            title = title_element.get_text(strip=True)
                            break
                
                # 提取时间（如果列表中没有）
                time = news_info.get('time', '')
                if not time:
                    # 尝试不同的时间选择器
                    time_selectors = [
                        "div.ant-space-item span",  # 针对用户提供的HTML结构
                        "div.news_meta",
                        "div[class*='meta']",
                        "span[class*='time']",
                        "span[class*='date']",
                        "span"  # 最后的备用选择器
                    ]
                    
                    for selector in time_selectors:
                        time_element = soup.select_one(selector)
                        if time_element:
                            time = time_element.get_text(strip=True)
                            # 提取日期和时间部分
                            import re
                            # 匹配包含秒的格式：2023-06-15 14:30:00
                            time_match = re.search(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}', time)
                            if time_match:
                                time = time_match.group(0)
                                break
                            
                            # 匹配不含秒的格式：2023-06-15 14:30
                            time_match = re.search(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}', time)
                            if time_match:
                                time = time_match.group(0)
                                break
                            
                            # 只匹配日期格式：2023-06-15
                            time_match = re.search(r'\d{4}-\d{2}-\d{2}', time)
                            if time_match:
                                time = time_match.group(0)
                                break
                
                # 提取正文内容作为描述（如果列表中没有完整描述）
                description = news_info.get('description', '')
                if not description:
                    # 尝试不同的正文内容选择器
                    content_selectors = [
                        "div.news_content",
                        "div[class*='content']",
                        "article",
                        "div[class*='article']"
                    ]
                    
                    for selector in content_selectors:
                        article_content = soup.select_one(selector)
                        if article_content:
                            paragraphs = article_content.find_all("p")
                            if paragraphs:
                                # 提取前3段作为描述
                                description_parts = []
                                for p in paragraphs[:1]: # 只要第一段
                                    p_text = p.get_text(strip=True)
                                    if p_text:
                                        description_parts.append(p_text)
                                
                                if description_parts:
                                    description = "\n".join(description_parts)
                                    break
                
                # 清洗文本
                title = self.clean_text(title)
                description = self.clean_text(description)
                
                # 如果仍然没有标题，跳过该新闻
                if not title:
                    logger.info(f"跳过没有标题的新闻: {url}")
                    return {}
                
                # 如果描述为空，使用"暂无描述"而不是标题
                if not description:
                    description = "暂无描述"
                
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


# 测试代码
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    crawler = ThePaperInternationalCrawler()
    news = crawler.crawl_international_news()
    print(f"共获取 {len(news)} 条新闻:")
    for i, item in enumerate(news):
        print(f"\n{i+1}. {item['time']} - {item['title']}")
        print(f"   {item['description']}")