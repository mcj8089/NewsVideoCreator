import sys
import os

# 将项目根目录添加到Python路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

import asyncio
import logging
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
from app.services.crawl.base_crawler import BaseCrawler, max_return

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class ReutersCrawler(BaseCrawler):
    def __init__(self):
        # 只使用指定的URL
        self.base_url = "https://www.reuters.com/world/"

        # 设置更完整的浏览器请求头，模拟真实浏览器
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://www.reuters.com/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1"
        }
        
        # 调用父类构造函数
        super().__init__(base_url=self.base_url)
        
    def crawl_reuters_news(self):
        """爬取路透社世界新闻"""
        try:
            logger.info("开始爬取路透社世界新闻")
            
            # 同步调用异步方法
            news_list = asyncio.run(self._async_crawl_news())
            
            if not news_list:
                logger.warning("未获取到路透社新闻，可能是IP限制或地区限制导致")
                logger.info("解决方案：")
                logger.info("1. 使用VPN连接到允许访问路透社的地区")
                logger.info("2. 在配置文件中设置代理服务器")
                logger.info("3. 检查网络连接是否正常")
            else:
                logger.info(f"成功爬取 {len(news_list)} 条新闻")
                
            return news_list
            
        except Exception as e:
            logger.error(f"爬取路透社世界新闻失败: {e}")
            import traceback
            traceback.print_exc()
            logger.warning("爬取失败，可能是IP限制或地区限制导致")
            logger.info("解决方案：")
            logger.info("1. 使用VPN连接到允许访问路透社的地区")
            logger.info("2. 在配置文件中设置代理服务器")
            logger.info("3. 检查网络连接是否正常")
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
            elif isinstance(news, Exception):
                logger.error(f"获取新闻内容失败: {news}")
        
        return successful_news

    async def _get_news_list(self):
        """获取最新新闻链接和基本信息"""
        async with async_playwright() as p:
            # 使用Chromium浏览器
            browser = await p.chromium.launch(
                headless=False,  # 使用非无头模式
                args=[
                    "--no-sandbox",
                    "--disable-gpu",
                    "--disable-dev-shm-usage",
                    "--disable-blink-features=AutomationControlled",  # 禁用自动化控制标志
                    "--start-maximized",
                    "--disable-extensions",
                    "--disable-plugins",
                    "--disable-infobars",
                    "--window-size=1920,1080",
                ],
                ignore_default_args=["--enable-automation"],  # 忽略默认的自动化参数
                slow_mo=100,  # 减慢操作速度，更像人类
            )
            
            page = await browser.new_page()
            
            # 设置更真实的浏览器参数
            await page.set_extra_http_headers(self.headers)
            await page.set_viewport_size({"width": 1920, "height": 1080})
            
            # 高级反检测措施
            await page.evaluate('''() => {
                // 移除webdriver痕迹
                delete window.navigator.__proto__.webdriver;
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                
                // 修改浏览器指纹
                Object.defineProperty(navigator, 'plugins', {
                    get: () => [
                        {name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer', description: 'Portable Document Format'},
                        {name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai', description: 'Portable Document Format'},
                        {name: 'Native Client', filename: 'internal-nacl-plugin', description: 'Native Client Executable'}
                    ]
                });
                
                // 修改语言设置
                Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en', 'zh-CN'] });
                
                // 修改userAgentData
                if (navigator.userAgentData) {
                    Object.defineProperty(navigator.userAgentData, 'brands', {
                        get: () => [{brand: 'Google Chrome', version: '120'}, {brand: 'Not:A-Brand', version: '99'}]
                    });
                }
                
                // 增加屏幕信息
                Object.defineProperty(window, 'screen', {
                    get: () => {
                        return {
                            width: 1920,
                            height: 1080,
                            availWidth: 1920,
                            availHeight: 1040,
                            colorDepth: 24,
                            pixelDepth: 24,
                            orientation: {type: 'landscape-primary', angle: 0}
                        };
                    }
                });
                
                // 添加Chrome特定属性
                window.chrome = {
                    app: {isInstalled: false},
                    webstore: {},
                    runtime: {OnInstalledReason: {}, OnRestartRequiredReason: {}, PlatformOs: {}, PlatformArch: {}, PlatformNaclArch: {}, RequestUpdateCheckStatus: {}, lastError: null}
                };
            }''')
            
            try:
                logger.info(f"正在访问: {self.base_url}")
                
                # 导航到页面，使用更宽松的等待条件
                response = await page.goto(self.base_url, timeout=60000, wait_until="load")
                
                logger.info(f"响应状态码: {response.status if response else '无响应'}")
                
                # 检查是否需要处理验证码或其他验证
                if response and response.status == 401:
                    logger.warning("访问被拒绝，可能需要处理验证码或使用VPN/代理")
                    await browser.close()
                    return []
                
                # 等待页面加载
                await page.wait_for_load_state("domcontentloaded")
                await asyncio.sleep(3)
                
                # 处理cookie同意弹窗
                try:
                    await page.wait_for_selector("button[class*='cookie']", timeout=5000)
                    await page.click("button[class*='cookie']")
                    logger.info("已处理cookie同意弹窗")
                    await asyncio.sleep(2)
                except Exception as e:
                    logger.info(f"没有找到cookie弹窗: {e}")
                
                # 滚动页面以加载更多内容
                for _ in range(2):
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await asyncio.sleep(3)
                
                # 获取页面内容
                html_content = await page.content()
                soup = BeautifulSoup(html_content, "html.parser")
                
                logger.info(f"页面标题: {soup.title.string if soup.title else '无标题'}")
                
                # 尝试查找新闻元素
                news_items = []
                
                # 尝试不同的选择器
                selectors = [
                    ("article", {"class": "story-card"}),
                    ("div", {"class": "story-card"}),
                    ("article", {"data-testid": "StoryCard"}),
                    ("div", {"data-testid": "StoryCard"}),
                    ("div", {"class": "news-card"}),
                ]
                
                for tag, attrs in selectors:
                    items = soup.find_all(tag, attrs=attrs)
                    if items:
                        news_items = items
                        logger.info(f"使用选择器 {tag}{{class={attrs.get('class', '')}, data-testid={attrs.get('data-testid', '')}}} 找到 {len(items)} 条新闻")
                        break
                
                if not news_items:
                    logger.warning("没有找到新闻元素，尝试通用选择器")
                    # 尝试更通用的选择器
                    news_items = soup.find_all("article")
                    logger.info(f"找到 {len(news_items)} 个article元素")
                    
                    if not news_items:
                        news_items = soup.find_all("div", class_=lambda x: x and "story" in x.lower())
                        logger.info(f"找到 {len(news_items)} 个包含'story'的div元素")
                
                # 提取新闻信息
                news_list = []
                for item in news_items:
                    try:
                        # 查找链接
                        a_tag = item.find("a", href=True)
                        if not a_tag:
                            continue
                        
                        href = a_tag["href"]
                        if not href.startswith("http"):
                            href = "https://www.reuters.com" + href
                        
                        # 提取标题
                        title = ""
                        for tag in ["h1", "h2", "h3", "h4"]:
                            title_elem = item.find(tag)
                            if title_elem:
                                title = title_elem.get_text(strip=True)
                                break
                        
                        if not title:
                            title_elem = a_tag.find("span", class_=lambda x: x and "title" in x.lower())
                            if title_elem:
                                title = title_elem.get_text(strip=True)
                        
                        if not title:
                            continue
                        
                        # 提取时间
                        time = ""
                        time_elem = item.find("time")
                        if time_elem:
                            time = time_elem.get_text(strip=True)
                        else:
                            time_elem = item.find("span", class_=lambda x: x and ("time" in x.lower() or "date" in x.lower()))
                            if time_elem:
                                time = time_elem.get_text(strip=True)
                        
                        # 提取摘要
                        summary = ""
                        summary_elem = item.find("p")
                        if summary_elem:
                            summary = summary_elem.get_text(strip=True)
                        
                        if not summary:
                            summary_elem = item.find("div", class_=lambda x: x and "summary" in x.lower() or "description" in x.lower())
                            if summary_elem:
                                summary = summary_elem.get_text(strip=True)
                        
                        if title and href:
                            news_list.append({
                                "url": href,
                                "title": title,
                                "time": time,
                                "description": summary
                            })
                            
                            if len(news_list) >= max_return:
                                break
                        
                    except Exception as e:
                        logger.error(f"提取新闻失败: {e}")
                        continue
                
                logger.info(f"成功提取 {len(news_list)} 条新闻")
                await browser.close()
                return news_list
                
            except Exception as e:
                logger.error(f"获取新闻列表失败: {e}")
                import traceback
                traceback.print_exc()
                await browser.close()
                return []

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
                    title_element = soup.find("h1", class_="article-header__title")
                    if not title_element:
                        title_element = soup.find("h1")
                    if title_element:
                        title = title_element.get_text(strip=True)
                
                # 提取时间（如果列表中没有）
                time = news_info.get('time', '')
                if not time:
                    time_element = soup.find("span", class_="date-line__date")
                    if not time_element:
                        time_element = soup.find("time")
                    if time_element:
                        time = time_element.get_text(strip=True)
                
                # 提取描述（如果列表中没有）
                description = news_info.get('description', '')
                if not description:
                    # 尝试获取正文内容
                    article_content = soup.find("article", class_="article-body")
                    if article_content:
                        paragraphs = article_content.find_all("p")
                        meaningful_paragraphs = [
                            p.get_text(strip=True) for p in paragraphs 
                            if len(p.get_text(strip=True)) > 50
                        ]
                        if meaningful_paragraphs:
                            description = meaningful_paragraphs[0]
                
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
                logger.error(f"获取新闻内容失败 (URL: {url}): {e}")
                return {}
            finally:
                await browser.close()


# 测试代码
if __name__ == "__main__":
    crawler = ReutersCrawler()
    news = crawler.crawl_reuters_news()
    for item in news[:3]:
        print(f"标题: {item['title']}")
        print(f"时间: {item['time']}")
        print(f"描述: {item['description']}")
        print("---")