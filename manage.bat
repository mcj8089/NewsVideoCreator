@echo off

REM 激活虚拟环境
echo Activating virtual environment...
call myenv\Scripts\activate

REM 运行Video.py
echo Starting Video Slicer...
streamlit run .\webui\Manage.py --browser.gatherUsageStats=False --server.enableCORS=True --server.fileWatcherType none