"""
LinearClaw Server - FastAPI 应用入口

运行方式：
    cd server && source .venv/bin/activate
    uvicorn main:app --reload --port 3777
"""

from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from services.openclaw_data import get_service
from services.database import get_db
from services.phase_watcher import PhaseWatcher
from services.session_watcher import SessionWatcher
from services.websocket_manager import get_websocket_manager


# ============================================
# 配置
# ============================================

SERVER_PORT = 3777
DB_PATH = Path(__file__).parent / "data" / "linearclaw.db"
SCHEMA_PATH = Path(__file__).parent / "models" / "schema.sql"

# Watcher 实例
phase_watcher: PhaseWatcher | None = None
session_watcher: SessionWatcher | None = None


# ============================================
# 生命周期管理
# ============================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    global phase_watcher, session_watcher

    # 启动时
    print("[LinearClaw] Starting up...")
    
    # 初始化数据库
    db = get_db()
    if not DB_PATH.exists():
        print("[LinearClaw] Initializing database...")
        init_database()
    
    # 获取 WebSocket 管理器
    ws_manager = get_websocket_manager()
    
    # 启动 Session Watcher
    session_watcher = SessionWatcher(
        websocket_broadcast=ws_manager.broadcast
    )
    await session_watcher.start()
    print("[LinearClaw] SessionWatcher started")
    
    # 启动 Phase Watcher
    phase_watcher = PhaseWatcher(
        websocket_broadcast=ws_manager.broadcast
    )
    await phase_watcher.start()
    print("[LinearClaw] PhaseWatcher started")

    yield

    # 关闭时
    print("[LinearClaw] Shutting down...")
    if phase_watcher:
        await phase_watcher.stop()
    if session_watcher:
        await session_watcher.stop()
    print("[LinearClaw] Goodbye!")


def init_database():
    """初始化数据库并插入种子数据"""
    import sqlite3
    from datetime import datetime
    
    db = get_db()
    db.init_database(SCHEMA_PATH)
    
    # 种子数据
    seed_tasks = [
        {
            "id": "TSK-001",
            "title": "修复登录页样式问题",
            "goal": "移动端登录按钮在 iOS 15 上显示异常",
            "state": "running",
            "priority": "high",
            "agent_id": "fs",
            "model": "gpt",
        },
        {
            "id": "TSK-002",
            "title": "添加用户偏好设置页面",
            "goal": "用户可以自定义主题和通知偏好",
            "state": "backlog",
            "priority": "medium",
            "agent_id": None,
            "model": None,
        },
        {
            "id": "TSK-003",
            "title": "优化数据库查询性能",
            "goal": "列表页加载时间从 3s 降到 500ms",
            "state": "ready",
            "priority": "high",
            "agent_id": "fs",
            "model": "gpt",
        },
    ]
    
    for task in seed_tasks:
        try:
            db.insert_task(task)
        except Exception:
            pass  # Task 可能已存在
    
    print(f"[LinearClaw] Inserted {len(seed_tasks)} seed tasks")


# ============================================
# FastAPI App
# ============================================

app = FastAPI(
    title="LinearClaw API",
    description="Sidecar control panel for OpenClaw",
    version="0.1.0",
    lifespan=lifespan
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================
# Health Check
# ============================================

@app.get("/")
@app.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "ok", "service": "linearclaw", "version": "0.1.0"}


# ============================================
# WebSocket
# ============================================

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket 端点
    
    用于实时推送事件（阶段变化、任务更新等）
    """
    manager = get_websocket_manager()
    await manager.connect(websocket)
    
    try:
        while True:
            # 接收客户端消息（可以用于 ping/pong 或订阅过滤）
            data = await websocket.receive_text()
            # 目前只做简单 echo，后续可以扩展订阅逻辑
            if data == "ping":
                await websocket.send_text('{"type":"pong"}')
    except WebSocketDisconnect:
        await manager.disconnect(websocket)
    except Exception as e:
        print(f"[WebSocket] Error: {e}")
        await manager.disconnect(websocket)


# ============================================
# Session Sync API
# ============================================

@app.post("/api/v1/sync/pull")
async def pull_sessions():
    """
    强制拉取最新 sessions
    
    忽略 mtime 检查，强制重新读取 sessions.json 并同步到数据库
    返回变化详情
    """
    global session_watcher
    
    if not session_watcher:
        raise HTTPException(status_code=500, detail="SessionWatcher not initialized")
    
    result = await session_watcher.force_sync()
    
    return {
        "success": True,
        "changes": result,
    }


@app.get("/api/v1/sync/status")
async def sync_status():
    """
    返回同步状态
    
    包括：
    - last_sync: 上次同步时间
    - total_sessions: sessions 总数
    - watcher_running: 监听器是否运行
    """
    global session_watcher
    
    if not session_watcher:
        raise HTTPException(status_code=500, detail="SessionWatcher not initialized")
    
    status = session_watcher.get_status()
    
    return {
        "success": True,
        **status,
    }


# ============================================
# Sessions API
# ============================================

@app.get("/api/v1/sessions")
async def list_sessions():
    """获取所有 Session 摘要（从数据库读取，包含所有 agents）"""
    db = get_db()
    sessions = db.get_active_sessions(limit=100)
    return {
        "sessions": sessions,
        "total": len(sessions),
        "limit": 100
    }


@app.get("/api/v1/sessions/{session_key:path}")
async def get_session_detail(session_key: str):
    """获取单个 Session 详情"""
    service = get_service()
    session = service.get_session(session_key)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Session not found: {session_key}")

    # 获取 JSONL 尾部
    jsonl_lines = service.read_jsonl_tail(session_key, lines=50)

    return {
        "session": session.model_dump(),
        "jsonl_tail": [line.strip() for line in jsonl_lines[:50]],
        "jsonl_path": str(service.get_jsonl_path(session_key) or "")
    }


@app.get("/api/v1/sessions/{session_key:path}/jsonl")
async def get_session_jsonl(session_key: str, lines: int = 200):
    """获取 Session JSONL 内容"""
    service = get_service()
    jsonl_lines = service.read_jsonl_tail(session_key, lines=min(lines, 500))
    return {"lines": [l.strip() for l in jsonl_lines]}


# ============================================
# Session Task Splitting API
# ============================================

@app.post("/api/v1/sessions/{session_key:path}/analyze")
async def analyze_session_for_tasks(session_key: str):
    """
    分析 session，返回拆解建议

    不创建 Task，只返回建议供用户确认
    """
    from services.task_splitter import TaskSplitter

    splitter = TaskSplitter()
    tasks = splitter.analyze_session(session_key)

    return {
        "session_key": session_key,
        "task_suggestions": tasks,
        "total_suggested": len(tasks),
        "split_strategies": [
            "time_gap",  # 基于时间间隔
            "topic_change",  # 基于关键词
            "file_context",  # 基于文件/项目
        ],
    }


class CreateTasksRequest(BaseModel):
    """批量创建 Tasks 请求"""
    task_indices: Optional[list[int]] = None  # 选择创建哪些（None = 全部）


@app.post("/api/v1/sessions/{session_key:path}/create-tasks")
async def create_multiple_tasks_from_session(session_key: str, request: CreateTasksRequest):
    """
    从 session 创建多个 Task

    task_indices: 选择创建哪些（None = 全部）
    """
    from services.task_splitter import create_multiple_tasks

    result = await create_multiple_tasks(session_key, request.task_indices)
    return result


# ============================================
# Session Summarization API (LLM-based)
# ============================================

@app.post("/api/v1/sessions/{session_key:path}/summarize")
async def summarize_session(session_key: str):
    """
    总结单个 session，生成 Task 数据
    
    使用规则方法分析 session，提取任务标题、目标、状态等信息
    无需外部 LLM API
    """
    from services.openclaw_summarizer import OpenClawSummarizer
    
    summarizer = OpenClawSummarizer()
    
    try:
        result = summarizer._rule_based_summary(
            session_key,
            summarizer.collector.get_session_summary(session_key)
        )
        return {
            "success": True,
            "session_key": session_key,
            "task_data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/sessions/{session_key:path}/create-task")
async def create_task_from_session_api(session_key: str):
    """
    从 session 直接创建 Task
    
    使用规则方法总结 session，然后插入数据库
    """
    from services.openclaw_summarizer import create_task_from_session
    
    try:
        task = await create_task_from_session(session_key)
        return {
            "success": True,
            "task": task,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/sessions/{session_key:path}/create-task")
async def create_task_from_session(session_key: str):
    """
    从 session 创建 Task
    
    使用 LLM 分析 session 并创建 Task
    """
    from services.task_summarizer import TaskSummarizer, TaskSummarizerError
    
    summarizer = TaskSummarizer()
    
    try:
        task = await summarizer.create_task_from_session(session_key)
        return JSONResponse(
            status_code=201,
            content={
                "success": True,
                "session_key": session_key,
                "task": task,
            }
        )
    except TaskSummarizerError as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/sync")
async def sync_sessions(limit: int = 10):
    """
    同步所有 sessions 并生成 Tasks
    
    遍历未处理的 sessions，为其创建 Tasks
    """
    from services.openclaw_summarizer import OpenClawSummarizer, create_task_from_session
    
    summarizer = OpenClawSummarizer()
    collector = summarizer.collector
    
    sessions = collector.get_all_sessions()
    
    results = {
        "processed": 0,
        "created": 0,
        "skipped": 0,
        "errors": [],
        "tasks": [],
    }
    
    for session in sessions[:limit]:
        session_key = session.get("session_key")
        if not session_key:
            continue
            
        results["processed"] += 1
        
        try:
            # 创建 Task
            task = await create_task_from_session(session_key)
            results["created"] += 1
            results["tasks"].append({
                "id": task.get("id"),
                "title": task.get("title"),
                "session_key": session_key,
            })
            
            # 创建 session 关联
            db = get_db()
            db.insert_session_link({
                "task_id": task.get("id"),
                "session_key": session_key,
                "link_type": "automatic",
            })
            
        except Exception as e:
            results["errors"].append({
                "session_key": session_key,
                "error": str(e),
            })
    
    return {
        "success": True,
        **results,
    }


@app.get("/api/v1/sessions/unprocessed")
async def list_unprocessed_sessions():
    """获取未处理的 sessions（当前为所有 sessions；后续可加是否已生成 Task 的过滤）"""
    from services.data_collector import DataCollector
    
    collector = DataCollector()
    sessions = collector.get_all_sessions()
    keys = [s.get("session_key") for s in sessions if s.get("session_key")]
    
    return {
        "sessions": keys,
        "total": len(keys),
    }


# ============================================
# Tasks API
# ============================================

@app.get("/api/v1/tasks")
async def list_tasks(
    state: str = None,
    priority: str = None,
    agent_id: str = None,
    limit: int = 50,
    offset: int = 0,
):
    """获取 Task 列表"""
    db = get_db()
    tasks = db.get_tasks(state=state, priority=priority, agent_id=agent_id, limit=limit, offset=offset)
    total = db.count_tasks(state=state, priority=priority, agent_id=agent_id)
    
    return {
        "tasks": tasks,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@app.get("/api/v1/tasks/{task_id}")
async def get_task(task_id: str):
    """获取单个 Task 详情"""
    db = get_db()
    task = db.get_task(task_id)
    
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")
    
    # 获取关联的 sessions 和 runs
    links = db.get_session_links(task_id)
    runs = db.get_runs(task_id)
    
    task["sessions"] = links
    task["runs"] = runs
    
    return task


@app.post("/api/v1/tasks")
async def create_task(task: dict):
    """创建 Task"""
    db = get_db()
    
    # 必填字段校验
    if not task.get("title"):
        raise HTTPException(status_code=400, detail="title is required")
    
    inserted = db.insert_task(task)
    return JSONResponse(status_code=201, content=inserted)


@app.patch("/api/v1/tasks/{task_id}")
async def update_task(task_id: str, updates: dict):
    """更新 Task"""
    db = get_db()
    
    # 检查 Task 是否存在
    existing = db.get_task(task_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")
    
    updated = db.update_task(task_id, updates)
    return updated


@app.delete("/api/v1/tasks/{task_id}")
async def delete_task(task_id: str):
    """删除 Task"""
    db = get_db()
    
    deleted = db.delete_task(task_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")
    
    return JSONResponse(status_code=204, content=None)


# ============================================
# Task Logs API ✨ NEW
# ============================================

@app.get("/api/v1/tasks/{task_id}/logs")
async def get_task_logs(task_id: str):
    """获取 Task 的过程日志"""
    db = get_db()
    
    # 检查 Task 是否存在
    task = db.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")
    
    logs = db.get_task_logs(task_id)
    
    return {
        "task_id": task_id,
        "logs": logs,
        "total": len(logs),
    }


class CreateTaskLogRequest(BaseModel):
    """创建 Task Log 请求"""
    phase: str
    phase_order: Optional[int] = None
    summary: str
    detail: Optional[str] = None
    session_key: Optional[str] = None
    message_start_idx: Optional[int] = None
    message_end_idx: Optional[int] = None
    key_files: Optional[list[str]] = None
    key_tools: Optional[list[str]] = None
    confidence: Optional[float] = None


@app.post("/api/v1/tasks/{task_id}/logs")
async def create_task_log(task_id: str, request: CreateTaskLogRequest):
    """手动创建 Task Log"""
    db = get_db()
    
    # 检查 Task 是否存在
    task = db.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")
    
    # 自动计算 phase_order
    phase_order = request.phase_order
    if phase_order is None:
        existing_logs = db.get_task_logs(task_id)
        phase_order = len(existing_logs) + 1
    
    log = db.insert_task_log({
        "task_id": task_id,
        "phase": request.phase,
        "phase_order": phase_order,
        "summary": request.summary,
        "detail": request.detail,
        "session_key": request.session_key,
        "message_start_idx": request.message_start_idx,
        "message_end_idx": request.message_end_idx,
        "key_files": request.key_files,
        "key_tools": request.key_tools,
        "confidence": request.confidence,
    })
    
    return JSONResponse(status_code=201, content=log)


@app.post("/api/v1/tasks/{task_id}/generate-logs")
async def generate_task_logs(task_id: str):
    """
    为 Task 自动生成过程日志
    
    使用 oracle CLI 分析 session 消息，生成每个阶段的总结
    """
    from services.task_log_generator import TaskLogGenerator
    
    db = get_db()
    
    # 检查 Task 是否存在
    task = db.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")
    
    # 获取关联的 session
    links = db.get_session_links(task_id)
    if not links:
        raise HTTPException(status_code=400, detail="Task has no linked sessions")
    
    # 取第一个 session
    session_key = links[0].get("session_key")
    
    # 生成 logs
    generator = TaskLogGenerator()
    try:
        logs = await generator.generate_logs_for_task(task_id, session_key)
        return {
            "success": True,
            "task_id": task_id,
            "session_key": session_key,
            "logs": logs,
            "total": len(logs),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate logs: {e}")


@app.delete("/api/v1/tasks/{task_id}/logs")
async def delete_task_logs(task_id: str):
    """删除 Task 的所有 Log"""
    db = get_db()
    
    deleted_count = db.delete_task_logs(task_id)
    
    return {
        "success": True,
        "task_id": task_id,
        "deleted": deleted_count,
    }


# ============================================
# Runs API
# ============================================

@app.post("/api/v1/tasks/{task_id}/run")
async def run_task(task_id: str, params: dict = None):
    """执行 Task"""
    db = get_db()
    
    # 检查 Task 是否存在
    task = db.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")
    
    # 创建 Run 记录
    run = db.insert_run({
        "task_id": task_id,
        "agent_id": params.get("agent_id") or task.get("agent_id"),
        "model": params.get("model") or task.get("model"),
        "status": "pending",
    })
    
    # 阶段 A：返回 mock 响应
    # TODO: 调用 OpenClaw sessions_spawn API
    
    return JSONResponse(
        status_code=202,
        content={
            "run": run,
            "message": "Run initiated (mock response)",
        },
    )


@app.get("/api/v1/tasks/{task_id}/runs")
async def list_runs(task_id: str):
    """获取 Task 的 Runs 列表"""
    db = get_db()
    runs = db.get_runs(task_id)
    return {"runs": runs, "task_id": task_id}


@app.post("/api/v1/runs/{run_id}/kill")
async def kill_run(run_id: str):
    """终止 Run"""
    db = get_db()
    
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
    
    # 更新状态
    updated = db.update_run_status(run_id, "killed")
    
    # 阶段 A：返回 mock 响应
    # TODO: 调用 OpenClaw subagents kill API
    
    return JSONResponse(
        status_code=202,
        content={
            "run": updated,
            "message": "Run killed (mock response)",
        },
    )


@app.get("/api/v1/runs/{run_id}")
async def get_run(run_id: str):
    """获取单个 Run 详情"""
    db = get_db()
    
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
    
    return run


@app.patch("/api/v1/runs/{run_id}")
async def update_run(run_id: str, updates: dict):
    """更新 Run"""
    db = get_db()
    
    # 检查 Run 是否存在
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
    
    # 更新状态
    if "status" in updates:
        updated = db.update_run_status(run_id, updates["status"])
    else:
        updated = run
    
    return updated


# ============================================
# Session Links API
# ============================================

@app.post("/api/v1/tasks/{task_id}/attach-session")
async def attach_session(task_id: str, params: dict):
    """关联 Session 到 Task"""
    db = get_db()
    
    # 检查 Task 是否存在
    task = db.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")
    
    session_key = params.get("session_key")
    if not session_key:
        raise HTTPException(status_code=400, detail="session_key is required")
    
    # 创建关联
    link = db.insert_session_link({
        "task_id": task_id,
        "session_key": session_key,
        "link_type": params.get("link_type", "manual"),
    })
    
    return JSONResponse(status_code=201, content={"link": link})


@app.get("/api/v1/tasks/{task_id}/sessions")
async def list_task_sessions(task_id: str):
    """获取 Task 的 Session 关联列表"""
    db = get_db()
    links = db.get_session_links(task_id)
    return {"links": links, "task_id": task_id}


@app.delete("/api/v1/tasks/{task_id}/sessions/{session_key}")
async def detach_session(task_id: str, session_key: str):
    """取消 Session 关联"""
    # TODO: 实现删除关联
    return JSONResponse(status_code=204, content=None)


@app.get("/api/v1/tasks/{task_id}/relations")
async def get_task_relations(task_id: str):
    """获取 Task 的关联信息"""
    db = get_db()
    
    # 检查 Task 是否存在
    task = db.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")
    
    # 获取关联的 sessions、runs
    sessions = db.get_session_links(task_id)
    runs = db.get_runs(task_id)
    
    return {
        "task_id": task_id,
        "sessions": sessions,
        "runs": runs,
        "session_count": len(sessions),
        "run_count": len(runs),
    }


# ============================================
# Artifacts API
# ============================================

@app.get("/api/v1/tasks/{task_id}/artifacts")
async def list_artifacts(task_id: str):
    """获取 Task 的 Artifacts"""
    # 阶段 A：返回空列表
    return {"artifacts": [], "task_id": task_id}


# ============================================
# Events API
# ============================================

@app.get("/api/v1/events")
async def list_events(
    task_id: str = None,
    run_id: str = None,
    type: str = None,
    limit: int = 100,
):
    """获取事件列表"""
    # 阶段 A：返回空列表
    return {"events": [], "total": 0, "limit": limit}


# ============================================
# Due Task Checker API
# ============================================

@app.get("/api/v1/tasks/due/overdue")
async def get_overdue_due_tasks():
    """
    获取逾期任务列表

    Returns:
        {
            "overdue": list[dict],
            "total": int,
            "checked_at": str,
        }
    """
    from services.due_task_checker import DueTaskChecker

    checker = DueTaskChecker()
    overdue = checker.check_overdue_tasks()

    return {
        "overdue": overdue,
        "total": len(overdue),
        "checked_at": datetime.now().isoformat(),
    }


@app.get("/api/v1/tasks/due/upcoming")
async def get_upcoming_due_tasks(days: int = 1):
    """
    获取即将到期任务列表

    Args:
        days: 未来几天内到期的任务（默认 1 天）

    Returns:
        {
            "upcoming": list[dict],
            "total": int,
            "checked_at": str,
        }
    """
    from services.due_task_checker import DueTaskChecker

    checker = DueTaskChecker()
    upcoming = checker.check_upcoming_tasks(days)

    return {
        "upcoming": upcoming,
        "total": len(upcoming),
        "checked_at": datetime.now().isoformat(),
    }


@app.get("/api/v1/tasks/due/alert")
async def get_due_tasks_alert(alert_type: str = "combined"):
    """
    生成任务到期警告消息

    Args:
        alert_type: 警告类型 (overdue/upcoming/combined)

    Returns:
        {
            "alert": str,  # Markdown 格式
            "overdue_count": int,
            "upcoming_count": int,
            "has_issues": bool,
        }
    """
    from services.due_task_checker import DueTaskChecker

    checker = DueTaskChecker()

    overdue = checker.check_overdue_tasks()
    upcoming = checker.check_upcoming_tasks(days=1)

    if alert_type == "overdue":
        alert = checker.generate_alert(overdue, "overdue")
    elif alert_type == "upcoming":
        alert = checker.generate_alert(upcoming, "upcoming")
    else:
        # combined: 合并所有任务
        all_tasks = overdue + upcoming
        alert = checker.generate_alert(all_tasks, "combined")

    return {
        "alert": alert,
        "overdue_count": len(overdue),
        "upcoming_count": len(upcoming),
        "has_issues": len(overdue) > 0 or len(upcoming) > 0,
        "checked_at": datetime.now().isoformat(),
    }


@app.post("/api/v1/tasks/due/check")
async def run_due_tasks_check():
    """
    执行完整检查，用于 Cron Job 触发

    Returns:
        {
            "overdue": list[dict],
            "upcoming": list[dict],
            "overdue_alert": str,
            "upcoming_alert": str,
            "has_issues": bool,
        }
    """
    from services.due_task_checker import DueTaskChecker

    checker = DueTaskChecker()
    result = await checker.run_check()

    # 如果有问题，通过 WebSocket 广播
    if result["has_issues"]:
        ws_manager = get_websocket_manager()
        await ws_manager.broadcast({
            "type": "due_tasks_alert",
            "data": result,
        })

    return result


# ============================================
# Task Runner API
# ============================================

@app.post("/api/v1/tasks/runner/check")
async def check_due_tasks_for_runner():
    """
    检查到期任务

    Returns:
        {
            "success": bool,
            "tasks": list[dict],
            "total": int,
            "checked_at": str,
        }
    """
    from services.task_runner import check_tasks
    return await check_tasks()


@app.post("/api/v1/tasks/runner/execute/{task_id}")
async def execute_task_by_runner(task_id: str):
    """
    执行单个任务

    Args:
        task_id: 任务 ID

    Returns:
        {
            "success": bool,
            "task_id": str,
            "run_id": str,
            "log_id": str,
            "agent": str,
            "model": str,
            "instruction": str,
            "message": str,
        }
    """
    from services.task_runner import execute_task
    result = await execute_task(task_id)

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Execution failed"))

    return result


@app.post("/api/v1/tasks/runner/schedule")
async def run_task_runner_schedule():
    """
    定时调度入口（由 OpenClaw cron 调用）

    Returns:
        {
            "success": bool,
            "checked": int,
            "triggered": int,
            "errors": list,
            "results": list,
        }
    """
    from services.task_runner import run_schedule
    return await run_schedule()


@app.get("/api/v1/tasks/runner/status")
async def get_task_runner_status():
    """
    获取 Task Runner 状态

    Returns:
        {
            "success": bool,
            "agents": dict,
            "due_tasks_count": int,
            "checked_at": str,
        }
    """
    from services.task_runner import get_status
    return await get_status()


# ============================================
# Memory Task Sync API
# ============================================

@app.get("/api/v1/memory/tasks")
async def get_memory_tasks():
    """获取 MEMORY.md 中的任务"""
    from services.memory_parser import MemoryParser
    
    parser = MemoryParser()
    tasks = parser.parse()
    
    return {
        "memory_path": str(parser.memory_path),
        "exists": parser.memory_path.exists(),
        "total": len(tasks),
        "tasks": [
            {
                "id": t.id,
                "title": t.title,
                "priority": t.priority,
                "status": t.status,
                "project": t.project,
                "due": str(t.due) if t.due else None,
                "assignee": t.assignee,
                "tags": t.tags,
                "created": str(t.created) if t.created else None,
                "completed": str(t.completed) if t.completed else None,
                "line_number": t.line_number,
            }
            for t in tasks
        ],
    }


@app.post("/api/v1/memory/sync")
async def sync_memory_tasks():
    """手动触发 MEMORY.md → Task DB 同步"""
    from services.memory_task_sync import MemoryTaskSync
    
    sync = MemoryTaskSync()
    result = await sync.sync_from_memory()
    
    return {
        "success": len(result["errors"]) == 0,
        **result,
    }


@app.get("/api/v1/memory/status")
async def get_memory_sync_status():
    """获取同步状态"""
    from services.memory_task_sync import MemoryTaskSync
    
    sync = MemoryTaskSync()
    return await sync.get_sync_status()


@app.post("/api/v1/memory/sync-to/{task_id}")
async def sync_task_to_memory(task_id: str):
    """将任务状态同步回 MEMORY.md（双向同步）"""
    from services.memory_task_sync import MemoryTaskSync
    
    sync = MemoryTaskSync()
    success = await sync.sync_to_memory(task_id)
    
    return {
        "success": success,
        "task_id": task_id,
        "message": f"Task {task_id} synced to MEMORY.md" if success else f"Failed to sync {task_id}",
    }


@app.get("/api/v1/memory/overdue")
async def get_overdue_tasks():
    """获取逾期任务"""
    from services.memory_task_sync import MemoryTaskSync
    
    sync = MemoryTaskSync()
    return await sync.check_overdue_tasks()


@app.get("/api/v1/memory/report")
async def get_daily_report():
    """生成每日任务报告"""
    from services.memory_task_sync import MemoryTaskSync
    
    sync = MemoryTaskSync()
    report = await sync.generate_daily_report()
    
    return {
        "report": report,
        "generated_at": datetime.now().isoformat(),
    }


# ============================================
# Main Entry
# ============================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=SERVER_PORT)
