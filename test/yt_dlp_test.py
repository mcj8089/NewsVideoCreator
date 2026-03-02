import yt_dlp
import os
import sys
import logging

# Add the root directory of the project to the system path to allow importing modules from the project
root_dir = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if root_dir not in sys.path:
    sys.path.append(root_dir)

from app.utils.proxy_manager import proxy_context, get_proxy_url
from app.config import config

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_yt_dlp_search():
    # 配置yt-dlp选项
    ydl_opts = {
        'format': '18',
        'verbose': True,  # 增加日志详细度
        'quiet': True,
        'no_warnings': True
    }

    proxy_config = config.proxy
    proxy_url = get_proxy_url(proxy_config)
    logger.info(f"生成的代理URL: {proxy_url}")
    
    try:
        # 使用代理上下文管理器
        with proxy_context(proxy_config):
            # 确认代理设置已应用
            logger.info(f"代理上下文内的环境变量: HTTPS_PROXY={os.environ.get('HTTPS_PROXY')}, HTTP_PROXY={os.environ.get('HTTP_PROXY')}")
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                # webpage_url='https://www.youtube.com/watch?v=DgvBjtjG_0M'
                webpage_url='https://www.youtube.com/watch?v=Jq89x7xGMm4'
                info_dict = ydl.extract_info(webpage_url, download=True)
                video_path = ydl.prepare_filename(info_dict)
                print(f'视频下载路径: {video_path}')

    except Exception as e:
        logger.error(f'搜索出错：{e}', exc_info=True)
        print(f'搜索出错：{e}')

if __name__ == '__main__':
    test_yt_dlp_search()