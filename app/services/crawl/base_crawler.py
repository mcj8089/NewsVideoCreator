import requests
import re
import json
import logging
from typing import List, Dict, Optional
from loguru import logger
from app.config import config
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

import sys
import asyncio

# 适配Windows asyncio事件循环（关键修复）
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

# 配置日志
logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

max_return = 8 # 最大返回条数

class BaseCrawler:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.8,en-US;q=0.5,en;q=0.3"
        }
        self.proxy_api_url = config.app.get("proxy_api_url", "")
        self.proxy = None
        
    def get_proxy(self) -> Optional[Dict[str, str]]:
        """
        从API获取代理IP
        """
        if not self.proxy_api_url:
            logger.warning("未配置代理API URL，将不使用代理")
            return None
            
        try:
            response = requests.get(self.proxy_api_url, timeout=10)
            if response.status_code == 200:
                proxy_data = response.json()
                # 假设API返回格式为 {"ip": "123.45.67.89", "port": "8080"}
                if "ip" in proxy_data and "port" in proxy_data:
                    proxy = {
                        "http": f"http://{proxy_data['ip']}:{proxy_data['port']}",
                        "https": f"http://{proxy_data['ip']}:{proxy_data['port']}"
                    }
                    logger.info(f"成功获取代理: {proxy_data['ip']}:{proxy_data['port']}")
                    self.proxy = proxy
                    return proxy
        except Exception as e:
            logger.error(f"获取代理失败: {e}")
        return None
    
    def clean_text(self, text: str) -> str:
        """
        清洗文本，去掉开头 | 之前的文字 和 末尾括号内的文字
        """
        if not text:
            return text
        
        # 去掉开头 | 之前的文字
        if '|' in text:
            text = text.split('|', 1)[-1].strip()
        
        # 去掉末尾括号内的文字（包括括号本身）
        # 匹配末尾的 (内容)、[内容]、（内容）、【内容】
        import re
        text = re.sub(r'\([^)]*\)$', '', text).strip()  # 去掉末尾的 (内容)
        text = re.sub(r'\[[^\]]*\]$', '', text).strip()  # 去掉末尾的 [内容]
        text = re.sub(r'\（[^\）]*\）$', '', text).strip()  # 去掉末尾的 （内容）
        text = re.sub(r'\【[^\】]*\】$', '', text).strip()  # 去掉末尾的 【内容】
        
        return text
    
    def parse_news(self, html_content: str) -> List[Dict[str, str]]:
        """
        解析HTML内容获取新闻
        """
        news_list = []
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # 尝试不同的新闻条目选择器
        news_selectors = [
            'div[class*="news"]',  # 匹配包含"news"的class
            'div.mdCard',           # 匹配class="mdCard"
            'div.ant-timeline-item-content'  # 匹配class="ant-timeline-item-content"
        ]
        
        found_news = False
        for selector in news_selectors:
            news_items = soup.select(selector)
            if len(news_items) > 0:
                logger.info(f"使用选择器 {selector} 找到 {len(news_items)} 条新闻")
                found_news = True
                
                for item in news_items[:30]:  # 只处理前30条新闻
                    try:
                        # 提取标题
                        title = ""
                        # 尝试不同的标题选择器
                        title_selectors = [
                            'h3',  # 直接是h3标签
                            'a',   # 链接标签
                            'div[class*="title"]',  # 包含"title"的class
                            'p[class*="title"]'     # 包含"title"的p标签
                        ]
                        
                        for title_selector in title_selectors:
                            title_element = item.select_one(title_selector)
                            if title_element:
                                title = title_element.get_text(strip=True)
                                if title:  # 如果提取到了标题，就停止尝试
                                    break
                        
                        if not title:  # 如果没有提取到标题，跳过这条新闻
                            continue
                        
                        # 提取时间
                        time = ""
                        # 尝试不同的时间选择器
                        time_selectors = [
                            'span[class*="time"]',  # 包含"time"的class
                            'div[class*="time"]',   # 包含"time"的class
                            'p[class*="time"]',     # 包含"time"的p标签
                            'span[class*="date"]',  # 包含"date"的class
                            'div[class*="date"]'    # 包含"date"的class
                        ]
                        
                        for time_selector in time_selectors:
                            time_element = item.select_one(time_selector)
                            if time_element:
                                time = time_element.get_text(strip=True)
                                if time:  # 如果提取到了时间，就停止尝试
                                    break
                        
                        # 提取描述
                        description = ""
                        # 尝试不同的描述选择器
                        desc_selectors = [
                            'div[class*="desc"]',  # 包含"desc"的class
                            'p[class*="desc"]',    # 包含"desc"的p标签
                            'div[class*="content"]',  # 包含"content"的class
                            'p[class*="content"]',    # 包含"content"的p标签
                            'div:not([class*="title"]):not([class*="time"])'
                        ]
                        
                        for desc_selector in desc_selectors:
                            desc_element = item.select_one(desc_selector)
                            if desc_element:
                                description = desc_element.get_text(strip=True)
                                if description and description != title:  # 确保不是标题的重复
                                    break
                        
                        if not description:  # 如果没有提取到描述，使用标题作为描述
                            description = title
                        
                        # 清洗文本
                        title = self.clean_text(title)
                        description = self.clean_text(description)
                        
                        # 添加到新闻列表
                        news_list.append({
                            "time": time,
                            "title": title,
                            "description": description
                        })
                        
                    except Exception as e:
                        logger.error(f"解析新闻项失败: {e}")
                        continue
        
        if not found_news:
            logger.warning("没有找到新闻条目")
        
        return news_list