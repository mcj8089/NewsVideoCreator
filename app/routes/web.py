from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.templating import Jinja2Templates
import os
from os import path
from datetime import datetime
from app.utils import utils
from loguru import logger

router = APIRouter(prefix='/web-video', tags=['web-video'])

# 设置模板目录
templates = Jinja2Templates(directory=path.join(utils.root_dir(), 'app', 'templates'))

@router.get('/', response_class=HTMLResponse)
def index(request: Request):
    """
    首页，默认显示当前日期的视频和主题
    """
    today = datetime.now().strftime('%Y%m%d')
    return templates.TemplateResponse('index.html', {'request': request, 'current_date': today})

@router.get('/get_task_data', response_class=JSONResponse)
def get_task_data(date: str = None, folder: str = None):
    """
    获取指定日期和文件夹的任务数据
    """
    if not date:
        date = datetime.now().strftime('%Y%m%d')
    
    # 构建任务目录路径
    task_dir = path.join(utils.root_dir(), 'storage', 'tasks')
    date_folders = []
    date_to_folders = {}
    
    # 打印调试信息
    logger.info(f"任务目录路径: {task_dir}")
    logger.info(f"任务目录是否存在: {os.path.exists(task_dir)}")
    
    # 遍历所有日期文件夹
    if os.path.exists(task_dir):
        logger.info(f"任务目录中的文件和文件夹:")
        for item in os.listdir(task_dir):
            item_path = os.path.join(task_dir, item)
            logger.info(f"  - {item} (文件夹: {os.path.isdir(item_path)})")
        
        for folder_name in os.listdir(task_dir):
            folder_path = os.path.join(task_dir, folder_name)
            if os.path.isdir(folder_path) and folder_name.isdigit():
                # 提取日期部分（前8位）
                if len(folder_name) >= 8:
                    date_part = folder_name[:8]
                    if date_part not in date_folders:
                        date_folders.append(date_part)
                    # 保存每个日期对应的所有文件夹
                    if date_part not in date_to_folders:
                        date_to_folders[date_part] = []
                    date_to_folders[date_part].append(folder_name)
    
    # 打印调试信息
    logger.info(f"日期文件夹列表: {date_folders}")
    logger.info(f"日期到文件夹的映射: {date_to_folders}")
    
    # 按日期降序排序
    date_folders.sort(reverse=True)
    # 对每个日期下的文件夹按时间降序排序
    for date_part in date_to_folders:
        date_to_folders[date_part].sort(reverse=True)
    
    # 查找指定日期的文件夹
    target_folder = folder
    if not target_folder and date in date_to_folders and date_to_folders[date]:
        target_folder = date_to_folders[date][0]  # 默认使用第一个文件夹
    
    # 获取指定日期的文件
    video_path = None
    subject_path = None
    if target_folder:
        video_path = path.join(task_dir, target_folder, 'total-video-full.mp4')
        subject_path = path.join(task_dir, target_folder, 'subject.txt')
    
    # 检查文件是否存在
    video_exists = video_path and os.path.exists(video_path)
    subject_exists = subject_path and os.path.exists(subject_path)
    
    # 读取主题文件内容
    subject_content = ''
    if subject_exists:
        try:
            with open(subject_path, 'r', encoding='utf-8') as f:
                subject_content = f.read()
        except Exception as e:
            subject_content = f'读取失败: {str(e)}'
    
    return {
        'date': date,
        'folder': target_folder,
        'date_folders': date_folders,
        'date_to_folders': date_to_folders,
        'video_exists': video_exists,
        'subject_exists': subject_exists,
        'subject_content': subject_content
    }

@router.get('/download_video')
def download_video(date: str = None, folder: str = None):
    """
    下载指定日期和文件夹的视频文件
    """
    if not date:
        date = datetime.now().strftime('%Y%m%d')
    
    # 构建任务目录路径
    task_dir = path.join(utils.root_dir(), 'storage', 'tasks')
    
    # 查找指定日期的文件夹
    target_folder = folder
    if not target_folder:
        if os.path.exists(task_dir):
            for folder_name in os.listdir(task_dir):
                if folder_name.isdigit() and len(folder_name) >= 8 and folder_name.startswith(date):
                    target_folder = folder_name
                    break
    
    # 获取视频文件路径
    video_path = None
    if target_folder:
        video_path = path.join(task_dir, target_folder, 'total-video-full.mp4')
    
    if video_path and os.path.exists(video_path):
        return FileResponse(video_path, filename=f'{date}-video.mp4')
    else:
        return JSONResponse({'error': '视频文件不存在'}, status_code=404)