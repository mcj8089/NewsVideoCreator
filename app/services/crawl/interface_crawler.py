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

class InterfaceCrawler(BaseCrawler):
    def __init__(self):
        super().__init__(base_url="https://www.jiemian.com/lists/1325kb.html")
        # 设置Referer
        self.headers["Referer"] = "https://www.jiemian.com/"
    
    def parse_news(self, html_content: str) -> List[Dict[str, str]]:
        """
        解析界面新闻的HTML内容
        """
        import re
        from bs4 import BeautifulSoup
        
        news_list = []
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # 找到所有新闻内容块
        content_blocks = soup.find_all('div', class_='columns-right-center__newsflash-content')
        logger.info(f"找到 {len(content_blocks)} 个新闻内容块")
        
        # 尝试从页面中提取日期信息
        date_str = ""
        
        # 方法1: 从时间节点中提取（例如"1月23日"）
        all_text = soup.get_text()
        # 匹配中文日期格式，如"1月23日"（可能显示为乱码"1鏈�23鏃チ"）
        date_match = re.search(r'(\d+)[鏈�月](\d+)[鏃チ日]', all_text)
        if date_match:
            month = date_match.group(1).zfill(2)
            day = date_match.group(2).zfill(2)
            # 使用当前年份
            import datetime
            year = str(datetime.datetime.now().year)
            date_str = f"{year}-{month}-{day}"
        
        # 方法2: 如果方法1失败，使用当前日期
        if not date_str:
            import datetime
            date_str = datetime.datetime.now().strftime("%Y-%m-%d")
        
        logger.info(f"使用的日期: {date_str}")
        
        # 从整个页面提取所有时间（如"21:36"）
        all_times = re.findall(r'(\d{1,2}):(\d{2})', all_text)
        # 转换为时间字符串列表
        time_list = [f"{hour}:{minute}" for hour, minute in all_times]
        logger.info(f"从页面中提取到 {len(time_list)} 个时间")
        
        # 过滤掉不是新闻的内容块（如标题块）
        actual_news_blocks = []
        for block in content_blocks:
            h4_tag = block.find('h4')
            if h4_tag and h4_tag.get_text(strip=True) == '24小时滚动快报':
                logger.info("跳过'24小时滚动快报'标题块")
                continue
            actual_news_blocks.append(block)
        
        logger.info(f"实际新闻块数量: {len(actual_news_blocks)}")
        
        # 遍历新闻块，按顺序分配时间
        for i, block in enumerate(actual_news_blocks):
            try:
                # 按顺序获取时间，如果没有足够的时间，只显示日期
                time_str = time_list[i] if i < len(time_list) else ""
                
                # 组合日期和时间
                full_time = f"{date_str} {time_str}" if time_str else date_str
                
                # 获取标题
                title = ""
                h4_tag = block.find('h4')
                if h4_tag:
                    title = h4_tag.get_text(strip=True)
                
                # 获取描述（新闻内容）
                desc_element = block.find('div', class_='columns-right-center__newsflash-content__summary')
                description = desc_element.get_text(strip=True) if desc_element else ""
                # 去除末尾的括号内容，如“（新华社）”或"(新华社)"
                if description:
                    description = re.sub(r'[\(\（][^\)\）]*[\)\）]$', '', description).strip()
                
                # 如果没有标题，从描述中提取
                if not title and description:
                    title = description[:50] + "..." if len(description) > 50 else description
                
                # 如果标题或描述都没有，跳过这条新闻
                if not title and not description:
                    continue
                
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
                logger.error(f"解析界面新闻项失败: {e}")
                continue
        
        return news_list

    def crawl_interface_news(self) -> List[Dict[str, str]]:
        """
        爬取界面新闻页面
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
                    page.wait_for_selector('div.columns-right-center__newsflash-content', timeout=10000)
                    logger.info("成功等待到界面新闻元素出现")
                except Exception as e:
                    logger.warning(f"等待界面新闻元素超时: {e}")
                
                # 获取渲染后的页面内容
                html_content = page.content()
                
                # 关闭浏览器
                browser.close()
            
            # 解析HTML内容获取新闻
            news_list = self.parse_news(html_content)
            
            logger.info(f"成功爬取界面新闻 {len(news_list)} 条")
            return news_list
            
        except Exception as e:
            logger.error(f"界面新闻爬取失败: {e}")
            import traceback
            traceback.print_exc()
            return []


if __name__ == "__main__":
    """调试主函数"""
    print("=== 调试 InterfaceCrawler ===")
    try:
        crawler = InterfaceCrawler()
        print("初始化成功")
        
        print("\n开始采集界面新闻...")
        news = crawler.crawl_interface_news()
        
        print(f"\n采集完成，共获取 {len(news)} 条新闻：")
        for i, item in enumerate(news[:5]):  # 显示前5条
            print(f"{i+1}. {item['time']} - {item['title']}")
            if 'description' in item and item['description']:
                print(f"   {item['description']}")
            print()
        
    except Exception as e:
        print(f"发生错误：{e}")
        import traceback
        traceback.print_exc()