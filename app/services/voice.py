import asyncio
import os
import re
from datetime import datetime, timedelta
from typing import Union, Optional
from xml.sax.saxutils import unescape

import edge_tts
import requests
from edge_tts import SubMaker, submaker
from loguru import logger
from moviepy.video.tools import subtitles
from moviepy.audio.io.AudioFileClip import AudioFileClip


# 实现timedelta_to_srt_timestamp函数，将timedelta对象转换为SRT格式的时间戳
def timedelta_to_srt_timestamp(delta: timedelta) -> str:
    """
    将timedelta对象转换为SRT格式的时间戳字符串
    
    Args:
        delta: timedelta对象
        
    Returns:
        str: SRT格式的时间戳，格式为HH:MM:SS,mmm
    """
    # 计算总秒数
    total_seconds = delta.total_seconds()
    
    # 计算小时、分钟、秒和毫秒
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    milliseconds = int((seconds % 1) * 1000)
    seconds = int(seconds)
    
    # 格式化输出为SRT时间戳格式
    return f"{int(hours):02d}:{int(minutes):02d}:{seconds:02d},{milliseconds:03d}"

from app.config import config
from app.utils import utils


def get_siliconflow_voices() -> list[str]:
    """
    获取硅基流动的声音列表

    Returns:
        声音列表，格式为 ["siliconflow:FunAudioLLM/CosyVoice2-0.5B:alex", ...]
    """
    # 硅基流动的声音列表和对应的性别（用于显示）
    voices_with_gender = [
        ("FunAudioLLM/CosyVoice2-0.5B", "alex", "Male"),
        ("FunAudioLLM/CosyVoice2-0.5B", "anna", "Female"),
        ("FunAudioLLM/CosyVoice2-0.5B", "bella", "Female"),
        ("FunAudioLLM/CosyVoice2-0.5B", "benjamin", "Male"),
        ("FunAudioLLM/CosyVoice2-0.5B", "charles", "Male"),
        ("FunAudioLLM/CosyVoice2-0.5B", "claire", "Female"),
        ("FunAudioLLM/CosyVoice2-0.5B", "david", "Male"),
        ("FunAudioLLM/CosyVoice2-0.5B", "diana", "Female"),
    ]

    # 添加siliconflow:前缀，并格式化为显示名称
    return [
        f"siliconflow:{model}:{voice}-{gender}"
        for model, voice, gender in voices_with_gender
    ]


def get_gemini_voices() -> list[str]:
    """
    获取Gemini TTS的声音列表

    Returns:
        声音列表，格式为 ["gemini:Zephyr-Female", "gemini:Puck-Male", ...]
    """
    # Gemini TTS支持的语音列表
    voices_with_gender = [
        ("Zephyr", "Female"),
        ("Puck", "Male"),
        ("Charon", "Male"),
        ("Kore", "Female"),
        ("Fenrir", "Male"),
        ("Aoede", "Female"),
        ("Thalia", "Female"),
        ("Sage", "Male"),
        ("Echo", "Female"),
        ("Harmony", "Female"),
        ("Lux", "Female"),
        ("Nova", "Female"),
        ("Vale", "Male"),
        ("Orion", "Male"),
        ("Atlas", "Male"),
    ]

    # 添加gemini:前缀，并格式化为显示名称
    return [
        f"gemini:{voice}-{gender}"
        for voice, gender in voices_with_gender
    ]


def get_all_azure_voices(filter_locals=None) -> list[str]:
    azure_voices_str = """
Name: zh-CN-XiaoxiaoNeural
Gender: Female

Name: zh-CN-XiaoyiNeural
Gender: Female

Name: zh-CN-YunjianNeural
Gender: Male

Name: zh-CN-YunxiNeural
Gender: Male

Name: zh-CN-YunxiaNeural
Gender: Male

Name: zh-CN-YunyangNeural
Gender: Male

Name: zh-CN-liaoning-XiaobeiNeural
Gender: Female

Name: zh-CN-shaanxi-XiaoniNeural
Gender: Female

Name: zh-HK-HiuGaaiNeural
Gender: Female

Name: zh-HK-HiuMaanNeural
Gender: Female

Name: zh-HK-WanLungNeural
Gender: Male

Name: zh-TW-HsiaoChenNeural
Gender: Female

Name: zh-TW-HsiaoYuNeural
Gender: Female

Name: zh-TW-YunJheNeural
Gender: Male

Name: en-US-AnaNeural
Gender: Female

Name: en-US-AndrewMultilingualNeural
Gender: Male

Name: en-US-AndrewNeural
Gender: Male

Name: en-US-AriaNeural
Gender: Female

Name: en-US-AvaMultilingualNeural
Gender: Female

Name: en-US-AvaNeural
Gender: Female

Name: en-US-BrianMultilingualNeural
Gender: Male

Name: en-US-BrianNeural
Gender: Male

Name: en-US-ChristopherNeural
Gender: Male

Name: en-US-EmmaMultilingualNeural
Gender: Female

Name: en-US-EmmaNeural
Gender: Female

Name: en-US-EricNeural
Gender: Male

Name: en-US-GuyNeural
Gender: Male

Name: en-US-JennyNeural
Gender: Female

Name: en-US-MichelleNeural
Gender: Female

Name: en-US-RogerNeural
Gender: Male

Name: en-US-SteffanNeural
Gender: Male
    """.strip()
    voices = []
    # 定义正则表达式模式，用于匹配 Name 和 Gender 行
    pattern = re.compile(r"Name:\s*(.+)\s*Gender:\s*(.+)\s*", re.MULTILINE)
    # 使用正则表达式查找所有匹配项
    matches = pattern.findall(azure_voices_str)

    for name, gender in matches:
        # 应用过滤条件
        if filter_locals and any(
            name.lower().startswith(fl.lower()) for fl in filter_locals
        ):
            voices.append(f"{name}-{gender}")
        elif not filter_locals:
            voices.append(f"{name}-{gender}")

    voices.sort()
    return voices


def parse_voice_name(name: str):
    # zh-CN-XiaoyiNeural-Female
    # zh-CN-YunxiNeural-Male
    # zh-CN-XiaoxiaoMultilingualNeural-V2-Female
    name = name.replace("-Female", "").replace("-Male", "").strip()
    return name


def is_azure_v2_voice(voice_name: str):
    voice_name = parse_voice_name(voice_name)
    if voice_name.endswith("-V2"):
        return voice_name.replace("-V2", "").strip()
    return ""


def is_siliconflow_voice(voice_name: str):
    """检查是否是硅基流动的声音"""
    return voice_name.startswith("siliconflow:")


def is_gemini_voice(voice_name: str):
    """检查是否是Gemini TTS的声音"""
    return voice_name.startswith("gemini:")


def tts(
    text: str,
    voice_name: str,
    voice_rate: float,
    voice_file: str,
    voice_volume: float = 1.0,
) -> Union[SubMaker, None]:
    if is_azure_v2_voice(voice_name):
        return azure_tts_v2(text, voice_name, voice_file)
    elif is_siliconflow_voice(voice_name):
        # 从voice_name中提取模型和声音
        # 格式: siliconflow:model:voice-Gender
        parts = voice_name.split(":")
        if len(parts) >= 3:
            model = parts[1]
            # 移除性别后缀，例如 "alex-Male" -> "alex"
            voice_with_gender = parts[2]
            voice = voice_with_gender.split("-")[0]
            # 构建完整的voice参数，格式为 "model:voice"
            full_voice = f"{model}:{voice}"
            return siliconflow_tts(
                text, model, full_voice, voice_rate, voice_file, voice_volume
            )
        else:
            logger.error(f"Invalid siliconflow voice name format: {voice_name}")
            return None
    elif is_gemini_voice(voice_name):
        # 从voice_name中提取声音名称
        # 格式: gemini:voice-Gender
        parts = voice_name.split(":")
        if len(parts) >= 2:
            # 移除性别后缀，例如 "Zephyr-Female" -> "Zephyr"
            voice_with_gender = parts[1]
            voice = voice_with_gender.split("-")[0]
            return gemini_tts(text, voice, voice_rate, voice_file, voice_volume)
        else:
            logger.error(f"Invalid gemini voice name format: {voice_name}")
            return None
    return azure_tts_v1(text, voice_name, voice_rate, voice_file)


def convert_rate_to_percent(rate: float) -> str:
    if rate == 1.0:
        return "+0%"
    percent = round((rate - 1.0) * 100)
    if percent > 0:
        return f"+{percent}%"
    else:
        return f"{percent}%"


def azure_tts_v1(
    text: str, voice_name: str, voice_rate: float, voice_file: str
) -> Union[SubMaker, None]:
    voice_name = parse_voice_name(voice_name)
    text = text.strip()
    rate_str = convert_rate_to_percent(voice_rate)
    try:
        logger.info(f"开始生成语音，语音名称: {voice_name}")

        # 设置代理环境变量（支持WSS协议）
        from app.config import proxy as proxy_config
        from app.utils.proxy_manager import get_proxy_url, set_proxy, clear_proxy
        proxy_url = get_proxy_url(proxy_config)
        if proxy_url:
            set_proxy(proxy_config)
            logger.info(f"设置代理: {proxy_url}")

        async def _do() -> SubMaker:
            # 创建合成实例，尝试显式启用WordBoundary事件
            communicate = edge_tts.Communicate(text, voice_name, rate=rate_str)
            sub_maker = edge_tts.SubMaker()
            logger.debug(f"SubMaker实例创建成功，类型: {type(sub_maker)}")
            logger.debug(f"SubMaker方法列表: {[m for m in dir(sub_maker) if not m.startswith('_')]}")

            with open(voice_file, "wb") as file:
                async for chunk in communicate.stream():
                    # logger.debug(f"收到chunk: type={chunk.get('type')}, keys={list(chunk.keys())}")
                    if chunk["type"] == "audio":
                        file.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        logger.debug(f"WordBoundary内容: {chunk}")
                        # 添加条件检查
                        if hasattr(sub_maker, 'feed'):
                            logger.debug("使用feed方法处理WordBoundary")
                            try:
                                sub_maker.feed(chunk)
                                logger.debug(f"处理后cues: {sub_maker.cues}")
                            except Exception as e:
                                logger.error(f"feed方法调用失败: {str(e)}")
                        else:
                            logger.error("错误: SubMaker没有feed方法!")
            return sub_maker

        try:
            # 在调试环境中改进事件循环管理
            if "PYDEVD_LOAD_VALUES_ASYNC" in os.environ:
                # 调试模式：使用现有的事件循环或创建新的
                loop = asyncio.get_event_loop()
                if loop.is_closed():
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                sub_maker = loop.run_until_complete(_do())
                # 等待所有任务完成
                loop.run_until_complete(asyncio.gather(*asyncio.all_tasks(loop)))
                loop.close()
            else:
                # 正常模式
                sub_maker = asyncio.run(_do())
        except RuntimeError as e:
            # 处理事件循环已关闭的情况
            if "Event loop is closed" in str(e):
                logger.warning("事件循环已关闭，创建新的事件循环")
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                sub_maker = loop.run_until_complete(_do())
                loop.close()
            else:
                raise
                
        if not sub_maker:
            logger.warning("失败: sub_maker为None")
            return None

        # 检查subtitle属性
        logger.debug(f"SubMaker属性列表: {[attr for attr in dir(sub_maker) if not attr.startswith('_')]}")
        if hasattr(sub_maker, 'cues'):
            logger.debug(f"sub_maker.cues: {sub_maker.cues}")
        elif hasattr(sub_maker, 'subs'):
            logger.debug(f"sub_maker.subs: {sub_maker.subs}")
        elif hasattr(sub_maker, 'subtitles'):
            logger.debug(f"sub_maker.subtitles: {sub_maker.subtitles}")
        else:
            logger.error("错误: SubMaker没有cues、subs或subtitles属性!")
            return None

        # 测试获取SRT内容
        if hasattr(sub_maker, 'get_srt'):
            srt_content = sub_maker.get_srt()
            logger.debug(f"SRT内容:\n{srt_content}")

        logger.info(f"生成完成，输出文件: {voice_file}")
        return sub_maker
    except Exception as e:
        logger.error(f"失败，错误: {str(e)}")
        import traceback
        traceback.print_exc()
        return None
    finally:
        # 清除代理设置
        clear_proxy()


def siliconflow_tts(
    text: str,
    model: str,
    voice: str,
    voice_rate: float,
    voice_file: str,
    voice_volume: float = 1.0,
) -> Union[SubMaker, None]:
    """
    使用硅基流动的API生成语音

    Args:
        text: 要转换为语音的文本
        model: 模型名称，如 "FunAudioLLM/CosyVoice2-0.5B"
        voice: 声音名称，如 "FunAudioLLM/CosyVoice2-0.5B:alex"
        voice_rate: 语音速度，范围[0.25, 4.0]
        voice_file: 输出的音频文件路径
        voice_volume: 语音音量，范围[0.6, 5.0]，需要转换为硅基流动的增益范围[-10, 10]

    Returns:
        SubMaker对象或None
    """
    text = text.strip()
    api_key = config.siliconflow.get("api_key", "")

    if not api_key:
        logger.error("SiliconFlow API key is not set")
        return None

    # 将voice_volume转换为硅基流动的增益范围
    # 默认voice_volume为1.0，对应gain为0
    gain = voice_volume - 1.0
    # 确保gain在[-10, 10]范围内
    gain = max(-10, min(10, gain))

    url = "https://api.siliconflow.cn/v1/audio/speech"

    payload = {
        "model": model,
        "input": text,
        "voice": voice,
        "response_format": "mp3",
        "sample_rate": 32000,
        "stream": False,
        "speed": voice_rate,
        "gain": gain,
    }

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    for i in range(3):  # 尝试3次
        try:
            logger.info(
                f"start siliconflow tts, model: {model}, voice: {voice}, try: {i + 1}"
            )

            response = requests.post(url, json=payload, headers=headers)

            if response.status_code == 200:
                # 保存音频文件
                with open(voice_file, "wb") as f:
                    f.write(response.content)

                # 创建一个空的SubMaker对象
                sub_maker = SubMaker()

                # 获取音频文件的实际长度
                try:
                    # 尝试使用moviepy获取音频长度
                    from moviepy import AudioFileClip

                    audio_clip = AudioFileClip(voice_file)
                    audio_duration = audio_clip.duration
                    audio_clip.close()

                    # 将音频长度转换为100纳秒单位（与edge_tts兼容）
                    audio_duration_100ns = int(audio_duration * 10000000)

                    # 使用文本分割来创建更准确的字幕
                    # 将文本按标点符号分割成句子
                    sentences = utils.split_string_by_punctuations(text)

                    if sentences:
                        # 计算每个句子的大致时长（按字符数比例分配）
                        total_chars = sum(len(s) for s in sentences)
                        
                        # 考虑voice_rate对时长的影响
                        # 当voice_rate>1时，实际时长会缩短；当voice_rate<1时，实际时长会延长
                        # 但是audio_duration_100ns已经是实际音频的时长，所以不需要额外调整
                        char_duration = (
                            audio_duration_100ns / total_chars if total_chars > 0 else 0
                        )

                        current_offset = 0
                        for sentence in sentences:
                            if not sentence.strip():
                                continue

                            # 计算当前句子的时长
                            sentence_chars = len(sentence)
                            sentence_duration = int(sentence_chars * char_duration)

                            # 添加到SubMaker
                            sub_maker.subs.append(sentence)
                            sub_maker.offset.append(
                                (current_offset, current_offset + sentence_duration)
                            )

                            # 更新偏移量
                            current_offset += sentence_duration
                    else:
                        # 如果无法分割，则使用整个文本作为一个字幕
                        sub_maker.subs = [text]
                        sub_maker.offset = [(0, audio_duration_100ns)]

                except Exception as e:
                    logger.warning(f"Failed to create accurate subtitles: {str(e)}")
                    # 回退到简单的字幕
                    sub_maker.subs = [text]
                    # 使用音频文件的实际长度，如果无法获取，则假设为10秒
                    sub_maker.offset = [
                        (
                            0,
                            audio_duration_100ns
                            if "audio_duration_100ns" in locals()
                            else 10000000,
                        )
                    ]

                logger.success(f"siliconflow tts succeeded: {voice_file}")
                print("s", sub_maker.subs, sub_maker.offset)
                return sub_maker
            else:
                logger.error(
                    f"siliconflow tts failed with status code {response.status_code}: {response.text}"
                )
        except Exception as e:
            logger.error(f"siliconflow tts failed: {str(e)}")

    return None


def azure_tts_v2(text: str, voice_name: str, voice_file: str) -> Union[SubMaker, None]:
    voice_name = is_azure_v2_voice(voice_name)
    if not voice_name:
        logger.error(f"invalid voice name: {voice_name}")
        raise ValueError(f"invalid voice name: {voice_name}")
    text = text.strip()

    def _format_duration_to_offset(duration) -> int:
        if isinstance(duration, str):
            time_obj = datetime.strptime(duration, "%H:%M:%S.%f")
            milliseconds = (
                (time_obj.hour * 3600000)
                + (time_obj.minute * 60000)
                + (time_obj.second * 1000)
                + (time_obj.microsecond // 1000)
            )
            return milliseconds * 10000

        if isinstance(duration, int):
            return duration

        return 0

    for i in range(3):
        try:
            logger.info(f"start, voice name: {voice_name}, try: {i + 1}")

            import azure.cognitiveservices.speech as speechsdk

            sub_maker = SubMaker()

            def speech_synthesizer_word_boundary_cb(evt: speechsdk.SessionEventArgs):
                # print('WordBoundary event:')
                # print('\tBoundaryType: {}'.format(evt.boundary_type))
                # print('\tAudioOffset: {}ms'.format((evt.audio_offset + 5000)))
                # print('\tDuration: {}'.format(evt.duration))
                # print('\tText: {}'.format(evt.text))
                # print('\tTextOffset: {}'.format(evt.text_offset))
                # print('\tWordLength: {}'.format(evt.word_length))

                duration = _format_duration_to_offset(str(evt.duration))
                offset = _format_duration_to_offset(evt.audio_offset)
                sub_maker.subs.append(evt.text)
                sub_maker.offset.append((offset, offset + duration))

            # Creates an instance of a speech config with specified subscription key and service region.
            speech_key = config.azure.get("speech_key", "")
            service_region = config.azure.get("speech_region", "")
            if not speech_key or not service_region:
                logger.error("Azure speech key or region is not set")
                return None

            audio_config = speechsdk.audio.AudioOutputConfig(
                filename=voice_file, use_default_speaker=True
            )
            speech_config = speechsdk.SpeechConfig(
                subscription=speech_key, region=service_region
            )
            speech_config.speech_synthesis_voice_name = voice_name
            # speech_config.set_property(property_id=speechsdk.PropertyId.SpeechServiceResponse_RequestSentenceBoundary,
            #                            value='true')
            speech_config.set_property(
                property_id=speechsdk.PropertyId.SpeechServiceResponse_RequestWordBoundary,
                value="true",
            )

            speech_config.set_speech_synthesis_output_format(
                speechsdk.SpeechSynthesisOutputFormat.Audio48Khz192KBitRateMonoMp3
            )
            speech_synthesizer = speechsdk.SpeechSynthesizer(
                audio_config=audio_config, speech_config=speech_config
            )
            speech_synthesizer.synthesis_word_boundary.connect(
                speech_synthesizer_word_boundary_cb
            )

            result = speech_synthesizer.speak_text_async(text).get()
            if result.reason == speechsdk.ResultReason.SynthesizingAudioCompleted:
                logger.success(f"azure v2 speech synthesis succeeded: {voice_file}")
                return sub_maker
            elif result.reason == speechsdk.ResultReason.Canceled:
                cancellation_details = result.cancellation_details
                logger.error(
                    f"azure v2 speech synthesis canceled: {cancellation_details.reason}"
                )
                if cancellation_details.reason == speechsdk.CancellationReason.Error:
                    logger.error(
                        f"azure v2 speech synthesis error: {cancellation_details.error_details}"
                    )
            logger.info(f"completed, output file: {voice_file}")
        except Exception as e:
            logger.error(f"failed, error: {str(e)}")
    return None


def gemini_tts(
    text: str,
    voice_name: str,
    voice_rate: float,
    voice_file: str,
    voice_volume: float = 1.0,
) -> Union[SubMaker, None]:
    """
    使用Google Gemini TTS生成语音

    Args:
        text: 要转换的文本
        voice_name: 语音名称，如 "Zephyr", "Puck" 等
        voice_rate: 语音速率（当前未使用）
        voice_file: 输出音频文件路径
        voice_volume: 音频音量（当前未使用）

    Returns:
        SubMaker对象或None
    """
    import base64
    import json
    import io
    from pydub import AudioSegment
    import google.generativeai as genai

    try:
        # 配置Gemini API
        api_key = config.app.get("gemini_api_key", "")
        if not api_key:
            logger.error("Gemini API key is not set")
            return None

        genai.configure(api_key=api_key)

        logger.info(f"start, voice name: {voice_name}, try: 1")

        # 使用Gemini TTS API
        model = genai.GenerativeModel("gemini-2.5-flash-preview-tts")

        generation_config = {
            "response_modalities": ["AUDIO"],
            "speech_config": {
                "voice_config": {
                    "prebuilt_voice_config": {
                        "voice_name": voice_name
                    }
                }
            }
        }

        response = model.generate_content(
            contents=text,
            generation_config=generation_config
        )

        # 检查响应
        if not response.candidates or not response.candidates[0].content:
            logger.error("No audio content received from Gemini TTS")
            return None

        # 获取音频数据
        audio_data = None
        for part in response.candidates[0].content.parts:
            if hasattr(part, 'inline_data') and part.inline_data:
                audio_data = part.inline_data.data
                break

        if not audio_data:
            logger.error("No audio data found in response")
            return None

        # 音频数据已经是原始字节，不需要base64解码
        if isinstance(audio_data, str):
            # 如果是字符串，则需要base64解码
            audio_bytes = base64.b64decode(audio_data)
        else:
            # 如果已经是字节，直接使用
            audio_bytes = audio_data

        # 尝试不同的音频格式 - Gemini可能返回不同的格式
        audio_segment = None

        # Gemini返回Linear PCM格式，按照文档参数解析
        try:
            audio_segment = AudioSegment.from_file(
                io.BytesIO(audio_bytes),
                format="raw",
                frame_rate=24000,  # Gemini TTS默认采样率
                channels=1,        # 单声道
                sample_width=2     # 16-bit
            )
        except Exception as e:
            logger.error(f"Failed to load PCM audio: {e}")
            return None

        # 导出为MP3格式
        audio_segment.export(voice_file, format="mp3")

        logger.info(f"completed, output file: {voice_file}")

        # 创建SubMaker对象用于字幕
        sub_maker = SubMaker()
        audio_duration = len(audio_segment) / 1000.0  # 转换为秒

        # 将音频长度转换为100纳秒单位（与edge_tts兼容）
        audio_duration_100ns = int(audio_duration * 10000000)

        # 使用create_sub方法正确创建字幕项
        sub_maker.create_sub(
            (0, audio_duration_100ns),
            text
        )

        return sub_maker

    except ImportError as e:
        logger.error(f"Missing required package for Gemini TTS: {str(e)}. Please install: pip install pydub")
        return None
    except Exception as e:
        logger.error(f"Gemini TTS failed, error: {str(e)}")
        return None


def _format_text(text: str) -> str:
    # text = text.replace("\n", " ")
    text = text.replace("[", " ")
    text = text.replace("]", " ")
    text = text.replace("(", " ")
    text = text.replace(")", " ")
    text = text.replace("{", " ")
    text = text.replace("}", " ")
    text = text.strip()
    return text


def create_subtitle(sub_maker: submaker.SubMaker, text: str, subtitle_file: str):
    """
    优化字幕文件
    1. 将字幕文件按照标点符号分割成多行
    2. 逐行匹配字幕文件中的文本
    3. 生成新的字幕文件
    """

    text = _format_text(text)

    def formatter(idx: int, start_time: float, end_time: float, sub_text: str) -> str:
        """
        1
        00:00:00,000 --> 00:00:02,360
        跑步是一项简单易行的运动
        """
        start_t = timedelta_to_srt_timestamp(timedelta(seconds=start_time))
        end_t = timedelta_to_srt_timestamp(timedelta(seconds=end_time))
        return f"{idx}\n{start_t} --> {end_t}\n{sub_text}\n"

    start_time = -1.0
    sub_items = []
    sub_index = 0

    script_lines = utils.split_string_by_punctuations(text)

    def match_line(_sub_line: str, _sub_index: int):
        if len(script_lines) <= _sub_index:
            return ""

        _line = script_lines[_sub_index]
        if _sub_line == _line:
            return script_lines[_sub_index].strip()

        _sub_line_ = re.sub(r"[^\w\s]", "", _sub_line)
        _line_ = re.sub(r"[^\w\s]", "", _line)
        if _sub_line_ == _line_:
            return _line_.strip()

        _sub_line_ = re.sub(r"\W+", "", _sub_line)
        _line_ = re.sub(r"\W+", "", _line)
        if _sub_line_ == _line_:
            return _line.strip()

        return ""

    sub_line = ""

    try:
        # 检查SubMaker对象的属性
        if hasattr(sub_maker, 'cues') and sub_maker.cues:
            # 使用cues属性（新的SubMaker接口）
            for cue in sub_maker.cues:
                # cue格式: (start_time, end_time, text)
                if len(cue) >= 3:
                    _start_time, end_time, sub = cue[0], cue[1], cue[2]
                else:
                    continue

                if start_time < 0:
                    start_time = _start_time

                sub = unescape(sub)
                sub_line += sub
                sub_text = match_line(sub_line, sub_index)
                if sub_text:
                    sub_index += 1
                    line = formatter(
                        idx=sub_index,
                        start_time=start_time,
                        end_time=end_time,
                        sub_text=sub_text,
                    )
                    sub_items.append(line)
                    start_time = -1.0
                    sub_line = ''
        elif hasattr(sub_maker, 'offset') and hasattr(sub_maker, 'subs'):
            # 兼容旧的SubMaker接口
            for _, (offset, sub) in enumerate(zip(sub_maker.offset, sub_maker.subs)):
                _start_time, end_time = offset
                if start_time < 0:
                    start_time = _start_time

                sub = unescape(sub)
                sub_line += sub
                sub_text = match_line(sub_line, sub_index)
                if sub_text:
                    sub_index += 1
                    line = formatter(
                        idx=sub_index,
                        start_time=start_time,
                        end_time=end_time,
                        sub_text=sub_text,
                    )
                    sub_items.append(line)
                    start_time = -1.0
                    sub_line = ''
        if len(sub_items) == len(script_lines):
            with open(subtitle_file, "w", encoding="utf-8") as file:
                file.write("\n".join(sub_items) + "\n")
            try:
                sbs = subtitles.file_to_subtitles(subtitle_file, encoding="utf-8")
                duration = max([tb for ((ta, tb), txt) in sbs])
                logger.info(
                    f"completed, subtitle file created: {subtitle_file}, duration: {duration}"
                )
            except Exception as e:
                logger.error(f"failed, error: {str(e)}")
                os.remove(subtitle_file)
        else:
            logger.warning(
                f"failed, sub_items len: {len(sub_items)}, script_lines len: {len(script_lines)}"
            )

    except Exception as e:
        logger.error(f"failed, error: {str(e)}")


def _get_audio_duration_from_submaker(sub_maker: submaker.SubMaker):
    """
    获取音频时长
    """
    try:
        # 检查是否有cues属性
        if hasattr(sub_maker, 'cues'):
            logger.debug(f"sub_maker.cues: {sub_maker.cues}")
            if sub_maker.cues:
                # 假设cues是一个列表，最后一个元素包含结束时间
                # 具体结构需要根据edge_tts的实际实现调整
                last_cue = sub_maker.cues[-1]
                logger.debug(f"last_cue: {last_cue}")

                # 根据不同的cues结构尝试获取结束时间
                if isinstance(last_cue, tuple) and len(last_cue) >= 2:
                    # 假设格式是(start_time, end_time)或类似结构
                    end_time = last_cue[1]
                    return end_time / 10000000  # 转换为秒
                elif hasattr(last_cue, 'end_time'):
                    # 假设是一个具有end_time属性的对象
                    return last_cue.end_time / 10000000
                elif hasattr(last_cue, 'Offset'):
                    # 可能是另一种属性名
                    return last_cue.Offset / 10000000
            return 0.0

        # 向后兼容：如果没有cues属性但有offset属性
        if hasattr(sub_maker, 'offset'):
            if sub_maker.offset:
                # 修复：使用最后一个offset的结束时间作为总时长
                # 这确保了即使voice_rate调整语速，也能正确获取音频的实际时长
                return sub_maker.offset[-1][1] / 10000000

        logger.warning("SubMaker没有cues或offset属性")
        return 0.0
    except Exception as e:
        logger.error(f"获取音频时长失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return 0.0

def _get_audio_duration_from_mp3(mp3_file: str) -> float:
    """
    获取MP3音频时长
    """
    if not os.path.exists(mp3_file):
        logger.error(f"MP3 file does not exist: {mp3_file}")
        return 0.0

    try:
        # Use moviepy to get the duration of the MP3 file
        with AudioFileClip(mp3_file) as audio:
            return audio.duration  # Duration in seconds
    except Exception as e:
        logger.error(f"Failed to get audio duration from MP3: {str(e)}")
        return 0.0

def get_audio_duration( target: Union[str, submaker.SubMaker], mp3_file: Optional[str] = None) -> float:
    """
    获取音频时长

    参数:
        target: SubMaker对象或MP3文件路径
        mp3_file: 如果target是SubMaker对象，可以提供对应的MP3文件路径以获取更准确的时长

    返回:
        音频时长（秒）
    """
    # 如果提供了mp3_file，优先从MP3文件获取时长
    if mp3_file and os.path.exists(mp3_file):
        logger.debug(f"从MP3文件获取时长: {mp3_file}")
        return _get_audio_duration_from_mp3(mp3_file)

    # 如果target是MP3文件路径
    if isinstance(target, str) and target.endswith(".mp3"):
        logger.debug(f"从MP3文件获取时长: {target}")
        return _get_audio_duration_from_mp3(target)

    # 如果target是SubMaker对象，尝试从SubMaker获取时长
    if isinstance(target, submaker.SubMaker):
        logger.debug("从SubMaker获取时长")
        return _get_audio_duration_from_submaker(target)

    logger.error(f"Invalid target type: {type(target)}")
    return 0.0

if __name__ == "__main__":
    voice_name = "zh-CN-YunjianNeural"
    voice_name = parse_voice_name(voice_name)
    voice_name = is_azure_v2_voice(voice_name)
    print(voice_name)

    voices = get_all_azure_voices()
    print(len(voices))
    text = "静夜思是唐代诗人李白创作的一首五言古诗。这首诗描绘了诗人在寂静的夜晚，看到窗前的明月，不禁想起远方的家乡和亲人"

    text = _format_text(text)
    lines = utils.split_string_by_punctuations(text)
    print(lines)

    temp_dir = utils.storage_dir("temp")

    voice_names = [
        # 女性
        "zh-CN-XiaoxiaoNeural",
        # 男性
        "zh-CN-YunyangNeural",
    ]

    for voice_name in voice_names:
        voice_file = f"{temp_dir}/tts-{voice_name}.mp3"
        sub_maker = azure_tts_v1(
            text=text, voice_name=voice_name, voice_rate=1.3, voice_file=voice_file
        )
        # 添加详细的调试信息
        if sub_maker:
            print(f"\n调试信息: voice_name={voice_name}")
            print(f"sub_maker类型: {type(sub_maker)}")
            print(f"sub_maker属性: {[attr for attr in dir(sub_maker) if not attr.startswith('_')]}")
            if hasattr(sub_maker, 'cues'):
                print(f"cues长度: {len(sub_maker.cues)}")
                print(f"cues内容: {sub_maker.cues}")
            if hasattr(sub_maker, 'get_srt'):
                srt_content = sub_maker.get_srt()
                print(f"SRT内容: {srt_content}")
        # 调用get_audio_duration时传递mp3_file参数
        audio_duration = get_audio_duration(sub_maker, mp3_file=voice_file)
        print(f"voice: {voice_name}, audio duration: {audio_duration}s")