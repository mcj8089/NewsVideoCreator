import math
import os.path
import os
import re
import sys
from os import path
import json
import random

from loguru import logger
from moviepy import ImageClip, VideoFileClip, CompositeVideoClip, AudioFileClip, CompositeAudioClip, afx

# 导入视频编码参数
from app.services.video import audio_codec, video_codec, fps

# 定义项目根目录
root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

from app.config import config
from app.models import const
from app.models.schema import VideoConcatMode, VideoParams, VideoTransitionMode, VideoAspect
from app.services import llm, material, subtitle, video, voice
from app.services import state as sm
from app.utils import utils
from app.utils.image_to_video import ImageToVideoConverter

def add_title_to_video(video_clip, params):
    """
    为视频添加标题
    
    Args:
        video_clip: 视频剪辑对象
        params: 视频参数
        
    Returns:
        VideoFileClip: 添加了标题的视频剪辑
    """
    from app.services import video as video_service
    
    if not params.video_subject:
        return video_clip

    logger.info(f"添加视频标题: {params.video_subject}")
    
    # 准备字体路径
    if params.subtitle_enabled:
        # if not params.font_name:
        #     params.font_name = "MicrosoftYaHeiBold.ttc"

        # 强制使用黑体加粗
        params.font_name = "MicrosoftYaHeiBold.ttc"
        font_path = os.path.join(utils.font_dir(), params.font_name)
        if os.name == "nt":
            font_path = font_path.replace("\\", "/")
        logger.info(f"  字体文件: {font_path}")
    else:
        font_path = ""
    
    # 添加标题
    text_clips = video_service.add_title(video_clip, params, font_path)
    if text_clips:
        video_clip = CompositeVideoClip([video_clip, *text_clips])
    
    return video_clip


def add_subtitle_to_video(video_clip, subtitle_path, params):
    """
    为视频添加字幕
    
    Args:
        video_clip: 视频剪辑对象
        subtitle_path: 字幕文件路径
        params: 视频参数
        
    Returns:
        VideoFileClip: 添加了字幕的视频剪辑
    """
    from app.services import video as video_service
    
    if not params.subtitle_enabled or not subtitle_path or not os.path.exists(subtitle_path):
        return video_clip
    
    logger.info(f"添加字幕: {subtitle_path}")
    
    # 准备字体路径
    if not params.font_name:
        params.font_name = "STHeitiMedium.ttc"
    font_path = os.path.join(utils.font_dir(), params.font_name)
    if os.name == "nt":
        font_path = font_path.replace("\\", "/")
    logger.info(f"  字体文件: {font_path}")
    
    # 添加字幕
    text_clips = video_service.add_subtitle(video_clip, subtitle_path, params, font_path)
    if text_clips:
        video_clip = CompositeVideoClip([video_clip, *text_clips])
    
    return video_clip


def generate_cover(video_path, title_text, task_id, version):
    """
    生成视频封面
    
    Args:
        video_path: 视频路径，可以是字符串或列表
        title_text: 封面标题文本
        task_id: 任务ID
        
    Returns:
        str: 生成的封面图片路径
    """
    from app.utils import utils
    from moviepy import VideoFileClip, ImageClip, TextClip, CompositeVideoClip
    
    # 处理video_path参数，可以是字符串或列表
    if isinstance(video_path, list):
        if not video_path:
            logger.error(f"视频路径列表为空，无法生成封面")
            return ""
        # 从列表中随机选择一个视频路径
        video_path = random.choice(video_path)
        if isinstance(video_path, list):
            video_path = random.choice(video_path)
    
    # 检查视频文件是否存在
    if not os.path.exists(video_path):
        logger.error(f"视频文件不存在: {video_path}")
        return ""
    
    logger.info(f"生成视频封面: {video_path}")
    
    try:
        # 加载视频
        video_clip = VideoFileClip(video_path)
        
        # 随机选择一个时间点
        random_time = random.uniform(0, video_clip.duration)
        
        # 截取帧
        frame = video_clip.get_frame(random_time)
        
        # 创建图片剪辑并设置透明度
        image_clip = ImageClip(frame).with_opacity(0.8)

        # 如果是纵向封面，则设置封面上下为黑色，中间区域放置图片
        if version == "v":
            # 创建黑色背景
            target_size = (1080, 1920)

            # 创建黑色背景（9:16尺寸）
            from moviepy.video.VideoClip import ColorClip
            black_clip = ColorClip(size=target_size, color=(0, 0, 0))

            # 调整原始图片尺寸以适应新背景（保持宽高比，缩放到背景宽度的80%）
            scale_factor = 1
            new_width = int(target_size[0] * scale_factor)
            new_height = int(new_width * (image_clip.size[1] / image_clip.size[0]))  # 保持原始宽高比
            resized_image = image_clip.resized(width=new_width, height=new_height)

            # 合并图片和黑色背景（9:16尺寸）
            image_clip = CompositeVideoClip(
                [black_clip, resized_image.with_position("center")],
                size=target_size
            )

        # 准备字体路径
        font_name = "MicrosoftYaHeiBold.ttc"
        font_path = os.path.join(utils.font_dir(), font_name)
        if os.name == "nt":
            font_path = font_path.replace("\\", "/")

        logger.info(f"  字体文件: {font_path}")

        # 如果title_text没有\n，则将最后4个字符前面加一个\n； 需要确保字符长度> 4
        if "\n" not in title_text and len(title_text) > 4:
            title_text = title_text[:-4] + "\n" + title_text[-4:]

        # 创建文本剪辑
        text_clip = TextClip(
            text=title_text,
            font=font_path,
            font_size=90,
            color='#F9FF35',
            stroke_color='black',
            stroke_width=5,

            horizontal_align="center",
            text_align="center",
        )
        
        # 设置文本位置为中心
        text_clip = text_clip.with_position('center')
        
        # 合成封面
        cover_clip = CompositeVideoClip([image_clip, text_clip], size=image_clip.size)
        
        # 生成封面路径
        cover_path = os.path.join(utils.task_dir(task_id), f"cover-{version}.png")
        
        # 保存封面
        cover_clip.save_frame(cover_path)
        
        # 关闭资源
        video_clip.close()
        image_clip.close()
        text_clip.close()
        cover_clip.close()
        
        logger.info(f"封面生成成功: {cover_path}")
        return cover_path
        
    except Exception as e:
        logger.error(f"生成封面失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return ""


def generate_total_subtitle(task_id, params, video_script, total_audio_path):
    """
    生成总字幕文件
    
    Args:
        task_id: 任务ID
        params: 视频参数
        video_script: 视频脚本
        total_audio_path: 总音频文件路径
        
    Returns:
        str: 生成的字幕文件路径
    """
    logger.info("\n\n## 生成总字幕文件")
    
    if not params.subtitle_enabled:
        return ""
    
    # 检查音频文件是否存在
    if not os.path.exists(total_audio_path):
        logger.error(f"音频文件不存在: {total_audio_path}")
        return ""
    
    logger.info(f"使用音频文件: {total_audio_path}")
    subtitle_path = path.join(utils.task_dir(task_id), "total-subtitle.srt")
    
    # 使用whisper生成字幕
    from app.services import subtitle
    
    # 确保路径中的反斜杠正确转义
    total_audio_path = total_audio_path.replace('\\', '/')
    subtitle_path = subtitle_path.replace('\\', '/')
    
    # 直接使用原音频生成字幕，设置最大字幕长度为20字符
    subtitle.create(audio_file=total_audio_path, subtitle_file=subtitle_path, max_length=15)

    # logger.info("\n\n## 纠正字幕")
    # 纠正字幕会引起错乱
    # subtitle.correct(subtitle_file=subtitle_path, video_script=video_script)
    
    subtitle_lines = subtitle.file_to_subtitles(subtitle_path)
    if not subtitle_lines:
        logger.warning(f"字幕文件无效: {subtitle_path}")
        return ""
    
    logger.info(f"总字幕文件生成成功: {subtitle_path}")

    # 读取生成的字幕文件，验证是否为简体中文
    with open(subtitle_path, 'r', encoding='utf-8') as f:
        subtitle_content = f.read()
    logger.info(f"字幕内容示例: {subtitle_content[:200]}...")
    
    # 替换政治性敏感词汇为星号
    # 从配置文件中读取敏感词汇（逗号分隔字符串）
    sensitive_words_str = config.sensitive.get('words', '')
    # 将逗号分隔的字符串解析为列表，去除空格和空元素
    sensitive_words = [word.strip() for word in sensitive_words_str.split(',') if word.strip()]
    replaced_content = subtitle_content
    for word in sensitive_words:
        # 将每个敏感词替换为相同长度的星号
        replaced_content = replaced_content.replace(word, '*' * len(word))
    
    # 如果有替换发生，写回文件
    if replaced_content != subtitle_content:
        with open(subtitle_path, 'w', encoding='utf-8') as f:
            f.write(replaced_content)
        logger.info("已替换字幕中的政治性敏感词汇")
    
    return subtitle_path


def _generate_subtitle_paths(task_id, params, video_script, sub_makers, audio_files):
    """
    生成字幕路径列表
    
    Args:
        task_id: 任务ID
        params: 参数对象
        video_script: 视频脚本
        sub_makers: 字幕生成器列表
        audio_files: 音频文件列表
        
    Returns:
        tuple: (subtitle_path, subtitle_paths)
            subtitle_path: 主字幕路径
            subtitle_paths: 所有字幕路径列表
    """
    if hasattr(params, 'video_entries') and params.video_entries and len(params.video_entries) > 1:
        # 多字幕情况：为每个条目生成字幕
        subtitle_paths = []
        for idx, (sub_mkr, audio_f, entry) in enumerate(zip(sub_makers, audio_files, params.video_entries)):
            # 获取条目的文本内容
            if isinstance(entry, dict):
                entry_text = entry.get('text', video_script)
            else:
                entry_text = entry.text if hasattr(entry, 'text') and entry.text else video_script
            # 为每个条目生成独立的字幕文件
            entry_subtitle_path = path.join(utils.task_dir(task_id), f"subtitle_{idx + 1}.srt")
            subtitle_path = generate_subtitle(
                task_id, params, entry_text, sub_mkr, audio_f, entry_subtitle_path
            )
            subtitle_paths.append(subtitle_path)
        main_subtitle_path = subtitle_paths[0]  # 使用第一个字幕路径作为主字幕
    else:
        # 单字幕情况
        subtitle_path = generate_subtitle(
            task_id, params, video_script, sub_makers[0], audio_files[0]
        )
        main_subtitle_path = subtitle_path
        subtitle_paths = [subtitle_path]
    return main_subtitle_path, subtitle_paths

def generate_script(task_id, params):
    logger.info("\n\n## generating video script")
    video_script = params.video_script.strip()
    if not video_script:
        video_script = llm.generate_script(
            video_subject=params.video_subject,
            language=params.video_language,
            paragraph_number=params.paragraph_number,
        )
    else:
        logger.debug(f"video script: \n{video_script}")

    if not video_script:
        sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
        logger.error("failed to generate video script.")
        return None

    return video_script

def generate_terms(task_id, params, video_script):
    logger.info("\n\n## generating video terms")
    video_terms = params.video_terms
    
    # 无论是否提供了video_terms，都调用新函数提取事件、标签和关键词来生成video_entries
    # 调用新的函数提取事件、标签和关键词
    event_tags_terms = llm.generate_event_tags_terms(
        video_subject=params.video_subject, video_script=video_script, amount=5
    )
    
    # 检查是否有多个条目
    if isinstance(event_tags_terms, dict) and "entries" in event_tags_terms:
        logger.info(f"Extracted {len(event_tags_terms['entries'])} entries")
        
        # 设置video_entries
        if hasattr(params, 'video_entries'):
            params.video_entries = event_tags_terms['entries']
            
            # 为每个条目确保事件不超过20个字符
            for entry in params.video_entries:
                if 'event' in entry and len(entry['event']) > 20:
                    entry['event'] = entry['event'][:20]
                    logger.info(f"Truncated event to: {entry['event']}")
            
            logger.debug(f"Extracted entries: {utils.to_json(params.video_entries)}")
            
            # 如果没有提供video_terms，合并所有关键词作为默认video_terms
            if not video_terms:
                video_terms = []
                for entry in params.video_entries:
                    if 'keywords' in entry and isinstance(entry['keywords'], list):
                        video_terms.extend(entry['keywords'])
                # 去重
                video_terms = list(set(video_terms))

    else:
        # 单条目处理
        # 设置事件（20字以内）
        if isinstance(event_tags_terms, dict) and "event" in event_tags_terms:
            params.video_event = event_tags_terms["event"][:20]  # 确保不超过20个字符
            logger.info(f"Extracted event: {params.video_event}")

        # 如果没有提供video_terms，使用提取的关键词
        if not video_terms:
            if isinstance(event_tags_terms, dict) and "keywords" in event_tags_terms:
                video_terms = event_tags_terms["keywords"]
            else:
                # 如果新函数失败，回退到原来的函数
                video_terms = llm.generate_terms(
                    video_subject=params.video_subject, video_script=video_script, amount=5
                )
    if isinstance(video_terms, str):
        video_terms = [term.strip() for term in re.split(r"[,，]", video_terms)]
    elif isinstance(video_terms, list):
        video_terms = [term.strip() for term in video_terms]
    else:
        raise ValueError("video_terms must be a string or a list of strings.")

    logger.debug(f"video terms: {utils.to_json(video_terms)}")

    if not video_terms:
        sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
        logger.error("failed to generate video terms.")
        return None

    return video_terms

def save_script_data(task_id, video_script, video_terms, params):
    script_file = path.join(utils.task_dir(task_id), "script.json")
    script_data = {
        "script": video_script,
        "search_terms": video_terms,
        "params": params,
    }

    with open(script_file, "w", encoding="utf-8") as f:
        f.write(utils.to_json(script_data))

def generate_audio(task_id, params, video_script):
    '''
    Generate audio for the video script.
    If a custom audio file is provided, it will be used directly.
    There will be no subtitle maker object returned in this case.
    Otherwise, TTS will be used to generate the audio.
    For local_index video source with multiple entries, generate audio for each entry.
    Returns:
        - audio_files: list of audio file paths (for multiple entries)
        - audio_durations: list of audio durations (for multiple entries)
        - sub_makers: list of subtitle maker objects (for multiple entries)
        OR
        - audio_file: path to the generated or provided audio file (for single entry)
        - audio_duration: duration of the audio in seconds (for single entry)
        - sub_maker: subtitle maker object if TTS is used, None otherwise
    '''
    logger.info("\n\n## generating audio")
    custom_audio_file = params.custom_audio_file
    
    # 检查是否为local_index模式且有多个视频条目
    if hasattr(params, 'video_source') and params.video_source == "local_index" and hasattr(params, 'video_entries') and params.video_entries:
        logger.info(f"Generating audio for {len(params.video_entries)} video entries")
        
        audio_files = []
        audio_durations = []
        sub_makers = []
        
        for entry_idx, entry in enumerate(params.video_entries):
            logger.info(f"\nGenerating audio for entry {entry_idx + 1}")
            
            # 获取条目的文本内容 - 支持字典和对象两种格式
            if isinstance(entry, dict):
                entry_text = entry.get('text', video_script)
            else:
                entry_text = entry.text if hasattr(entry, 'text') and entry.text else video_script
            
            # 生成音频文件路径
            audio_file = path.join(utils.task_dir(task_id), f"audio_{entry_idx + 1}.mp3")
            
            # 使用TTS生成音频
            sub_maker = voice.tts(
                text=entry_text,
                voice_name=voice.parse_voice_name(params.voice_name),
                voice_rate=params.voice_rate,
                # voice_rate=1.0,
                voice_file=audio_file,
            )
            
            if sub_maker is None:
                sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
                logger.error(f"Failed to generate audio for entry {entry_idx + 1}")
                return [], [], []
            
            # 获取音频时长 - 传递audio_file参数以优先从MP3文件获取时长
            audio_duration = math.ceil(voice.get_audio_duration(sub_maker, mp3_file=audio_file))
            if audio_duration == 0:
                sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
                logger.error(f"Failed to get audio duration for entry {entry_idx + 1}")
                return None, None, None
            
            # 将音频信息添加到条目 - 支持字典和对象两种格式
            if isinstance(entry, dict):
                entry['audio_file'] = audio_file
                entry['audio_duration'] = audio_duration
            else:
                entry.audio_file = audio_file
                entry.audio_duration = audio_duration
            
            # 添加到返回列表
            audio_files.append(audio_file)
            audio_durations.append(audio_duration)
            sub_makers.append(sub_maker)
            
            logger.info(f"Generated audio for entry {entry_idx + 1}: {audio_file}, duration: {audio_duration}s")
        
        return audio_files, audio_durations, sub_makers
    
    # 单条目处理逻辑（保持不变）
    if not custom_audio_file or not os.path.exists(custom_audio_file):
        if custom_audio_file:
            logger.warning(
                f"custom audio file not found: {custom_audio_file}, using TTS to generate audio."
            )
        else:
            logger.info("no custom audio file provided, using TTS to generate audio.")
        audio_file = path.join(utils.task_dir(task_id), "audio.mp3")
        sub_maker = voice.tts(
            text=video_script,
            voice_name=voice.parse_voice_name(params.voice_name),
            # voice_rate=params.voice_rate,
            voice_rate=1.0,
            voice_file=audio_file,
        )
        if sub_maker is None:
            sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
            logger.error(
                """failed to generate audio:
1. check if the language of the voice matches the language of the video script.
2. check if the network is available. If you are in China, it is recommended to use a VPN and enable the global traffic mode.
            """.strip()
            )
            return [], [], []
        # 获取音频时长 - 传递audio_file参数以优先从MP3文件获取时长
        audio_duration = math.ceil(voice.get_audio_duration(sub_maker, mp3_file=audio_file))
        if audio_duration == 0:
            sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
            logger.error("failed to get audio duration.")
            return [], [], []
        return [audio_file], [audio_duration], [sub_maker]
    else:
        logger.info(f"using custom audio file: {custom_audio_file}")
        audio_duration = voice.get_audio_duration(custom_audio_file)
        if audio_duration == 0:
            sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
            logger.error("failed to get audio duration from custom audio file.")
            return [], [], []
        return [custom_audio_file], [audio_duration], [None]

def generate_subtitle(task_id, params, video_script, sub_maker, audio_file, subtitle_path=None):
    '''
    Generate subtitle for the video script.
    If subtitle generation is disabled or no subtitle maker is provided, it will return an empty string.
    Otherwise, it will generate the subtitle using the specified provider.
    Returns:
        - subtitle_path: path to the generated subtitle file
    '''
    logger.info("\n\n## generating subtitle")
    if not params.subtitle_enabled or sub_maker is None:
        return ""

    # 如果没有提供字幕路径，使用默认路径
    if not subtitle_path:
        subtitle_path = path.join(utils.task_dir(task_id), "subtitle.srt")
    subtitle_provider = config.app.get("subtitle_provider", "edge").strip().lower()
    logger.info(f"\n\n## generating subtitle, provider: {subtitle_provider}")

    subtitle_fallback = False
    if subtitle_provider == "edge":
        voice.create_subtitle(
            text=video_script, sub_maker=sub_maker, subtitle_file=subtitle_path
        )
        if not os.path.exists(subtitle_path):
            subtitle_fallback = True
            logger.warning("subtitle file not found, fallback to whisper")

    if subtitle_provider == "whisper" or subtitle_fallback:
        # 直接使用原音频生成字幕，设置最大字幕长度为50字符
        subtitle.create(audio_file=audio_file, subtitle_file=subtitle_path, max_length=15)
        logger.info("\n\n## correcting subtitle")
        subtitle.correct(subtitle_file=subtitle_path, video_script=video_script)
    subtitle_lines = subtitle.file_to_subtitles(subtitle_path)
    if not subtitle_lines:
        logger.warning(f"subtitle file is invalid: {subtitle_path}")
        return ""

    return subtitle_path


def _download_and_slice_from_youtube(index_data, index_path, slice_directory, event_to_match, keywords_to_match, used_video_keys, root_dir, params=None, max_retries=3):

    """
    从YouTube下载视频并切片，更新本地索引，然后重新匹配视频

    参数:
    - index_data: 本地索引数据
    - index_path: 索引文件路径
    - slice_directory: 切片目录
    - event_to_match: 事件匹配条件
    - keywords_to_match: 关键词匹配条件
    - used_video_keys: 已使用的视频键集合
    - root_dir: 根目录

    返回:
    - matched_videos: 匹配的视频键列表
    """
    matched_videos = []
    retry_count = 0

    # 创建已采集YouTube链接的存储文件路径
    import os
    youtube_links_file = os.path.join(root_dir, "storage", "youtube_collected_links.json")
    collected_links = set()

    # 尝试读取已采集的链接
    try:
        if os.path.exists(youtube_links_file):
            with open(youtube_links_file, 'r', encoding='utf-8') as f:
                collected_links = set(json.load(f))
    except Exception as e:
        logger.error(f"Failed to read collected YouTube links: {str(e)}")

    # 关键词索引，用于追踪已使用的关键词
    keyword_index = 0
    all_potential_keywords = []
    
    # 准备所有潜在的关键词列表
    if event_to_match:
        all_potential_keywords.append(event_to_match)

    # 添加关键词中的英文关键词
    for keyword in keywords_to_match:
        if keyword and all(ord(c) < 128 for c in keyword):
            all_potential_keywords.append(keyword)
    
    # 如果没有找到英文关键词，添加默认值
    if not all_potential_keywords:
        all_potential_keywords.append("Latest International News Briefs")
    
    # 去重关键词列表
    all_potential_keywords = list(set(all_potential_keywords))
    
    def get_next_keyword():
        """
        获取下一个搜索关键词
        
        返回:
        - search_query: 下一个搜索关键词
        - has_more: 是否还有更多关键词可用
        """
        nonlocal keyword_index
        if keyword_index < len(all_potential_keywords):
            search_query = all_potential_keywords[keyword_index]
            keyword_index += 1
            return search_query, True
        else:
            # 如果所有关键词都已使用，回到第一个并增加重试计数
            keyword_index = 0
            return all_potential_keywords[0], False

    while not matched_videos and retry_count < max_retries:
        retry_count += 1
        logger.info(f"Retry {retry_count}/{max_retries}: No videos matched, trying to download and slice from YouTube")
        
        # 重置关键词索引，以便在每次重试时重新开始尝试关键词
        keyword_index = 0

        try:
            # 导入yt-dlp和moviepy
            import yt_dlp
            # 使用已经导入的VideoFileClip

            # 设置代理（如果有）
            from app.config import proxy as proxy_config
            ydl_opts = {
                # 'format': '18',
                # 'format': 'best[ext=mp4][aspect_ratio>1]',  # 只选择横屏视频 (width > height)
                'quiet': True,
                'no_warnings': True,
            }
            
            # 添加代理配置
            from app.utils.proxy_manager import get_proxy_url, set_proxy
            proxy_url = get_proxy_url(proxy_config)
            if proxy_url:
                ydl_opts['proxy'] = proxy_url
                logger.info(f"YouTube download using proxy: {proxy_url}")
                # 同时设置环境变量代理（防止某些依赖库无法通过yt-dlp配置获取代理）
                set_proxy(proxy_config)
            
            # 添加Cookie支持
            cookie_file = config.youtube.get("cookie_file", "")
            if cookie_file and os.path.exists(cookie_file):
                ydl_opts['cookies'] = cookie_file
                logger.info(f"Using YouTube cookies from: {cookie_file}")
            else:
                logger.warning("No valid YouTube cookie file found. YouTube search may fail with age restrictions or bot detection.")
                logger.warning("To fix this, export cookies from your browser and set cookie_file in config.toml")

            # 搜索YouTube视频
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:

                # 循环尝试所有关键词，直到找到匹配的视频或用尽所有关键词
                has_more_keywords = True
                while not matched_videos and has_more_keywords:
                    # 获取下一个关键词
                    search_query, has_more_keywords = get_next_keyword()

                logger.info(f"Searching YouTube for: {search_query}")
                search_results = ydl.extract_info(f"ytsearch5:{search_query}", download=False)

                # 筛选出时长低于5分钟的视频，如果没有则随机获取一个
                valid_videos = [entry for entry in search_results.get('entries', []) if entry.get('duration') and entry.get('duration') < config.youtube.get("max_video_duration", 600)]

                if not valid_videos:
                    logger.info("\t没有时长低于5分钟的视频，随机获取一个")
                    valid_videos = [entry for entry in search_results.get('entries', []) if entry.get('duration')]
                    if valid_videos:
                        entry = random.choice(valid_videos)
                    else:
                        logger.info(f"\t没有可用视频，跳过: {entry.get('title')}")
                        continue
                else:
                    # 从valid_videos筛选大小最小的视频
                    smallest_entry = None
                    smallest_size = float('inf')
                    
                    for video_entry in valid_videos:
                        formats = video_entry.get('formats', [])
                        # 只考虑包含filesize的格式
                        valid_formats = [f for f in formats if f.get('filesize')]
                        
                        if valid_formats:
                            # 找到该视频的最小格式
                            min_format = min(valid_formats, key=lambda f: f['filesize'])
                            min_size = min_format['filesize']
                            
                            # 如果这是目前找到的最小视频，则更新
                            if min_size < smallest_size:
                                smallest_size = min_size
                                smallest_entry = video_entry
                    
                    # 如果找到了最小视频，就使用它，否则随机选择
                    if smallest_entry:
                        logger.info(f"选择了最小的视频: {smallest_entry.get('title')}, 大小: {smallest_size/(1024*1024):.2f} MB")
                        entry = smallest_entry
                    else:
                        logger.info("无法确定视频大小，随机选择一个")
                        entry = random.choice(valid_videos)

                # 找到未采集过且时长低于5分钟的视频
                video_url = None
                video_name = None
                # 输出entry的信息
                logger.info(f"Entry: {entry.get('title')}, Duration: {entry.get('duration')}, URL: {entry.get('webpage_url')}")

                if entry.get('webpage_url') not in collected_links:
                    video_url = entry.get('webpage_url')
                    video_name = entry.get('title')
                    collected_links.add(video_url)

                if not video_url:
                    logger.info(f"No new YouTube videos found for query: {search_query}")
                    # 如果没有找到视频，继续尝试下一个关键词
                    continue

                # 下载视频
                logger.info(f"Downloading YouTube video:  {video_name} ({video_url})")
                download_path = os.path.join(root_dir, "storage", "youtube_downloads")
                os.makedirs(download_path, exist_ok=True)

                # 使用公共视频下载方法
                from app.services.utils.video_downloader import VideoDownloader
                downloaded_video_path = VideoDownloader.reliable_video_download(
                    video_url,
                    output_dir=download_path,
                    proxy_enabled=True,
                    max_attempts=3
                )
                
                if downloaded_video_path:
                    logger.info(f"YouTube video downloaded successfully: {downloaded_video_path}")
                else:
                    logger.error(f"Failed to download YouTube video: {video_url}")
                    continue

                # 切片视频
                logger.info(f"Slicing downloaded video: {downloaded_video_path}")
                slice_duration = config.index.get("slice_duration", 10)  # 默认切片时长5秒，可以从配置中读取
                clip = VideoFileClip(downloaded_video_path)
                video_duration = clip.duration
                fps = clip.fps

                # 获取当前日期并创建年月目录
                import datetime
                current_date = datetime.datetime.now()
                year_month_dir = current_date.strftime("%Y-%m")
                
                # 创建按年月分类的切片目录
                slice_dir = os.path.join(root_dir, "storage", slice_directory, "youtube", year_month_dir)
                os.makedirs(slice_dir, exist_ok=True)

                # 查找输出目录中现有的最大切片序号
                import re
                max_slice_num = 0
                for file in os.listdir(slice_dir):
                    match = re.match(r'yotube_slice_(\d{4})\.mp4$', file)
                    if match:
                        num = int(match.group(1))
                        if num > max_slice_num:
                            max_slice_num = num

                # 计算切片数量
                total_slices = int(video_duration / slice_duration) + 1
                # 限制切片数量
                max_slice_count = config.youtube.get("max_slice_count", 4)
                total_slices = min(total_slices, max_slice_count)
                
                # 如果提供了用户指定的切片数量且大于0，则使用该数量
                if hasattr(params, 'slice_count') and params.slice_count is not None and params.slice_count > 0:
                    total_slices = min(params.slice_count, max_slice_count)

                # 定义一个数组用来存储所有的切片路径
                slice_paths = []

                # 提取整个视频的音频用于语音识别
                logger.info(f"Extracting full video audio for speech recognition")
                full_audio_filename = f"yotube_full_{os.path.basename(downloaded_video_path).split('.')[0]}.mp3"
                full_audio_path = os.path.join(slice_dir, full_audio_filename)
                
                # 从原始视频clip中提取完整音频
                full_audio_clip = clip.audio
                full_audio_clip.write_audiofile(full_audio_path, logger=None)
                
                # 生成完整音频的字幕文件路径
                full_srt_path = os.path.join(slice_dir, f"yotube_full_{os.path.basename(downloaded_video_path).split('.')[0]}.srt")
                
                # 调用语音识别服务生成完整字幕
                full_transcript_text = ""
                try:
                    from app.services import subtitle as subtitle_service
                    subtitle_service.create(full_audio_path, full_srt_path)
                    
                    # 读取完整识别结果
                    if os.path.exists(full_srt_path):
                        with open(full_srt_path, 'r', encoding='utf-8') as f:
                            full_transcript_text = f.read().strip()
                except Exception as e:
                    logger.error(f"Full video audio processing failed: {e}")
                    import traceback
                    traceback.print_exc()
                
                # 使用LLM提取整个视频的关键词和事件信息
                extracted_keywords = keywords_to_match
                extracted_event = event_to_match if event_to_match else search_query
                
                if full_transcript_text:
                    try:
                        from app.services import llm
                        
                        # 为整个视频生成关键词和事件
                        prompt = f"分析这段完整视频的内容，总结主要关键词、20字符以内的简短事件描述。\n\n"
                        prompt += f"视频信息:\n"
                        prompt += f"- 视频标题: {video_name}\n"
                        prompt += f"- 视频时长: {video_duration:.2f}秒\n"
                        prompt += f"- 语音转录文本:\n{full_transcript_text}\n\n"
                        prompt += f"最终目标:\n"
                        prompt += f"- 从头到尾按顺序返回 关键词、主体和事件。\n"
                        prompt += f"- 简短事件描述，描述中需包含事件参与国家名称、人物、地点等（限制在20字符以内）\n"
                        prompt += f"- 用于视频匹配的关键词、人名、地点、国家名称等，每个关键词最少2个字符（限制在20字符以内）\n\n"

                        prompt += f"关键要求：\n"
                        prompt += f"- 所有事件、关键词不能包含任何空格、括号、引号等特殊字符\n\n"
                        prompt += f"- 返回的关键词、主体和事件必须仅与以下特定领域相关：政治、军事、金融、体育、技术、股票、战争、冲突。\n"
                        prompt += f"- 不要返回单纯的日期、数字、动作、形容词、副词等，需要返回国家名称、人物、地点、事件等有具体意义的词。\n"
                        prompt += f"- 对于国家要返回全名，举个例子，比如'乌美俄会谈未解决领土问题'要返回: 乌克兰、美国、俄罗斯、俄乌战争。\n"
                        prompt += f"- 如果转录文本中包含英文单词，对于每个英文关键词，请同时提供英文单词及其中文翻译。例如：如果关键词是'machine learning'，请返回'machine learning', '机器学习'。\n"

                        prompt += f"返回格式要求:\n\n"
                        prompt += f"Keywords: 关键词1, 关键词2, 关键词3, ...\n"
                        prompt += f"Event: 简短事件描述"
                        
                        # 提取关键词
                        response = llm._generate_response(prompt)
                        if response is not None:
                            response = response.replace("\n", " ").strip()
                            logger.info(f"完整视频关键词提取成功: {response}")

                            # 将当前的搜索词放到extracted_keywords
                            extracted_keywords.append(search_query)

                            if "Keywords:" in response:
                                # 处理关键词部分，支持逗号和分号分隔
                                keywords_part = response.split("Keywords:")[1].split("Event:")[0].strip()
                                # 首先用逗号分割
                                keywords_list = keywords_part.split(",")
                                # 然后处理每个元素，检查是否包含分号
                                for item in keywords_list:
                                    item = item.strip()
                                    if ";" in item:
                                        # 如果包含分号，进一步分割
                                        sub_items = [sub.strip().rstrip(")") for sub in item.split(";" if ";" in item else ",") if sub.strip()]
                                        extracted_keywords.extend(sub_items)
                                    else:
                                        if item:
                                            extracted_keywords.append(item)

                            if "Event:" in response:
                                event_part = response.split("Event:")[1].strip()
                                # 确保事件信息不超过20个字符
                                extracted_event = event_part[:20].strip()

                    except Exception as e:
                        logger.error(f"完整视频关键词提取失败: {e}")
                        import traceback
                        traceback.print_exc()
                
                # 切片处理 - 所有切片共享同一套关键词信息
                for i in range(total_slices):
                    start_time = i * slice_duration
                    end_time = min((i + 1) * slice_duration, video_duration)

                    # 跳过太短的切片
                    if end_time - start_time < 2:
                        continue
                        
                    # 使用全局连续的切片序号
                    current_slice_num = max_slice_num + i + 1

                    logger.info(f"Processing slice {current_slice_num:04d}/{total_slices} ({start_time:.2f}s - {end_time:.2f}s)")

                    # 切片
                    sliced_clip = clip.subclipped(start_time, end_time)

                    # 保存切片
                    slice_filename = f"yotube_slice_{current_slice_num:04d}.mp4"
                    slice_path = os.path.join(slice_dir, slice_filename)
                    sliced_clip.write_videofile(
                        slice_path,
                        fps=fps,
                        codec="libx264",
                        audio_codec="aac",

                        threads=params.n_threads or 8,
                        logger=None,

                        preset='superfast',
                        bitrate='2000k',
                        ffmpeg_params=[
                            '-crf', '23',  # 恒定速率因子，值越大质量越低但速度越快
                            '-pix_fmt', 'yuv420p',  # 兼容性更好的像素格式
                        ]
                    )

                    # 添加到索引数据
                    slice_key = f"youtube/{year_month_dir}/{slice_filename}"
                    slice_paths.append(slice_key)
                    logger.debug(f"已将切片键添加到slice_paths: {slice_key}")

                    # 输出日志slice_key和extracted_keywords
                    logger.info(f"切片 {slice_key} 关键词: {extracted_keywords}")

                    # 获取当前日期
                    import datetime
                    current_date = datetime.datetime.now()
                    
                    if slice_key not in index_data.get("videos", {}):
                        # 如果切片不存在，追加到索引中
                        # 获取源文件名
                        source_filename = '[auto]' + video_name
                        index_data.setdefault("videos", {})[slice_key] = {
                            "slice_num": current_slice_num,
                            "filename": slice_filename,
                            "directory": year_month_dir,
                            "source_filename": source_filename,
                            "start_time": start_time,
                            "end_time": end_time,
                            "duration": end_time - start_time,
                            "keywords": extracted_keywords,
                            "event": extracted_event,
                            "created_at": current_date.strftime("%Y-%m-%d %H:%M:%S")
                        }
                    else:
                        # 如果切片已存在，更新信息
                        existing_data = index_data["videos"][slice_key]
                        # 如果没有源文件名，则添加
                        if "source_filename" not in existing_data:
                            existing_data["source_filename"] = os.path.basename(downloaded_video_path)
                        # 保留原有的创建时间和切片序号
                        created_at = existing_data.get("created_at", current_date.strftime("%Y-%m-%d %H:%M:%S"))
                        existing_slice_num = existing_data.get("slice_num", current_slice_num)
                        # 更新切片信息
                        index_data["videos"][slice_key] = {
                            "slice_num": existing_slice_num,  # 保留原有的切片序号
                            "filename": slice_filename,
                            "directory": year_month_dir,
                            "start_time": start_time,
                            "end_time": end_time,
                            "duration": end_time - start_time,
                            "keywords": extracted_keywords,
                            "event": extracted_event,
                            "created_at": created_at,  # 保留原有创建时间
                            "updated_at": current_date.strftime("%Y-%m-%d %H:%M:%S")  # 添加更新时间
                        }
                    
                    # 更新关键词索引
                    # 先移除旧的关键词关联
                    if slice_key in index_data.get("videos", {}):
                        old_keywords = index_data["videos"][slice_key].get("keywords", [])
                        for keyword in old_keywords:
                            if keyword and keyword.lower() in index_data.get("keywords_index", {}):
                                if slice_key in index_data["keywords_index"][keyword.lower()]:
                                    index_data["keywords_index"][keyword.lower()].remove(slice_key)
                                # 如果该关键词没有关联的切片了，删除该关键词
                                if not index_data["keywords_index"][keyword.lower()]:
                                    del index_data["keywords_index"][keyword.lower()]
                    
                    # 添加新的关键词关联
                    for keyword in extracted_keywords:
                        if keyword:
                            index_data.setdefault("keywords_index", {}).setdefault(keyword.lower(), []).append(slice_key)

                    # 删除切片的MP3和SRT
                    mp3_path = os.path.join(year_month_dir, slice_filename.replace('.mp4', '.mp3'))
                    if os.path.exists(mp3_path):
                        os.remove(mp3_path)
                        logger.info(f"Deleted MP3 file: {mp3_path}")

                    srt_path = os.path.join(year_month_dir, slice_filename.replace('.mp4', '.srt'))
                    if os.path.exists(srt_path):
                        os.remove(srt_path)
                        logger.info(f"Deleted SRT file: {srt_path}")

                clip.close()
                logger.info(f"Video slicing completed, created {total_slices} slices")
                # 输出上面新获取的所有slice_key
                logger.info(f"所有新切片键: {slice_paths}")

                # 确保索引结构完整（即使是新创建的索引）
                if "videos" not in index_data:
                    index_data["videos"] = {}
                if "keywords_index" not in index_data:
                    index_data["keywords_index"] = {}

                # 保存更新后的索引
                with open(index_path, 'w', encoding='utf-8') as f:
                    json.dump(index_data, f, ensure_ascii=False, indent=4)
                logger.info(f"Local index updated with new YouTube slices")

                # 重新尝试匹配
                logger.info(f"Retrying video matching after YouTube download and slicing")

                if not matched_videos and slice_paths:
                    logger.info(f"Matched videos by slice paths: {slice_paths}")
                    matched_videos.extend(slice_paths)

                # 对匹配的视频进行去重
                unique_videos = list(set(matched_videos))
                matched_videos.clear()
                matched_videos.extend(unique_videos)
                logger.info(f"Final matched videos (after deduplication): {matched_videos}")

                # 如果匹配到了视频。可直接返回
                if matched_videos:
                    logger.info(f"Matched videos: {matched_videos}")
                    return matched_videos

        except Exception as e:
            logger.error(f"Error during YouTube download and slicing: {str(e)}")
            import traceback
            traceback.print_exc()
        finally:
            # 无论下载成功还是失败，都要清理代理设置
            from app.utils.proxy_manager import clear_proxy
            clear_proxy()

            # 保存已采集的链接
            try:
                with open(youtube_links_file, 'w', encoding='utf-8') as f:
                    json.dump(list(collected_links), f, ensure_ascii=False, indent=4)
            except Exception as e:
                logger.error(f"Failed to save collected YouTube links: {str(e)}")

    return []

def get_video_materials(task_id, params, video_terms, audio_duration, fetch_method="random"):
    """获取视频素材
    
    根据参数获取视频素材，返回二维数组：
    - 每个元素对应一个事件（或条目）
    - 每个元素包含该事件匹配到的所有视频路径
    
    Args:
        task_id: 任务ID
        params: 参数对象
        video_terms: 视频搜索关键词
        audio_duration: 音频时长
        fetch_method: 视频获取方式，可选值："random"（随机获取）、"latest"（返回最后一个），默认"random"
    
    Returns:
        list[list[str]]: 二维数组，每个元素是事件对应的视频路径列表
    """
    from app.services import video
    if params.video_source == "local":
        logger.info("\n\n## preprocess local materials")



        materials = video.preprocess_video(
            materials=params.video_materials, clip_duration=params.video_clip_duration
        )
        if not materials:
            sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
            logger.error(
                "no valid materials found, please check the materials and try again."
            )
            return None
        # 返回二维数组，local视频源视为单个事件的所有视频
        return [[material_info.url for material_info in materials]]
    elif params.video_source == "local_index":
        logger.info("\n\n## getting videos from local index")
        import json
        import os
        from app.utils import utils
        
        # 从配置中读取索引配置
        index_config = config.index
        index_file = index_config.get("index_file", "video_index.json")
        slice_directory = index_config.get("slice_directory", "sliced_videos")
        
        # 构建索引文件路径
        index_path = os.path.join(root_dir, "storage", slice_directory, index_file)
        if not os.path.exists(index_path):
            logger.info(f"Local index file not found, create one {index_path}")
            # 此处创建一个空的索引文件
            new_index_data = {
                "videos": {},
                "keywords_index": {}
            }
            with open(index_path, 'w', encoding='utf-8') as f:
                json.dump(new_index_data, f, ensure_ascii=False, indent=4)
        
        # 加载索引数据
        try:
            with open(index_path, 'r', encoding='utf-8') as f:
                index_data = json.load(f)
        except Exception as e:
            logger.error(f"Failed to load index file: {str(e)}")
            sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
            return None
        
        # 检查是否有多个视频条目
        if hasattr(params, 'video_entries') and params.video_entries:
            logger.info(f"Processing {len(params.video_entries)} video entries")
            all_selected_videos = []  # 二维数组，每个元素对应一个条目
            
            for entry_idx, entry in enumerate(params.video_entries):
                logger.info(f"\nProcessing entry {entry_idx + 1}: {entry['event'] if isinstance(entry, dict) else getattr(entry, 'event', '')}")
                
                # 获取条目属性 - 支持字典和对象两种格式
                entry_event = entry['event'] if isinstance(entry, dict) else getattr(entry, 'event', '')
                entry_event_en = entry['event_en'] if isinstance(entry, dict) else getattr(entry, 'event_en', '')
                if not entry_event_en:
                    entry_event_en = entry_event

                entry_keywords = entry['keywords'] if isinstance(entry, dict) else getattr(entry, 'keywords', [])
                
                # 准备匹配条件
                event_to_match = entry_event if entry_event else None
                keywords_to_match = entry_keywords if isinstance(entry_keywords, list) else [kw.strip() for kw in entry_keywords.split(",")] if isinstance(entry_keywords, str) else []

                matched_videos = []
                all_videos = []
                keywords_matched = [] # 每个关键词匹配到的数组

                # 首先根据EVENT匹配视频
                if not matched_videos and event_to_match:
                    logger.info(f"No videos matched by keywords, Matching videos by event: {event_to_match}")
                    for video_key, video_info in index_data.get("videos", {}).items():
                        video_event = video_info.get("event", "").lower()
                        event_to_match_lower = event_to_match.lower()
                        # 检查事件是否匹配
                        if event_to_match_lower in video_event:
                            matched_videos.append(video_key)
                            # 输出日志
                            logger.info(f"Matched video: {video_key} with event: {video_event}")

                # 如果没有匹配的标签，则根据Keywords匹配视频
                if keywords_to_match:
                    logger.info(f"Matching by keywords: {keywords_to_match}")
                    keywords_index = index_data.get("keywords_index", {})
                    for keyword in keywords_to_match:
                        keyword_lower = keyword.lower()
                        logger.info(f"Searching for keyword: {keyword_lower}")
                        # 检查关键词是否存在于keywords_index中（忽略大小写）
                        matching_keyword_keys = [key for key in keywords_index if key.lower() == keyword_lower]
                        if not matching_keyword_keys:
                            # 将等于改为包含关系
                            matching_keyword_keys = [key for key in keywords_index if keyword_lower in key.lower()]

                        if matching_keyword_keys:
                            keyword_matched = []
                            for key in matching_keyword_keys:
                                # 将匹配的视频键添加到matched_videos
                                all_videos.extend(keywords_index[key])
                                keyword_matched.extend(keywords_index[key])
                                # 输出日志
                                logger.info(f"Matched videos by keyword '{keyword}': {keywords_index[key]}")
                            keywords_matched.append(keyword_matched)
                        else:

                            # 如果keywords_matched长度已经超过5，那么就跳出循环
                            if len(keywords_matched) > 5:
                                continue

                            # 如果keyword是中文则continue
                            if any('\u4e00' <= char <= '\u9fff' for char in keyword):
                                continue

                            # 如果没有匹配到视频，那么尝试从网络搜索图片，并将图片转为2秒的视频
                            logger.info(f"没有匹配到视频，尝试从网络搜索图片: {keyword}")
                            
                            # 创建图片转视频转换器实例
                            image_to_video_converter = ImageToVideoConverter()
                            
                            # 获取图片和视频
                            image_paths, video_path = image_to_video_converter.get_image_and_video(keyword, duration=6, size=2)
                            
                            if image_paths and video_path:
                                # 将视频路径添加到keywords_matched
                                keyword_matched = [video_path]
                                keywords_matched.append(keyword_matched)
                                all_videos.append(video_path)
                                logger.info(f"成功将图片转换为视频: {video_path}")
                            else:
                                logger.warning(f"图片搜索和转换视频失败: {keyword}")


                    # 匹配事件图片作为压轴视频
                    logger.info(f"尝试从网络搜索图片: {entry_event_en}")
                    image_to_video_converter = ImageToVideoConverter()

                    # 获取图片和视频
                    image_paths, video_path = image_to_video_converter.get_image_and_video(entry_event_en, duration=2, size=1)

                    if image_paths and video_path:
                        # 将视频路径添加到keywords_matched
                        keyword_matched = [video_path]
                        keywords_matched.append(keyword_matched)
                        all_videos.append(video_path)
                        logger.info(f"成功将图片转换为视频: {video_path}")
                    else:
                        logger.warning(f"图片搜索和转换视频失败: {entry_event_en}")


                    # 对于keywords_matched中的每个子数组，每次从每个子数组中取一个item放到matched_videos，然后移除item。如此循环len(keywords_matched)次
                    loop_count = len(keywords_matched)
                    for _ in range(loop_count):
                        for i, keyword_array in enumerate(keywords_matched):
                            if keyword_array:  # 确保子数组不为空

                                # 优先获取名字为slice_的视频
                                slice_videos = [v for v in keyword_array if "slice_" in v]
                                if slice_videos:
                                    # 根据fetch_method处理视频路径列表
                                    if fetch_method == "lastest":
                                        video = slice_videos.pop(-1)
                                    elif fetch_method == "random":
                                        # 随机选择一个视频返回
                                        random_index = random.randint(0, len(slice_videos) - 1)
                                        video = slice_videos.pop(random_index)
                                    else:
                                        video = slice_videos.pop(0)
                                else:
                                    # 根据fetch_method处理视频路径列表
                                    if fetch_method == "lastest":
                                        video = keyword_array.pop(-1)
                                    elif fetch_method == "random":
                                        # 随机选择一个视频返回
                                        random_index = random.randint(0, len(keyword_array) - 1)
                                        video = keyword_array.pop(random_index)
                                    else:
                                        video = keyword_array.pop(0)

                                matched_videos.append(video)
                                logger.info(f"Added video from keyword group {i}: {video}")

                # 对matched_videos排序，将slice_开头的视频放到前面
                matched_videos.sort(key=lambda x: (not x.startswith("slice_"), x))

                min_video_len = 2
                if len(matched_videos) < min_video_len:
                    matched_videos.extend(all_videos);

                # 对匹配的视频进行去重，保持顺序，让后面重复的消失
                matched_videos = list(dict.fromkeys(matched_videos))
                logger.info(f"Final matched videos (after deduplication): {matched_videos}")

                # 此处增加功能，如果没有匹配到视频，则按照事件从Youtube查找、下载、切片，一切完成后再重新匹配；同时需要把采集过的Youtube链接存储到本地，避免重复采集；此行为进行3次，如果3次还没有匹配成功，则继续执行代码
                max_retries = 3
                if not matched_videos:
                    matched_videos = _download_and_slice_from_youtube(
                        index_data=index_data,
                        index_path=index_path,
                        slice_directory=slice_directory,
                        event_to_match=entry_event_en,
                        keywords_to_match=keywords_to_match,
                        used_video_keys=set(),  # 不再限制已使用视频
                        root_dir=root_dir,
                        params=params,
                        max_retries=max_retries
                    )

                logger.info(f"Final matched videos (after sorting): {matched_videos}")

                # 收集所有匹配的视频路径
                event_videos = []
                for video_key in matched_videos:
                    try:
                        selected_video_info = index_data["videos"][video_key]
                    except Exception as e:
                        event_videos.append(video_key)
                        continue

                    # 构建视频文件路径
                    video_filename = selected_video_info["filename"]
                    video_directory = selected_video_info["directory"]
                    video_path = os.path.join(root_dir, "storage", slice_directory, video_directory, video_filename)

                    # 检查视频文件是否存在
                    if not os.path.exists(video_path):
                        logger.error(f"Selected video file not found: {video_path}")
                        continue

                    # 添加到当前事件的视频列表
                    event_videos.append(video_path)

                # 确保至少有一个视频
                if not event_videos or len(event_videos) < min_video_len:
                    logger.info(f"{len(event_videos)} valid video files found for entry {entry_idx + 1}")

                    # 遍历index_data["videos"]中的commom=true的key，将对应的视频路径加入到event_videos
                    for video_key, video_info in index_data.get("videos", {}).items():
                        if video_info.get("common", False):
                            video_filename = video_info["filename"]
                            video_directory = video_info["directory"]
                            video_path = os.path.join(root_dir, "storage", slice_directory, video_directory, video_filename)
                            if os.path.exists(video_path):
                                event_videos.append(video_path)
                                logger.info(f"Added common video: {video_path} to entry {entry_idx + 1}")
                            else:
                                logger.error(f"Common video file not found: {video_path}")

                    # 日志打印
                    logger.info(f"Added {len(event_videos)} common videos to entry {entry_idx + 1}")

                # 将当前事件的所有视频路径添加到结果列表（二维数组）
                all_selected_videos.append(event_videos)
                logger.debug(f"Added video_slices to entry {entry_idx + 1}: {event_videos}")
                
                # 将视频切片信息添加到条目 - 设置为所有匹配的视频路径
                # Ensure entry has video_slices attribute or key
                if isinstance(entry, dict):
                    entry['video_slices'] = event_videos
                else:
                    entry.video_slices = event_videos
                
                logger.info(f"Selected {len(event_videos)} videos for entry {entry_idx + 1}")
            
            # Ensure all entries have video_slices field
            for entry_idx, entry in enumerate(params.video_entries):
                if isinstance(entry, dict):
                    if 'video_slices' not in entry:
                        entry['video_slices'] = []
                        logger.warning(f"Entry {entry_idx + 1} had no video_slices field, added empty list")
                else:
                    if not hasattr(entry, 'video_slices'):
                        entry.video_slices = []
                        logger.warning(f"Entry {entry_idx + 1} had no video_slices attribute, added empty list")
            
            return all_selected_videos
        else:
            return []

def process_video_segment(task_id, index, combined_video_path, final_video_path, current_audio_file, 
                         current_subtitle_path, params, _progress, progress_increment):
    """
    处理单个视频片段的通用方法
    
    Args:
        task_id: 任务ID
        index: 视频片段索引
        combined_video_path: 合成后的视频路径
        final_video_path: 最终视频路径
        current_audio_file: 当前音频文件路径
        current_subtitle_path: 当前字幕文件路径
        params: 视频参数
        _progress: 当前进度
        progress_increment: 进度增量
        
    Returns:
        tuple: (更新后的进度, 最终视频路径, 合成后的视频路径)
    """
    logger.info(f"Generating video segment: {index} => {final_video_path}")
    # 加载原始视频剪辑
    video_clip = VideoFileClip(combined_video_path).without_audio()

    from app.services import video as video_service

    # 1. 添加背景
    logger.info(f"  添加背景")
    video_clip = video_service.add_background(video_clip, params)

    # 2. 加载音频
    logger.info(f"  加载音频")
    audio_clip = AudioFileClip(current_audio_file).with_effects(
        [afx.MultiplyVolume(params.voice_volume)]
    )
    
    # 3. 添加BGM
    logger.info(f"  添加BGM")
    bgm_file = video_service.get_bgm_file(bgm_type=params.bgm_type, bgm_file=params.bgm_file)
    if bgm_file:
        try:
            # 获取原音频长度，将BGM循环到原音频长度而不是视频长度
            original_audio_duration = audio_clip.duration
            bgm_clip = AudioFileClip(bgm_file).with_effects(
                [
                    afx.MultiplyVolume(params.bgm_volume),
                    afx.AudioFadeOut(3),
                    afx.AudioLoop(duration=original_audio_duration),
                ]
            )
            audio_clip = CompositeAudioClip([audio_clip, bgm_clip])
        except Exception as e:
            logger.error(f"  failed to add bgm: {str(e)}")
    
    # 4. 比较视频和音频长度，如果视频更长则切割视频
    logger.info(f"  比较视频和音频长度")
    video_duration = video_clip.duration
    audio_duration = audio_clip.duration
    
    if video_duration > audio_duration:
        logger.info(f"  视频长度 ({video_duration:.2f}s) 大于音频长度 ({audio_duration:.2f}s)，切割视频")
        # 切割视频使其长度匹配音频
        video_clip = video_clip.subclipped(0, audio_duration)
    
    # 5. 添加音频到视频
    logger.info(f"  添加音频到视频")
    video_clip = video_clip.with_audio(audio_clip)
    
    # 6. 准备字体路径
    font_path = ""
    if params.subtitle_enabled:
        if not params.font_name:
            params.font_name = "STHeitiMedium.ttc"
        font_path = os.path.join(utils.font_dir(), params.font_name)
        if os.name == "nt":
            font_path = font_path.replace("\\", "/")
        logger.info(f"  字体文件: {font_path}")

    # 7. 添加标题和字幕
    logger.info(f"  添加标题到视频")
    video_clip = add_title_to_video(video_clip, params)
    
    if params.subtitle_enabled and current_subtitle_path:
        logger.info(f"  添加字幕到视频: {current_subtitle_path}")
        video_clip = add_subtitle_to_video(video_clip, current_subtitle_path, params)
    
    logger.info(f"  视频片段处理完成，包含标题和字幕")
    
    # 8. 写入视频文件
    logger.info(f"  写入视频文件: {final_video_path}")
    output_dir = os.path.dirname(final_video_path)
    video_clip.write_videofile(
        final_video_path,
        audio_codec=video_service.audio_codec,
        temp_audiofile_path=output_dir,
        threads=params.n_threads or 8,
        logger=None,
        fps=video_service.fps,

        preset='superfast',
        bitrate='2000k',
        ffmpeg_params=[
            '-crf', '23',  # 恒定速率因子，值越大质量越低但速度越快
            '-pix_fmt', 'yuv420p',  # 兼容性更好的像素格式
        ]
    )
    video_clip.close()
    del video_clip

    _progress += progress_increment
    sm.state.update_task(task_id, progress=_progress)

    return _progress, final_video_path, combined_video_path


def generate_final_videos(task_id, params, downloaded_videos, audio_files, subtitle_paths ):
    """生成最终视频
    
    处理二维数组的视频素材，将每个音频对应的视频数组合并、切割并与音频合并
    
    Args:
        task_id: 任务ID
        params: 参数对象
        downloaded_videos: 二维数组，每个元素是事件对应的视频路径列表
        audio_files: 音频文件路径列表
        subtitle_paths: 字幕文件路径列表
    
    Returns:
        list[str]: 生成的最终视频路径列表
    """
    final_video_paths = []
    combined_video_paths = []
    
    # 确保utils模块可用
    from app.utils import utils
    
    # 检查是否有多个条目
    has_multiple_entries = hasattr(params, 'video_entries') and params.video_entries and len(params.video_entries) >= 1

    if has_multiple_entries:
        # 多条目情况：每个条目对应一个音频文件和字幕路径
        video_concat_mode = VideoConcatMode.sequential
        logger.info(f"使用顺序连接模式处理多个条目: {video_concat_mode}")
        
        _progress = 50
        for i in range(len(params.video_entries)):
            index = i + 1
            logger.info(f"\n\n## 处理条目 {index} 的视频片段")
            
            # 获取当前条目的视频切片
            entry = params.video_entries[i]
            logger.debug(f"条目 {index} 的类型: {type(entry)}, 内容: {entry}")
            entry_video_slices = entry.get('video_slices', []) if isinstance(entry, dict) else getattr(entry, 'video_slices', [])
            
            # 如果没有专门的视频切片，从downloaded_videos获取视频路径
            if not entry_video_slices and downloaded_videos:
                # 检查downloaded_videos是二维数组还是一维数组
                if i < len(downloaded_videos) and isinstance(downloaded_videos[i], (list, tuple)):
                    # 二维数组：每个条目有自己的视频列表
                    entry_video_slices = downloaded_videos[i]
                else:
                    # 一维数组：所有条目共享相同的视频列表
                    entry_video_slices = downloaded_videos
            
            combined_video_path = path.join(
                utils.task_dir(task_id), f"combined-segment-{index}.mp4"
            )
            logger.info(f"Combining video segment: {index} => {combined_video_path}")
            
            # 使用当前条目的音频文件
            current_audio_file = audio_files[i] if i < len(audio_files) else audio_files[0]
            # 处理空的subtitle_paths
            current_subtitle_path = subtitle_paths[i] if i < len(subtitle_paths) and subtitle_paths else ""

            # 强制横屏处理视频片段
            video.combine_videos(
                combined_video_path=combined_video_path,
                video_paths=entry_video_slices,
                audio_file=current_audio_file,
                # video_aspect=params.video_aspect,
                video_aspect=VideoAspect.landscape,
                video_concat_mode=video_concat_mode,
                video_transition_mode=params.video_transition_mode,
                max_clip_duration=params.video_clip_duration,
                threads=params.n_threads,
            )

            _progress += 50 / len(params.video_entries) / 2
            sm.state.update_task(task_id, progress=_progress)

            final_video_path = path.join(utils.task_dir(task_id), f"final-segment-{index}.mp4")
            
            # 调用通用方法处理视频片段
            _progress, final_path, combined_path = process_video_segment(
                task_id=task_id,
                index=index,
                combined_video_path=combined_video_path,
                final_video_path=final_video_path,
                current_audio_file=current_audio_file,
                current_subtitle_path=current_subtitle_path,
                params=params,
                _progress=_progress,
                progress_increment=50 / len(params.video_entries) / 2
            )

            final_video_paths.append(final_path)
            combined_video_paths.append(combined_path)
    else:
        logger.error("单条视频实现逻辑暂不支持，当前仅支持多条目视频")

    return final_video_paths, combined_video_paths


def generate_head_video(task_id, params, downloaded_videos):
    """
    生成片头视频

    Args:
        task_id: 任务ID
        params: 视频参数
        downloaded_videos: 下载的视频列表

    Returns:
        tuple: (head_voice_file, head_video_file)，失败返回(None, None)
    """
    logger.info(f"\n\n## Generating head video")

    # 生成片头语音
    head_voice_file = path.join(utils.task_dir(task_id), "head-voice.mp3")
    logger.info(f"生成片头语音: {head_voice_file}")

    from app.services import voice
    voice.tts(
        text=params.video_subject,
        voice_name=params.voice_name,
        voice_rate=params.voice_rate,
        # voice_rate=1.0,
        voice_file=head_voice_file,
        voice_volume=params.voice_volume,
    )

    # 检查语音文件是否生成成功
    if not path.exists(head_voice_file):
        logger.error(f"片头语音生成失败: {head_voice_file}")
        sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
        return None, None

    # 合成片头视频
    head_video_file = path.join(utils.task_dir(task_id), "head-video.mp4")
    logger.info(f"合成片头视频: {head_video_file}")

    # 将downloaded_videos转换为video.combine_videos需要的格式
    video_paths = []
    for video_list in downloaded_videos:
        video_paths.append(random.choice(video_list))
        video_paths.append(random.choice(video_list))

    # 确保video_paths不为空
    if not video_paths:
        logger.error("没有可用的视频片段生成片头")
        sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
        return None, None

    # video_paths去重
    video_paths = list(set(video_paths))

    # 合成片头视频，使用顺序模式，max_clip_duration=1
    video.combine_videos(
        combined_video_path=head_video_file,
        video_paths=video_paths,
        audio_file=head_voice_file,  # 使用片头语音作为音频
        # video_aspect=params.video_aspect,
        video_aspect=VideoAspect.landscape,
        video_concat_mode=VideoConcatMode.sequential,
        video_transition_mode=params.video_transition_mode,
        max_clip_duration=1.5,  # 每个视频片段最大时长为1秒
        threads=params.n_threads,
    )

    # 检查片头视频是否生成成功
    if not path.exists(head_video_file):
        logger.error(f"片头视频生成失败: {head_video_file}")
        sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
        return None, None

    logger.info(f"片头视频生成成功: {head_video_file}")
    return head_voice_file, head_video_file



def write_keywords_file(task_id, params):
    """
    从params.video_entries中提取关键词并写入subject.txt文件

    Args:
        task_id: 任务ID
        params: 视频参数
    """
    # 从params.video_entries每个元素中keywords获取5个字以上的中文关键词
    video_terms = []
    for entry in params.video_entries:
        if isinstance(entry, dict):
            if entry.get('keywords'):
                # 过滤出5个字以上的中文关键词
                video_terms.extend([term for term in entry['keywords'] if len(term) >= 5 and any('\u4e00' <= char <= '\u9fff' for char in term)])
        else:
            if hasattr(entry, 'keywords') and entry.keywords:
                # 过滤出5个字以上的中文关键词
                video_terms.extend([term for term in entry.keywords if len(term) >= 5 and any('\u4e00' <= char <= '\u9fff' for char in term)])

    # 将video_terms中每个关键词前面加一个#，后面加一个空格，组成一个字符串
    video_terms_str = " ".join([f"#{term} " for term in video_terms])

    # 在目录下生成一个subject.txt文件，内容为params.video_subject + video_terms_str + “#国际新闻 #国际局势 #热点新闻事件 #全球看点 #国际事件 #大国博弈”
    subject_file_path = path.join(utils.task_dir(task_id), f"subject.txt")
    with open(subject_file_path, "w", encoding="utf-8") as file:
        file.write((params.video_subject + " #国际新闻 #国际局势 #热点新闻事件 #全球看点 #国际事件 #大国博弈 " + video_terms_str).replace("\n", ""))

    logger.info(f"关键词文件写入成功: {subject_file_path}")


def generate_final_video_with_cover_and_titles(task_id, params, downloaded_videos, total_video_path, head_video_file, head_voice_file):
    """
    生成封面、片头和片尾，合成最终视频

    Args:
        task_id: 任务ID
        params: 视频参数
        downloaded_videos: 下载的视频列表
        total_video_path: 合并后的总视频路径
        head_video_file: 片头视频文件路径
        head_voice_file: 片头语音文件路径

    Returns:
        tuple: (final_total_video_path, cover_path_h, cover_path_v)，失败返回(None, None, None)
    """
    from moviepy import VideoFileClip, AudioFileClip, ImageClip, afx, concatenate_videoclips
    import os
    from app.services import video

    # 生成封面图
    # 如果title_text没有\n，则将最后4个字符前面加一个\n； 需要确保字符长度> 4
    if "\n" not in params.video_subject and len(params.video_subject) > 4:
        params.video_subject = params.video_subject[:-4] + "\n" + params.video_subject[-4:]

    cover_path_h = generate_cover( random.choice( downloaded_videos ), params.video_subject, task_id, "h" ) # 横向封面
    cover_path_v = generate_cover( random.choice( downloaded_videos ), params.video_subject, task_id, 'v' ) # 纵向封面

    # 为最终视频添加字幕和标题
    final_total_video_path = path.join(utils.task_dir(task_id), f"total-video-full.mp4")

    try:
        # 加载最终视频
        video_clip = VideoFileClip(total_video_path)

        # 将cover_path_v转成2秒的视频
        from moviepy import ImageClip
        cover_clip_v = ImageClip(cover_path_v).with_duration(1)
        cover_clip_v = cover_clip_v.with_fps(video_clip.fps)
        cover_clip_v = cover_clip_v.with_position("center")
        cover_clip_v = cover_clip_v.resized(video_clip.size)

        # 加载头视频
        head_clip = VideoFileClip(head_video_file)
        audio_clip = AudioFileClip(head_voice_file).with_effects(
            [afx.MultiplyVolume(params.voice_volume)]
        )
        # 添加音频到视频
        head_clip = head_clip.with_audio(audio_clip)
        head_clip = head_clip.with_fps(video_clip.fps)
        head_clip = head_clip.with_position("center")
        # 给head_clip增加背景
        head_clip = video.add_background(head_clip, params)
        # 给head_clip增加标题
        head_clip = add_title_to_video(head_clip, params)
        head_clip = head_clip.resized(video_clip.size)

        # 加载尾部视频, 不加速
        tail_clip = None
        tail_video_file = path.join(utils.root_dir(), "storage", "background", "howaboutyou.mp4")
        if path.exists(tail_video_file):
            tail_clip = VideoFileClip(tail_video_file)
            # 调整tail_clip属性以匹配merged_clip，避免花屏
            tail_clip = video.add_background(tail_clip, params)
            tail_clip = tail_clip.with_fps(video_clip.fps)
            tail_clip = tail_clip.with_position("center")
            tail_clip = tail_clip.resized(video_clip.size)

            merged_clip = concatenate_videoclips([cover_clip_v, head_clip, video_clip, tail_clip])
        else:
            merged_clip = concatenate_videoclips([cover_clip_v, head_clip, video_clip])

        # 写入最终视频
        logger.info(f"写入最终视频文件: {final_total_video_path}")
        output_dir = os.path.dirname(final_total_video_path)
        merged_clip.write_videofile(
            final_total_video_path,
            audio_codec=video.audio_codec,
            temp_audiofile_path=output_dir,
            threads=params.n_threads or 8,
            logger=None,
            fps=video.fps,

            preset='superfast',  # 更高质量的编码
            bitrate='2000k',  # 适当的比特率
            ffmpeg_params=[
                '-crf', '23',  # 更高质量的CRF值
                '-pix_fmt', 'yuv420p',  # 兼容性更好的像素格式
                '-profile:v', 'main',  # 主流配置文件
                '-level', '3.1'  # 适当的编码级别
            ]

            # preset='ultrafast',
            # bitrate='3000k',
            # ffmpeg_params=[
            #     '-crf', '25',  # 恒定速率因子，值越大质量越低但速度越快
            #     '-pix_fmt', 'yuv420p',  # 兼容性更好的像素格式
            # ]
        )

        # 关闭视频剪辑
        video_clip.close()
        del video_clip
        head_clip.close()
        del head_clip

        if tail_clip:
            tail_clip.close()
        merged_clip.close()

        logger.info(f"最终视频生成成功: {final_total_video_path}")
        return final_total_video_path, cover_path_h, cover_path_v

    except Exception as e:
        logger.error(f"生成最终视频失败: {str(e)}")
        # 尝试关闭已打开的剪辑
        try:
            if 'video_clip' in locals():
                video_clip.close()
                del video_clip
            if 'head_clip' in locals():
                head_clip.close()
                del head_clip
            if 'tail_clip' in locals():
                tail_clip.close()
            if 'merged_clip' in locals():
                merged_clip.close()
        except:
            pass
        return None, None, None

def start(task_id, params: VideoParams, stop_at: str = "video"):
    logger.info(f"start task: {task_id}, stop_at: {stop_at}")
    sm.state.update_task(task_id, state=const.TASK_STATE_PROCESSING, progress=5)

    if type(params.video_concat_mode) is str:
        params.video_concat_mode = VideoConcatMode(params.video_concat_mode)

    # 1. Generate script
    video_script = generate_script(task_id, params)
    if not video_script or "Error: " in video_script:
        sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
        return

    sm.state.update_task(task_id, state=const.TASK_STATE_PROCESSING, progress=10)

    if stop_at == "script":
        sm.state.update_task(
            task_id, state=const.TASK_STATE_COMPLETE, progress=100, script=video_script
        )
        return {"script": video_script}

    # 2. Generate terms
    video_terms = ""
    if params.video_source != "local" and params.video_source != "local_index":
        video_terms = generate_terms(task_id, params, video_script)
        if not video_terms:
            sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
            return

    save_script_data(task_id, video_script, video_terms, params)

    if stop_at == "terms":
        sm.state.update_task(
            task_id, state=const.TASK_STATE_COMPLETE, progress=100, terms=video_terms
        )
        return {"script": video_script, "terms": video_terms}

    sm.state.update_task(task_id, state=const.TASK_STATE_PROCESSING, progress=20)

    # 3. Generate audio
    audio_files, audio_durations, sub_makers = generate_audio(
        task_id, params, video_script
    )
    if not audio_files:
        sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
        return

    # 记录音频生成结果
    if len(audio_files) > 1:
        # 多音频情况
        logger.info(f"Generated {len(audio_files)} audio files for multiple entries")
    else:
        # 单音频情况
        logger.info(f"Generated single audio file: {audio_files[0]}, duration: {audio_durations[0]}s")

    sm.state.update_task(task_id, state=const.TASK_STATE_PROCESSING, progress=30)

    if stop_at == "audio":
        if len(audio_files) > 1:
            return {"audio_files": audio_files, "audio_durations": audio_durations}
        else:
            sm.state.update_task(
                task_id,
                state=const.TASK_STATE_COMPLETE,
                progress=100,
                audio_file=audio_files[0],
            )
            return {"audio_file": audio_files[0], "audio_duration": audio_durations[0]}

    # 4. Generate subtitle (only if stop_at is subtitle)
    subtitle_path, subtitle_paths = _generate_subtitle_paths(task_id, params, video_script, sub_makers, audio_files)
    if stop_at == "subtitle":
        # 使用辅助函数生成字幕路径
        sm.state.update_task(
            task_id,
            state=const.TASK_STATE_COMPLETE,
            progress=100,
            subtitle_path=subtitle_path,
        )
        return {"subtitle_path": subtitle_path}

    sm.state.update_task(task_id, state=const.TASK_STATE_PROCESSING, progress=40)

    # 5. Get video materials
    # 根据是否有多个音频文件决定传递单个还是多个音频时长
    if len(audio_durations) > 1:
        downloaded_videos = get_video_materials(
            task_id, params, video_terms, audio_durations, params.fetch_method
        )
    else:
        downloaded_videos = get_video_materials(
            task_id, params, video_terms, audio_durations[0], params.fetch_method
        )
    if not downloaded_videos:
        sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
        return

    if stop_at == "materials":
        sm.state.update_task(
            task_id,
            state=const.TASK_STATE_COMPLETE,
            progress=100,
            materials=downloaded_videos,
        )
        return {"materials": downloaded_videos}

    sm.state.update_task(task_id, state=const.TASK_STATE_PROCESSING, progress=50)

    # 6. Generate final videos
    # 移除字幕路径，不在这个阶段生成字幕
    final_video_paths, combined_video_paths = generate_final_videos(
        task_id, params, downloaded_videos, audio_files, subtitle_paths
    )

    if not final_video_paths:
        sm.state.update_task(task_id, state=const.TASK_STATE_FAILED)
        return

    # 7. 生成片头视频head_video
    head_voice_file, head_video_file = generate_head_video(task_id, params, downloaded_videos)
    if not head_voice_file or not head_video_file:
        return

    # 合成最终的长视频
    total_video_path = path.join(utils.task_dir(task_id), f"total-video.mp4")
    logger.info(f"\n\n## Generating total video: => {total_video_path}")

    # 合并所有分段视频
    if len(final_video_paths) > 1:
        video.combine_videos(
            combined_video_path=total_video_path,
            video_paths=final_video_paths,
            audio_file=None,  # 总视频不使用单独音频，使用各分段视频自带音频
            # 此处使用正常比例
            video_aspect=params.video_aspect,
            video_concat_mode=VideoConcatMode.sequential,
            video_transition_mode=params.video_transition_mode,
            max_clip_duration=None,  # 不限制单个片段时长
            threads=params.n_threads,
        )
        logger.info(f"Total video generated: {total_video_path}")
    else:
        # 如果只有一个视频，直接复制
        import shutil
        shutil.copy2(final_video_paths[0], total_video_path)
        logger.info(f"Total video is the same as the only segment: {total_video_path}")

    # 生成封面、片头和片尾，合成最终视频
    final_total_video_path, cover_path_h, cover_path_v = generate_final_video_with_cover_and_titles(task_id, params, downloaded_videos, total_video_path, head_video_file, head_voice_file)
    if not final_total_video_path:
        return

    # 写入关键词文件
    write_keywords_file(task_id, params)

    logger.success(
        f"task {task_id} finished, generated {len(final_video_paths)} videos."
    )

    # 打开最终文件所在目录
    utils.open_dir(path.dirname(final_total_video_path))

    kwargs = {
        "videos": final_video_paths,
        "combined_videos": combined_video_paths,
        "total_video": total_video_path,
        "script": video_script,
        "terms": video_terms,
        "audio_file": audio_files[0] if audio_files else None,
        "audio_duration": audio_durations[0] if audio_durations else None,
        "subtitle_path": subtitle_paths[0] if subtitle_paths else None,
        "subtitle_paths": subtitle_paths,
        "materials": downloaded_videos,
    }
    sm.state.update_task(
        task_id, state=const.TASK_STATE_COMPLETE, progress=100, **kwargs
    )
    return kwargs

if __name__ == "__main__":
    task_id = "task_id"
    params = VideoParams(
        video_subject= "2026年1月27日中午",
        title_color="#00FFFF",
        title_font_size=55,
        video_script="第2条. 泰国南部",
        video_terms=None,
        video_event=None,
        video_entries=[
            {
                "event": "泰国",
                "event_en": "Explosion and shooting in Thailand's Yala injures 1",
                "keywords": [
                    "泰国"
                ],
                "text": "第1条。泰国2026年1月27日中午",
            },
            {
                "event": "泰国",
                "event_en": "E injures 1",
                "keywords": [
                    "伊朗"
                ],
                "text": "第2条。拉看到了年1月27日中午",
            }
        ],
        video_aspect="9:16",
        video_concat_mode="sequential", # random\sequential
        video_transition_mode="None",
        video_clip_duration=6,
        video_count=1,
        fetch_method="random",
        video_source="local_index",
        video_materials=None,
        custom_audio_file=None,
        video_language="",
        voice_name="zh-CN-YunjianNeural-Male",
        voice_volume=1.0,
        voice_rate=2,
        bgm_type="random",
        bgm_file="",
        bgm_volume=0.2,
        subtitle_enabled=True,
        subtitle_position="custom",
        custom_position=75.0,
        font_name="MicrosoftYaHeiBold.ttc",
        text_fore_color="#FFFFFF",
        text_background_color=True,
        font_size=40,
        stroke_color="#000000",
        stroke_width=1.5,
        n_threads=16,
        paragraph_number=1,
        title_line_height_factor=1.4,
        title_duration_adjustment=0.5,
        title_top_margin=0.15,

        # 背景模糊效果
        # background_type="default",
        # background_file=""

        # background_blur=0.8,
        # background_type="custom_video",
        # background_file= "storage\\temp\\backgrounds\\1.mp4"

        background_type="custom_image",
        background_file= "storage\\temp\\backgrounds\\1.jpeg"
    )
    # start(task_id, params, stop_at="video")

    # 测试生成封面
    generate_cover("D:\\Source\\Python_Work\\MoneyPrinterTurbo\\storage\\tasks\\20260213104401\\combined-segment-1.mp4", "2025n年\n最新消息", "20260213104401", "v")