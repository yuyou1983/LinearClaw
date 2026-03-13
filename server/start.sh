#!/bin/bash
# LinearClaw Control API Server 启动脚本

cd "$(dirname "$0")"

# 激活虚拟环境
source .venv/bin/activate

# 启动服务
echo "🚀 Starting LinearClaw Control API on port 3777..."
echo "📖 API Docs: http://localhost:3777/docs"
uvicorn main:app --host 0.0.0.0 --port 3777 --reload
