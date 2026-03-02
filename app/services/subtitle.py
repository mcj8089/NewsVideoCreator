import json
import os.path
import re
import os
from timeit import default_timer as timer
import zhconv
from app.config import proxy as proxy_config

try:
    from faster_whisper import WhisperModel
except ImportError:
    WhisperModel = None
from loguru import logger

from app.config import config
from app.utils import utils

# 支持的Whisper模型大小
SUPPORTED_MODELS = ["tiny", "base", "small", "medium", "large", "large-v3"]

# 默认模型配置
DEFAULT_MODEL_SIZE = config.whisper.get("model_size", "base")
DEFAULT_DEVICE = config.whisper.get("device", "cpu")
DEFAULT_COMPUTE_TYPE = config.whisper.get("compute_type", "int8")

# 模型缓存，按模型大小存储
model_cache = {}

# 检查CUDA环境的函数，按需调用
def check_cuda_environment():
    try:
        # 延迟导入torch，避免事件循环问题
        import sys
        if 'torch' not in sys.modules:
            import torch
        logger.info(f"PyTorch版本: {torch.__version__}")
        logger.info(f"CUDA可用: {torch.cuda.is_available()}")
        if torch.cuda.is_available():
            logger.info(f"CUDA设备数量: {torch.cuda.device_count()}")
            logger.info(f"当前CUDA设备: {torch.cuda.current_device()}")
            logger.info(f"CUDA设备名称: {torch.cuda.get_device_name(torch.cuda.current_device())}")
            logger.info(f"CUDA设备内存: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.2f} GB")
        else:
            logger.warning("CUDA不可用，将使用CPU")
    except Exception as e:
        logger.warning(f"CUDA环境检查失败: {e}")


def create(audio_file, subtitle_file: str = "", model_size: str = DEFAULT_MODEL_SIZE, max_length: int = 50):
    global model_cache
    
    if WhisperModel is None:
        logger.warning("faster_whisper not available, skipping whisper subtitle generation")
        return ""
    
    # 设置代理环境变量
    from app.utils.proxy_manager import get_proxy_url, set_proxy, clear_proxy
    proxy_url = get_proxy_url(proxy_config)
    if proxy_url:
        set_proxy(proxy_config)
        logger.info(f"设置代理: {proxy_url}")
    else:
        logger.info("未配置代理，使用默认网络设置")
    
    try:
        # 确保模型大小有效
        if model_size not in SUPPORTED_MODELS:
            logger.warning(f"Unsupported model size: {model_size}, using default: {DEFAULT_MODEL_SIZE}")
            model_size = DEFAULT_MODEL_SIZE

        # 检查模型是否已缓存
        if model_size not in model_cache:
            model_path = f"{utils.root_dir()}/models/whisper-{model_size}"
            model_bin_file = f"{model_path}/model.bin"
            if not os.path.isdir(model_path) or not os.path.isfile(model_bin_file):
                model_path = model_size
                logger.info(f"模型文件不存在于本地，将从Hugging Face下载: {model_size}")
            else:
                logger.info(f"使用本地模型文件: {model_path}")

            logger.info(
                f"开始加载模型: {model_path}, 设备: {DEFAULT_DEVICE}, 计算类型: {DEFAULT_COMPUTE_TYPE}"
            )
            # 加载模型前检查CUDA环境
            check_cuda_environment()
            try:
                # 尝试使用指定设备加载模型
                model = WhisperModel(
                    model_size_or_path=model_path, device=DEFAULT_DEVICE, compute_type=DEFAULT_COMPUTE_TYPE
                )
                model_cache[model_size] = model
                logger.success(f"模型加载成功: {model_size}")
            except Exception as e:
                logger.error(f"使用{DEFAULT_DEVICE}加载模型失败: {e}")

                # 如果是CUDA相关错误，尝试降级到CPU
                if "cuda" in str(DEFAULT_DEVICE).lower():
                    logger.warning("CUDA加载失败，尝试使用CPU作为后备方案")
                    try:
                        cpu_model = WhisperModel(
                            model_size_or_path=model_path, device="cpu", compute_type="int8"
                        )
                        model_cache[model_size] = cpu_model
                        logger.success(f"模型已使用CPU加载成功: {model_size}")
                    except Exception as cpu_e:
                        logger.error(f"使用CPU加载模型也失败: {cpu_e}")
                        logger.error(
                            f"********************************************\n"
                            f"模型加载失败可能的原因: \n"
                            f"1. 网络问题导致模型下载失败\n"
                            f"2. CUDA环境配置错误 (缺少cublas64_12.dll等文件)\n"
                            f"3. 模型文件损坏或不完整\n"
                            f"请尝试: \n"
                            f"- 检查网络连接和代理设置\n"
                            f"- 安装CUDA 12.x工具包\n"
                            f"- 手动下载模型到models文件夹\n"
                            f"********************************************\n"
                        )
                        return None
                else:
                    logger.error(
                        f"********************************************\n"
                        f"模型加载失败可能的原因: \n"
                        f"1. 网络问题导致模型下载失败\n"
                        f"2. 模型文件损坏或不完整\n"
                        f"请尝试: \n"
                        f"- 检查网络连接和代理设置\n"
                        f"- 手动下载模型到models文件夹\n"
                        f"********************************************\n"
                    )
                    return None

        model = model_cache[model_size]

        logger.info(f"start, output file: {subtitle_file}")
        if not subtitle_file:
            subtitle_file = f"{audio_file}.srt"

        logger.info(f"开始转录音频: {audio_file}")
        logger.info(f"转录参数: beam_size=5, word_timestamps=True, vad_filter=True")

        segments, info = model.transcribe(
            audio_file,
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500),
            language="zh",  # 使用中文，后续会转换为简体中文
        )

        logger.info(
            f"语言检测结果: '{info.language}', 概率: {info.language_probability:.2f}"
        )

        start = timer()
        subtitles = []

        def recognized(seg_text, seg_start, seg_end):
            seg_text = seg_text.strip()
            if not seg_text:
                return

            # 将繁体中文转换为简体中文
            seg_text = zhconv.convert(seg_text, 'zh-cn')
            
            msg = "[%.2fs -> %.2fs] %s" % (seg_start, seg_end, seg_text)
            logger.debug(msg)

            # 检查字幕长度，如果超过max_length，进行分割
            if len(seg_text) > max_length:
                logger.info(f"句子过长 ({len(seg_text)} 字符)，将进行分割: {seg_text}")
                
                # 使用utils.split_string_by_punctuations分割长句子
                split_segments = utils.split_string_by_punctuations(seg_text)
                
                # 如果分割失败（可能没有标点符号），直接按长度分割
                if not split_segments or len(split_segments) == 1:
                    # 计算每个分割部分的时长
                    total_chars = len(seg_text)
                    segment_duration = seg_end - seg_start
                    
                    # 按max_length分割
                    split_segments = []
                    for i in range(0, total_chars, max_length):
                        split_segments.append(seg_text[i:i+max_length])
                
                # 计算每个分割部分的时长和时间戳
                total_duration = seg_end - seg_start
                total_parts = len(split_segments)
                
                for i, part in enumerate(split_segments):
                    if not part.strip():
                        continue
                    
                    # 计算当前部分的开始和结束时间
                    part_start = seg_start + (total_duration * i / total_parts)
                    part_end = seg_start + (total_duration * (i + 1) / total_parts)
                    
                    # 调整最后一个部分的结束时间，确保与原始结束时间一致
                    if i == total_parts - 1:
                        part_end = seg_end
                    
                    logger.debug(f"分割后: [%.2fs -> %.2fs] %s" % (part_start, part_end, part))
                    subtitles.append(
                        {"msg": part.strip(), "start_time": part_start, "end_time": part_end}
                    )
            else:
                subtitles.append(
                    {"msg": seg_text, "start_time": seg_start, "end_time": seg_end}
                )

        for segment in segments:
            words_idx = 0
            words_len = len(segment.words)

            seg_start = 0
            seg_end = 0
            seg_text = ""

            if segment.words:
                is_segmented = False
                for word in segment.words:
                    if not is_segmented:
                        seg_start = word.start
                        is_segmented = True

                    seg_end = word.end
                    # If it contains punctuation, then break the sentence.
                    seg_text += word.word

                    if utils.str_contains_punctuation(word.word):
                        # remove last char
                        seg_text = seg_text[:-1]
                        if not seg_text:
                            continue

                        recognized(seg_text, seg_start, seg_end)

                        is_segmented = False
                        seg_text = ""

                    if words_idx == 0 and segment.start < word.start:
                        seg_start = word.start
                    if words_idx == (words_len - 1) and segment.end > word.end:
                        seg_end = word.end
                    words_idx += 1

            if not seg_text:
                continue

            recognized(seg_text, seg_start, seg_end)

        end = timer()

        diff = end - start
        logger.info(f"complete, elapsed: {diff:.2f} s")

        idx = 1
        lines = []
        for subtitle in subtitles:
            text = subtitle.get("msg")
            if text:
                lines.append(
                    utils.text_to_srt(
                        idx, text, subtitle.get("start_time"), subtitle.get("end_time")
                    )
                )
                idx += 1

        sub = "\n".join(lines) + "\n"
        with open(subtitle_file, "w", encoding="utf-8") as f:
            f.write(sub)
        logger.info(f"subtitle file created: {subtitle_file}")

    finally:
        # 清除代理设置
        clear_proxy()


def file_to_subtitles(filename):
    if not filename or not os.path.isfile(filename):
        return []

    times_texts = []
    current_times = None
    current_text = ""
    index = 0
    with open(filename, "r", encoding="utf-8") as f:
        for line in f:
            times = re.findall("([0-9]*:[0-9]*:[0-9]*,[0-9]*)", line)
            if times:
                current_times = line
            elif line.strip() == "" and current_times:
                index += 1
                times_texts.append((index, current_times.strip(), current_text.strip()))
                current_times, current_text = None, ""
            elif current_times:
                current_text += line
    return times_texts


def levenshtein_distance(s1, s2):
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)

    if len(s2) == 0:
        return len(s1)

    previous_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row

    return previous_row[-1]


def similarity(a, b):
    distance = levenshtein_distance(a.lower(), b.lower())
    max_length = max(len(a), len(b))
    return 1 - (distance / max_length)


def correct(subtitle_file, video_script):
    subtitle_items = file_to_subtitles(subtitle_file)
    script_lines = utils.split_string_by_punctuations(video_script)

    corrected = False
    new_subtitle_items = []
    script_index = 0
    subtitle_index = 0

    while script_index < len(script_lines) and subtitle_index < len(subtitle_items):
        script_line = script_lines[script_index].strip()
        subtitle_line = subtitle_items[subtitle_index][2].strip()

        if script_line == subtitle_line:
            new_subtitle_items.append(subtitle_items[subtitle_index])
            script_index += 1
            subtitle_index += 1
        else:
            combined_subtitle = subtitle_line
            start_time = subtitle_items[subtitle_index][1].split(" --> ")[0]
            end_time = subtitle_items[subtitle_index][1].split(" --> ")[1]
            next_subtitle_index = subtitle_index + 1

            while next_subtitle_index < len(subtitle_items):
                next_subtitle = subtitle_items[next_subtitle_index][2].strip()
                if similarity(
                    script_line, combined_subtitle + " " + next_subtitle
                ) > similarity(script_line, combined_subtitle):
                    combined_subtitle += " " + next_subtitle
                    end_time = subtitle_items[next_subtitle_index][1].split(" --> ")[1]
                    next_subtitle_index += 1
                else:
                    break

            if similarity(script_line, combined_subtitle) > 0.8:
                logger.warning(
                    f"Merged/Corrected - Script: {script_line}, Subtitle: {combined_subtitle}"
                )
                new_subtitle_items.append(
                    (
                        len(new_subtitle_items) + 1,
                        f"{start_time} --> {end_time}",
                        script_line,
                    )
                )
                corrected = True
            else:
                logger.warning(
                    f"Mismatch - Script: {script_line}, Subtitle: {combined_subtitle}"
                )
                new_subtitle_items.append(
                    (
                        len(new_subtitle_items) + 1,
                        f"{start_time} --> {end_time}",
                        script_line,
                    )
                )
                corrected = True

            script_index += 1
            subtitle_index = next_subtitle_index

    # Process the remaining lines of the script.
    # 跟踪最后一个有效的结束时间
    last_end_time = "00:00:00,000"
    if new_subtitle_items:
        last_end_time = new_subtitle_items[-1][1].split(" --> ")[1]
    
    while script_index < len(script_lines):
        logger.warning(f"Extra script line: {script_lines[script_index]}")
        if subtitle_index < len(subtitle_items):
            new_subtitle_items.append(
                (
                    len(new_subtitle_items) + 1,
                    subtitle_items[subtitle_index][1],
                    script_lines[script_index],
                )
            )
            subtitle_index += 1
        else:
            # 为剩余的脚本行分配合理的时间范围
            # 使用最后一个有效的结束时间作为开始时间
            # 假设每行持续1秒
            import re
            
            # 解析最后一个结束时间
            time_match = re.match(r'(\d+):(\d+):(\d+),(\d+)', last_end_time)
            if time_match:
                hours, minutes, seconds, milliseconds = map(int, time_match.groups())
                
                # 计算新的时间范围（持续1秒）
                new_start_seconds = hours * 3600 + minutes * 60 + seconds + milliseconds / 1000
                new_end_seconds = new_start_seconds + 1
                
                # 转换回SRT时间格式
                def seconds_to_srt_time(seconds):
                    hours = int(seconds // 3600)
                    minutes = int((seconds % 3600) // 60)
                    secs = int(seconds % 60)
                    millis = int((seconds % 1) * 1000)
                    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"
                
                start_time = seconds_to_srt_time(new_start_seconds)
                end_time = seconds_to_srt_time(new_end_seconds)
                time_range = f"{start_time} --> {end_time}"
                
                # 更新最后一个结束时间
                last_end_time = end_time
            else:
                # 如果时间解析失败，使用默认时间范围
                time_range = "00:00:00,000 --> 00:00:01,000"
            
            new_subtitle_items.append(
                (
                    len(new_subtitle_items) + 1,
                    time_range,
                    script_lines[script_index],
                )
            )
        script_index += 1
        corrected = True

    if corrected:
        with open(subtitle_file, "w", encoding="utf-8") as fd:
            for i, item in enumerate(new_subtitle_items):
                fd.write(f"{i + 1}\n{item[1]}\n{item[2]}\n\n")
        logger.info("Subtitle corrected")
    else:
        logger.success("Subtitle is correct")


if __name__ == "__main__":
    task_id = "c12fd1e6-4b0a-4d65-a075-c87abe35a072"
    task_dir = utils.task_dir(task_id)
    subtitle_file = f"{task_dir}/subtitle.srt"
    audio_file = f"{task_dir}/audio.mp3"

    subtitles = file_to_subtitles(subtitle_file)
    print(subtitles)

    script_file = f"{task_dir}/script.json"
    with open(script_file, "r") as f:
        script_content = f.read()
    s = json.loads(script_content)
    script = s.get("script")

    correct(subtitle_file, script)

    subtitle_file = f"{task_dir}/subtitle-test.srt"
    create(audio_file, subtitle_file)