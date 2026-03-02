import os
import platform
import sys
import uuid
import shutil
from pathlib import Path
import streamlit as st
from loguru import logger
import tempfile
import random
import itertools
import traceback
import json
import datetime

# Add the root directory of the project to the system path to allow importing modules from the project
root_dir = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if root_dir not in sys.path:
    sys.path.append(root_dir)

from app.config import config
from app.services import llm
from app.utils import utils

if "HTTPS_PROXY" in os.environ:
    del os.environ["HTTPS_PROXY"]
if "HTTP_PROXY" in os.environ:
    del os.environ["HTTP_PROXY"]

st.set_page_config(
    page_title="Manage Video Slices - MoneyPrinterTurbo",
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
if "output_dir" not in st.session_state:
    st.session_state["output_dir"] = os.path.join(root_dir, "storage", "sliced_videos")
if "ui_language" not in st.session_state:
    st.session_state["ui_language"] = "zh"  # 默认使用中文

# 加载语言文件
locales = utils.load_locales(i18n_dir)

# 创建一个顶部栏，包含标题和语言选择
title_col, lang_col = st.columns([3, 1])

with title_col:
    st.title("🎬 管理切片视频")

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

# 获取索引文件路径
index_file = config.index.get("index_file", "video_index.json")
index_path = os.path.join(st.session_state["output_dir"], index_file)

# 加载索引数据
index_data = {}
if os.path.exists(index_path):
    with open(index_path, 'r', encoding='utf-8') as f:
        index_data = json.load(f)

# 如果有索引数据，显示所有切片
if index_data and "videos" in index_data:
    # 添加搜索功能
    st.markdown("---")
    search_query = st.text_input("🔍 搜索视频（支持事件描述和关键词）", placeholder="输入搜索关键词...")
    
    # 按源文件名分组切片
    slices_by_source = {}
    
    # 过滤视频
    for index_key, video_info in index_data["videos"].items():
        # 检查是否匹配搜索条件
        match_search = True
        if search_query:
            search_lower = search_query.lower()
            # 检查事件描述
            event = video_info.get("event", "").lower()
            # 检查关键词
            keywords = " ".join(video_info.get("keywords", [])).lower()
            # 检查源文件名
            source_filename = video_info.get("source_filename", "").lower()
            
            # 如果搜索词不在任何字段中，则不匹配
            if search_lower not in event and search_lower not in keywords and search_lower not in source_filename:
                match_search = False
        
        if match_search:
            source_filename = video_info.get("source_filename", "未知来源")
            if source_filename not in slices_by_source:
                slices_by_source[source_filename] = []
            slices_by_source[source_filename].append((index_key, video_info))
    
    # 对每个源文件下的切片按切片序号排序
    for source_filename in slices_by_source:
        slices_by_source[source_filename].sort(key=lambda x: x[1]["created_at"], reverse=False)
    
    # 显示搜索结果数量
    total_slices = sum(len(slices) for slices in slices_by_source.values())
    if search_query:
        st.markdown(f"📊 搜索结果：共 **{total_slices}** 个切片")
    else:
        st.markdown(f"📊 所有切片：共 **{total_slices}** 个切片")
    
    # 初始化会话状态以存储选中的切片
    if "selected_slices" not in st.session_state:
        st.session_state["selected_slices"] = set()
    
    # 初始化会话状态以存储expander的展开状态
    if "expander_states" not in st.session_state:
        st.session_state["expander_states"] = {}
    
    # 仅在首次加载时初始化expander状态
    if "initial_expander_setup" not in st.session_state:
        # 初始化所有expander的默认状态为折叠
        for source_filename in slices_by_source:
            expander_key = f"expander_{source_filename}"
            st.session_state["expander_states"][expander_key] = False
        st.session_state["initial_expander_setup"] = True
    else:
        # 确保新添加的源文件有对应的expander状态
        for source_filename in slices_by_source:
            expander_key = f"expander_{source_filename}"
            if expander_key not in st.session_state["expander_states"]:
                st.session_state["expander_states"][expander_key] = False
    
    # 批量操作按钮
    col1, col2, col3, col4 = st.columns([1, 1, 1, 1])
    with col1:
        if st.button("全选", use_container_width=True):
            all_slices = {index_key for source_slices in slices_by_source.values() for index_key, _ in source_slices}
            st.session_state["selected_slices"] = all_slices
    with col2:
        if st.button("取消全选", use_container_width=True):
            st.session_state["selected_slices"] = set()
    with col3:
        if st.button("展开", use_container_width=True):
            for source_filename in slices_by_source:
                expander_key = f"expander_{source_filename}"
                st.session_state["expander_states"][expander_key] = True
    with col4:
        if st.button("折叠", use_container_width=True):
            for source_filename in slices_by_source:
                expander_key = f"expander_{source_filename}"
                st.session_state["expander_states"][expander_key] = False
    
    # 批量更新功能
    st.markdown("---")
    # st.subheader("批量更新切片信息")
    col3, col4 = st.columns(2)
    with col3:
        batch_event = st.text_input("事件描述（20字符以内）", max_chars=20)
    with col4:
        batch_keywords = st.text_input("关键词（用逗号分隔）")

    # 将保存批量修改和删除选中的切片按钮放在同一行
    col6, col7 = st.columns([1, 1])
    with col6:
        save_button = st.button("保存批量修改", type="primary", use_container_width=True)
    with col7:
        delete_button = st.button("删除选中的切片", type="primary", use_container_width=True)

        # 处理保存批量修改按钮点击
        if save_button:
            if not st.session_state["selected_slices"]:
                st.warning("请先选择要批量修改的切片!")
            else:
                try:
                    # 解析新的关键词
                    # 同时支持中文逗号和英文逗号分割
                    new_keywords = [k.strip() for k in batch_keywords.replace('，', ',').split(',') if k.strip()] if batch_keywords else None
                    new_event = batch_event.strip() if batch_event else None
                    
                    # 更新选中的切片
                    for index_key in st.session_state["selected_slices"]:
                        if index_key in index_data["videos"]:
                            video_info = index_data["videos"][index_key]
                            
                            # 保存旧的关键词
                            old_keywords = video_info.get('keywords', [])
                            
                            # 更新信息
                            if new_event is not None:
                                video_info['event'] = new_event
                            if new_keywords is not None:
                                video_info['keywords'] = new_keywords
                        
                        # 更新关键词索引
                        if new_keywords is not None:
                            # 移除旧关键词的索引
                            for keyword in old_keywords:
                                if keyword in index_data["keywords_index"] and index_key in index_data["keywords_index"][keyword]:
                                    index_data["keywords_index"][keyword].remove(index_key)
                                    # 如果关键词没有关联的视频了，删除该关键词
                                    if not index_data["keywords_index"][keyword]:
                                        del index_data["keywords_index"][keyword]
                            
                            # 添加新关键词的索引
                            for keyword in new_keywords:
                                if keyword not in index_data["keywords_index"]:
                                    index_data["keywords_index"][keyword] = []
                                # 避免重复添加同一视频到同一关键词
                                if index_key not in index_data["keywords_index"][keyword]:
                                    index_data["keywords_index"][keyword].append(index_key)
                    
                    # 保存更新后的索引
                    with open(index_path, 'w', encoding='utf-8') as f:
                        json.dump(index_data, f, ensure_ascii=False, indent=4)
                    
                    st.success(f"已成功批量更新 {len(st.session_state['selected_slices'])} 个切片的信息!")
                except Exception as e:
                    st.error(f"批量更新切片信息失败: {str(e)}")
                    logger.error(f"批量更新切片信息失败: {e}")
                    logger.error(f"错误堆栈信息: {traceback.format_exc()}")

        # 处理删除选中的切片按钮点击
        if delete_button:
            if not st.session_state["selected_slices"]:
                st.warning("请先选择要删除的切片!")
            else:
                try:
                    deleted_count = 0
                    for index_key in list(st.session_state["selected_slices"]):
                        if index_key in index_data["videos"]:
                            video_info = index_data["videos"][index_key]
                            slice_filename = video_info["filename"]
                            slice_dir = video_info["directory"]
                            slice_path = os.path.join(st.session_state["output_dir"], slice_dir, slice_filename)
                            
                            # 删除视频文件
                            if os.path.exists(slice_path):
                                os.remove(slice_path)
                            
                            # 删除相关文件（字幕、关键词等）
                            files_to_delete = [
                                os.path.join(st.session_state["output_dir"], slice_dir, f"slice_{video_info['slice_num']:04d}.srt"),
                                os.path.join(st.session_state["output_dir"], slice_dir, f"slice_{video_info['slice_num']:04d}_keywords.txt")
                            ]
                            
                            for file in files_to_delete:
                                if os.path.exists(file):
                                    os.remove(file)
                            
                            # 获取视频的关键词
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
                            deleted_count += 1
                    
                    # 保存更新后的索引
                    with open(index_path, 'w', encoding='utf-8') as f:
                        json.dump(index_data, f, ensure_ascii=False, indent=4)
                    
                    # 清空选中状态
                    st.session_state["selected_slices"] = set()
                    
                    st.success(f"成功删除 {deleted_count} 个切片!")
                    
                    # 重新加载索引数据
                    with open(index_path, 'r', encoding='utf-8') as f:
                        index_data = json.load(f)
                    
                    # 重新分组切片
                    slices_by_source = {}
                    for index_key, video_info in index_data["videos"].items():
                        source_filename = video_info.get("source_filename", "未知来源")
                        if source_filename not in slices_by_source:
                            slices_by_source[source_filename] = []
                        slices_by_source[source_filename].append((index_key, video_info))
                    
                    # 重新排序切片
                    for source_filename in slices_by_source:
                        slices_by_source[source_filename].sort(key=lambda x: x[1]["created_at"], reverse=True)
                except Exception as e:
                    st.error(f"批量删除切片失败: {str(e)}")
                    logger.error(f"批量删除切片失败: {e}")
                    logger.error(f"错误堆栈信息: {traceback.format_exc()}")

    # 按源文件名展示切片
    if slices_by_source:
        st.markdown("---")
        st.subheader("切片视频管理")

        # 按事件倒序排序（使用第一个切片的created_at作为事件时间）
        sorted_sources = sorted(slices_by_source.items(), 
                              key=lambda x: x[1][0][1]["created_at"], 
                              reverse=True)  # 倒序排列
        
        # 初始化折叠框架加载更多状态
        if "expander_load_more" not in st.session_state:
            st.session_state["expander_load_more"] = 10  # 默认显示前10个折叠框架
        
        # 每次加载增加的折叠框架数量
        expander_load_increment = 10
        
        # 获取当前需要显示的折叠框架数量
        current_expander_count = st.session_state["expander_load_more"]
        # 获取需要显示的折叠框架子集
        displayed_sources = sorted_sources[:current_expander_count]

        for source_filename, slices in displayed_sources:
            # 获取当前源文件的expander展开状态
            expander_key = f"expander_{source_filename}"

            # 使用expander按源文件名分组，保持之前的展开状态
            # 获取当前会话中的展开状态
            current_expanded = st.session_state["expander_states"][expander_key]

            # 创建一个唯一的key来跟踪expander状态
            expander_container_key = f"container_{expander_key}"

            # 使用容器和回调来跟踪expander的实际状态
            if expander_container_key not in st.session_state:
                st.session_state[expander_container_key] = current_expanded
            
            # 初始化加载更多状态
            load_more_key = f"load_more_{source_filename}"
            if load_more_key not in st.session_state:
                st.session_state[load_more_key] = 5  # 默认显示前5个切片
            
            # 每次加载增加的数量
            load_increment = 5
            
            # 获取当前需要显示的切片数量
            current_display_count = st.session_state[load_more_key]
            # 获取需要显示的切片子集
            displayed_slices = slices[:current_display_count]

            # 创建expander并使用会话状态来跟踪实际展开状态
            with st.expander(f"🍱 {source_filename} ({len(slices)}个切片)", expanded=current_expanded):
                # 更新会话状态以反映当前的展开状态
                # 注意：这种方法不是完美的，因为Streamlit没有直接提供expander状态变化的回调
                # 但它可以解决选择切片时expander状态重置的问题
                # 每行显示多个切片
                num_cols = 5
                cols = st.columns(num_cols)

                for i, (index_key, video_info) in enumerate(displayed_slices):
                    slice_filename = video_info["filename"]
                    slice_dir = video_info["directory"]
                    slice_path = os.path.join(st.session_state["output_dir"], slice_dir, slice_filename)

                    with cols[i % num_cols]:
                        # 创建card容器
                        with st.container(border=True):
                            # 显示选择复选框
                            is_selected = index_key in st.session_state["selected_slices"]
                            selected = st.checkbox(
                                f"切片 {video_info['slice_num']:04d}",
                                value=is_selected,
                                key=f"checkbox_{index_key}"
                            )

                            if selected:
                                st.session_state["selected_slices"].add(index_key)
                            else:
                                st.session_state["selected_slices"].discard(index_key)

                            # 显示视频预览
                            if os.path.exists(slice_path):
                                st.video(slice_path)
                            else:
                                st.info(f"视频文件不存在: {slice_filename}")
                            
                            # 显示切片信息
                            st.markdown(f"时长: {video_info['duration']:.2f}s")
                            st.markdown(f"创建时间: {video_info['created_at']}")
                            
                            # 编辑功能
                            with st.container(border=True):
                                # st.subheader("编辑信息")
                                # 获取当前值，如果不存在则使用默认值
                                current_event = video_info.get('event', '')
                                current_keywords = ", ".join(video_info.get('keywords', []))
                                
                                # 显示搜索高亮（仅显示，不用于编辑）
                                if 'search_query' in locals() and search_query:
                                    st.markdown("### 搜索匹配:")
                                    
                                    # 高亮显示事件描述
                                    if search_query.lower() in current_event.lower():
                                        # 找到所有匹配的位置
                                        search_lower = search_query.lower()
                                        event_lower = current_event.lower()
                                        highlighted_event = current_event
                                        start_pos = 0
                                        
                                        while True:
                                            match_pos = event_lower.find(search_lower, start_pos)
                                            if match_pos == -1:
                                                break
                                            
                                            # 高亮匹配的文本
                                            before = highlighted_event[:match_pos]
                                            match = highlighted_event[match_pos:match_pos+len(search_query)]
                                            after = highlighted_event[match_pos+len(search_query):]
                                            highlighted_event = f"{before}<mark style='background-color: yellow; color: black;'>{match}</mark>{after}"
                                            
                                            # 更新起始位置以查找下一个匹配
                                            start_pos = match_pos + len(search_query) + len("<mark style='background-color: yellow; color: black;'></mark>")
                                        
                                        st.markdown(f"**事件描述**: {highlighted_event}", unsafe_allow_html=True)
                                    
                                    # 高亮显示关键词
                                    if search_query.lower() in current_keywords.lower():
                                        # 找到所有匹配的位置
                                        search_lower = search_query.lower()
                                        keywords_lower = current_keywords.lower()
                                        highlighted_keywords = current_keywords
                                        start_pos = 0
                                        
                                        while True:
                                            match_pos = keywords_lower.find(search_lower, start_pos)
                                            if match_pos == -1:
                                                break
                                            
                                            # 高亮匹配的文本
                                            before = highlighted_keywords[:match_pos]
                                            match = highlighted_keywords[match_pos:match_pos+len(search_query)]
                                            after = highlighted_keywords[match_pos+len(search_query):]
                                            highlighted_keywords = f"{before}<mark style='background-color: yellow; color: black;'>{match}</mark>{after}"
                                            
                                            # 更新起始位置以查找下一个匹配
                                            start_pos = match_pos + len(search_query) + len("<mark style='background-color: yellow; color: black;'></mark>")
                                        
                                        st.markdown(f"**关键词**: {highlighted_keywords}", unsafe_allow_html=True)
                                
                                # 编辑表单 - 使用原始文本值
                                event_input = st.text_input("事件描述（20字符以内）", value=current_event, max_chars=20, key=f"event_{index_key}")
                                keywords_input = st.text_input("关键词（用逗号分隔）", value=current_keywords, key=f"keywords_{index_key}")
                                
                                # 添加通用视频标记复选框
                                current_common = video_info.get('common', False)
                                common_input = st.checkbox("通用", value=current_common, key=f"common_{index_key}")
                                
                                # 创建两列布局，用于放置保存和删除按钮
                                button_cols = st.columns([1, 1])
                                
                                with button_cols[0]:
                                    if st.button("保存修改", key=f"save_{index_key}", use_container_width=True):
                                        try:
                                            # 解析新的关键词
                                            # 同时支持中文逗号和英文逗号分割
                                            new_keywords = [k.strip() for k in keywords_input.replace('，', ',').split(',') if k.strip()]
                                            new_event = event_input.strip()
                                            
                                            # 更新视频信息
                                            old_keywords = video_info.get('keywords', [])
                                            
                                            video_info['event'] = new_event
                                            video_info['keywords'] = new_keywords
                                            video_info['common'] = common_input
                                            
                                            # 更新关键词索引
                                            # 移除旧关键词的索引
                                            for keyword in old_keywords:
                                                if keyword in index_data["keywords_index"] and index_key in index_data["keywords_index"][keyword]:
                                                    index_data["keywords_index"][keyword].remove(index_key)
                                                    # 如果关键词没有关联的视频了，删除该关键词
                                                    if not index_data["keywords_index"][keyword]:
                                                        del index_data["keywords_index"][keyword]
                                            
                                            # 添加新关键词的索引
                                            for keyword in new_keywords:
                                                if keyword not in index_data["keywords_index"]:
                                                    index_data["keywords_index"][keyword] = []
                                                # 避免重复添加同一视频到同一关键词
                                                if index_key not in index_data["keywords_index"][keyword]:
                                                    index_data["keywords_index"][keyword].append(index_key)
                                            
                                            # 保存更新后的索引
                                            with open(index_path, 'w', encoding='utf-8') as f:
                                                json.dump(index_data, f, ensure_ascii=False, indent=4)
                                            
                                            st.success("信息更新成功!")
                                        except Exception as e:
                                            st.error(f"更新信息失败: {str(e)}")
                                            logger.error(f"更新切片信息失败: {e}")
                                            logger.error(f"错误堆栈信息: {traceback.format_exc()}")
                                
                                with button_cols[1]:
                                    if st.button("删除", key=f"delete_{index_key}_manage", use_container_width=True):
                                        try:
                                            # 删除视频文件
                                            if os.path.exists(slice_path):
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
                                                # 获取视频的关键词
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
                                                
                                                # 从选中列表中移除
                                                st.session_state["selected_slices"].discard(index_key)
                                            
                                            # 保存更新后的索引
                                            with open(index_path, 'w', encoding='utf-8') as f:
                                                json.dump(index_data, f, ensure_ascii=False, indent=4)
                                            
                                            st.success("切片删除成功!")
                                            
                                            # 重新加载索引数据
                                            with open(index_path, 'r', encoding='utf-8') as f:
                                                index_data = json.load(f)
                                            
                                            # 重新分组切片
                                            slices_by_source = {}
                                            for index_key, video_info in index_data["videos"].items():
                                                source_filename = video_info.get("source_filename", "未知来源")
                                                if source_filename not in slices_by_source:
                                                    slices_by_source[source_filename] = []
                                                slices_by_source[source_filename].append((index_key, video_info))
                                            
                                            # 重新排序切片
                                            for source_filename in slices_by_source:
                                                slices_by_source[source_filename].sort(key=lambda x: x[1]["created_at"], reverse=True)
                                        except Exception as e:
                                            st.error(f"删除切片失败: {str(e)}")
                                            logger.error(f"删除切片失败: {e}")
                                            logger.error(f"错误堆栈信息: {traceback.format_exc()}")
                            
                            # # 显示事件信息
                            # if 'event' in video_info and video_info['event']:
                            #     st.markdown("**事件:**")
                            #     st.markdown(f"<small>{video_info['event']}</small>", unsafe_allow_html=True)
                            #
                            # # 显示关键词
                            # if 'keywords' in video_info and video_info['keywords']:
                            #     st.markdown("**关键词:**")
                            #     keywords_text = ", ".join(video_info['keywords'])
                            #     st.markdown(f"<small>{keywords_text}</small>", unsafe_allow_html=True)
                            #
                            # # 显示标签
                            # if 'tags' in video_info and video_info['tags']:
                            #     st.markdown("**标签:**")
                            #     tags_text = ", ".join(video_info['tags'])
                            #     st.markdown(f"<small>{tags_text}</small>", unsafe_allow_html=True)
                            
                # 添加加载更多按钮
                if current_display_count < len(slices):
                    if st.button(f"加载更多 ({len(slices) - current_display_count}个切片)", key=f"load_more_btn_{source_filename}"):
                        # 增加显示数量
                        st.session_state[load_more_key] += load_increment
                        # 不需要st.rerun()，Streamlit会自动重新渲染
                else:
                    # 已经显示了所有切片
                    st.info("已显示全部切片")

        # 添加加载更多折叠框架的按钮
        if current_expander_count < len(sorted_sources):
            if st.button("加载更多源文件", key="load_more_expanders"):
                st.session_state["expander_load_more"] += expander_load_increment
                # 不需要st.rerun()，Streamlit会自动重新渲染

    else:
        st.info("没有找到切片视频。请先制作切片。")

# 页脚
st.markdown("---")
st.markdown("**MoneyPrinterTurbo** - Video Slicer Tool")