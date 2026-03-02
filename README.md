# NewsVideoCreator

本项目基于 [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo.git) 开发，用于自动生成新闻短视频。即使你是编程小白，也能轻松上手！

## 环境准备

### 1. 安装 Python

首先，你需要在电脑上安装 Python。请按照以下步骤操作：

1. 访问 [Python 官网](https://www.python.org/downloads/)
2. 下载适合你操作系统的 Python 3.8 或更高版本
3. 安装时，请务必勾选 "Add Python to PATH" 选项
4. 安装完成后，打开命令提示符（Windows）或终端（Mac/Linux），输入 `python --version` 验证安装成功

### 2. 创建虚拟环境

虚拟环境可以隔离项目依赖，避免与其他项目冲突：

```bash
python -m venv myenv
```

### 3. 激活虚拟环境

- **Windows 系统**：
  ```bash
  myenv\Scripts\activate
  ```
  激活后，命令行前面会出现 `(myenv)` 标识

- **Linux/Mac 系统**：
  ```bash
  source myenv/bin/activate
  ```

### 4. 安装依赖

项目需要一些额外的库来运行，执行以下命令安装：

```bash
pip install -r requirements.txt
```

## 配置说明

### 1. 准备配置文件

1. 首先，将 `config.example.toml` 文件重命名为 `config.toml`

### 2. 获取火山引擎豆包 API Key

1. 访问 [火山引擎官网](https://www.volcengine.com/)
2. 点击 "注册" 或 "登录" 创建账号
3. 登录后，进入控制台
4. 找到 "豆包大模型" 服务
5. 申请 API Key（可能需要完成实名认证）
6. 复制生成的 API Key

### 3. 修改配置文件

1. 用记事本或其他文本编辑器打开 `config.toml` 文件
2. 找到 `[doubao]` 部分
3. 将 `api_key` 的值替换为你刚才获取的 API Key
4. 保存文件

示例：
```toml
[doubao]
api_key = "你的API Key在这里"
doubao_model_name = "doubao-seed-1-8-251228"
```

## 运行项目

### 1. 启动自动生成视频

最简单的方法是直接双击 `start_auto.bat` 文件，系统将自动：
- 激活虚拟环境
- 设置环境变量
- 运行自动生成视频的脚本

### 2. 查看生成结果

视频生成完成后，你可以在项目目录中找到生成的视频文件。

## 项目结构

- `config.toml` - 配置文件，包含 API Key 等设置
- `start_auto.bat` - 启动脚本，一键运行项目
- `requirements.txt` - 依赖文件，列出项目需要的库
- `app/` - 应用主目录
  - `services/` - 核心服务
    - `auto.py` - 自动生成视频的主脚本

## 常见问题与解决方案

### 1. 虚拟环境创建失败
- **问题**：执行 `python -m venv myenv` 时出错
- **解决方案**：确保 Python 已正确安装并添加到 PATH

### 2. 依赖安装失败
- **问题**：执行 `pip install -r requirements.txt` 时出错
- **解决方案**：检查网络连接，或尝试使用国内镜像源：
  ```bash
  pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
  ```

### 3. API Key 无效
- **问题**：运行时提示 API Key 错误
- **解决方案**：确保你复制的 API Key 正确，且没有过期

### 4. 视频生成失败
- **问题**：运行脚本后没有生成视频
- **解决方案**：检查网络连接，确保 API Key 配置正确，查看命令行中的错误信息

## 注意事项

- 确保网络连接稳定，因为项目需要调用外部 API
- 首次运行可能需要较长时间下载依赖和模型
- 生成视频的速度取决于你的电脑性能和网络速度
- 请合理使用 API，避免频繁调用导致限流

## 视频生成原理

### 实现逻辑流程图

```
采集视频文案 --> LLM提取关键词 --> 根据关键词匹配视频切片 --> 如果没有切片则从bing下载图片 --> 生成音频 --> 合成视频片段 --> 增加字幕和标题 --> 生成最终小视频
```

### 详细流程说明

1. **采集视频文案**：系统自动爬取最新的新闻内容
2. **LLM提取关键词**：使用豆包大模型对新闻进行处理，提取关键信息和关键词
3. **匹配视频切片**：根据提取的关键词匹配现有的视频切片
4. **下载图片**：如果没有匹配的视频切片，则从Bing下载相关图片
5. **生成音频**：将处理后的文案转换为语音旁白
6. **合成视频片段**：将图片或视频切片与音频合成
7. **增加字幕和标题**：为视频添加字幕和标题
8. **生成最终小视频**：合成完整的新闻视频

## 工具说明

### 1. manage.bat

双击运行 `manage.bat` 文件，可以查看所有已有的视频切片。

### 2. video.bat

双击运行 `video.bat` 文件，可以从YouTube或指定视频制作切片。

**注意**：如果要从YouTube下载视频，需要确保 `config.toml` 中的 `proxy` 设置可正常使用且 `open` 设置为 `true`。

## 配置文件说明

在 `config.toml` 文件中，你可以找到以下相关配置：

- **[doubao]**：豆包大模型的API Key配置
- **[azure]**：Azure相关配置
- **[proxy]**：代理设置，用于从YouTube下载视频

请确保根据你的实际情况修改这些配置。

希望你使用愉快！如果有任何问题，可以查看项目的文档或寻求社区帮助。

![微信二维码](weixin.jpg)