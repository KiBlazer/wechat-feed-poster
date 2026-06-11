FROM mcr.microsoft.com/playwright:v1.40.0-jammy

# 设置工作目录
WORKDIR /app

# 复制依赖说明文件并安装 Python 依赖
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt

# 复制整个项目到容器中
COPY . .

# 可选：如果需要在容器中全局安装该包
RUN pip3 install -e .

# 默认运行命令（使用 python 模块语法启动，默认加载 config.toml 进行预览）
CMD ["python3", "-m", "wechat_feed_poster.main", "--preview"]
