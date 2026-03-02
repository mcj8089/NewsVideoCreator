import os
import sys
import streamlit as st
from loguru import logger
from moviepy.video.io.VideoFileClip import VideoFileClip
import tempfile
import traceback
import json
import datetime

# Add the root directory of the project to the system path to allow importing modules from the project
root_dir = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if root_dir not in sys.path:
    sys.path.append(root_dir)

# 导入代理管理器
from app.utils.proxy_manager import get_proxy_url, proxy_context

from app.config import config
from app.services import llm
from app.utils import utils
from app.services.video import close_clip

if "HTTPS_PROXY" in os.environ:
    del os.environ["HTTPS_PROXY"]
if "HTTP_PROXY" in os.environ:
    del os.environ["HTTP_PROXY"]

st.set_page_config(
    page_title="Video Slicer - MoneyPrinterTurbo",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="auto",
)

# 添加自定义CSS以限制视频显示高度
st.markdown("""
<style>
    .stVideo {
        max-height: 600px;
        overflow: hidden;
    }
    .stVideo video {
        max-height: 600px;
        object-fit: contain;
    }
</style>
""", unsafe_allow_html=True)

# 定义资源目录
font_dir = os.path.join(root_dir, "resource", "fonts")
i18n_dir = os.path.join(root_dir, "webui", "i18n")
system_locale = utils.get_system_locale()

# 会话状态初始化
if "youtube_url" not in st.session_state:
    st.session_state["youtube_url"] = ""
if "local_video_file" not in st.session_state:
    st.session_state["local_video_file"] = None
if "slice_duration" not in st.session_state:
    st.session_state["slice_duration"] = 10
if "output_dir" not in st.session_state:
    st.session_state["output_dir"] = os.path.join(root_dir, "storage", "sliced_videos")
if "selected_option" not in st.session_state:
    st.session_state["selected_option"] = "Local Video"
if "ui_language" not in st.session_state:
    st.session_state["ui_language"] = "zh"  # 默认使用中文
if "video_path" not in st.session_state:
    st.session_state["video_path"] = None
if "is_slicing" not in st.session_state:
    st.session_state["is_slicing"] = False

# 加载语言文件
locales = utils.load_locales(i18n_dir)

# 创建一个顶部栏，包含标题和语言选择
title_col, lang_col = st.columns([3, 1])

with title_col:
    st.title("🎬 Video Slicer")

with lang_col:
    display_languages = []
    selected_index = 0
    for i, code in enumerate(locales.keys()):
        display_languages.append(f"{code} - {locales[code].get('Language')}")
        if code == st.session_state.get("ui_language", "zh"):  # 默认使用中文
            selected_index = i

    selected_language = st.selectbox(
        "Language / 语言",
        options=display_languages,
        index=selected_index,
        key="top_language_selector",
        label_visibility="collapsed",
    )
    st.session_state["ui_language"] = selected_language.split(" - ")[0]

# 主功能区域
st.markdown("---")

# 视频来源选择
st.header("1. Choose Video Source")
video_source = st.radio(
    "Select video source:",
    ("Local Video", "YouTube URL"),
    index=1 if st.session_state["selected_option"] == "Local Video" else 1,
    key="video_source"
)
st.session_state["selected_option"] = video_source

# 从会话状态获取视频路径
video_path = st.session_state["video_path"]

if video_source == "Local Video":
    uploaded_file = st.file_uploader(
        "Upload a video file:",
        type=["mp4", "avi", "mov", "mkv"],
        key="local_video_uploader"
    )
    if uploaded_file is not None:
        # Save uploaded file to temporary location
        temp_dir = tempfile.gettempdir()
        temp_video_path = os.path.join(temp_dir, uploaded_file.name)
        with open(temp_video_path, "wb") as f:
            f.write(uploaded_file.getbuffer())
        video_path = temp_video_path
        st.session_state["video_path"] = video_path
        # 显示视频
        # st.video(uploaded_file)
        st.success(f"Video uploaded successfully: {uploaded_file.name}")

elif video_source == "YouTube URL":
    col1, col2 = st.columns([3, 1])
    with col1:
        youtube_url = st.text_input(
            "YouTube URL",  # 提供非空标签以符合可访问性要求
            value=st.session_state["youtube_url"],
            key="youtube_url_input",
            placeholder="Enter YouTube URL",
            label_visibility="collapsed"  # 隐藏标签
        )
    st.session_state["youtube_url"] = youtube_url

    with col2:
        download_button = st.button("Download", key="youtube_download_button")

    # 添加下载路径选择
    download_path = st.text_input(
        "Download Path:",
        value=st.session_state.get("download_path", "D:\\Source\\Python_Work\\MoneyPrinterTurbo\\storage\\temp"),
        key="download_path_input"
    )
    st.session_state["download_path"] = download_path

    if youtube_url and download_button:
        try:
            import re
            import os

            # 清理URL
            youtube_url = youtube_url.strip()

            # 处理不同格式的YouTube URL
            if not youtube_url.startswith("http"):
                youtube_url = "https://" + youtube_url

            # 使用VideoDownloader获取视频信息
            from app.services.utils.video_downloader import VideoDownloader
            
            with st.spinner("Fetching video information..."):
                # 获取视频信息
                video_info = VideoDownloader.get_video_info(youtube_url, proxy_enabled=True)
                
                if video_info:
                    # 显示视频信息
                    st.write(f"**Video Title:** {video_info.get('title', 'N/A')}")
                    st.write(f"**Duration:** {video_info.get('duration', 0)} seconds")
                    st.write(f"**Author:** {video_info.get('uploader', 'N/A')}")
                    st.image(video_info.get('thumbnail', ''), width=300)
                else:
                    st.error("Failed to fetch video information.")

            with st.spinner("Downloading video..."):
                # 使用公共方法下载视频
                video_path = VideoDownloader.reliable_video_download(
                    youtube_url,
                    output_dir=download_path,
                    proxy_enabled=True,
                    max_attempts=2
                )
                
                if video_path:
                    st.session_state["video_path"] = video_path
                    st.success(f"YouTube video downloaded successfully!")
                    # 显示视频
                    # st.video(video_path)
                else:
                    st.error("Failed to download video. Please check your network connection or try again later.")
        except Exception as e:
            st.error(f"Error processing YouTube URL: {str(e)}")
            st.info("Please check the URL format and make sure the video is publicly accessible.")
        finally:
            logger.info("YouTube URL processing completed")

# 切片设置
if video_path:
    st.markdown("---")
    st.header("2. Slice Settings")
    
    # 重新显示视频，确保交互后视频不会消失
    st.markdown("### 当前视频")
    st.video(video_path)
    
    # 获取视频信息
    try:
        clip = VideoFileClip(video_path)
        video_duration = clip.duration
        video_width, video_height = clip.size
        fps = clip.fps
        clip.close()
        
        st.write(f"**Video Duration:** {video_duration:.2f} seconds")
        st.write(f"**Resolution:** {video_width}x{video_height}")
        st.write(f"**FPS:** {fps:.1f}")
    except Exception as e:
        st.error(f"Failed to get video information: {str(e)}")
        st.stop()
    
    # 起始切割点设置
    st.markdown("### 切割点选择")
    
    # 初始化会话状态
    if "time_range" not in st.session_state:
        st.session_state["time_range"] = (min(1.0, video_duration), min(50.0, video_duration))
    
    # 时间格式化函数
    def format_time(seconds):
        minutes, secs = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        return f"{int(hours):02d}:{int(minutes):02d}:{int(secs):02d}.{int((secs % 1) * 100):02d}"
    
    # 使用可输入的开始和结束时间替代范围滑块
    st.markdown("#### 输入时间范围：")
    
    # 初始化会话状态中的开始和结束时间（如果不存在）
    if "start_time" not in st.session_state or "end_time" not in st.session_state:
        start_time = min(1.0, video_duration)
        end_time = min(50.0, video_duration)
        st.session_state["start_time"] = start_time
        st.session_state["end_time"] = end_time
    else:
        start_time = st.session_state["start_time"]
        end_time = st.session_state["end_time"]
    
    # 创建两列布局，用于显示开始和结束时间输入框
    col1, col2 = st.columns(2)
    
    with col1:
        new_start_time = st.number_input(
            "Start Time (seconds):",
            min_value=0.0,
            # max_value=end_time - 0.1,  # 确保开始时间小于结束时间
            value=start_time,
            step=0.1,
            key="start_time_input",
            format="%.1f"
        )
    
    with col2:
        new_end_time = st.number_input(
            "End Time (seconds):",
            min_value=new_start_time + 0.1,  # 确保结束时间大于开始时间
            # max_value=video_duration,
            value=end_time,
            step=0.1,
            key="end_time_input",
            format="%.1f"
        )
    
    # 更新会话状态中的起始和结束时间
    st.session_state["start_time"] = new_start_time
    st.session_state["end_time"] = new_end_time
    
    # 更新time_range会话状态，保持向后兼容性
    st.session_state["time_range"] = (new_start_time, new_end_time)
    
    # 更新当前变量
    start_time, end_time = new_start_time, new_end_time
    
    # 显示当前选择的时间范围
    st.markdown(f"**Selected Time Range:** {format_time(start_time)} - {format_time(end_time)}")
    st.markdown(f"**Duration:** {end_time - start_time:.2f} seconds")
    
    # 传统切片设置（可选）
    st.markdown("### 传统切片设置（可选）")
    
    # 切片时长设置
    slice_duration = st.number_input(
        "Slice Duration (seconds):",
        min_value=1.0,
        max_value=30.0,
        value=float(st.session_state["slice_duration"]),
        step=1.0,
        key="slice_duration_input"
    )
    st.session_state["slice_duration"] = slice_duration
    
    # 切片数量设置（基于选择的时间范围）
    selected_duration = end_time - start_time
    max_possible_slices = int(selected_duration // slice_duration)
    if selected_duration % slice_duration > 0:
        max_possible_slices += 1
    
    slice_count = st.number_input(
        "Number of Slices:",
        min_value=1,
        max_value=max_possible_slices if max_possible_slices > 0 else 1,
        value=max_possible_slices if max_possible_slices > 0 else 1,  # 默认值为全部切片
        step=1,
        key="slice_count_input",
        help=f"Maximum possible slices: {max_possible_slices}"
    )
    
    # 视频路径显示
    st.markdown("### 当前视频信息")
    if "video_path" in st.session_state and st.session_state["video_path"]:
        video_path = st.session_state["video_path"]
        # 创建可点击的路径显示
        st.markdown("#### Video Path:")
        
        # 使用st.text_input来显示路径，用户可以直接点击复制
        st.text_input(
            "视频文件路径",
            value=video_path,
            disabled=False,
            key="video_path_display",
            help="点击文本框后可直接复制路径"
        )

    else:
        st.info("请先上传本地视频或输入YouTube URL")
    
    # 输出目录设置
    output_dir = st.text_input(
        "Output Directory:",
        value=st.session_state["output_dir"],
        key="output_dir_input"
    )
    st.session_state["output_dir"] = output_dir
    
    # Whisper模型设置
    st.subheader("语音识别模型设置")
    whisper_model_options = ["tiny", "base", "small", "medium", "large", "large-v3"]
    whisper_model_size = st.selectbox(
        "选择Whisper模型大小 (越小越快，越大越准确)",
        whisper_model_options,
        index=1  # 默认选择base模型
    )

    auto_slice_button = st.button(
        "Auto Slicing", 
        key="auto_slicing_button",
        disabled=st.session_state["is_slicing"],
        type="primary"
    )
    
    slice_only_button = st.button(
        "Slice Only", 
        key="slice_only_button",
        disabled=st.session_state["is_slicing"]
    )

    # 处理切片请求
    if auto_slice_button or slice_only_button:
        if not os.path.exists(output_dir):
            st.error("Output directory does not exist. Please create it first.")
        else:
            st.session_state["is_slicing"] = True
            with st.spinner("Slicing video..."):
                try:
                    # 打开视频
                    clip = VideoFileClip(video_path)
                    # 使用用户指定的切片数量，默认值为全部切片
                    total_slices = slice_count
                    
                    st.write(f"**Total Slices:** {total_slices}")
                    
                    # 创建进度条
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    # 获取当前日期
                    current_date = datetime.datetime.now()
                    year_month_dir = current_date.strftime("%Y-%m")
                    
                    # 创建按年月分类的目录
                    output_dir = os.path.join(st.session_state["output_dir"], year_month_dir)
                    os.makedirs(output_dir, exist_ok=True)
                    
                    # 查找输出目录中现有的最大切片序号
                    import re
                    max_slice_num = 0
                    for file in os.listdir(output_dir):
                        match = re.match(r'slice_(\d{4})\.mp4$', file)
                        if match:
                            num = int(match.group(1))
                            if num > max_slice_num:
                                max_slice_num = num
                    
                    # 获取索引文件路径
                    index_file = config.index.get("index_file", "video_index.json")
                    index_path = os.path.join(st.session_state["output_dir"], index_file)
                    
                    # 加载现有的索引数据
                    index_data = {}
                    if os.path.exists(index_path):
                        with open(index_path, 'r', encoding='utf-8') as f:
                            index_data = json.load(f)
                        
                        # 检查是否为旧格式索引（直接以文件路径为键），如果是则转换为新格式
                        if "videos" not in index_data and index_data:
                            # 创建新的索引结构
                            new_index_data = {
                                "videos": {},
                                "keywords_index": {}
                            }
                            
                            # 转换旧格式数据到新格式
                            for index_key, video_info in index_data.items():
                                # 添加到videos字典
                                new_index_data["videos"][index_key] = video_info
                                
                                # 提取关键词和标签并构建倒排索引
                                keywords = video_info.get("keywords", [])
                                for keyword in keywords:
                                    if keyword not in new_index_data["keywords_index"]:
                                        new_index_data["keywords_index"][keyword] = []
                                    if index_key not in new_index_data["keywords_index"][keyword]:
                                        new_index_data["keywords_index"][keyword].append(index_key)

                            # 更新索引数据
                            index_data = new_index_data
                            
                            # 保存转换后的新格式索引
                            with open(index_path, 'w', encoding='utf-8') as f:
                                json.dump(index_data, f, ensure_ascii=False, indent=4)
                    
                    # 确保索引结构完整（即使是新创建的索引）
                    if "videos" not in index_data:
                        index_data["videos"] = {}
                    if "keywords_index" not in index_data:
                        index_data["keywords_index"] = {}

                    # 记录本次生成的切片信息，用于后续显示
                    st.session_state["current_generated_slices"] = []

                    
                    # 进行切片
                    # 获取用户选择的起始和结束时间
                    user_start_time = st.session_state.get("start_time", 0.0)
                    user_end_time = st.session_state.get("end_time", video_duration)
                    
                    # 计算实际的切片时长，基于用户选择的时间范围
                    actual_duration = user_end_time - user_start_time
                    
                    # 如果用户选择的时间范围小于切片时长，则只生成一个切片
                    if actual_duration < slice_duration:
                        slice_count = 1
                        slice_duration = actual_duration
                    
                    for i in range(slice_count):
                        start_time = user_start_time + i * slice_duration
                        end_time = min(user_start_time + (i + 1) * slice_duration, user_end_time)
                        
                        # 使用现有最大序号+当前索引作为新序号
                        current_slice_num = max_slice_num + i + 1
                        
                        # 保存本次生成的切片索引键（为了后续显示）
                        slice_index_key = f"{year_month_dir}/slice_{current_slice_num:04d}.mp4"
                        
                        status_text.text(f"Processing slice {i+1}/{slice_count} ({start_time:.2f}s - {end_time:.2f}s)")
                        
                        # 切片
                        sliced_clip = clip.subclipped(start_time, end_time)
                        
                        # 保存切片
                        slice_filename = f"slice_{current_slice_num:04d}.mp4"
                        slice_path = os.path.join(output_dir, slice_filename)
                        sliced_clip.write_videofile(slice_path, logger=None, fps=fps, codec="libx264", audio_codec="aac")
                        
                        # 提取音频用于语音识别（仅在自动切片时执行）
                        if auto_slice_button:
                            # 扩展音频范围为切片的3倍（切片前后各一段），但不超出用户选择的时间范围
                            user_start_time = st.session_state.get("start_time", 0.0)
                            user_end_time = st.session_state.get("end_time", video_duration)
                            
                            # 扩展音频范围，但不超出用户选择的时间范围
                            audio_start = max(user_start_time, start_time - slice_duration)
                            audio_end = min(user_end_time, end_time + slice_duration)

                            # 从原始视频中提取扩展范围的音频
                            extended_audio_clip = clip.subclipped(audio_start, audio_end).audio

                            audio_filename = f"slice_{current_slice_num:04d}.mp3"
                            audio_path = os.path.join(output_dir, audio_filename)
                            extended_audio_clip.write_audiofile(audio_path, logger=None)

                            # 提取关键词和主题标签（仅在自动切片或提取关键词时执行）
                            with st.expander(f"Slice {current_slice_num} - Keywords"):
                                try:
                                    # 使用Whisper进行语音识别
                                    from app.services import subtitle as subtitle_service

                                    # 生成字幕文件路径
                                    srt_path = os.path.join(output_dir, f"slice_{current_slice_num:04d}.srt")

                                    # 调用语音识别服务
                                    subtitle_service.create(audio_path, srt_path, whisper_model_size)

                                    # 读取识别结果
                                    transcript_text = ""
                                    if os.path.exists(srt_path):
                                        with open(srt_path, 'r', encoding='utf-8') as f:
                                            transcript_text = f.read().strip()  # Trim whitespace

                                    prompt = f"分析这段视频切片的内容，总结主要关键词、20字符以内的简短事件描述。\n\n"
                                    prompt += f"视频切片信息:\n"
                                    prompt += f"- 视频时间范围: {start_time:.2f} 秒 至 {end_time:.2f} 秒\n"
                                    prompt += f"- 音频上下文范围: {audio_start:.2f} 秒 至 {audio_end:.2f} 秒\n"
                                    prompt += f"- 语音转录文本:\n{transcript_text}\n\n"
                                    prompt += f"最终目标:\n"
                                    prompt += f"- 简短事件描述，描述中需包含事件参与国家名称、人物、地点等（限制在20字符以内）\n"
                                    prompt += f"- 用于视频匹配的关键词、人名、地点、国家名称等，每个关键词最少2个字符（限制在20字符以内）\n\n"
                                    prompt += f"- 所有事件、关键词不能包含任何空格、括号、引号等特殊字符\n\n"

                                    prompt += f"关键要求：\n"
                                    prompt += f"- 返回的关键词、主体和事件必须仅与以下特定领域相关：政治、军事、金融、体育、技术、股票、战争、冲突。\n"
                                    prompt += f"- 不要返回单纯的日期、数字、动作、形容词、副词等，需要返回国家名称、人物、地点、事件等有具体意义的词。\n"
                                    prompt += f"- 如果转录文本中包含英文单词，对于每个英文关键词，请同时提供英文单词及其中文翻译。例如：如果关键词是'machine learning'，请返回'machine learning', '机器学习'。\n"

                                    prompt += f"返回格式要求:\n\n"
                                    prompt += f"Keywords: 关键词1, 关键词2, 关键词3, ...\n"
                                    prompt += f"Event: 简短事件描述"

                                    # 提取关键词
                                    try:
                                        logger.info(f"开始为切片 {current_slice_num} 提取关键词")
                                        logger.debug(f"切片 {current_slice_num} 的字幕内容: {transcript_text}")
                                        logger.debug(f"切片 {current_slice_num} 的LLM提示词: {prompt}")

                                        response = llm._generate_response(prompt)
                                        if response is None:
                                            logger.error(f"切片 {current_slice_num} 关键词提取失败: LLM返回了None值")
                                            st.error(f"切片 {current_slice_num} 关键词提取失败: LLM返回了None值")
                                        else:
                                            response = response.replace("\n", " ").strip()
                                            logger.info(f"切片 {current_slice_num} 关键词提取成功: {response}")

                                            # 保存关键词到文本文件
                                            keyword_file = os.path.join(output_dir, f"slice_{current_slice_num:04d}_keywords.txt")
                                            with open(keyword_file, "w", encoding="utf-8") as f:
                                                f.write(f"Video Slice: {slice_filename}\n")
                                                f.write(f"Time Range: {start_time:.2f}s - {end_time:.2f}s\n\n")
                                                f.write(response)

                                            # 解析关键词、标签和事件信息
                                            keywords = []
                                            event = ""
                                            if "Keywords:" in response:
                                                # 处理关键词部分，支持逗号和分号分隔
                                                keywords_part = response.split("Keywords:")[1].split("Event:")[0].strip()
                                                # 首先用逗号分割
                                                # 同时支持中文逗号和英文逗号分割
                                                keywords_list = [k.strip() for k in keywords_part.replace('，', ',').split(',') if k.strip()]
                                                # 然后处理每个元素，检查是否包含分号
                                                for item in keywords_list:
                                                    item = item.strip()
                                                    if ";" in item:
                                                        # 如果包含分号，进一步分割
                                                        sub_items = [sub.strip().rstrip(")") for sub in item.split(";") if sub.strip()]
                                                        keywords.extend(sub_items)
                                                    else:
                                                        if item:
                                                            keywords.append(item)
                                            if "Event:" in response:
                                                event_part = response.split("Event:")[1].strip()
                                                # 确保事件信息不超过20个字符
                                                event = event_part[:20].strip()

                                            # 添加到索引
                                            index_key = f"{year_month_dir}/{slice_filename}"
                                            # 获取源文件名
                                            source_filename = os.path.basename(video_path)
                                            video_info = {
                                                "slice_num": current_slice_num,
                                                "filename": slice_filename,
                                                "directory": year_month_dir,
                                                "source_filename": source_filename,
                                                "start_time": start_time,
                                                "end_time": end_time,
                                                "duration": end_time - start_time,
                                                "keywords": keywords,
                                                "event": event,
                                                "created_at": current_date.strftime("%Y-%m-%d %H:%M:%S")
                                            }

                                            # 确保索引结构完整
                                            if "videos" not in index_data:
                                                index_data["videos"] = {}
                                            if "keywords_index" not in index_data:
                                                index_data["keywords_index"] = {}

                                            # 添加视频信息
                                            index_data["videos"][index_key] = video_info

                                            # 更新关键词索引
                                            for keyword in keywords:
                                                if keyword not in index_data["keywords_index"]:
                                                    index_data["keywords_index"][keyword] = []
                                                # 避免重复添加同一视频到同一关键词
                                                if index_key not in index_data["keywords_index"][keyword]:
                                                    index_data["keywords_index"][keyword].append(index_key)

                                            # 保存索引文件
                                            with open(index_path, 'w', encoding='utf-8') as f:
                                                json.dump(index_data, f, ensure_ascii=False, indent=4)
                                            
                                            # 添加到本次生成的切片列表
                                            st.session_state["current_generated_slices"].append((index_key, video_info))
                                    except Exception as e:
                                        logger.error(f"切片 {current_slice_num} 关键词提取失败: {e}")
                                        logger.error(f"错误堆栈信息: {traceback.format_exc()}")
                                        st.warning(f"Failed to generate keywords: {str(e)}")
                                        response = ""

                                except Exception as e:
                                    logger.error(f"错误堆栈信息: {traceback.format_exc()}")
                                    st.warning(f"Failed to extract keywords for slice {current_slice_num}: {str(e)}")
                        
                        # 为Slice Only创建基本索引信息（在auto_slice_button条件之外）
                        elif slice_only_button:
                            # 创建基本视频信息索引
                            index_key = f"{year_month_dir}/{slice_filename}"
                            # 获取源文件名
                            source_filename = os.path.basename(video_path)
                            video_info = {
                                "slice_num": current_slice_num,
                                "filename": slice_filename,
                                "directory": year_month_dir,
                                "source_filename": source_filename,
                                "start_time": start_time,
                                "end_time": end_time,
                                "duration": end_time - start_time,
                                "keywords": [],
                                "event": "",
                                "created_at": current_date.strftime("%Y-%m-%d %H:%M:%S")
                            }
                            
                            # 确保索引结构完整
                            if "videos" not in index_data:
                                index_data["videos"] = {}
                            if "keywords_index" not in index_data:
                                index_data["keywords_index"] = {}
                            
                            # 添加视频信息
                            index_data["videos"][index_key] = video_info
                            
                            # 保存索引文件
                            with open(index_path, 'w', encoding='utf-8') as f:
                                json.dump(index_data, f, ensure_ascii=False, indent=4)

                        # 更新进度
                        progress_bar.progress((i + 1) / total_slices)
                    
                    # 关闭视频
                    close_clip(clip)
                    
                    # 处理完成后恢复按钮状态
                    st.session_state["is_slicing"] = False
                    st.success(f"Video slicing completed successfully!\n\nTotal slices: {total_slices}\nOutput directory: {output_dir}")
                    
                    # 删除了下载按钮功能
                    
                    # 显示本次切片结果并提供删除功能
                    st.markdown("---")
                    st.header("Current Sliced Videos")
                    
                    # 获取索引文件路径
                    index_file = config.index.get("index_file", "video_index.json")
                    index_path = os.path.join(st.session_state["output_dir"], index_file)
                    
                    # 加载索引数据
                    index_data = {}
                    if os.path.exists(index_path):
                        with open(index_path, 'r', encoding='utf-8') as f:
                            index_data = json.load(f)
                    
                    # 如果有本次生成的切片，显示结果
                    current_generated_slices = st.session_state.get("current_generated_slices", [])
                    if current_generated_slices:
                        # 按切片序号排序
                        sorted_slices = sorted(current_generated_slices, key=lambda x: x[1]["slice_num"])
                        
                        # 使用横向布局，每行显示多个切片
                        # 根据切片数量决定每行显示的数量
                        num_cols = min(len(sorted_slices), 5)
                        cols = st.columns(num_cols)
                        
                        for i, (index_key, video_info) in enumerate(sorted_slices):
                            slice_filename = video_info["filename"]
                            slice_dir = video_info["directory"]
                            slice_path = os.path.join(st.session_state["output_dir"], slice_dir, slice_filename)
                            
                            if os.path.exists(slice_path):
                                with cols[i % num_cols]:
                                    # 显示视频预览（不设置高度，使用默认高度）
                                    st.video(slice_path)
                                    
                                    # 显示切片信息
                                    st.text(f"Slice {video_info['slice_num']:04d}")
                                    st.text(f"Duration: {video_info['duration']:.2f}s")
                                    
                                    # 显示事件信息
                                    if 'event' in video_info and video_info['event']:
                                        st.markdown("**Event:**")
                                        st.markdown(f"<small>{video_info['event']}</small>", unsafe_allow_html=True)
                                    
                                    # 显示关键词
                                    if 'keywords' in video_info and video_info['keywords']:
                                        st.markdown("**Keywords:**")
                                        keywords_text = ", ".join(video_info['keywords'])
                                        st.markdown(f"<small>{keywords_text}</small>", unsafe_allow_html=True)
                                    
                                    # 删除按钮
                                    if st.button(f"Delete", key=f"delete_{index_key}"):
                                        try:
                                            # 删除视频文件
                                            os.remove(slice_path)
                                            
                                            # 删除相关文件（字幕、关键词等）
                                            files_to_delete = [
                                                os.path.join(st.session_state["output_dir"], slice_dir, f"slice_{video_info['slice_num']:04d}.srt"),
                                                os.path.join(st.session_state["output_dir"], slice_dir, f"slice_{video_info['slice_num']:04d}_keywords.txt")
                                            ]
                                            
                                            for file in files_to_delete:
                                                if os.path.exists(file):
                                                    os.remove(file)
                                            
                                            # 从索引中删除
                                            if index_key in index_data["videos"]:
                                                # 获取视频的关键词和标签
                                                keywords = video_info.get("keywords", [])

                                                # 从关键词索引中移除
                                                for keyword in keywords:
                                                    if keyword in index_data["keywords_index"] and index_key in index_data["keywords_index"][keyword]:
                                                        index_data["keywords_index"][keyword].remove(index_key)
                                                        # 如果关键词没有关联的视频了，删除该关键词
                                                        if not index_data["keywords_index"][keyword]:
                                                            del index_data["keywords_index"][keyword]

                                                # 从视频索引中移除
                                                del index_data["videos"][index_key]
                                                
                                                # 保存更新后的索引
                                                with open(index_path, 'w', encoding='utf-8') as f:
                                                    json.dump(index_data, f, ensure_ascii=False, indent=4)
                                            
                                            st.success(f"Slice {video_info['slice_num']:04d} deleted successfully!")
                                            # 刷新页面以更新显示
                                            st.rerun()
                                        except Exception as e:
                                            st.error(f"Failed to delete slice: {str(e)}")
                                            logger.error(f"删除切片失败: {e}")
                                            logger.error(f"错误堆栈信息: {traceback.format_exc()}")
                    else:
                        st.info("No sliced videos found. Please slice a video first.")
                        
                except Exception as e:
                    st.session_state["is_slicing"] = False
                    st.error(f"Error during video slicing: {str(e)}")
                    logger.error(f"Video slicing error: {str(e)}")



# 页脚
st.markdown("---")
st.markdown("**MoneyPrinterTurbo** - Video Slicer Tool")