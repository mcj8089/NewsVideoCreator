import json
import logging
from typing import List, Dict

from .thepaper_crawler import ThePaperCrawler
from .interface_crawler import InterfaceCrawler
from .sina_crawler import SinaCrawler
from .sohu_crawler import SohuCrawler
from .nbd_crawler import NBDCrawler
from .bjd_crawler import BJD_Crawler
from .thepaper_international_crawler import ThePaperInternationalCrawler
from .huanqiu_crawler import HuanQiu_Crawler
from .reuters_crawler import ReutersCrawler

# 配置日志
logger = logging.getLogger(__name__)

class NewsCrawler:
    def __init__(self):
        # 初始化所有新闻源的采集器
        self.crawlers = {
            "环球网": HuanQiu_Crawler(),
            "路透社": ReutersCrawler(),
            "新浪财经": SinaCrawler(),
            "澎湃新闻": ThePaperCrawler(),
            "澎湃国际": ThePaperInternationalCrawler(),
            "界面新闻": InterfaceCrawler(),
            "搜狐财经": SohuCrawler(),
            "NBD每经网": NBDCrawler(),
            "北京日报": BJD_Crawler()
        }
    
    def crawl_news(self, news_source: str) -> List[Dict[str, str]]:
        """
        根据新闻源名称调用对应的采集方法
        
        Args:
            news_source: 新闻源名称，必须是self.crawlers中的键
            
        Returns:
            新闻列表，格式为 [{"time": "2023-06-15 14:30", "title": "新闻标题", "description": "新闻描述"}]
        """
        logger.info(f"开始采集新闻源: {news_source}")
        
        # 检查新闻源是否支持
        if news_source not in self.crawlers:
            logger.error(f"不支持的新闻源: {news_source}")
            return []
        
        try:
            # 根据新闻源调用对应的采集方法
            crawler = self.crawlers[news_source]
            crawl_result = []
            
            if news_source == "澎湃新闻":
                crawl_result = crawler.crawl_express_news()
            elif news_source == "界面新闻":
                crawl_result = crawler.crawl_interface_news()
            elif news_source == "新浪财经":
                crawl_result = crawler.crawl_sina_finance()
            elif news_source == "搜狐财经":
                crawl_result = crawler.crawl_sohu_finance()
            elif news_source == "NBD每经网":
                crawl_result = crawler.crawl_nbd_news()
            elif news_source == "北京日报":
                crawl_result = crawler.crawl_bjd_news()
            elif news_source == "澎湃国际":
                crawl_result = crawler.crawl_international_news()
            elif news_source == "环球网":
                crawl_result = crawler.crawl_huanqiu_news()
            elif news_source == "路透社":
                crawl_result = crawler.crawl_reuters_news()
            else:
                logger.error(f"未实现的采集方法: {news_source}")

            # return crawl_result

            # 此处调用LLM对新闻进行筛选
            try:
                from app.services import llm

                # 为整个视频生成关键词和事件
                prompt = f"将输入信息整理出4条通俗易懂的新闻语言。\n\n"
                prompt += f"输入信息:\n"
                prompt += f"- {crawl_result}\n\n"
                prompt += "返回格式要为完整JSON，格式为:[{title,description}, {title,description}]\n"

                logger.info(f"生成的提示词: {prompt}")

                # 提取关键词
                response = llm._generate_response(prompt)
                if response is not None:
                    response = response.strip()
                    logger.info(f"完整整理成功: {response}")

                    # 此处对response进行处理，将其转换为列表
                    try:
                        # 尝试直接解析JSON格式的响应
                        news_list = json.loads(response)
                        logger.info(f"成功解析为列表，共{len(news_list)}条新闻")
                        
                        # 验证解析结果的格式
                        if isinstance(news_list, list):
                            # 对列表中的每个新闻项进行基本验证
                            for i, news_item in enumerate(news_list):
                                if not isinstance(news_item, dict):
                                    logger.warning(f"第{i+1}条新闻格式不正确，应为字典类型")
                                    continue
                                    
                                # 检查必要的字段
                                required_fields = ['title', 'description', 'time']
                                for field in required_fields:
                                    if field not in news_item:
                                        logger.warning(f"第{i+1}条新闻缺少必要字段: {field}")
                                        
                            # 返回处理后的新闻列表
                            return news_list
                        else:
                            logger.error(f"解析结果不是列表类型: {type(news_list)}")
                            
                    except json.JSONDecodeError as e:
                        logger.error(f"JSON解析失败: {e}")
                        logger.info(f"原始响应: {response}")
                        
                        # 尝试处理可能的格式问题
                        try:
                            # 移除可能的前后引号和空格
                            cleaned_response = response.strip().strip('"').strip("'")
                            
                            # 处理可能的转义字符问题
                            import re
                            cleaned_response = re.sub(r'\\n', '', cleaned_response)  # 移除换行符
                            cleaned_response = re.sub(r'\\"', '"', cleaned_response)  # 修复转义的引号
                            
                            # 再次尝试解析
                            news_list = json.loads(cleaned_response)
                            logger.info(f"清理后解析成功，共{len(news_list)}条新闻")
                            return news_list
                        except Exception as e2:
                            logger.error(f"清理后解析仍然失败: {e2}")
                            
                    except Exception as e:
                        logger.error(f"处理响应失败: {e}")
                        
                    # 如果解析失败，返回空列表
                    return []


            except Exception as e:
                logger.error(f"完整视频关键词提取失败: {e}")
                import traceback
                traceback.print_exc()

        except Exception as e:
            logger.error(f"采集 {news_source} 失败: {e}")
            import traceback
            traceback.print_exc()
            return []