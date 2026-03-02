#!/bin/bash

# 进入脚本所在目录（假设脚本在项目根目录）
cd "$(dirname "$0")"

# 检查是否有auto.py进程在运行
AUTO_PID=$(ps aux | grep "python app/services/auto.py" | grep -v grep | awk '{print $2}')
if [ ! -z "$AUTO_PID" ]; then
    echo "发现auto.py进程正在运行，PID: $AUTO_PID，正在终止..."
    kill -9 $AUTO_PID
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

# 运行auto.py
echo "运行auto.py..."
python app/services/auto.py