# LinearClaw

**OpenClaw Sidecar Task Orchestration Panel**

LinearClaw 是一个任务编排面板，用于管理 OpenClaw Agent 的任务生命周期。它提供看板视图、任务状态追踪、MEMORY.md 同步和自动化定时任务。

## 功能特性

- 📋 **看板视图** - 拖拽式任务管理，支持 backlog/ready/running/blocked/waiting/done 状态
- 🔄 **双向同步** - MEMORY.md 与数据库实时同步
- ⏰ **定时任务** - 到期检测、逾期警告、每日报告
- 🏷️ **项目分组** - 按 project 字段分类展示任务
- 🔗 **Session 关联** - 任务与 OpenClaw sessions 双向绑定
- 📊 **Activity Stream** - 实时追踪任务执行过程

## 架构

```
linearclaw/
├── server/           # FastAPI 后端
│   ├── main.py      # API 入口
│   ├── services/    # 业务逻辑
│   │   ├── database.py       # SQLite 数据库
│   │   ├── memory_parser.py  # MEMORY.md 解析
│   │   ├── memory_task_sync.py # 同步服务
│   │   └── due_task_checker.py # 到期检测
│   └── models/      # 数据模型
├── web/             # Next.js 前端
│   └── src/
│       ├── app/     # 页面
│       └── components/ # 组件
└── workspace/       # OpenClaw Agent 工作目录
    └── MEMORY.md    # 任务定义文件
```

## 快速开始

### 后端

```bash
cd server
python -m venv .venv
source .venv/bin/activate
pip install fastapi uvicorn pydantic
uvicorn main:app --host 0.0.0.0 --port 3777 --reload
```

### 前端

```bash
cd web
npm install
npm run dev
# 访问 http://localhost:3000
```

### 配置 OpenClaw Cron

在 OpenClaw 中配置定时任务：

1. **Task Sync** - 每小时同步 MEMORY.md → 数据库
2. **Due Checker** - 每 6 小时检查到期任务
3. **Overdue Check** - 每天检查逾期任务
4. **Daily Report** - 每天 09:00 生成报告

## API 端点

### Tasks

- `GET /api/v1/tasks` - 获取任务列表
- `POST /api/v1/tasks` - 创建任务
- `PATCH /api/v1/tasks/:id` - 更新任务
- `DELETE /api/v1/tasks/:id` - 删除任务

### Memory Sync

- `POST /api/v1/memory/sync` - 手动同步 MEMORY.md
- `GET /api/v1/memory/status` - 获取同步状态

### Due Tasks

- `GET /api/v1/tasks/due/upcoming?days=7` - 获取即将到期任务
- `GET /api/v1/tasks/due/overdue` - 获取逾期任务

## 数据模型

### Task

| 字段 | 类型 | 说明 |
|------|------|------|
| id | string | 任务 ID (TSK-YYYYMMDD-XXX) |
| title | string | 任务标题 |
| state | enum | backlog/ready/running/blocked/waiting/done |
| project | string | 项目名称 |
| priority | enum | p0/p1/p2 |
| assignee | string | 指派对象 |
| due | date | 截止日期 |
| labels | array | 标签列表 |

## 技术栈

- **后端**: Python 3.12 + FastAPI + SQLite
- **前端**: Next.js 15 + React 19 + Tailwind CSS
- **拖拽**: @dnd-kit/core
- **状态管理**: Zustand

## 开发状态

详见 [CHANGELOG.md](./CHANGELOG.md)

## License

MIT
