#!/bin/bash

# 进入脚本所在目录（假设脚本在项目根目录）
cd "$(dirname "$0")"

# 检查是否有Web服务进程在运行
WEB_PID=$(ps aux | grep "python main.py" | grep -v grep | awk '{print $2}')
if [ ! -z "$WEB_PID" ]; then
    echo "发现Web服务进程正在运行，PID: $WEB_PID，正在终止..."
    kill -9 $WEB_PID
    sleep 2
fi

# 激活虚拟环境（兼容Windows和Linux）
echo "激活虚拟环境..."
if [ -f "myenv/Scripts/activate" ]; then
    # Windows路径
    source myenv/Scripts/activate
elif [ -f "myenv/bin/activate" ]; then
    # Linux/Mac路径
    source myenv/bin/activate
else
    echo "错误：未找到虚拟环境激活脚本！"
    exit 1
fi

# 启动Web服务
echo "启动Web服务..."
python main.py