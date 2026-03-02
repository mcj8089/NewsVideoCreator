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

class ThePaperCrawler(BaseCrawler):
    def __init__(self):
        super().__init__(base_url="https://www.thepaper.cn/expressNews")
        # 设置Referer
        self.headers["Referer"] = "https://www.thepaper.cn/"
    
    def crawl_express_news(self) -> List[Dict[str, str]]:
        """
        爬取澎湃新闻快讯页面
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
                # 1. 等待网络空闲
                page.wait_for_load_state("networkidle")
                
                # 2. 额外等待一段时间，确保JavaScript有足够时间执行
                page.wait_for_timeout(2000)  # 等待2秒
                
                # 3. 尝试等待特定的新闻元素出现，确保页面结构已加载
                try:
                    # 等待新闻列表容器出现
                    page.wait_for_selector('div[class*="news"], div.mdCard, div.ant-timeline-item-content', timeout=10000)
                    logger.info("成功等待到新闻元素出现")
                except Exception as e:
                    logger.warning(f"等待新闻元素超时: {e}")
                
                # 获取渲染后的页面内容
                html_content = page.content()
                
                # 尝试直接从JavaScript上下文中提取新闻数据
                try:
                    # 等待更长时间确保所有JavaScript都已执行完成
                    page.wait_for_timeout(5000)
                    
                    logger.info("尝试直接从页面JavaScript中提取新闻数据")
                    
                    # 尝试从window.__NUXT__对象中提取新闻数据
                    news_data = page.evaluate(r'''() => {
                        // 首先尝试直接访问window.__NUXT__对象
                        if (window.__NUXT__) {
                            const nuxt = window.__NUXT__;
                            
                            // 检查不同可能的新闻数据位置
                            if (nuxt.state && nuxt.state.timeline) {
                                const timeline = nuxt.state.timeline;
                                
                                // 检查data字段（实际存储新闻数据的位置）
                                if (Array.isArray(timeline.data) && timeline.data.length > 0) {
                                    return timeline.data;
                                }
                                
                                // 检查list字段（备选）
                                if (Array.isArray(timeline.list) && timeline.list.length > 0) {
                                    return timeline.list;
                                }
                                
                                // 检查news字段（备选）
                                if (Array.isArray(timeline.news) && timeline.news.length > 0) {
                                    return timeline.news;
                                }
                            }
                        }
                        
                        // 如果直接访问失败，尝试从script标签中提取
                        const scripts = document.querySelectorAll('script');
                        for (const script of scripts) {
                            const content = script.textContent;
                            if (!content) continue;
                            
                            // 寻找包含window.__NUXT__的脚本
                            if (content.includes('window.__NUXT__')) {
                                try {
                                    // 提取NUXT数据
                                    const nuxtStart = content.indexOf('window.__NUXT__ = ');
                                    if (nuxtStart !== -1) {
                                        let nuxtText = content.substring(nuxtStart + 17);
                                        
                                        // 寻找NUXT数据的结束位置
                                        let braceCount = 0;
                                        let quoteCount = 0;
                                        let inString = false;
                                        let escapeNext = false;
                                        
                                        for (let i = 0; i < nuxtText.length; i++) {
                                            const char = nuxtText[i];
                                            
                                            if (escapeNext) {
                                                escapeNext = false;
                                                continue;
                                            }
                                            
                                            if (char === '\\') {
                                                escapeNext = true;
                                                continue;
                                            }
                                            
                                            if (char === '"') {
                                                inString = !inString;
                                                continue;
                                            }
                                            
                                            if (inString) continue;
                                            
                                            if (char === '{') {
                                                braceCount++;
                                            } else if (char === '}') {
                                                braceCount--;
                                                
                                                if (braceCount === 0) {
                                                    // 找到了完整的NUXT对象
                                                    const nuxtJson = nuxtText.substring(0, i + 1);
                                                    const nuxtData = JSON.parse(nuxtJson);
                                                    
                                                    // 从NUXT数据中提取新闻
                                                    if (nuxtData.state && nuxtData.state.timeline) {
                                                        const timeline = nuxtData.state.timeline;
                                                        
                                                        // 检查data字段（实际存储新闻数据的位置）
                                                        if (Array.isArray(timeline.data)) {
                                                            return timeline.data;
                                                        }
                                                        
                                                        if (Array.isArray(timeline.list)) {
                                                            return timeline.list;
                                                        }
                                                        
                                                        if (Array.isArray(timeline.news)) {
                                                            return timeline.news;
                                                        }
                                                    }
                                                    break;
                                                }
                                            }
                                        }
                                    }
                                } catch (e) {
                                    // 忽略解析错误
                                }
                            }
                        }
                        
                        return [];
                    }''')
                    
                    logger.info(f"从JavaScript中提取到 {len(news_data)} 条新闻数据")
                    
                    if news_data:
                        # 关闭浏览器
                        browser.close()
                        
                        return self.parse_json_news(news_data)
                        
                except Exception as e:
                    logger.error(f"从JavaScript上下文提取新闻数据失败: {e}")
                    import traceback
                    traceback.print_exc()
                
                # 获取所有script标签内容用于调试，但不保存到文件
                try:
                    scripts = page.evaluate('''() => {
                        return Array.from(document.querySelectorAll('script')).map(script => script.textContent);
                    }''')
                    logger.info(f"获取到 {len(scripts)} 个script标签内容")
                except Exception as e:
                    logger.error(f"获取script标签内容失败: {e}")
                
                # 关闭浏览器
                browser.close()
            
            # 解析HTML内容获取新闻
            news_list = self.parse_news(html_content)
            
            logger.info(f"成功爬取 {len(news_list)} 条新闻")
            return news_list
            
        except Exception as e:
            logger.error(f"爬取失败: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def parse_news(self, html_content: str) -> List[Dict[str, str]]:
        """
        解析HTML内容获取澎湃新闻快讯
        """
        from bs4 import BeautifulSoup
        import re
        
        soup = BeautifulSoup(html_content, 'html.parser')
        news_list = []
        
        # 先获取当前日期信息（年、月、日）
        current_date = {}
        date_elements = soup.select('div.date__MuAmj.shadow__KMPq0')
        if date_elements:
            date_parts = date_elements[0].find_all('p', class_='font_dina')
            if len(date_parts) >= 2:
                # 格式：2026.01 和 23
                current_date['year'] = date_parts[0].get_text(strip=True).split('.')[0]
                current_date['month'] = date_parts[0].get_text(strip=True).split('.')[1]
                current_date['day'] = date_parts[1].get_text(strip=True)
        
        # 获取所有新闻内容元素
        news_items = soup.select('div.ant-timeline-item-content')
        logger.info(f"使用选择器 div.ant-timeline-item-content 找到 {len(news_items)} 条新闻")
        
        # 处理每条新闻
        for i, item in enumerate(news_items[:30]):  # 只处理前30条新闻
            try:
                # 提取时间
                time_element = item.find('p', class_='time__H7mgY')
                time_str = time_element.get_text(strip=True) if time_element else ''
                
                # 构建完整时间字符串
                news_time = ''
                if time_str and current_date:
                    # 时间格式：20:29
                    news_time = f"{current_date['year']}-{current_date['month']}-{current_date['day']} {time_str}:00"
                
                # 提取标题
                title_element = item.find('h2', class_='title__boEY3')
                title = title_element.get_text(strip=True) if title_element else ''
                
                # 提取描述
                desc_element = item.find('div', class_='desc__xlcOl')
                description = desc_element.get_text(strip=True) if desc_element else ''
                
                # 清洗文本
                title = self.clean_text(title)
                description = self.clean_text(description)
                
                # 检查是否有有效内容
                if not title:
                    logger.warning(f"第 {i+1} 条新闻没有标题，跳过")
                    continue
                
                # 添加到新闻列表
                news_list.append({
                    "time": news_time,
                    "title": title,
                    "description": description
                })

                # 只获取前10条
                if len(news_list) >= max_return:
                    break

            except Exception as e:
                logger.error(f"解析第 {i+1} 条新闻失败: {e}")
                import traceback
                traceback.print_exc()
        
        # 过滤重复的新闻
        filtered_news = []
        seen_titles = set()
        
        for news in news_list:
            if news["title"] not in seen_titles:
                seen_titles.add(news["title"])
                filtered_news.append(news)
        
        return filtered_news
    
    def parse_json_news(self, news_data: List[Dict]) -> List[Dict[str, str]]:
        """
        解析从JSON中提取的新闻数据
        """
        news_list = []
        
        logger.info(f"开始解析JSON新闻数据，共 {len(news_data)} 条")
        
        for i, item in enumerate(news_data[:30]):  # 只处理前30条新闻
            if not isinstance(item, dict):
                logger.warning(f"第 {i+1} 条新闻不是字典类型，跳过")
                continue
            
            logger.info(f"开始解析新闻项，完整结构: {item}")
            
            # 提取时间，处理多种时间字段变体
            news_time = ""
            
            # 优先处理dateInfo字段（这是澎湃新闻实际使用的日期信息字段）
            if "dateInfo" in item and isinstance(item["dateInfo"], dict):
                date_info = item["dateInfo"]
                if all(k in date_info for k in ["year", "month", "day"]):
                    try:
                        # 构建时间字符串
                        hour = date_info.get("hour", 0)
                        minute = date_info.get("minute", 0)
                        second = date_info.get("second", 0)
                        
                        news_time = f"{date_info['year']}-{str(date_info['month']).zfill(2)}-{str(date_info['day']).zfill(2)} {str(hour).zfill(2)}:{str(minute).zfill(2)}:{str(second).zfill(2)}"
                        logger.info(f"从dateInfo提取时间: {news_time}")
                    except Exception as e:
                        logger.error(f"解析dateInfo失败: {e}")
            
            # 如果dateInfo解析失败，尝试其他时间字段
            if not news_time:
                # 尝试解析time字段
                if "time" in item:
                    news_time = item["time"]
                    logger.info(f"从time字段提取时间: {news_time}")
                # 尝试解析publishTime字段
                elif "publishTime" in item:
                    news_time = item["publishTime"]
                    logger.info(f"从publishTime字段提取时间: {news_time}")
            
            # 提取标题，处理多种标题字段变体
            title = ""
            
            # 尝试title字段
            if "title" in item:
                title = item["title"]
            # 尝试subject字段
            elif "subject" in item:
                title = item["subject"]
            # 尝试titleHtml字段
            elif "titleHtml" in item:
                title = item["titleHtml"]
            
            title = title.strip() if title else ""
            
            # 提取描述，处理多种描述字段变体
            description = ""
            
            # 尝试summary字段
            if "summary" in item:
                description = item["summary"]
            # 尝试content字段
            elif "content" in item:
                description = item["content"]
            # 尝试text字段
            elif "text" in item:
                description = item["text"]
            # 尝试html字段
            elif "html" in item:
                description = item["html"]
            
            description = description.strip() if description else ""
            
            # 如果没有描述，使用标题作为描述
            if not description:
                description = title
            
            # 清洗文本
            title = self.clean_text(title)
            description = self.clean_text(description)
            
            # 检查是否有有效内容
            if not title:
                logger.warning(f"第 {i+1} 条新闻没有标题，跳过")
                continue
            
            # 添加到新闻列表
            news_list.append({
                "time": news_time,
                "title": title,
                "description": description
            })
            
            logger.info(f"成功解析第 {i+1} 条新闻: {title}")
        
        # 过滤重复的新闻
        filtered_news = []
        seen_titles = set()
        
        for news in news_list:
            if news["title"] not in seen_titles:
                seen_titles.add(news["title"])
                filtered_news.append(news)
        
        logger.info(f"最终提取到 {len(filtered_news)} 条新闻")
        return filtered_news


if __name__ == "__main__":
    """调试主函数"""
    print("=== 调试 ThePaperCrawler ===")
    try:
        crawler = ThePaperCrawler()
        print("初始化成功")
        
        print("\n开始采集澎湃新闻快讯...")
        news = crawler.crawl_express_news()
        
        print(f"\n采集完成，共获取 {len(news)} 条新闻：")
        for i, item in enumerate(news):  # 显示前5条
            print(f"{i+1}. {item['time']} - {item['title']}")
            if 'description' in item and item['description']:
                print(f"   {item['description']}")
            print()
        
    except Exception as e:
        print(f"发生错误：{e}")
        import traceback
        traceback.print_exc()