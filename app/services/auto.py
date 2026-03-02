import logging
import datetime
import json
import random
from typing import List, Dict, Optional

from app.services.crawl.news_crawler import NewsCrawler
from app.services.llm import generate_event_tags_terms, generate_script
from app.services.task import start
from app.models.schema import VideoParams
from app.config import config
from app.utils import utils

# 配置日志
logger = logging.getLogger(__name__)

class AutoVideoGenerator:
    """
    自动视频生成器
    一次性执行任务
    功能：
    1. 按时间生成video_subject
    2. 调用环球网采集文案
    3. 使用doubao调用LLM获取关键词
    4. 生成视频
    5. 返回视频路径
    """
    
    def __init__(self):
        """
        初始化自动视频生成器
        """
        self.news_crawler = NewsCrawler()
        
    def _generate_video_subject(self) -> str:
        """
        按时间生成视频主题
        
        Returns:
            str: 视频主题
        """
        now = datetime.datetime.now()
        hour = now.hour
        
        # 根据当前时间选择不同的前缀
        if hour < 6:
            time_prefix = "凌晨"
        elif hour < 10:
            time_prefix = "上午"
        elif hour < 14:
            time_prefix = "中午"
        elif hour < 17:
            time_prefix = "下午"
        else:
            time_prefix = "夜间"
        
        return f"{now.strftime('%Y年%m月%d日')}{time_prefix}\n全球热点"
    
    def _crawl_huanqiu_news(self) -> List[Dict[str, str]]:
        """
        调用环球网采集文案
        
        Returns:
            List[Dict[str, str]]: 新闻列表
        """
        try:
            # 从澎湃国际、澎湃新闻、环球网、北京日报四个中随机选择一个
            news_sources = ["澎湃国际", "澎湃新闻", "环球网", "北京日报"]
            random_news_source = random.choice(news_sources)
            news_list = self.news_crawler.crawl_news(random_news_source)
            logger.info(f"成功采集{random_news_source}新闻 {len(news_list)} 条")
            return news_list
        except Exception as e:
            logger.error(f"采集环球网新闻失败: {e}")
            return []
    
    def _generate_video_script(self, video_subject: str) -> str:
        """
        生成视频脚本
        
        Args:
            video_subject: 视频主题
            
        Returns:
            str: 视频脚本
        """
        try:
            script = generate_script(video_subject, paragraph_number=3)
            logger.info(f"成功生成视频脚本")

            return script
        except Exception as e:
            logger.error(f"生成视频脚本失败: {e}")
            return ""
    
    def _generate_keywords(self, video_subject: str, video_script: str) -> dict:
        """
        使用doubao调用LLM获取关键词
        
        Args:
            video_subject: 视频主题
            video_script: 视频脚本
            
        Returns:
            dict: 包含事件和关键词的字典
        """
        try:
            result = generate_event_tags_terms(video_subject, video_script, amount=10)
            logger.info(f"成功生成关键词: {result}")

            return json.loads(result) if isinstance(result, str) else result
        except Exception as e:
            logger.error(f"生成关键词失败: {e}")
            return {"entries": []}
    
    def _create_video_params(self, video_subject: str, video_script: str, keywords_data: dict) -> VideoParams:
        """
        创建视频参数
        
        Args:
            video_subject: 视频主题
            video_script: 视频脚本
            keywords_data: 关键词数据
            
        Returns:
            VideoParams: 视频参数对象
        """
        # 默认参数配置
        default_params = {
            "video_subject": video_subject,
            "video_script": video_script,
            "video_terms": None,
            "video_tags": None,
            "video_event": None,
            "video_entries": keywords_data.get("entries", []),
            "video_aspect": "9:16",
            "video_concat_mode": "sequential",
            "video_transition_mode": "Shuffle", # Shuffle为随机切换
            "video_clip_duration": 4,
            "video_count": 1,
            "video_source": "local_index",
            "video_materials": None,
            "custom_audio_file": None,
            "slice_count": 0,
            "video_language": "",
            "voice_name": "zh-CN-YunjianNeural-Male",
            "voice_volume": 1.0,
            "voice_rate": 1.4,
            "bgm_type": "random",
            "bgm_file": "",
            "bgm_volume": 0.2,
            "subtitle_enabled": True,
            "subtitle_position": "custom",
            "custom_position": 72.0,
            "font_name": "STHeitiMedium.ttc",
            "text_fore_color": "#131311",
            "text_background_color": True,
            "font_size": 60,
            "line_height_factor": 1.4,
            "stroke_color": "#000000",
            "stroke_width": 1.5,
            "n_threads": 8,
            "paragraph_number": 1,
            "title_color": "#F9FF35",
            "title_font_size": 110,
            "fetch_method": "random",
            "title_line_height_factor": 1.4,
            "title_duration_adjustment": 0.5,
            "background_blur": 0.5,
            "title_top_margin": 0.2,
            "background_type": "custom_image",
            "background_file": "storage\\temp\\backgrounds\\background.jpeg"
        }
        
        return VideoParams(**default_params)
    
    def _generate_video(self, params: VideoParams) -> Optional[str]:
        """
        生成视频
        
        Args:
            params: 视频参数
            
        Returns:
            Optional[str]: 生成的视频路径，失败返回None
        """
        try:
            # 生成唯一的任务ID
            task_id = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
            
            logger.info(f"开始生成视频，任务ID: {task_id}")
            
            # 调用视频生成服务
            result = start(task_id=task_id, params=params)
            
            if result:
                # 处理字典类型的返回值
                if isinstance(result, dict) and 'videos' in result and result['videos']:
                    video_path = result['videos'][0]
                    logger.info(f"视频生成成功，路径: {video_path}")
                    return video_path
                # 处理对象类型的返回值
                elif hasattr(result, 'videos') and result.videos:
                    video_path = result.videos[0]
                    logger.info(f"视频生成成功，路径: {video_path}")
                    return video_path
                else:
                    logger.error(f"视频生成失败，结果格式不正确: {result}")
                    return None
            else:
                logger.error(f"视频生成失败，结果: {result}")
                return None
        except Exception as e:
            logger.error(f"视频生成异常: {e}")
            return None
    
    def _run_once(self) -> Optional[str]:
        """
        执行一次视频生成流程
        
        Returns:
            Optional[str]: 生成的视频路径，失败返回None
        """
        try:
            logger.info("=" * 50)
            logger.info("开始执行自动视频生成任务")
            
            # 1. 生成视频主题
            video_subject = self._generate_video_subject()
            logger.info(f"生成视频主题: {video_subject}")
            
            # 2. 采集环球网新闻
            news_list = self._crawl_huanqiu_news()
            if not news_list:
                logger.error("没有采集到新闻，跳过本次任务")
                return None

            # 将新闻整理成带数字序号的条目
            news_content = ""
            for i, news in enumerate(news_list[:30], 1):  # 只显示前30条
                time = news.get("time", "")
                title = news.get("title", "")
                description = news.get("description", "")
                # 构造条目内容
                # news_entry = f"{i}. {time}\n"
                # news_entry += f"{title}\n"
                news_entry = f"第{i}条. {title}\n"
                news_entry += f"{description}\n\n"
                news_content += news_entry

            video_script = news_content
            logger.info(f"从采集的新闻生成视频脚本: {video_script}")

            # 3. 生成视频脚本（注释掉生成模式）
            # video_script = self._generate_video_script(video_subject)
            # if not video_script:
            #     logger.error("生成视频脚本失败，跳过本次任务")
            #     return None
            #
            # logger.info(f"视频脚本: {video_script}")

            # video_script = "亚太经合组织（APEC）第一次高官会及相关会议在广州市举行，来自各成员经济体共1400余名代表与会。"
            
            # 4. 生成关键词
            keywords_data = self._generate_keywords(video_subject, video_script)
            if not keywords_data.get("entries"):
                logger.error("生成关键词失败，跳过本次任务")
                return None
            
            # 5. 创建视频参数
            params = self._create_video_params(video_subject, video_script, keywords_data)
            
            # 6. 生成视频
            video_path = self._generate_video(params)
            
            if video_path:
                logger.info(f"自动视频生成任务完成，视频路径: {video_path}")
                logger.info("=" * 50)
                return video_path
            else:
                logger.error("自动视频生成任务失败")
                logger.info("=" * 50)
                return None
                
        except Exception as e:
            logger.error(f"自动视频生成任务异常: {e}")
            logger.info("=" * 50)
            return None
    
    def run(self) -> Optional[str]:
        """
        执行一次性视频生成任务
        
        Returns:
            Optional[str]: 生成的视频路径，失败返回None
        """
        logger.info("执行一次性视频生成任务")
        try:
            return self._run_once()
        finally:
            # 清空app/temp目录下的临时文件
            self._cleanup_temp_files()
    
    def _cleanup_temp_files(self) -> None:
        """
        清空app/temp目录下的临时文件
        """
        import os
        import shutil
        
        temp_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "app", "temp")
        
        if os.path.exists(temp_dir):
            try:
                for item in os.listdir(temp_dir):
                    item_path = os.path.join(temp_dir, item)
                    if os.path.isfile(item_path):
                        os.remove(item_path)
                        # logger.info(f"删除临时文件: {item_path}")
                    elif os.path.isdir(item_path):
                        shutil.rmtree(item_path)
                        # logger.info(f"删除临时目录: {item_path}")
                logger.info("临时文件清理完成")
            except Exception as e:
                logger.error(f"清理临时文件失败: {e}")
        else:
            logger.warning(f"临时目录不存在: {temp_dir}")


if __name__ == "__main__":
    # 示例用法
    generator = AutoVideoGenerator()
    result = generator.run()
    print(f"视频生成结果: {result}")