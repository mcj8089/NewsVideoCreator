@echo off

REM 激活虚拟环境
echo Activating virtual environment...
call myenv\Scripts\activate

REM 运行Video.py
echo Starting WebUI...

set STREAMLIT_WATCHER_TYPE=none && streamlit run .\webui\Auto.py --browser.gatherUsageStats=False --server.enableCORS=True --server.fileWatcherType none
