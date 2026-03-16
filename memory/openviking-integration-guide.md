# OpenViking + OpenClaw 集成指南

> **最后更新**: 2026-03-16
> **模式**: Remote（旁路模式，不阻塞启动）

---

## 📋 概述

OpenViking 是 AI Agent 专用的上下文数据库，作为 OpenClaw 的**旁路增强层**：
- **MEMORY.md 保持不变** - 继续作为快速缓存
- **OpenViking 作为 deep memory** - 语义检索、分层加载
- **非阻塞启动** - OpenViking 不可用时不影响 OpenClaw 运行

---

## 🔧 架构

```
┌─────────────────────────────────────────────────────┐
│                   OpenClaw                          │
├─────────────────────────────────────────────────────┤
│  MEMORY.md (主记忆)         OpenViking (增强记忆)    │
│  ├── 快速访问               ├── 语义检索            │
│  ├── 无外部依赖             ├── 分层加载 L0/L1/L2   │
│  └── Agent 可读写           └── 自动捕获会话        │
│           ↓                          ↓              │
│        memory_search ─────────→ 合并结果            │
└─────────────────────────────────────────────────────┘
              │
              ↓ (HTTP, 非阻塞)
┌─────────────────────────────────────────────────────┐
│              OpenViking Server                      │
│              localhost:1933                         │
│  ┌───────────────────────────────────────────────┐  │
│  │ VLM: OpenAI gpt-4o-mini                        │  │
│  │ Embedding: OpenAI text-embedding-3-small      │  │
│  │ Storage: ~/.openviking/data                    │  │
│  └───────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────┘
```

---

## 📦 安装步骤

### 1. 安装 OpenViking (Python)

```bash
# 创建虚拟环境
mkdir -p ~/.openviking
cd ~/.openviking
python3 -m venv .venv
source .venv/bin/activate

# 安装 OpenViking
pip install openviking --upgrade
```

### 2. 配置文件

创建 `~/.openviking/ov.conf`:

```json
{
  "server": {
    "host": "127.0.0.1",
    "port": 1933
  },
  "storage": {
    "workspace": "~/.openviking/data",
    "vectordb": {
      "name": "context",
      "backend": "local"
    }
  },
  "embedding": {
    "dense": {
      "provider": "openai",
      "model": "text-embedding-3-small",
      "api_key": "<YOUR_OPENAI_API_KEY>",
      "api_base": "https://api.openai.com/v1",
      "dimension": 1536
    }
  },
  "vlm": {
    "provider": "openai",
    "model": "gpt-4o-mini",
    "api_key": "<YOUR_OPENAI_API_KEY>",
    "api_base": "https://api.openai.com/v1",
    "temperature": 0.0
  },
  "auto_generate_l0": true,
  "default_search_limit": 5,
  "log": {
    "level": "INFO",
    "output": "stdout"
  }
}
```

### 3. 创建 launchd 服务 (macOS)

创建 `~/Library/LaunchAgents/com.openviking.server.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.openviking.server</string>
    <key>ProgramArguments</key>
    <array>
        <string>/Users/yuyou/.openviking/.venv/bin/openviking-server</string>
        <string>--host</string>
        <string>127.0.0.1</string>
        <string>--port</string>
        <string>1933</string>
    </array>
    <key>EnvironmentVariables</key>
    <dict>
        <key>OPENVIKING_CONFIG_FILE</key>
        <string>/Users/yuyou/.openviking/ov.conf</string>
    </dict>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>/Users/yuyou/.openviking/server.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/yuyou/.openviking/server.err.log</string>
    <key>WorkingDirectory</key>
    <string>/Users/yuyou/.openviking</string>
</dict>
</plist>
```

加载服务：

```bash
launchctl load ~/Library/LaunchAgents/com.openviking.server.plist
```

### 4. 部署 OpenClaw 插件

```bash
# 创建插件目录
mkdir -p ~/.openclaw/extensions/memory-openviking

# 复制插件文件 (从 OpenViking 项目)
cp /path/to/OpenViking/examples/openclaw-memory-plugin/{index.ts,config.ts,client.ts,process-manager.ts,memory-ranking.ts,text-utils.ts,openclaw.plugin.json,package.json} \
   ~/.openclaw/extensions/memory-openviking/

# 安装依赖
cd ~/.openclaw/extensions/memory-openviking && npm install
```

### 5. 配置 OpenClaw (Remote 模式)

```bash
# 启用插件
openclaw config set plugins.enabled true
openclaw config set plugins.allow '["memory-openviking"]' --json
openclaw config set plugins.slots.memory memory-openviking

# 配置 remote 模式 (关键：不阻塞启动)
openclaw config set plugins.entries.memory-openviking.enabled true
openclaw config set plugins.entries.memory-openviking.config.mode "remote"
openclaw config set plugins.entries.memory-openviking.config.baseUrl "http://127.0.0.1:1933"
openclaw config set plugins.entries.memory-openviking.config.autoRecall true --json
openclaw config set plugins.entries.memory-openviking.config.autoCapture true --json

# 重启 Gateway
openclaw gateway restart
```

---

## ✅ 验证

```bash
# 检查 OpenViking 服务
curl http://127.0.0.1:1933/health
# 期望: {"status":"ok"}

# 检查插件状态
openclaw config get plugins.entries.memory-openviking.enabled
# 期望: true
```

---

## 🔄 工作流程

### 对话流程

```
用户消息 → OpenClaw Agent
              ↓
         1. 读取 MEMORY.md (快速缓存)
         2. 调用 OpenViking (如果可用)
              ↓
         3. 合并结果
              ↓
         4. 生成回复
              ↓
         5. 自动捕获到 OpenViking (autoCapture)
```

### 降级模式

| 场景 | 行为 |
|------|------|
| OpenViking 可用 | 增强：语义检索 + 自动捕获 |
| OpenViking 不可用 | 降级：仅使用 MEMORY.md |
| 插件配置错误 | 警告日志，继续运行 |

---

## 📝 常用命令

```bash
# OpenViking 服务管理
launchctl list | grep openviking          # 检查服务
launchctl stop com.openviking.server     # 停止服务
launchctl start com.openviking.server    # 启动服务

# OpenViking CLI
cd ~/.openviking && source .venv/bin/activate
openviking status                         # 查看状态
openviking find "搜索内容"                 # 语义搜索
openviking add-resource <文件> --parent viking://resources/ --wait

# 插件管理
openclaw config get plugins.entries.memory-openviking
openclaw config set plugins.entries.memory-openviking.enabled false  # 禁用
```

---

## ⚠️ 故障排除

| 问题 | 解决方案 |
|------|----------|
| Gateway 启动失败 | 检查插件配置，尝试禁用后重启 |
| OpenViking 连接失败 | `launchctl load ~/Library/LaunchAgents/com.openviking.server.plist` |
| 向量索引错误 | 删除 `~/.openviking/data/vectordb/` 后重启 |
| API Key 无效 | 检查 `~/.openviking/ov.conf` 中的 API 配置 |

---

## 🔗 相关链接

- **OpenViking 项目**: `/Users/yuyou/code/OpenViking`
- **OpenViking 配置**: `~/.openviking/ov.conf`
- **OpenViking 数据**: `~/.openviking/data/`
- **插件位置**: `~/.openclaw/extensions/memory-openviking/`
- **launchd 服务**: `~/Library/LaunchAgents/com.openviking.server.plist`

---

## 📊 配置对比

| 模式 | 启动方式 | 依赖 | 适用场景 |
|------|----------|------|----------|
| **local** | 插件启动子进程 | 强依赖 | 单机开发 |
| **remote** ✅ | 独立服务 | 弱依赖（降级） | 生产环境 |

**推荐使用 remote 模式**，确保 OpenClaw 高可用。

---

*此文档由 OpenClaw Agent 生成并维护*
