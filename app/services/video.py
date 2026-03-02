import glob
import itertools
import os
import sys
import random
import gc
import shutil
from typing import List, Union
from loguru import logger
from app.models.schema import VideoAspect
from moviepy import (
    AudioFileClip,
    ColorClip,
    CompositeAudioClip,
    CompositeVideoClip,
    ImageClip,
    TextClip,
    VideoFileClip,
    afx,
    concatenate_videoclips,
)
import cv2
import numpy as np
from PIL import Image, ImageFilter
from moviepy.video.tools.subtitles import SubtitlesClip
from PIL import ImageFont

from app.config import config
from app.models import const
from app.models.schema import (
    MaterialInfo,
    VideoAspect,
    VideoConcatMode,
    VideoParams,
    VideoTransitionMode,
)
from app.services.utils import video_effects
from app.utils import utils

class SubClippedVideoClip:
    def __init__(self, file_path, start_time=None, end_time=None, width=None, height=None, duration=None):
        self.file_path = file_path
        self.start_time = start_time
        self.end_time = end_time
        self.width = width
        self.height = height
        if duration is None:
            self.duration = end_time - start_time
        else:
            self.duration = duration

    def __str__(self):
        return f"SubClippedVideoClip(file_path={self.file_path}, start_time={self.start_time}, end_time={self.end_time}, duration={self.duration}, width={self.width}, height={self.height})"


audio_codec = "aac"
video_codec = "libx264"
fps = 30

def close_clip(clip):
    if clip is None:
        return
        
    try:
        # close main resources
        if hasattr(clip, 'reader') and clip.reader is not None:
            clip.reader.close()
            
        # close audio resources
        if hasattr(clip, 'audio') and clip.audio is not None:
            if hasattr(clip.audio, 'reader') and clip.audio.reader is not None:
                clip.audio.reader.close()
            del clip.audio
            
        # close mask resources
        if hasattr(clip, 'mask') and clip.mask is not None:
            if hasattr(clip.mask, 'reader') and clip.mask.reader is not None:
                clip.mask.reader.close()
            del clip.mask
            
        # handle child clips in composite clips
        if hasattr(clip, 'clips') and clip.clips:
            for child_clip in clip.clips:
                if child_clip is not clip:  # avoid possible circular references
                    close_clip(child_clip)
            
        # clear clip list
        if hasattr(clip, 'clips'):
            clip.clips = []
            
    except Exception as e:
        logger.error(f"failed to close clip: {str(e)}")
    
    del clip
    gc.collect()

def delete_files(files: List[str] | str):
    if isinstance(files, str):
        files = [files]
        
    for file in files:
        try:
            os.remove(file)
        except:
            pass

def get_bgm_file(bgm_type: str = "random", bgm_file: str = ""):
    if not bgm_type:
        return ""

    if bgm_file and os.path.exists(bgm_file):
        return bgm_file

    if bgm_type == "random":
        suffix = "*.mp3"
        song_dir = utils.song_dir()
        files = glob.glob(os.path.join(song_dir, suffix))
        return random.choice(files)

    return ""


def combine_videos(
    combined_video_path: str,
    video_paths: List[Union[List[str], str]],
    audio_file: str,
    video_aspect: VideoAspect = VideoAspect.portrait,
    video_concat_mode: VideoConcatMode = VideoConcatMode.random,
    video_transition_mode: VideoTransitionMode = None,
    max_clip_duration: int = None,
    threads: int = 8,
) -> str:
    """合并视频片段

    将多个视频片段合并成一个视频文件，根据音频时长调整视频长度，并应用过渡效果

    Args:
        combined_video_path: 合并后的视频文件路径
        video_paths: 视频片段路径的列表，可以是一维列表或二维列表
                     - 一维列表：[video1, video2, ...]，所有视频作为一个组
                     - 二维列表：[[group1_video1, group1_video2, ...], [group2_video1, ...]]，每个子列表代表一组相关视频
        audio_file: 音频文件路径
        video_aspect: 视频宽高比
        video_concat_mode: 视频连接模式（随机或顺序）
        video_transition_mode: 视频过渡效果模式
        max_clip_duration: 单个视频片段的最大时长（秒）
        threads: 合并视频时使用的线程数

    Returns:
        str: 合并后的视频文件路径
    """
    # 处理audio_file=None的情况
    audio_duration = None
    if audio_file:
        audio_clip = AudioFileClip(audio_file)
        audio_duration = audio_clip.duration
        logger.info(f"音频时长: {audio_duration} 秒")
    else:
        logger.info("未提供音频文件，使用视频片段的原始音频")

    # 单个视频片段的最大时长
    if max_clip_duration is not None:
        req_dur = max_clip_duration
        logger.info(f"单个视频片段最大时长: {req_dur} 秒")
    else:
        req_dur = None
        logger.info("不限制单个视频片段时长")
    logger.info(f"视频片段数量: {video_paths}")
    output_dir = os.path.dirname(combined_video_path)

    # 获取目标视频分辨率
    aspect = VideoAspect(video_aspect)
    video_width, video_height = aspect.to_resolution()

    processed_clips = []  # 已处理的视频片段
    video_duration = 0     # 当前视频总时长

    # 处理一维数组情况：将一维数组转换为二维数组
    if video_paths and isinstance(video_paths[0], str):
        video_paths = [video_paths]

    # 遍历所有视频路径子数组，将视频切割成指定时长的片段
    # video_paths 是二维数组，每个子数组代表一组相关视频
    video_groups = []
    for video_group in video_paths:
        group_items = []
        for video_path in video_group:
            clip = VideoFileClip(video_path)
            clip_duration = clip.duration
            clip_w, clip_h = clip.size
            close_clip(clip)

            if req_dur is not None:
                # 如果设置了最大时长限制，切割视频
                start_time = 0
                while start_time < clip_duration:
                    end_time = min(start_time + req_dur, clip_duration)
                    if clip_duration - start_time >= req_dur:
                        group_items.append(SubClippedVideoClip(
                            file_path=video_path,
                            start_time=start_time,
                            end_time=end_time,
                            width=clip_w,
                            height=clip_h
                        ))
                    start_time = end_time

                    # 如果是顺序模式，只取第一个片段
                    if video_concat_mode.value == VideoConcatMode.sequential.value:
                        break
            else:
                # 如果没有设置最大时长限制，使用整个视频
                group_items.append(SubClippedVideoClip(
                    file_path=video_path,
                    start_time=0,
                    end_time=clip_duration,
                    width=clip_w,
                    height=clip_h
                ))
        if group_items:
            video_groups.append(group_items)

    # 如果是随机模式，打乱每个视频组内的片段顺序
    if video_concat_mode.value == VideoConcatMode.random.value:
        for group in video_groups:
            random.shuffle(group)

    # 生成子剪辑项目列表
    subclipped_items = []

    # 如果没有音频文件，使用所有视频组的片段
    if not audio_duration:
        for group in video_groups:
            subclipped_items.extend(group)
    else:
        # 从每个视频组中选择片段，直到视频总时长达到或超过音频时长
        # 使用循环迭代器来循环获取每个组中的片段
        group_iterators = [itertools.cycle(group) for group in video_groups]
        current_duration = 0
        max_iterations = 1000  # 防止无限循环的最大迭代次数
        iteration_count = 0

        while current_duration < audio_duration:
            # 从每个组中获取一个片段
            selected_items = [next(iterator) for iterator in group_iterators]
            subclipped_items.extend(selected_items)

            # 计算当前总时长
            for item in selected_items:
                current_duration += item.duration

            # 防止无限循环
            iteration_count += 1
            if iteration_count >= max_iterations:
                logger.warning(f"已达到最大迭代次数 {max_iterations}，停止生成子剪辑项目")
                break

    # 注意：不再需要打乱整个subclipped_items列表，因为我们已经在每个视频组内打乱了顺序，
    # 并且按照组的顺序组合片段，以确保从每个组中选择一个视频进行组合

    logger.debug(f"总视频片段数量: {len(subclipped_items)}")

    # 处理视频片段，直到视频总时长达到或超过音频时长（如果提供了音频）
    for i, subclipped_item in enumerate(subclipped_items):
        # 如果没有指定音频文件，则不限制视频时长
        if audio_duration and video_duration > audio_duration:
            break

        if audio_duration:
            logger.debug(f"处理片段 {i+1}: {subclipped_item.width}x{subclipped_item.height}, 当前时长: {float(video_duration):.2f}s, 剩余需要时长: {float(audio_duration - video_duration):.2f}s")
        else:
            logger.debug(f"处理片段 {i+1}: {subclipped_item.width}x{subclipped_item.height}, 当前时长: {float(video_duration):.2f}s")

        try:
            clip = VideoFileClip(subclipped_item.file_path).subclipped(subclipped_item.start_time, subclipped_item.end_time)
            
            # 如果提供了音频文件，去除视频片段的原音
            if audio_duration:
                clip = clip.without_audio()
                logger.debug("已去除视频片段的原音")
            
            clip_duration = clip.duration

            # Not all videos are same size, so we need to resize them
            clip_w, clip_h = clip.size
            if clip_w != video_width or clip_h != video_height:
                clip_ratio = clip.w / clip.h
                video_ratio = video_width / video_height
                logger.debug(f"resizing clip, source: {clip_w}x{clip_h}, ratio: {clip_ratio:.2f}, target: {video_width}x{video_height}, ratio: {video_ratio:.2f}")

                if clip_ratio == video_ratio:
                    clip = clip.resized(new_size=(video_width, video_height))
                else:
                    if clip_ratio > video_ratio:
                        scale_factor = video_width / clip_w
                    else:
                        scale_factor = video_height / clip_h

                    new_width = int(clip_w * scale_factor)
                    new_height = int(clip_h * scale_factor)

                    background = ColorClip(size=(video_width, video_height), color=(0, 0, 0)).with_duration(clip_duration)
                    clip_resized = clip.resized(new_size=(new_width, new_height)).with_position("center")
                    clip = CompositeVideoClip([background, clip_resized])

            # 应用视频过渡效果
            shuffle_side = random.choice(["left", "right", "top", "bottom"])
            if video_transition_mode.value == VideoTransitionMode.none.value:
                pass  # 不应用过渡效果
            elif video_transition_mode.value == VideoTransitionMode.fade_in.value:
                clip = video_effects.fadein_transition(clip, 1)
            elif video_transition_mode.value == VideoTransitionMode.fade_out.value:
                clip = video_effects.fadeout_transition(clip, 1)
            elif video_transition_mode.value == VideoTransitionMode.slide_in.value:
                clip = video_effects.slidein_transition(clip, 1, shuffle_side)
            elif video_transition_mode.value == VideoTransitionMode.slide_out.value:
                clip = video_effects.slideout_transition(clip, 1, shuffle_side)
            elif video_transition_mode.value == VideoTransitionMode.shuffle.value:
                # 随机选择过渡效果
                transition_funcs = [
                    lambda c: video_effects.fadein_transition(c, 1),
                    lambda c: video_effects.fadeout_transition(c, 1),
                    lambda c: video_effects.slidein_transition(c, 1, shuffle_side),
                    lambda c: video_effects.slideout_transition(c, 1, shuffle_side),
                ]
                shuffle_transition = random.choice(transition_funcs)
                clip = shuffle_transition(clip)

            # 确保视频片段不超过最大时长（仅当设置了时长限制时）
            if req_dur is not None and clip.duration > req_dur:
                clip = clip.subclipped(0, req_dur)

            # 将处理后的视频片段保存到临时文件
            clip_file = f"{output_dir}/temp-clip-{i+1}.mp4"
            clip.write_videofile(
                clip_file,
                fps=fps,
                codec=video_codec,
                threads=8,
                logger=None,

                preset='ultrafast',
                bitrate='3000k',
                ffmpeg_params=[
                    '-crf', '25',  # 恒定速率因子，值越大质量越低但速度越快
                    '-pix_fmt', 'yuv420p',  # 兼容性更好的像素格式
                ]
            )
            
            close_clip(clip)
        
            # 更新处理后的视频片段列表和总时长
            processed_clips.append(SubClippedVideoClip(
                file_path=clip_file, 
                duration=clip.duration, 
                width=clip_w, 
                height=clip_h
            ))
            video_duration += clip.duration
            
        except Exception as e:
            logger.error(f"处理视频片段失败: {str(e)}")
    
    # 如果视频时长短于音频时长，循环使用处理后的视频片段
    if audio_duration and video_duration < audio_duration:
        logger.warning(f"视频时长 ({float(video_duration):.2f}s) 短于音频时长 ({float(audio_duration):.2f}s)，循环使用视频片段以匹配音频长度")
        base_clips = processed_clips.copy()
        for clip in itertools.cycle(base_clips):
            if video_duration >= audio_duration:
                break
            processed_clips.append(clip)
            video_duration += clip.duration
        logger.info(f"视频时长: {float(video_duration):.2f}s, 音频时长: {float(audio_duration):.2f}s, 循环使用了 {len(processed_clips)-len(base_clips)} 个片段")
    else:
        logger.info(f"最终视频时长: {float(video_duration):.2f}s")

    # 渐进式合并视频片段，避免一次性加载所有视频导致内存溢出
    logger.info("开始合并视频片段")
    if not processed_clips:
        logger.warning("没有可合并的视频片段")
        return combined_video_path
    
    # 如果只有一个视频片段，直接使用
    if len(processed_clips) == 1:
        logger.info("只有一个视频片段，直接使用")
        shutil.copy(processed_clips[0].file_path, combined_video_path)
        delete_files(processed_clips)
        logger.info("视频合并完成")
        return combined_video_path
    
    # 创建初始合并视频作为基础
    base_clip_path = processed_clips[0].file_path
    temp_merged_video = f"{output_dir}/temp-merged-video.mp4"
    temp_merged_next = f"{output_dir}/temp-merged-next.mp4"
    
    # 复制第一个片段作为初始合并视频
    shutil.copy(base_clip_path, temp_merged_video)
    
    # 逐个合并剩余的视频片段
    for i, clip in enumerate(processed_clips[1:], 1):
        logger.info(f"合并片段 {i}/{len(processed_clips)-1}, 时长: {float(clip.duration):.2f}s")
        
        try:
            # 加载当前基础视频和下一个要合并的片段
            base_clip = VideoFileClip(temp_merged_video)
            next_clip = VideoFileClip(clip.file_path)
            
            # 合并这两个视频片段
            merged_clip = concatenate_videoclips([base_clip, next_clip])

            # 保存合并结果到临时文件
            merged_clip.write_videofile(
                filename=temp_merged_next,
                threads=threads or 8,
                temp_audiofile_path=output_dir,
                audio_codec=audio_codec,
                fps=fps,

                codec=video_codec,
                logger=None,

                preset='ultrafast',
                bitrate='3000k',
                ffmpeg_params=[
                    '-crf', '25',  # 恒定速率因子，值越大质量越低但速度越快
                    '-pix_fmt', 'yuv420p',  # 兼容性更好的像素格式
                ]
            )
            close_clip(base_clip)
            close_clip(next_clip)
            close_clip(merged_clip)
            
            # 用新的合并文件替换基础文件
            delete_files(temp_merged_video)
            os.rename(temp_merged_next, temp_merged_video)
            
        except Exception as e:
            logger.error(f"合并视频片段失败: {str(e)}")
            continue
    
    # 合并完成后，检查并调整视频时长以匹配音频时长
    if audio_duration:
        logger.info(f"检查视频时长是否与音频时长匹配...")
        final_clip = VideoFileClip(temp_merged_video)
        final_duration = final_clip.duration
        
        if abs(final_duration - audio_duration) > 0.01:  # 允许0.1秒的误差
            # 取两者的最小值
            min_duration = min(final_duration, audio_duration)
            logger.info(f"视频时长 ({float(final_duration):.2f}s) 与音频时长 ({float(audio_duration):.2f}s) 不一致，取最小值 {float(min_duration):.2f}s 进行切割...")
            
            # 切割视频以匹配最小时长
            final_clip = final_clip.subclipped(0, min_duration)
            
            # 保存切割后的视频
            cut_video_path = f"{output_dir}/temp-cut-video.mp4"
            final_clip.write_videofile(
                cut_video_path,
                fps=fps,
                codec=video_codec,
                threads=threads,
                logger=None,
                preset='ultrafast',
                bitrate='3000k',
                ffmpeg_params=[
                    '-crf', '25',
                    '-pix_fmt', 'yuv420p',
                ]
            )
            close_clip(final_clip)
            
            # 用切割后的视频替换原视频
            os.remove(temp_merged_video)
            os.rename(cut_video_path, temp_merged_video)
            logger.info(f"视频已切割至 {float(min_duration):.2f}s")
        else:
            close_clip(final_clip)
            logger.info(f"视频时长 ({float(final_duration):.2f}s) 与音频时长 ({float(audio_duration):.2f}s) 匹配")
    
    # 重命名最终结果
    os.rename(temp_merged_video, combined_video_path)
    
    # 清理临时文件
    clip_files = [clip.file_path for clip in processed_clips]
    delete_files(clip_files)
            
    logger.info("视频合并完成")
    return combined_video_path


def wrap_text(text, max_width, font="Arial", fontsize=60, line_height_factor=1.0):
    # Create ImageFont
    font = ImageFont.truetype(font, fontsize)

    def get_text_size(inner_text):
        inner_text = inner_text.strip()
        left, top, right, bottom = font.getbbox(inner_text)
        return right - left, bottom - top

    # 处理文本中已有的换行符
    lines = text.split('\n')
    final_wrapped_lines = []
    
    # 对每行文本分别进行自动换行处理
    for line in lines:
        # 先检查当前行是否已经符合宽度要求
        width, height = get_text_size(line)
        if width <= max_width:
            final_wrapped_lines.append(line)
            continue

        processed = True

        _wrapped_lines_ = []
        words = line.split(" ")
        _txt_ = ""
        for word in words:
            _before = _txt_
            _txt_ += f"{word} "
            _width, _height = get_text_size(_txt_)
            if _width <= max_width:
                continue
            else:
                if _txt_.strip() == word.strip():
                    processed = False
                    break
                _wrapped_lines_.append(_before)
                _txt_ = f"{word} "
        _wrapped_lines_.append(_txt_)
        if processed:
            _wrapped_lines_ = [line.strip() for line in _wrapped_lines_]
            final_wrapped_lines.extend(_wrapped_lines_)
            continue

        # 逐字符换行
        _wrapped_lines_ = []
        chars = list(line)
        _txt_ = ""
        for char in chars:
            _txt_ += char
            _width, _height = get_text_size(_txt_)
            if _width <= max_width:
                continue
            else:
                _wrapped_lines_.append(_txt_)
                _txt_ = ""
        _wrapped_lines_.append(_txt_)
        final_wrapped_lines.extend([line.strip() for line in _wrapped_lines_ if line.strip()])
    
    result = "\n".join(final_wrapped_lines).strip()
    base_line_height = get_text_size("Test")[1]  # 估算基础行高
    line_height = base_line_height * line_height_factor  # 应用行高因子
    total_height = len(final_wrapped_lines) * line_height
    
    return result, total_height


def add_background(video_clip, params):
    """
    为视频添加背景
    
    Args:
        video_clip: 原始视频剪辑
        params: 视频参数，包含背景类型和背景文件路径

    Returns:
        VideoClip: 添加背景后的视频剪辑
    """

    # 获取视频尺寸和时长
    video_width, video_height = video_clip.size
    video_duration = video_clip.duration

    if hasattr(params, 'background_type') and params.background_type != 'default':
        logger.info(f"Applying custom background: {params.background_type}")
        logger.info(f"Background file path: {params.background_file}")
        # 因为文件路径使用的是相对路径，所以需要转换为绝对路径
        params.background_file = os.path.join(utils.root_dir(), params.background_file)
        logger.info(f"Absolute background file path: {params.background_file}")

        try:
            if params.background_type == 'custom_image' and params.background_file and os.path.exists(params.background_file):
                # 使用图片作为背景
                logger.info(f"Using image background: {params.background_file}")
                bg_clip = ImageClip(params.background_file)

                # 应用背景模糊效果
                if hasattr(params, 'background_blur') and params.background_blur > 0:
                    logger.info(f"Applying background blur effect with intensity: {params.background_blur}")
                    # 使用自定义的全屏模糊效果
                    def blur_filter(gf, t):
                        im = gf(t).copy()
                        # 使用OpenCV的高斯模糊实现全屏模糊
                        blurred = cv2.GaussianBlur(im, (0, 0), sigmaX=params.background_blur * 10, sigmaY=params.background_blur * 10)
                        return blurred
                    bg_clip = bg_clip.transform(blur_filter)

                # 获取背景的宽高
                bg_width, bg_height = bg_clip.size

                # 如果时宽度>高度，调整视频的尺寸以匹配背景
                if video_width > video_height:
                    video_height = int(video_height * bg_width / video_width)
                    video_clip = video_clip.resized(new_size=(bg_width, video_height)).with_position(('center', 'center'))

                # 调整背景尺寸以匹配视频尺寸
                # bg_clip = bg_clip.resized(new_size=(video_width, video_height))

                # 设置背景时长为视频时长
                bg_clip = bg_clip.with_duration(video_duration)

                # 将原始视频与背景叠加，同时让原始视频垂直居中
                video_clip = CompositeVideoClip([bg_clip, video_clip], use_bgclip=True)

            elif params.background_type == 'custom_video' and params.background_file and os.path.exists(params.background_file):
                # 使用视频作为背景
                logger.info(f"Using video background: {params.background_file}")
                bg_clip = VideoFileClip(params.background_file).without_audio()

                # 根据params.video_aspect调整背景视频的分辨率
                if hasattr(params, 'video_aspect') and params.video_aspect:
                    aspect = VideoAspect(params.video_aspect)

                    target_width, target_height = aspect.to_resolution()
                    logger.info(f"Resizing background video to {target_width}x{target_height} ({params.video_aspect})")
                    bg_clip = bg_clip.resized(new_size=(target_width, target_height))

                # 应用背景模糊效果
                if hasattr(params, 'background_blur') and params.background_blur > 0:
                    logger.info(f"Applying background blur effect with intensity: {params.background_blur}")
                    # 使用自定义的全屏模糊效果
                    def blur_filter(gf, t):
                        im = gf(t).copy()
                        # 使用OpenCV的高斯模糊实现全屏模糊
                        blurred = cv2.GaussianBlur(im, (0, 0), sigmaX=params.background_blur * 10, sigmaY=params.background_blur * 10)
                        return blurred
                    bg_clip = bg_clip.transform(blur_filter)

                bg_width, bg_height = bg_clip.size

                # 如果时宽度>高度，调整视频的尺寸以匹配背景
                if video_width > video_height:
                    video_height = int(video_height * video_width / bg_width)
                    video_clip = video_clip.resized(new_size=(bg_width, video_height)).with_position(('center', 'center'))

                # 循环背景视频以匹配原始视频时长
                if bg_clip.duration < video_duration:
                    bg_clip = bg_clip.loop(duration=video_duration)
                else:
                    bg_clip = bg_clip.subclipped(0, video_duration)

                # 移除背景音频
                bg_clip = bg_clip.without_audio()

                # 将原始视频与背景叠加
                video_clip = CompositeVideoClip([bg_clip, video_clip], use_bgclip=True)
        except Exception as e:
            logger.error(f"Failed to apply custom background: {str(e)}")

    else:
        # 默认黑色背景
        aspect = VideoAspect(params.video_aspect)
        video_width, video_height = aspect.to_resolution()

        logger.info("Using default solid color background")
        bg_clip = ColorClip(size=(video_width, video_height), color=(0, 0, 0))
        bg_clip = bg_clip.with_duration(video_duration)
        video_clip = CompositeVideoClip([bg_clip, video_clip.with_position("center")], use_bgclip=True)

    return video_clip


def add_title(video_clip, params, font_path):
    """
    为视频添加标题
    
    Args:
        video_clip: 视频剪辑
        params: 视频参数，包含标题内容和样式
        font_path: 字体文件路径
        
    Returns:
        list: 包含标题剪辑的列表
    """
    title_clips = []
    if params.video_subject:
        logger.info(f"  添加视频标题: {params.video_subject}")
        # 获取视频尺寸
        video_width, video_height = video_clip.size
        
        # 使用标题专用的字体大小和颜色
        title_font_size = params.title_font_size if hasattr(params, 'title_font_size') else 80
        title_color = params.title_color if hasattr(params, 'title_color') else "#FFFFFF"
        
        # 计算标题的最大宽度（视频宽度的90%）
        max_title_width = video_width * 0.9
        
        # 设置标题行高
        line_height_factor = params.title_line_height_factor if hasattr(params, 'title_line_height_factor') else 1.4
        
        # 自动换行标题文字
        wrapped_title, title_height = wrap_text(
            params.video_subject, 
            max_width=max_title_width, 
            font=font_path, 
            fontsize=title_font_size,
            line_height_factor=line_height_factor
        )
        
        # 创建标题文字剪辑
        title_clip = TextClip(
            text=wrapped_title,
            font=font_path,
            font_size=title_font_size,

            color=title_color,
            stroke_color=params.stroke_color if hasattr(params, 'stroke_color') else "#000000",
            stroke_width=4,

            bg_color=True,
            horizontal_align="center",
            text_align="center",
            interline=title_font_size * (line_height_factor - 1)  # 设置行间距
        )
        
        # 设置标题的位置（顶部居中）
        title_top_margin = params.title_top_margin if hasattr(params, 'title_top_margin') else 0.15
        title_clip = title_clip.with_position(('center', title_top_margin * video_height))
        
        # 设置标题的持续时间为视频时长减去消失时间
        # 添加边界检查，确保时长不为负数
        title_duration_adjustment = params.title_duration_adjustment if hasattr(params, 'title_duration_adjustment') else config.app.get("title_duration_adjustment", 0.5)
        title_duration = max(0, video_clip.duration - title_duration_adjustment)
        title_clip = title_clip.with_duration(title_duration)
        
        # 将标题添加到文字剪辑列表
        title_clips.append(title_clip)
    return title_clips


def add_subtitle(video_clip, subtitle_path, params, font_path):
    """
    为视频添加字幕
    
    Args:
        video_clip: 视频剪辑
        subtitle_path: 字幕文件路径
        params: 视频参数，包含字幕样式和设置
        font_path: 字体文件路径
        
    Returns:
        list: 包含字幕剪辑的列表
    """
    subtitle_clips = []
    if subtitle_path and os.path.exists(subtitle_path) and params.subtitle_enabled:
        video_width, video_height = video_clip.size
        
        def create_text_clip(subtitle_item):
            params.font_size = int(params.font_size)
            params.stroke_width = int(params.stroke_width)
            phrase = subtitle_item[1]
            max_width = video_width * 0.85
            wrapped_txt, txt_height = wrap_text(
                phrase, max_width=max_width, font=font_path, fontsize=params.font_size
            )
            # 设置标题行高
            line_height_factor = params.title_line_height_factor if hasattr(params, 'line_height_factor') else 1.4

            interline = int(params.font_size * (line_height_factor - 1))
            size=(int(max_width), int(txt_height + params.font_size * 0.25 + (interline * (wrapped_txt.count("\n") + 1))))

            _clip = TextClip(
                text=wrapped_txt,
                font=font_path,
                font_size=params.font_size,
                color=params.text_fore_color,
                bg_color=params.text_background_color,

                horizontal_align="center",
                text_align="center",
                interline=interline,
                size=size,

                stroke_color=params.stroke_color if hasattr(params, 'stroke_color') else "#000000",
                stroke_width=int(params.stroke_width) if hasattr(params, 'stroke_width') else 3
            )
            duration = subtitle_item[0][1] - subtitle_item[0][0]
            _clip = _clip.with_start(subtitle_item[0][0])
            _clip = _clip.with_end(subtitle_item[0][1])
            _clip = _clip.with_duration(duration)
            if params.subtitle_position == "bottom":
                _clip = _clip.with_position(("center", video_height * 0.95 - _clip.h))
            elif params.subtitle_position == "top":
                _clip = _clip.with_position(("center", video_height * 0.05))
            elif params.subtitle_position == "custom":
                # Ensure the subtitle is fully within the screen bounds
                margin = 10  # Additional margin, in pixels
                max_y = video_height - _clip.h - margin
                min_y = margin
                custom_y = (video_height - _clip.h) * (params.custom_position / 100)
                custom_y = max(
                    min_y, min(custom_y, max_y)
                )  # Constrain the y value within the valid range
                _clip = _clip.with_position(("center", custom_y))
            else:  # center
                _clip = _clip.with_position(("center", "center"))
            return _clip
        
        def make_textclip(text):
            return TextClip(
                text=text,
                font=font_path,
                font_size=params.font_size,
                horizontal_align="center",
                text_align="center",

                stroke_color=params.stroke_color if hasattr(params, 'stroke_color') else "#000000",
                stroke_width=int(params.stroke_width) if hasattr(params, 'stroke_width') else 5,
            )
        
        sub = SubtitlesClip(
            subtitles=subtitle_path, encoding="utf-8", make_textclip=make_textclip
        )
        for item in sub.subtitles:
            clip = create_text_clip(subtitle_item=item)
            subtitle_clips.append(clip)
    return subtitle_clips


def generate_video(
    video_path: str,
    audio_path: str,
    subtitle_path: str,
    output_file: str,
    params: VideoParams,
):
    aspect = VideoAspect(params.video_aspect)
    video_width, video_height = aspect.to_resolution()

    logger.info(f"generating video: {video_width} x {video_height}")
    logger.info(f"  ① video: {video_path}")
    logger.info(f"  ② audio: {audio_path}")
    logger.info(f"  ③ subtitle: {subtitle_path}")
    logger.info(f"  ④ output: {output_file}")

    # https://github.com/harry0703/MoneyPrinterTurbo/issues/217
    # PermissionError: [WinError 32] The process cannot access the file because it is being used by another process: 'final-1.mp4.tempTEMP_MPY_wvf_snd.mp3'
    # write into the same directory as the output file
    output_dir = os.path.dirname(output_file)

    # 加载原始视频剪辑
    video_clip = VideoFileClip(video_path).without_audio()
    
    # 加载音频剪辑
    audio_clip = AudioFileClip(audio_path).with_effects(
        [afx.MultiplyVolume(params.voice_volume)]
    )

    # 添加BGM
    bgm_file = get_bgm_file(bgm_type=params.bgm_type, bgm_file=params.bgm_file)
    if bgm_file:
        try:
            bgm_clip = AudioFileClip(bgm_file).with_effects(
                [
                    afx.MultiplyVolume(params.bgm_volume),
                    afx.AudioFadeOut(3),
                    afx.AudioLoop(duration=video_clip.duration),
                ]
            )
            audio_clip = CompositeAudioClip([audio_clip, bgm_clip])
        except Exception as e:
            logger.error(f"failed to add bgm: {str(e)}")

    # 将音频添加到视频中
    video_clip = video_clip.with_audio(audio_clip)
    
    # 写入视频文件
    video_clip.write_videofile(
        output_file,
        audio_codec=audio_codec,
        temp_audiofile_path=output_dir,
        threads=params.n_threads or 8,
        logger=None,
        fps=fps,

        codec=video_codec,

        preset='ultrafast',
        bitrate='3000k',
        ffmpeg_params=[
            '-crf', '25',  # 恒定速率因子，值越大质量越低但速度越快
            '-pix_fmt', 'yuv420p',  # 兼容性更好的像素格式
        ]
    )
    video_clip.close()
    del video_clip


def preprocess_video(materials: List[MaterialInfo], clip_duration=4):
    for material in materials:
        if not material.url:
            continue

        ext = utils.parse_extension(material.url)
        try:
            clip = VideoFileClip(material.url)
        except Exception:
            clip = ImageClip(material.url)

        width = clip.size[0]
        height = clip.size[1]
        if width < 480 or height < 480:
            logger.warning(f"low resolution material: {width}x{height}, minimum 480x480 required")
            continue

        if ext in const.FILE_TYPE_IMAGES:
            logger.info(f"processing image: {material.url}")
            # Create an image clip and set its duration to 3 seconds
            clip = (
                ImageClip(material.url)
                .with_duration(clip_duration)
                .with_position("center")
            )
            # Apply a zoom effect using the resize method.
            # A lambda function is used to make the zoom effect dynamic over time.
            # The zoom effect starts from the original size and gradually scales up to 120%.
            # t represents the current time, and clip.duration is the total duration of the clip (3 seconds).
            # Note: 1 represents 100% size, so 1.2 represents 120% size.
            zoom_clip = clip.resized(
                lambda t: 1 + (clip_duration * 0.03) * (t / clip.duration)
            )

            # Optionally, create a composite video clip containing the zoomed clip.
            # This is useful when you want to add other elements to the video.
            final_clip = CompositeVideoClip([zoom_clip])

            # Output the video to a file.
            video_file = f"{material.url}.mp4"
            final_clip.write_videofile(
                video_file,
                fps=30,
                logger=None,
                threads=8,

                preset='ultrafast',
                bitrate='3000k',
                ffmpeg_params=[
                    '-crf', '25',  # 恒定速率因子，值越大质量越低但速度越快
                    '-pix_fmt', 'yuv420p',  # 兼容性更好的像素格式
                ]
            )
            close_clip(clip)
            material.url = video_file
            logger.success(f"image processed: {video_file}")
    return materials