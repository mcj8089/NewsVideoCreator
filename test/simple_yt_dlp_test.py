import os
import sys
import logging
import time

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

def simple_test():
    """简单的yt-dlp测试，专注于核心配置"""
    logger = logging.getLogger('simple_yt_dlp_test')
    try:
        import yt_dlp
        
        logger.info("开始简单的yt-dlp测试...")
        
        # 基础配置
        ydl_opts = {
            'quiet': False,
            'no_warnings': False,
            'verbose': True,
            'retries': 5,
            'fragment_retries': 10,
            'skip_unavailable_fragments': True,
            'ignore_errors': True,
            'timeout': 60,
            'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'referer': 'https://www.youtube.com/',
            'no_check_certificate': True,
        }
        
        proxy_config = config.proxy
        
        with proxy_context(proxy_config):
            logger.info(f"代理配置: {os.environ.get('HTTPS_PROXY')}")
            
            # 1. 先获取视频信息和可用格式
            logger.info("\n1. 获取视频信息...")
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info_dict = ydl.extract_info(test_url, download=False)
                logger.info(f"视频标题: {info_dict.get('title')}")
                
                # 列出所有可用格式
                formats = info_dict.get('formats', [])
                logger.info(f"可用格式数量: {len(formats)}")
                logger.info("\n前10个可用格式:")
                for i, f in enumerate(formats[:10]):
                    logger.info(f"  {i+1}. format_id: {f.get('format_id')}, ext: {f.get('ext')}, resolution: {f.get('resolution')}, fps: {f.get('fps')}, file_size: {f.get('filesize')}")
            
            # 2. 尝试使用特定的格式ID下载
            # 从上面的输出中选择一个合适的格式ID
            # 这里我们尝试几个常见的格式ID
            format_ids_to_try = ['22', '18', '137+140', '136+140', '135+140']  # 22=720p, 18=360p, 137=1080p视频+140=音频等
            
            for format_id in format_ids_to_try:
                try:
                    logger.info(f"\n2. 尝试使用格式ID '{format_id}' 下载...")
                    
                    # 更新格式配置
                    ydl_opts['format'] = format_id
                    
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        info_dict = ydl.extract_info(test_url, download=True)
                        video_path = ydl.prepare_filename(info_dict)
                        
                        # 检查文件
                        if os.path.exists(video_path):
                            size = os.path.getsize(video_path)
                            if size > 0:
                                logger.info(f"✅ 下载成功! 文件路径: {video_path}")
                                logger.info(f"文件大小: {size / (1024*1024):.2f} MB")
                                return True
                            else:
                                logger.warning(f"❌ 下载的文件为空 (大小: {size} bytes)")
                                os.remove(video_path)
                        else:
                            logger.warning(f"❌ 文件不存在")
                    
                    # 每次尝试后稍作休息
                    time.sleep(3)
                    
                except Exception as e:
                    logger.error(f"❌ 使用格式ID '{format_id}' 下载出错: {e}")
                    continue
        
        logger.error("所有格式尝试都失败了")
        return False
        
    except ImportError:
        logger.error("yt_dlp库未安装，请使用 'pip install yt-dlp' 安装")
        return False
    except Exception as e:
        logger.error(f"测试出错: {e}", exc_info=True)
        return False

def test_without_proxy():
    """测试不使用代理的情况"""
    logger = logging.getLogger('test_without_proxy')
    try:
        import yt_dlp
        
        logger.info("\n\n3. 测试不使用代理的情况...")
        
        # 基础配置
        ydl_opts = {
            'quiet': False,
            'no_warnings': False,
            'verbose': True,
            'retries': 3,
            'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'format': '18',  # 使用较低质量的360p格式，可能更容易下载
        }
        
        # 清除代理设置
        original_http_proxy = os.environ.get('HTTP_PROXY')
        original_https_proxy = os.environ.get('HTTPS_PROXY')
        
        if 'HTTP_PROXY' in os.environ:
            del os.environ['HTTP_PROXY']
        if 'HTTPS_PROXY' in os.environ:
            del os.environ['HTTPS_PROXY']
        
        try:
            logger.info("不使用代理尝试下载...")
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info_dict = ydl.extract_info(test_url, download=True)
                video_path = ydl.prepare_filename(info_dict)
                
                if os.path.exists(video_path) and os.path.getsize(video_path) > 0:
                    logger.info(f"✅ 不使用代理下载成功! 文件路径: {video_path}")
                    logger.info(f"文件大小: {os.path.getsize(video_path) / (1024*1024):.2f} MB")
                    return True
                else:
                    logger.warning(f"❌ 不使用代理下载失败")
                    return False
                    
        finally:
            # 恢复原始代理设置
            if original_http_proxy:
                os.environ['HTTP_PROXY'] = original_http_proxy
            if original_https_proxy:
                os.environ['HTTPS_PROXY'] = original_https_proxy
        
    except Exception as e:
        logger.error(f"不使用代理测试出错: {e}", exc_info=True)
        return False

if __name__ == '__main__':
    logger = logging.getLogger('main')
    logger.info("开始简单的yt-dlp测试...")
    
    # 运行测试
    simple_test()
    # test_without_proxy()
    
    logger.info("所有测试完成")