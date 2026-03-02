import os
import requests
import random
import string
from bs4 import BeautifulSoup
from moviepy import ImageClip
from loguru import logger

class ImageToVideoConverter:
    """
    根据关键词从网络获取图片并转换为视频的工具类
    """
    
    def __init__(self):
        # 定义临时文件目录
        self.temp_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "temp")
        os.makedirs(self.temp_dir, exist_ok=True)
        
        # Bing图片搜索URL
        self.bing_image_search_url = "https://www.bing.com/images/search"
        
        # 浏览器请求头
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"
        }
    
    def _generate_random_filename(self, extension):
        """
        生成随机文件名
        """
        random_str = ''.join(random.choices(string.ascii_letters + string.digits, k=10))
        return f"{random_str}.{extension}"
    
    def search_images(self, keyword, num_images=3):
        """
        从Bing图片搜索获取横向图片URL
        
        Args:
            keyword: 搜索关键词
            num_images: 要获取的图片数量
            
        Returns:
            横向图片URL列表
        """
        try:
            params = {
                "q": keyword,
                "form": "HDRSC2",
                "first": 1
            }
            
            response = requests.get(self.bing_image_search_url, headers=self.headers, params=params, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, "html.parser")
            image_elements = soup.find_all("a", class_="iusc")
            
            image_urls = []
            processed_urls = 0
            
            # 处理更多图片元素，因为需要过滤出横向图片
            for elem in image_elements:
                if len(image_urls) >= num_images:
                    break
                    
                processed_urls += 1
                try:
                    m = elem.get("m")
                    if not m:
                        continue
                    
                    import json
                    img_info = json.loads(m)
                    img_url = img_info.get("murl")
                    if not img_url:
                        continue
                    
                    # 从配置文件读取是否要检测横向图片
                    from app.config import config
                    check_horizontal = config.app.get("check_horizontal_images", True)
                    
                    # 下载图片并检查是否为横向
                    temp_path = self.download_image(img_url)
                    if temp_path:
                        try:
                            from PIL import Image
                            with Image.open(temp_path) as img:
                                width, height = img.size
                                if not check_horizontal or width > height:
                                    image_urls.append(img_url)
                                    if check_horizontal:
                                        logger.info(f"找到横向图片: {img_url} ({width}x{height})")
                                    else:
                                        logger.info(f"添加图片: {img_url} ({width}x{height})")
                                else:
                                    logger.info(f"跳过纵向图片: {img_url} ({width}x{height})")
                        except Exception as e:
                            logger.error(f"检查图片方向失败: {e}")
                        finally:
                            # 删除临时下载的图片
                            if os.path.exists(temp_path):
                                os.remove(temp_path)
                except Exception as e:
                    logger.error(f"处理图片URL失败: {e}")
                    continue
            
            logger.info(f"从 {processed_urls} 张图片中筛选出 {len(image_urls)} 张横向图片")
            return image_urls
            
        except Exception as e:
            logger.error(f"搜索图片失败: {e}")
            return []
    
    def download_image(self, image_url):
        """
        下载图片到临时目录
        
        Args:
            image_url: 图片URL
            
        Returns:
            图片保存路径，失败返回None
        """
        try:
            # 获取图片扩展名
            extension = image_url.split('.')[-1].split('?')[0].lower()
            if len(extension) > 5:
                extension = 'jpg'
            
            # 生成随机文件名
            filename = self._generate_random_filename(extension)
            filepath = os.path.join(self.temp_dir, filename)
            
            # 下载图片
            response = requests.get(image_url, headers=self.headers, timeout=10, stream=True)
            response.raise_for_status()
            
            with open(filepath, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            logger.info(f"成功下载图片到: {filepath}")
            return filepath
            
        except Exception as e:
            logger.error(f"下载图片失败: {e}")
            return None
    
    def image_to_video(self, image_path, duration=2, output_path=None, zoom_factor=1.3):
        """
        将单张图片转换为带有缩放动画的视频
        
        Args:
            image_path: 图片路径
            duration: 视频时长（秒）
            output_path: 输出视频路径，None则使用临时文件
            zoom_factor: 缩放因子，默认为1.3
            
        Returns:
            视频保存路径，失败返回None
        """
        try:
            # 设置视频编码参数
            fps = 24
            codec = "libx264"
            
            # 生成输出路径
            if not output_path:
                output_path = os.path.join(self.temp_dir, self._generate_random_filename("mp4"))
            
            # 使用PIL创建缩放动画
            from PIL import Image
            import numpy as np
            
            # 打开原始图片
            img = Image.open(image_path)
            width, height = img.size
            
            # 计算总帧数
            total_frames = int(duration * fps)
            
            # 创建临时帧目录
            frames_dir = os.path.join(self.temp_dir, "frames")
            os.makedirs(frames_dir, exist_ok=True)
            
            # 生成每一帧
            for frame_idx in range(total_frames):
                # 计算当前时间
                t = frame_idx / fps
                
                # 计算缩放比例，从1.0线性增加到指定的缩放因子
                current_zoom = 1.0 + (zoom_factor - 1.0) * (t / duration)
                
                # 计算缩放后的尺寸
                new_width = int(width * current_zoom)
                new_height = int(height * current_zoom)
                
                # 计算居中裁剪的起始位置
                start_x = (new_width - width) // 2
                start_y = (new_height - height) // 2
                
                # 缩放图像
                resized_img = img.resize((new_width, new_height), Image.LANCZOS)
                
                # 居中裁剪回原始尺寸
                cropped_img = resized_img.crop((start_x, start_y, start_x + width, start_y + height))
                
                # 保存帧
                frame_path = os.path.join(frames_dir, f"frame_{frame_idx:04d}.jpg")
                cropped_img.save(frame_path, quality=95)
            
            # 使用MoviePy将帧转换为视频
            from moviepy.video.io.ImageSequenceClip import ImageSequenceClip
            
            # 创建视频剪辑
            frame_files = [os.path.join(frames_dir, f"frame_{i:04d}.jpg") for i in range(total_frames)]
            clip = ImageSequenceClip(frame_files, fps=fps)
            
            # 保存视频
            clip.write_videofile(output_path, codec=codec, preset="ultrafast")
            
            # 清理临时帧文件
            import shutil
            shutil.rmtree(frames_dir)
            
            logger.info(f"成功将图片转换为视频: {output_path}")
            return output_path
            
        except Exception as e:
            logger.error(f"图片转视频失败: {e}")
            return None
    
    def get_image_and_video(self, keyword, duration=4, size=2, zoom_factor=1.3):
        """
        根据关键词获取图片并转换为视频
        
        Args:
            keyword: 搜索关键词
            duration: 视频总时长（秒）
            size: 获取图片的数量
            zoom_factor: 缩放因子，默认为1.3
            
        Returns:
            元组：(图片路径列表, 视频路径)，失败返回(None, None)
        """
        try:
            # 搜索图片
            image_urls = self.search_images(keyword, num_images=size)
            if not image_urls:
                logger.error("未找到图片")
                return (None, None)
            
            # 下载所有图片（已经在search_images中过滤出横向图片）
            image_paths = []
            for image_url in image_urls:
                image_path = self.download_image(image_url)
                if image_path:
                    image_paths.append(image_path)
            
            if not image_paths:
                logger.error("所有图片下载失败")
                return (None, None)
            
            logger.info(f"成功下载 {len(image_paths)} 张横向图片")
            
            # 如果只有一张图片，直接转换
            if len(image_paths) == 1:
                video_path = self.image_to_video(image_paths[0], duration=duration, zoom_factor=zoom_factor)
                if not video_path:
                    logger.error("图片转视频失败")
                    # 删除已下载的图片
                    for image_path in image_paths:
                        if os.path.exists(image_path):
                            os.remove(image_path)
                    return (None, None)
                
                logger.info(f"成功获取图片和视频: {image_paths[0]} -> {video_path}")
                return (image_paths, video_path)
            
            # 如果有多张图片，创建轮播视频
            # 计算每张图片的展示时间
            per_image_duration = duration / len(image_paths)
            
            # 设置视频编码参数
            fps = 24
            codec = "libx264"
            
            # 生成输出路径
            video_path = os.path.join(self.temp_dir, self._generate_random_filename("mp4"))
            
            # 确定统一的图片尺寸（使用第一张图片的尺寸）
            from PIL import Image
            first_img = Image.open(image_paths[0])
            common_width, common_height = first_img.size
            
            # 生成帧序列
            frames = []
            for image_path in image_paths:
                # 打开图片
                img = Image.open(image_path)
                
                # 先放大zoom_factor倍，然后截取中间区域
                # 计算放大后的尺寸
                zoomed_width = int(img.width * zoom_factor)
                zoomed_height = int(img.height * zoom_factor)
                
                # 缩放图像
                zoomed_img = img.resize((zoomed_width, zoomed_height), Image.LANCZOS)
                
                # 计算居中裁剪的起始位置
                start_x = (zoomed_width - common_width) // 2
                start_y = (zoomed_height - common_height) // 2
                
                # 从中间截取common_width和common_height的区域
                cropped_img = zoomed_img.crop((start_x, start_y, start_x + common_width, start_y + common_height))
                
                # 使用截取后的图像
                img = cropped_img
                # 确保所有图片都为RGB模式
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                
                # 计算每张图片需要的帧数
                frames_per_image = int(per_image_duration * fps)
                
                # 生成缩放动画帧
                for frame_idx in range(frames_per_image):
                    # 计算当前时间
                    t = frame_idx / fps
                    
                    # 计算缩放比例，从1.0线性增加到1.15
                    zoom_factor = 1.0 + 0.15 * (t / per_image_duration)
                    
                    # 计算缩放后的尺寸
                    new_width = int(common_width * zoom_factor)
                    new_height = int(common_height * zoom_factor)
                    
                    # 计算居中裁剪的起始位置
                    start_x = (new_width - common_width) // 2
                    start_y = (new_height - common_height) // 2
                    
                    # 缩放图像
                    resized_img = img.resize((new_width, new_height), Image.LANCZOS)
                    
                    # 居中裁剪回原始尺寸
                    cropped_img = resized_img.crop((start_x, start_y, start_x + common_width, start_y + common_height))
                    
                    # 转换为numpy数组
                    import numpy as np
                    frame_array = np.array(cropped_img)
                    frames.append(frame_array)
            
            # 使用MoviePy的ImageSequenceClip创建轮播视频
            from moviepy.video.io.ImageSequenceClip import ImageSequenceClip
            
            # 创建视频剪辑
            clip = ImageSequenceClip(frames, fps=fps)
            
            # 保存视频
            clip.write_videofile(video_path, codec=codec, preset="ultrafast")
            
            logger.info(f"成功创建轮播视频: {video_path}")
            return (image_paths, video_path)
            
        except Exception as e:
            logger.error(f"获取图片和视频失败: {e}")
            import traceback
            traceback.print_exc()
            return (None, None)


# 测试代码
if __name__ == "__main__":
    # 直接使用当前模块中的ImageToVideoConverter类，避免循环导入
    converter = ImageToVideoConverter()
    keyword = "俄乌冲突"
    
    # 测试单张图片
    print("=== 测试单张图片 ===")
    image_paths, video_path = converter.get_image_and_video(keyword, duration=6, size=4)
    print(f"图片路径列表: {image_paths}")
    print(f"视频路径: {video_path}")
    
    # 测试多张图片轮播
    print("\n=== 测试多张图片轮播 ===")
    image_paths, video_path = converter.get_image_and_video(keyword, duration=4, size=2)
    print(f"图片路径列表: {image_paths}")
    print(f"视频路径: {video_path}")