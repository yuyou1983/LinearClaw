"""
Task Runner - 任务自动执行引擎

Phase 3: 自动执行到期/即将到期的任务

功能：
1. 检查到期任务（due <= 今天 + 1天）
2. 根据 assignee 映射到具体 agent
3. 调用 OpenClaw API 触发 agent 执行
4. 记录执行日志到 task_logs 表
"""

import json
import logging
from datetime import datetime, date, timedelta
from typing import Optional

from services.database import get_db

logger = logging.getLogger(__name__)

# Agent 映射：assignee → agent 配置
AGENT_MAPPING = {
    "agent:pm": {
        "agent_name": "pm",
        "model": "ksyun-mgw/glm-5",
        "description": "PM Agent - 项目管理和任务调度",
    },
    "agent:fs": {
        "agent_name": "fs",
        "model": "anthropic/claude-sonnet-4-20250514",
        "description": "FS Agent - 功能开发和代码实现",
    },
    "agent:qa": {
        "agent_name": "qa",
        "model": "anthropic/claude-sonnet-4-20250514",
        "description": "QA Agent - 测试和质量保证",
    },
}


class TaskRunner:
    """任务自动执行引擎"""

    def __init__(self):
        self.db = get_db()

    async def check_due_tasks(self, days_ahead: int = 1) -> list[dict]:
        """
        检查到期/即将到期的任务

        Args:
            days_ahead: 提前天数（默认 1 天，即检查明天或更早的任务）

        Returns:
            需要执行的任务列表
        """
        # 计算截止日期
        today = date.today()
        due_threshold = today + timedelta(days=days_ahead)

        # 查询符合条件的任务
        # 条件：
        # 1. status = pending (对应 state = backlog 或 ready)
        # 2. due <= today + days_ahead
        # 3. assignee 以 'agent:' 开头
        tasks = self._get_pending_agent_tasks(due_threshold)

        logger.info(f"check_due_tasks: found {len(tasks)} tasks due by {due_threshold}")

        return tasks

    def _get_pending_agent_tasks(self, due_threshold: date) -> list[dict]:
        """
        从数据库获取待执行的 agent 任务

        Args:
            due_threshold: 截止日期阈值

        Returns:
            任务列表
        """
        sql = """
            SELECT * FROM tasks
            WHERE state IN ('backlog', 'ready')
            AND due IS NOT NULL
            AND due <= ?
            AND assignee LIKE 'agent:%'
            ORDER BY due ASC, priority DESC
        """

        with self.db.get_connection() as conn:
            cursor = conn.execute(sql, (due_threshold.isoformat(),))
            return [dict(row) for row in cursor.fetchall()]

    async def trigger_task_execution(self, task_id: str) -> dict:
        """
        触发任务执行

        Args:
            task_id: 任务 ID

        Returns:
            执行结果
        """
        # 1. 获取任务信息
        task = self.db.get_task(task_id)
        if not task:
            return {
                "success": False,
                "error": f"Task not found: {task_id}",
            }

        assignee = task.get("assignee")
        if not assignee or not assignee.startswith("agent:"):
            return {
                "success": False,
                "error": f"Task has no valid agent assignee: {assignee}",
            }

        # 2. 获取 agent 配置
        agent_config = AGENT_MAPPING.get(assignee)
        if not agent_config:
            return {
                "success": False,
                "error": f"Unknown agent: {assignee}",
            }

        # 3. 准备执行参数
        agent_name = agent_config["agent_name"]
        model = agent_config["model"]

        # 构建任务指令
        task_instruction = self._build_task_instruction(task)

        # 4. 创建 Run 记录
        run = self.db.insert_run({
            "task_id": task_id,
            "agent_id": agent_name,
            "model": model,
            "status": "pending",
        })

        # 5. 记录执行日志（phase = running）
        log = self.db.insert_task_log({
            "task_id": task_id,
            "phase": "running",
            "phase_order": 1,
            "summary": f"触发 {agent_name} agent 执行",
            "detail": f"Assignee: {assignee}\nModel: {model}\nInstruction:\n{task_instruction}",
        })

        # 6. 调用 OpenClaw API 触发 agent（TODO: 实际调用）
        # 目前返回 mock 响应
        # 实际实现：
        # - 调用 sessions_spawn API 创建子会话
        # - 传递 task_instruction 作为初始指令
        # - 设置 runtime="subagent" 标记

        # 更新任务状态
        self.db.update_task(task_id, {
            "state": "running",
            "state_reason": f"Auto-triggered by TaskRunner (agent: {agent_name})",
        })

        # 更新 Run 状态
        self.db.update_run_status(run["id"], "running")

        logger.info(f"trigger_task_execution: {task_id} → {agent_name} (run: {run['id']})")

        return {
            "success": True,
            "task_id": task_id,
            "run_id": run["id"],
            "log_id": log["id"],
            "agent": agent_name,
            "model": model,
            "instruction": task_instruction,
            "message": f"Task triggered successfully (mock response)",
        }

    def _build_task_instruction(self, task: dict) -> str:
        """
        构建任务指令

        Args:
            task: 任务信息

        Returns:
            指令文本
        """
        title = task.get("title", "Unknown Task")
        goal = task.get("goal", "")
        spec = task.get("spec", "")
        context = task.get("context_pack", "")

        instruction = f"""## 任务：{title}

### 目标
{goal or '（未指定）'}

### 规格说明
{spec or '（未指定）'}

### 上下文
{context or '（无额外上下文）'}

---
*此任务由 TaskRunner 自动触发*
"""
        return instruction

    async def run_scheduler(self) -> dict:
        """
        定时调度入口（由 OpenClaw cron 调用）

        Returns:
            调度结果
        """
        logger.info("TaskRunner scheduler started")

        # 1. 检查到期任务
        due_tasks = await self.check_due_tasks(days_ahead=1)

        if not due_tasks:
            return {
                "success": True,
                "checked": 0,
                "triggered": 0,
                "errors": [],
                "message": "No due tasks found",
            }

        # 2. 触发执行
        results = []
        errors = []

        for task in due_tasks:
            try:
                result = await self.trigger_task_execution(task["id"])
                results.append(result)
            except Exception as e:
                error_msg = f"Failed to trigger {task['id']}: {str(e)}"
                logger.error(error_msg)
                errors.append({
                    "task_id": task["id"],
                    "error": str(e),
                })

        logger.info(f"TaskRunner scheduler completed: {len(results)} triggered, {len(errors)} errors")

        return {
            "success": len(errors) == 0,
            "checked": len(due_tasks),
            "triggered": len(results),
            "errors": errors,
            "results": results,
        }

    async def get_agent_status(self) -> dict:
        """
        获取 Agent 状态

        Returns:
            各 Agent 的状态信息
        """
        status = {}

        for assignee, config in AGENT_MAPPING.items():
            # 查询该 agent 正在执行的任务数
            sql = """
                SELECT COUNT(*) as count
                FROM tasks
                WHERE assignee = ? AND state = 'running'
            """

            with self.db.get_connection() as conn:
                cursor = conn.execute(sql, (assignee,))
                row = cursor.fetchone()
                running_count = row["count"] if row else 0

            status[assignee] = {
                **config,
                "running_tasks": running_count,
                "available": running_count < 3,  # 假设每个 agent 最多 3 个并发任务
            }

        return status


# ============================================
# API 端点辅助函数
# ============================================

async def check_tasks() -> dict:
    """检查到期任务（便捷函数）"""
    runner = TaskRunner()
    tasks = await runner.check_due_tasks()
    return {
        "success": True,
        "tasks": tasks,
        "total": len(tasks),
        "checked_at": datetime.now().isoformat(),
    }


async def execute_task(task_id: str) -> dict:
    """执行单个任务（便捷函数）"""
    runner = TaskRunner()
    return await runner.trigger_task_execution(task_id)


async def run_schedule() -> dict:
    """运行调度（便捷函数）"""
    runner = TaskRunner()
    return await runner.run_scheduler()


async def get_status() -> dict:
    """获取状态（便捷函数）"""
    runner = TaskRunner()
    agent_status = await runner.get_agent_status()
    due_tasks = await runner.check_due_tasks()

    return {
        "success": True,
        "agents": agent_status,
        "due_tasks_count": len(due_tasks),
        "checked_at": datetime.now().isoformat(),
    }
