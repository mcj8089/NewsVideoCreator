import json
import logging
import re
import requests
from typing import List

import g4f
from loguru import logger
from openai import AzureOpenAI, OpenAI
from openai.types.chat import ChatCompletion

from app.config import config

_max_retries = 5


def _generate_response(prompt: str, search: bool = False) -> str:
    try:
        content = ""
        llm_provider = config.app.get("llm_provider", "openai")
        logger.info(f"llm provider: {llm_provider}")
        if llm_provider == "g4f":
            model_name = config.app.get("g4f_model_name", "")
            if not model_name:
                model_name = "gpt-3.5-turbo-16k-0613"
            content = g4f.ChatCompletion.create(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
            )
        else:
            api_version = ""  # for azure
            if llm_provider == "moonshot":
                api_key = config.app.get("moonshot_api_key")
                model_name = config.app.get("moonshot_model_name")
                base_url = "https://api.moonshot.cn/v1"
            elif llm_provider == "ollama":
                # api_key = config.app.get("openai_api_key")
                api_key = "ollama"  # any string works but you are required to have one
                model_name = config.app.get("ollama_model_name")
                base_url = config.app.get("ollama_base_url", "")
                if not base_url:
                    base_url = "http://localhost:11434/v1"
            elif llm_provider == "openai":
                api_key = config.app.get("openai_api_key")
                model_name = config.app.get("openai_model_name")
                base_url = config.app.get("openai_base_url", "")
                if not base_url:
                    base_url = "https://api.openai.com/v1"
            elif llm_provider == "oneapi":
                api_key = config.app.get("oneapi_api_key")
                model_name = config.app.get("oneapi_model_name")
                base_url = config.app.get("oneapi_base_url", "")
            elif llm_provider == "azure":
                api_key = config.app.get("azure_api_key")
                model_name = config.app.get("azure_model_name")
                base_url = config.app.get("azure_base_url", "")
                api_version = config.app.get("azure_api_version", "2024-02-15-preview")
            elif llm_provider == "gemini":
                api_key = config.app.get("gemini_api_key")
                model_name = config.app.get("gemini_model_name")
                base_url = config.app.get("gemini_base_url", "")
            elif llm_provider == "qwen":
                api_key = config.app.get("qwen_api_key")
                model_name = config.app.get("qwen_model_name")
                base_url = "***"
            elif llm_provider == "cloudflare":
                api_key = config.app.get("cloudflare_api_key")
                model_name = config.app.get("cloudflare_model_name")
                account_id = config.app.get("cloudflare_account_id")
                base_url = "***"
            elif llm_provider == "deepseek":
                api_key = config.app.get("deepseek_api_key")
                model_name = config.app.get("deepseek_model_name")
                base_url = config.app.get("deepseek_base_url")
                if not base_url:
                    base_url = "https://api.deepseek.com"
            elif llm_provider == "modelscope":
                api_key = config.app.get("modelscope_api_key")
                model_name = config.app.get("modelscope_model_name")
                base_url = config.app.get("modelscope_base_url")
                if not base_url:
                    base_url = "https://api-inference.modelscope.cn/v1/"
            elif llm_provider == "ernie":
                api_key = config.app.get("ernie_api_key")
                secret_key = config.app.get("ernie_secret_key")
                base_url = config.app.get("ernie_base_url")
                model_name = "***"
                if not secret_key:
                    raise ValueError(
                        f"{llm_provider}: secret_key is not set, please set it in the config.toml file."
                    )
            elif llm_provider == "doubao":
                api_key = config.app.get("doubao_api_key")
                model_name = config.app.get("doubao_model_name")
                base_url = config.app.get("doubao_base_url")
                if not base_url:
                    base_url = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
            elif llm_provider == "pollinations":
                try:
                    base_url = config.app.get("pollinations_base_url", "")
                    if not base_url:
                        base_url = "https://text.pollinations.ai/openai"
                    model_name = config.app.get("pollinations_model_name", "openai-fast")
                    
                    # Prepare the payload
                    payload = {
                        "model": model_name,
                        "messages": [
                            {"role": "user", "content": prompt}
                        ],
                        "seed": 101  # Optional but helps with reproducibility
                    }
                    
                    # Optional parameters if configured
                    if config.app.get("pollinations_private"):
                        payload["private"] = True
                    if config.app.get("pollinations_referrer"):
                        payload["referrer"] = config.app.get("pollinations_referrer")
                    
                    headers = {
                        "Content-Type": "application/json"
                    }
                    
                    # Make the API request
                    response = requests.post(base_url, headers=headers, json=payload)
                    response.raise_for_status()
                    result = response.json()
                    
                    if result and "choices" in result and len(result["choices"]) > 0:
                        content = result["choices"][0]["message"]["content"]
                        return content.replace("\n", "")
                    else:
                        raise Exception(f"[{llm_provider}] returned an invalid response format")
                        
                except requests.exceptions.RequestException as e:
                    raise Exception(f"[{llm_provider}] request failed: {str(e)}")
                except Exception as e:
                    raise Exception(f"[{llm_provider}] error: {str(e)}")

            if llm_provider not in ["pollinations", "ollama"]:  # Skip validation for providers that don't require API key
                if not api_key:
                    raise ValueError(
                        f"{llm_provider}: api_key is not set, please set it in the config.toml file."
                    )
                if not model_name:
                    raise ValueError(
                        f"{llm_provider}: model_name is not set, please set it in the config.toml file."
                    )
                if not base_url:
                    raise ValueError(
                        f"{llm_provider}: base_url is not set, please set it in the config.toml file."
                    )

            if llm_provider == "qwen":
                import dashscope
                from dashscope.api_entities.dashscope_response import GenerationResponse

                dashscope.api_key = api_key
                response = dashscope.Generation.call(
                    model=model_name,
                    messages=[{"role": "user", "content": prompt}]
                )
                if response:
                    if isinstance(response, GenerationResponse):
                        status_code = response.status_code
                        if status_code != 200:
                            raise Exception(
                                f'[{llm_provider}] returned an error response: "{response}"'
                            )

                        content = response["output"]["text"]
                        if content is None:
                            raise Exception(f"[{llm_provider}] returned None content")
                        return content.replace("\n", "")
                    else:
                        raise Exception(
                            f'[{llm_provider}] returned an invalid response: "{response}"'
                        )
                else:
                    raise Exception(f"[{llm_provider}] returned an empty response")

            if llm_provider == "gemini":
                import google.generativeai as genai

                if not base_url:
                    genai.configure(api_key=api_key, transport="rest")
                else:
                    genai.configure(api_key=api_key, transport="rest", client_options={'api_endpoint': base_url})

                generation_config = {
                    "temperature": 0.5,
                    "top_p": 1,
                    "top_k": 1,
                    "max_output_tokens": 2048,
                }

                safety_settings = [
                    {
                        "category": "HARM_CATEGORY_HARASSMENT",
                        "threshold": "BLOCK_ONLY_HIGH",
                    },
                    {
                        "category": "HARM_CATEGORY_HATE_SPEECH",
                        "threshold": "BLOCK_ONLY_HIGH",
                    },
                    {
                        "category": "HARM_CATEGORY_SEXUALLY_EXPLICIT",
                        "threshold": "BLOCK_ONLY_HIGH",
                    },
                    {
                        "category": "HARM_CATEGORY_DANGEROUS_CONTENT",
                        "threshold": "BLOCK_ONLY_HIGH",
                    },
                ]

                model = genai.GenerativeModel(
                    model_name=model_name,
                    generation_config=generation_config,
                    safety_settings=safety_settings,
                )

                try:
                    response = model.generate_content(prompt)
                    candidates = response.candidates
                    generated_text = candidates[0].content.parts[0].text
                except (AttributeError, IndexError) as e:
                    print("Gemini Error:", e)

                return generated_text

            if llm_provider == "cloudflare":
                response = requests.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model_name}",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "messages": [
                            {
                                "role": "system",
                                "content": "You are a friendly assistant",
                            },
                            {"role": "user", "content": prompt},
                        ]
                    },
                )
                result = response.json()
                logger.info(result)
                return result["result"]["response"]

            if llm_provider == "ernie":
                response = requests.post(
                    "https://aip.baidubce.com/oauth/2.0/token", 
                    params={
                        "grant_type": "client_credentials",
                        "client_id": api_key,
                        "client_secret": secret_key,
                    }
                )
                access_token = response.json().get("access_token")
                url = f"{base_url}?access_token={access_token}"

                payload = json.dumps(
                    {
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.5,
                        "top_p": 0.8,
                        "penalty_score": 1,
                        "disable_search": not search,
                        "enable_citation": search,
                        "response_format": "text",
                    }
                )
                headers = {"Content-Type": "application/json"}

                response = requests.request(
                    "POST", url, headers=headers, data=payload
                ).json()
                return response.get("result")

            if llm_provider == "doubao":
                # 豆包API使用OpenAI兼容的接口
                client = OpenAI(
                    api_key=api_key,
                    base_url=base_url,
                )
                
                response = client.chat.completions.create(
                    model=model_name,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.5,
                    top_p=0.8,
                    extra_body={"enable_search": search},
                    stream=False
                )
                
                if response:
                    if isinstance(response, ChatCompletion):
                        content = response.choices[0].message.content
                        if content:
                            return content.replace("\n", "")
                        else:
                            raise Exception(f"[{llm_provider}] returned empty content")
                    else:
                        raise Exception(
                            f'[{llm_provider}] returned an invalid response: "{response}"'  
                        )
                else:
                    raise Exception(f"[{llm_provider}] returned an empty response")

            if llm_provider == "azure":
                client = AzureOpenAI(
                    api_key=api_key,
                    api_version=api_version,
                    azure_endpoint=base_url,
                )

            if llm_provider == "modelscope":
                content = ''
                client = OpenAI(
                    api_key=api_key,
                    base_url=base_url,
                )
                response = client.chat.completions.create(
                    model=model_name,
                    messages=[{"role": "user", "content": prompt}],
                    extra_body={"enable_thinking": False},
                    stream=True
                )
                if response:
                    for chunk in response:
                        if not chunk.choices:
                            continue
                        delta = chunk.choices[0].delta
                        if delta and delta.content:
                            content += delta.content
                    
                    if not content.strip():
                        raise ValueError("Empty content in stream response")
                    
                    return content.replace("\n", "")
                else:
                    raise Exception(f"[{llm_provider}] returned an empty response")

            else:
                client = OpenAI(
                    api_key=api_key,
                    base_url=base_url,
                )

            response = client.chat.completions.create(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                extra_body={"enable_search": search},
                stream=False
            )
            if response:
                if isinstance(response, ChatCompletion):
                    content = response.choices[0].message.content
                else:
                    raise Exception(
                        f'[{llm_provider}] returned an invalid response: "{response}", please check your network '
                        f"connection and try again."
                    )
            else:
                raise Exception(
                    f"[{llm_provider}] returned an empty response, please check your network connection and try again."
                )

        return content.replace("\n", "")
    except Exception as e:
        return f"Error: {str(e)}"


def generate_script(
    video_subject: str, language: str = "", paragraph_number: int = 1, search: bool = True
) -> str:
    prompt = f"""
# Role: 视频脚本生成器

## Goals:
根据视频主题生成一段视频脚本。

## Constrains:
1. 脚本应作为指定段落数的字符串返回。
2. 在任何情况下，您的回复中都不得引用本提示词的内容。
3. 直接进入主题。不要以"欢迎观看本视频"等无关内容开头，内容应简洁。
4. 脚本中不允许使用任何类型的markdown或格式化，在任何情况下都不得使用标题。
5. 只返回脚本的原始内容。
6. 不要在每个段落或行的开头添加"旁白"、"解说"或类似的表达提示。
7. 严禁提及本提示词或与脚本本身相关的任何内容；同时，不要提及段落数或行数等信息，直接编写脚本即可。
8. 请使用与视频主题相同的语言回复。
9. 有必要深入思考事件之间的因果关系。
10. 有必要连接网络获取最新数据。
11. 请注意，不得包含中国国家领导人的姓名。

# 初始化:
- 视频主题: {video_subject}
- 段落数量: {paragraph_number}
""".strip()
    if language:
        prompt += f"\n- language: {language}"

    final_script = ""
    logger.info(f"subject: {video_subject}")

    def format_response(response):
        # Clean the script
        # Remove asterisks, hashes
        response = response.replace("*", "")
        response = response.replace("#", "")

        # Remove markdown syntax
        response = re.sub(r"\[.*\]", "", response)
        response = re.sub(r"\(.*\)", "", response)

        # Split the script into paragraphs
        paragraphs = response.split("\n\n")

        # Select the specified number of paragraphs
        # selected_paragraphs = paragraphs[:paragraph_number]

        # Join the selected paragraphs into a single string
        return "\n\n".join(paragraphs)

    for i in range(_max_retries):
        try:
            response = _generate_response(prompt=prompt, search=search)
            if response:
                final_script = format_response(response)
            else:
                logging.error("gpt returned an empty response")

            # g4f may return an error message
            if final_script and "当日额度已消耗完" in final_script:
                raise ValueError(final_script)

            if final_script:
                break
        except Exception as e:
            logger.error(f"failed to generate script: {e}")

        if i < _max_retries:
            logger.warning(f"failed to generate video script, trying again... {i + 1}")
    if "Error: " in final_script:
        logger.error(f"failed to generate video script: {final_script}")
    else:
        logger.success(f"completed: \n{final_script}")
    return final_script.strip()


def generate_event_tags_terms(video_subject: str, video_script: str, amount: int = 5, search: bool = False) -> dict:
    # Split video script into entries by empty lines (paragraphs)
    import re
    paragraphs = [p.strip() for p in re.split(r'\n\s*\n', video_script) if p.strip()]
    
    # If there are multiple paragraphs, process each as a separate entry
    if len(paragraphs) > 1:
        prompt = f"""
# Role: 视频内容分析器

## Goals:
分析视频内容的每个段落，并为每个段落提取：
1. 简短事件描述，描述中需包含事件参与国家、人物、地点等（限制在20字符以内）
2. 分析相关关键词，将中文关键词翻译为英文关键词，同时保留中文关键词和英文关键词。

## Constrains:
1. 以JSON格式返回结果，键为："entries"
2. "entries"应为对象数组，每个对象包含键："event", "keywords"
3. 事件描述必须在20个字符以内
3. 同时返回英文和中文内容。先返回所有英文内容，然后返回所有中文内容。
4. 只返回JSON对象，不返回其他任何内容
5. 需要深入思考因果关系。
6. 不要返回单纯的日期、数字、动作、形容词、副词等，需要返回国家、人物、地点、事件等有具体意义的词。
7. 对于国家要返回全名，举个例子，比如'乌美俄会谈未解决领土问题'要返回: 乌克兰、美国、俄罗斯、俄乌战争。
8. 从头到尾按顺序处理每个段落，返回 关键词、主体和事件。
9. 优先返回字数多的关键词，对于长关键词进行切割，并将切割的短关键词放在后面（可以参考输出示例）。
10. 确保每个中文关键词都有对应的英文翻译。

## 输出示例:
{{
    "entries": [
        {{
            "event": "特朗普宣布增加芯片关税",
            "event_en": "Donald Trump announced an increase in tariffs on chips",
            "keywords": ["特朗普", "芯片关税", "美国关税", "关税", "美国", "芯片"]
        }},
        {{
            "event": "日本强降雪致42人死亡",
            "event_en": "Japan's heavy snow kills 42 people",
            "keywords": ["日本强降雪", "Japan casualties", "强降雪", "降雪", "日本"]
        }}
    ]
}}

## 上下文:
### 视频主题
{video_subject}

### 视频脚本
{video_script}
""".strip()
    else:
        # Single paragraph, use original prompt
        prompt = f"""
# Role: 视频内容分析器

## Goals:
分析视频内容并提取：
1. 简短事件描述，描述中需包含事件参与国家、人物、地点等（限制在20字符以内）
2. 分析相关关键词，将中文关键词翻译为英文关键词，同时保留中文关键词和英文关键词。

## Constrains:
1. 以JSON格式返回结果，键为："event", "keywords"
2. 事件描述必须在20个字符以内
3. 同时返回英文和中文关键词。先返回所有英文内容，然后返回所有中文内容。
4. 只返回JSON对象，不返回其他任何内容
5. 您需要深入思考因果关系。
6. 不要返回单纯的日期、数字、动作、形容词、副词等，需要返回国家、人物、地点、事件等有具体意义的词。
7. 对于国家要返回全名，举个例子，比如'乌美俄会谈未解决领土问题'要返回: 乌克兰、美国、俄罗斯、俄乌战争。
8. 从头到尾按顺序处理每个段落，返回 关键词、主体和事件。
9. 优先返回字数多的关键词，对于长关键词进行切割，并将切割的短关键词放在后面（可以参考输出示例）。
10. 确保每个中文关键词都有对应的英文翻译。

## 输出示例:
{{
    "event": "特朗普宣布增加芯片关税",
    "event_en": "Donald Trump announced an increase in tariffs on chips",
    "keywords": ["特朗普", "芯片关税", "美国关税", "关税", "美国", "芯片"]
}},

## 上下文:
### 视频主题
{video_subject}

### 视频脚本
{video_script}
""".strip()

    logger.info(f"subject: {video_subject}")

    result = {}
    response = ""
    for i in range(_max_retries):
        try:
            response = _generate_response(prompt, search=search)
            if "Error: " in response:
                logger.error(f"failed to generate event, terms: {response}")
                return response
            result = json.loads(response)

            # 输出日志
            logger.info(f"response: {response}")
            
            # Check if response has entries (multiple paragraphs)
            if "entries" in result:
                if isinstance(result["entries"], list):
                    # Filter out empty entries
                    result["entries"] = [entry for entry in result["entries"] if entry.get("event") or entry.get("event_en") or entry.get("keywords")]
                    # Add original paragraph text to each entry
                    for i, entry in enumerate(result["entries"]):
                        if i < len(paragraphs):
                            entry["text"] = paragraphs[i]
                    break
            # Check if response has single event, keywords (single paragraph)
            elif all(key in result for key in ["event", "event_en", "keywords"]):
                # Convert single entry to entries format with text field
                if paragraphs:
                    result = {
                        "entries": [
                            {
                                "event": result["event"],
                                "event_en": result["event_en"],
                                "keywords": result["keywords"],
                                "text": paragraphs[0]
                            }
                        ]
                    }
                break
            else:
                logger.error("response is not a valid dict with event, keywords or entries.")
                continue

        except Exception as e:
            logger.warning(f"failed to generate event, terms: {str(e)}")
            if response:
                try:
                    result = json.loads(response)
                except Exception as e:
                    logger.warning(f"failed to parse response as JSON: {str(e)}")
                    pass

        if result and ("entries" in result or all(key in result for key in ["event", "keywords"])):
            break
        if i < _max_retries:
            logger.warning(f"failed to generate event, terms, trying again... {i + 1}")

    logger.success(f"completed: \n{result}")
    return result


def generate_terms(video_subject: str, video_script: str, amount: int = 5, search: bool = False) -> List[str]:
    prompt = f"""
# Role: 视频搜索词生成器

## Goals:
根据视频主题生成{amount}个用于素材视频的关键词，每个关键词最少2个字符（限制在20字符以内）

## Constrains:
1. 搜索词以字符串的json数组形式返回。
2. 每个搜索词应由1-5个单词组成，务必添加视频的主要主题。
3. 您只能返回字符串的json数组。不得返回其他任何内容。不得返回脚本。
4. 搜索词必须与视频主题相关。
5. 只返回英文和中文的搜索词。先返回所有英文内容，然后返回所有中文内容。
6. 您需要深入思考因果关系。
7. 不要返回单纯的日期、数字、动作、形容词、副词等，需要返回国家、人物、地点、事件等有具体意义的词。
8. 对于国家要返回全名，举个例子，比如'乌美俄会谈未解决领土问题'要返回: 乌克兰、美国、俄罗斯、俄乌战争。

## 输出示例:
["Trump","特朗普", ......]

## 上下文:
### 视频主题
{video_subject}

### 视频脚本
{video_script}
""".strip()

    logger.info(f"subject: {video_subject}")

    search_terms = []
    response = ""
    for i in range(_max_retries):
        try:
            response = _generate_response(prompt, search=search)
            if "Error: " in response:
                logger.error(f"failed to generate video script: {response}")
                return response
            search_terms = json.loads(response)
            if not isinstance(search_terms, list) or not all(
                isinstance(term, str) for term in search_terms
            ):
                logger.error("response is not a list of strings.")
                continue

        except Exception as e:
            logger.warning(f"failed to generate video terms: {str(e)}")
            if response:
                match = re.search(r"\[.*]", response)
                if match:
                    try:
                        search_terms = json.loads(match.group())
                    except Exception as e:
                        logger.warning(f"failed to generate video terms: {str(e)}")
                        pass

        if search_terms and len(search_terms) > 0:
            break
        if i < _max_retries:
            logger.warning(f"failed to generate video terms, trying again... {i + 1}")

    logger.success(f"completed: \n{search_terms}")
    return search_terms


if __name__ == "__main__":
    prompt = """获取资源的网址：https://www.thepaper.cn/expressNews
要求从以上网址获取：
1. 最近5小时的国际快讯，最终整理10条，无需翻页。
2. 要确保是今日的消息，确保消息可靠非猜想或杜撰。
3. 重点关注：地缘政治、各国领导人、财经、科技、军事、体育。
4. 返回JSON格式：[{time, title, major, descp, from}]"""
    
    # 调用LLM获取结果
    result = _generate_response(prompt)
    print("LLM Response:")
    print(result)