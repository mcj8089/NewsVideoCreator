import os
import sys
import logging
import time
import tempfile

# Add the root directory of the project to the system path
global_logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Add the root directory of the project to the system path to allow importing modules from the project
root_dir = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if root_dir not in sys.path:
    sys.path.append(root_dir)

from app.config import config
from app.utils.proxy_manager import proxy_context

# 测试视频URL
test_url = 'https://www.youtube.com/watch?v=P-t2AMQphMo'

def reliable_video_download(url, output_dir=None, proxy_enabled=True, max_attempts=3):
    """可靠的视频下载函数，结合多种策略
    
    Args:
        url (str): 视频URL
        output_dir (str): 输出目录，默认为当前目录
        proxy_enabled (bool): 是否启用代理
        max_attempts (int): 最大尝试次数
        
    Returns:
        str: 下载成功的文件路径，失败则返回None
    """
    logger = logging.getLogger('reliable_download')
    
    try:
        import yt_dlp
    except ImportError:
        logger.error("yt_dlp库未安装，请使用 'pip install yt-dlp' 安装")
        return None
    
    if output_dir is None:
        output_dir = os.getcwd()
    
    # 确保输出目录存在
    os.makedirs(output_dir, exist_ok=True)
    
    # 基础配置
    base_ydl_opts = {
        'quiet': False,
        'no_warnings': False,
        'retries': 5,
        'fragment_retries': 10,
        'skip_unavailable_fragments': True,
        'ignore_errors': True,
        'timeout': 60,
        'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'referer': 'https://www.youtube.com/',
        'no_check_certificate': True,
        'outtmpl': os.path.join(output_dir, '%(title)s.%(ext)s'),
    }
    
    # 可用的格式列表，从简单到复杂
    format_list = [
        '18',  # 360p MP4 (最可靠)
        '22',  # 720p MP4
        '135+140',  # 480p视频 + AAC音频
        '136+140',  # 720p视频 + AAC音频
        'best[ext=mp4]/best',  # 最佳MP4格式
    ]
    
    attempt = 0
    while attempt < max_attempts:
        attempt += 1
        logger.info(f"\n尝试下载 {attempt}/{max_attempts}")
        
        # 尝试不同的格式
        for format_id in format_list:
            try:
                logger.info(f"尝试使用格式: {format_id}")
                
                # 复制基础配置并更新格式
                ydl_opts = base_ydl_opts.copy()
                ydl_opts['format'] = format_id
                
                # 处理代理设置
                proxy_config = config.proxy.copy() if proxy_enabled else {'enabled': False}
                
                with proxy_context(proxy_config):
                    current_proxy = os.environ.get('HTTPS_PROXY')
                    logger.info(f"当前代理: {'已启用' if current_proxy else '未启用'}")
                    
                    try:
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            info_dict = ydl.extract_info(url, download=True)
                            video_path = ydl.prepare_filename(info_dict)
                            
                            # 检查文件是否有效
                            if os.path.exists(video_path) and os.path.getsize(video_path) > 0:
                                file_size = os.path.getsize(video_path)
                                logger.info(f"✅ 下载成功!")
                                logger.info(f"  文件路径: {video_path}")
                                logger.info(f"  文件大小: {file_size / (1024*1024):.2f} MB")
                                logger.info(f"  视频标题: {info_dict.get('title')}")
                                logger.info(f"  格式: {format_id}")
                                return video_path
                            else:
                                logger.warning(f"❌ 下载的文件为空或不存在")
                                if os.path.exists(video_path):
                                    os.remove(video_path)
                    
                    except Exception as e:
                        logger.error(f"下载出错: {e}")
                        continue
                
            except Exception as e:
                logger.error(f"使用格式 {format_id} 出错: {e}")
                continue
        
        # 尝试关闭代理
        if proxy_enabled:
            logger.info(f"\n尝试 {attempt} 失败，下一次尝试将 {'切换代理' if attempt < max_attempts-1 else '关闭代理'}")
        
        # 休息一段时间再重试
        time.sleep(3)
    
    # 如果所有尝试都失败，尝试使用无代理模式作为最后的手段
    if proxy_enabled:
        logger.info("\n所有带代理的尝试都失败了，最后尝试一次无代理下载...")
        return reliable_video_download(url, output_dir, proxy_enabled=False, max_attempts=1)
    
    logger.error("所有下载尝试都失败了")
    return None

def batch_download(urls, output_dir=None):
    """批量下载视频
    
    Args:
        urls (list): 视频URL列表
        output_dir (str): 输出目录
        
    Returns:
        dict: 下载结果，键为URL，值为文件路径或None
    """
    logger = logging.getLogger('batch_download')
    results = {}
    
    for i, url in enumerate(urls):
        logger.info(f"\n=== 批量下载 {i+1}/{len(urls)}: {url} ===")
        result = reliable_video_download(url, output_dir)
        results[url] = result
    
    return results

def get_video_info(url, proxy_enabled=True):
    """获取视频信息但不下载
    
    Args:
        url (str): 视频URL
        proxy_enabled (bool): 是否启用代理
        
    Returns:
        dict: 视频信息
    """
    logger = logging.getLogger('get_video_info')
    
    try:
        import yt_dlp
        
        ydl_opts = {
            'quiet': False,
            'no_warnings': False,
            'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'referer': 'https://www.youtube.com/',
            'no_check_certificate': True,
        }
        
        proxy_config = config.proxy.copy() if proxy_enabled else {'enabled': False}
        
        with proxy_context(proxy_config):
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info_dict = ydl.extract_info(url, download=False)
                return info_dict
    
    except Exception as e:
        logger.error(f"获取视频信息出错: {e}")
        return None

if __name__ == '__main__':
    logger = logging.getLogger('main')
    logger.info("开始测试可靠的视频下载方案...")
    
    # 1. 测试单个视频下载
    logger.info("\n=== 测试单个视频下载 ===")
    result = reliable_video_download(
        test_url,
        output_dir=os.path.join(root_dir, 'downloads'),
        proxy_enabled=True,
        max_attempts=2
    )
    
    if result:
        logger.info(f"\n✅ 单个视频下载测试成功!")
    else:
        logger.info(f"\n❌ 单个视频下载测试失败!")
    
    # 2. 测试获取视频信息
    logger.info("\n=== 测试获取视频信息 ===")
    video_info = get_video_info(test_url)
    if video_info:
        logger.info(f"✅ 视频信息获取成功!")
        logger.info(f"  标题: {video_info.get('title')}")
        logger.info(f"  时长: {video_info.get('duration')} 秒")
        logger.info(f"  上传者: {video_info.get('uploader')}")
        logger.info(f"  视图数: {video_info.get('view_count')}")
    else:
        logger.info(f"❌ 视频信息获取失败!")
    
    # 3. 测试批量下载
    logger.info("\n=== 测试批量下载 ===")
    test_urls = [
        test_url,  # 与上面相同的视频，测试重复下载
    ]
    batch_results = batch_download(test_urls, output_dir=os.path.join(root_dir, 'downloads'))
    
    logger.info(f"\n批量下载结果:")
    for url, result in batch_results.items():
        if result:
            logger.info(f"✅ {url}: 下载成功")
        else:
            logger.info(f"❌ {url}: 下载失败")
    
    logger.info("\n所有测试完成")