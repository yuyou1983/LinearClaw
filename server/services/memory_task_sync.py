"""
Memory Task Sync - MEMORY.md ↔ Task DB 同步服务

Phase 1: 单向同步 (MEMORY.md → Task DB)
Phase 2: 双向同步 (MEMORY.md ↔ Task DB)

文件锁机制：
- 读 MEMORY.md 时获取读锁
- 写 MEMORY.md 时获取写锁
- 防止多 Agent 并发冲突
"""

from datetime import datetime
from typing import Optional
from dataclasses import asdict
import logging

from services.memory_parser import MemoryParser, MemoryTask
from services.database import get_db
from services.file_lock import (
    memory_read_lock,
    memory_write_lock,
    LockTimeoutError,
    DEFAULT_LOCK_PATH,
)

logger = logging.getLogger(__name__)


class MemoryTaskSync:
    """MEMORY.md 与 Task DB 同步"""

    def __init__(self, memory_path: str = None):
        self.parser = MemoryParser(memory_path)
        self.db = get_db()

    async def sync_from_memory(self) -> dict:
        """
        从 MEMORY.md 同步任务到 DB

        使用读锁保护 MEMORY.md 读取，防止并发写入冲突。

        Returns:
            {
                "added": int,
                "updated": int,
                "skipped": int,
                "errors": list,
                "tasks": list
            }
        """
        result = {
            "added": 0,
            "updated": 0,
            "skipped": 0,
            "errors": [],
            "tasks": [],
        }

        try:
            # 使用读锁保护 MEMORY.md 读取
            with memory_read_lock(timeout=10.0):
                # 解析 MEMORY.md
                memory_tasks = self.parser.parse()
                sync_time = datetime.now()

                for mt in memory_tasks:
                    try:
                        # 检查 DB 中是否已存在
                        existing = self.db.get_task(mt.id)

                        # 准备任务数据
                        task_data = self._memory_task_to_db(mt)

                        if existing:
                            # 检查是否需要更新
                            if self._needs_update(existing, mt):
                                self.db.update_task(mt.id, task_data)
                                result["updated"] += 1
                            else:
                                result["skipped"] += 1
                        else:
                            # 创建新任务
                            self.db.insert_task(task_data)
                            result["added"] += 1

                        result["tasks"].append(mt.id)

                    except Exception as e:
                        result["errors"].append({
                            "task_id": mt.id,
                            "error": str(e)
                        })

        except LockTimeoutError as e:
            logger.error(f"Failed to acquire read lock: {e}")
            result["errors"].append({
                "error": f"Lock timeout: {str(e)}"
            })
        except Exception as e:
            result["errors"].append({
                "error": f"Failed to parse MEMORY.md: {str(e)}"
            })

        # 添加前端兼容字段
        result["success"] = len(result["errors"]) == 0
        result["synced_at"] = datetime.now().isoformat()
        result["task_count"] = len(result["tasks"])

        return result

    def _memory_task_to_db(self, mt: MemoryTask) -> dict:
        """将 MemoryTask 转换为 DB 格式"""
        # 映射状态 - 支持两种写法
        # MEMORY.md 可以用 "running" 或 "in_progress" 表示进行中
        status_map = {
            "pending": "backlog",
            "in_progress": "running",
            "running": "running",  # ← 新增：支持直接使用 running
            "done": "done",
        }

        return {
            "id": mt.id,
            "title": mt.title,
            "goal": mt.metadata.get("goal"),
            "spec": mt.metadata.get("spec"),
            "state": status_map.get(mt.status, "backlog"),
            "project": mt.project,  # ← 添加 project 字段
            "priority": mt.priority,
            "labels": mt.tags,
            "assignee": mt.assignee,
            "due": mt.due.isoformat() if mt.due else None,
            "source": mt.metadata.get("source"),  # ← 添加 source 字段
            "created_at": datetime.combine(mt.created, datetime.min.time()).isoformat() if mt.created else datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }

    def _needs_update(self, db_task: dict, memory_task: MemoryTask) -> bool:
        """检查是否需要更新"""
        # 状态变更 - 支持两种写法
        status_map = {
            "pending": "backlog",
            "in_progress": "running",
            "running": "running",
            "done": "done",
        }
        db_state = db_task.get("state", "backlog")
        memory_state = status_map.get(memory_task.status, "backlog")
        if db_state != memory_state:
            return True

        # 优先级变更
        if db_task.get("priority") != memory_task.priority:
            return True

        # 标题变更
        if db_task.get("title") != memory_task.title:
            return True

        # project 变更
        if db_task.get("project") != memory_task.project:
            return True

        # assignee 变更
        if db_task.get("assignee") != memory_task.assignee:
            return True

        # due 变更
        db_due = db_task.get("due")
        memory_due = memory_task.due.isoformat() if memory_task.due else None
        if db_due != memory_due:
            return True

        return False

    async def sync_to_memory(self, task_id: str) -> bool:
        """
        将任务状态同步回 MEMORY.md（Phase 2）

        使用写锁保护 MEMORY.md 写入，防止并发读写冲突。

        Args:
            task_id: 任务 ID

        Returns:
            是否成功
        """
        import re

        try:
            # 1. 从 DB 获取任务状态
            db_task = self.db.get_task(task_id)
            if not db_task:
                logger.warning(f"Task {task_id} not found in DB")
                return False

            db_state = db_task.get("state", "backlog")

            # DB state → MEMORY.md status 映射（与 _memory_task_to_db 相反）
            state_to_status = {
                "backlog": "pending",
                "ready": "pending",
                "running": "in_progress",
                "blocked": "in_progress",
                "waiting": "pending",
                "done": "done",
            }
            memory_status = state_to_status.get(db_state, "pending")

            # 使用写锁保护 MEMORY.md 写入
            with memory_write_lock(timeout=10.0):
                # 2. 读取 MEMORY.md 内容
                if not self.parser.memory_path.exists():
                    logger.error(f"MEMORY.md not found: {self.parser.memory_path}")
                    return False

                with open(self.parser.memory_path, 'r', encoding='utf-8') as f:
                    lines = f.readlines()

                # 3. 找到任务对应的行
                # 任务行格式: - [ ] TSK-20260312-001 任务标题
                task_pattern = re.compile(
                    rf'^(-\s+\[)([ xX])(\]\s+)' + re.escape(task_id) + r'\s+'
                )

                task_line_idx = None
                for idx, line in enumerate(lines):
                    if task_pattern.match(line):
                        task_line_idx = idx
                        break

                if task_line_idx is None:
                    logger.warning(f"Task {task_id} not found in MEMORY.md")
                    return False

                # 4. 更新 checkbox（done 状态时打勾）
                is_done = db_state == "done"
                checkbox_char = 'x' if is_done else ' '

                # 替换 checkbox
                lines[task_line_idx] = task_pattern.sub(
                    rf'\g<1>{checkbox_char}\g<3>{task_id} ',
                    lines[task_line_idx]
                )

                # 5. 更新/添加 status 和 completed 字段
                # 找到该任务的所有元数据行（缩进的行）
                meta_start = task_line_idx + 1
                meta_end = meta_start

                # 找到元数据块的结束位置
                while meta_end < len(lines):
                    line = lines[meta_end]
                    # 元数据行以 2 个空格开头，后面跟 "- key: value"
                    if line.startswith('  - ') or line.startswith('  -\t'):
                        meta_end += 1
                    elif line.strip() == '':
                        # 空行可能是元数据块的一部分
                        meta_end += 1
                        # 检查后面是否还有元数据
                        if meta_end < len(lines) and not lines[meta_end].startswith('  - '):
                            break
                    else:
                        break

                # 提取元数据块
                meta_block = lines[meta_start:meta_end]

                # 更新/添加 status
                status_line_idx = None
                for idx, line in enumerate(meta_block):
                    if re.match(r'^\s*-\s+status:\s+', line):
                        status_line_idx = idx
                        break

                if status_line_idx is not None:
                    # 更新现有 status
                    meta_block[status_line_idx] = f"  - status: {memory_status}\n"
                else:
                    # 添加 status
                    meta_block.insert(0, f"  - status: {memory_status}\n")

                # 更新/添加 completed 日期（仅 done 状态）
                if is_done:
                    completed_date = datetime.now().strftime('%Y-%m-%d')
                    completed_line_idx = None
                    for idx, line in enumerate(meta_block):
                        if re.match(r'^\s*-\s+completed:\s+', line):
                            completed_line_idx = idx
                            break

                    if completed_line_idx is not None:
                        # 更新现有 completed
                        meta_block[completed_line_idx] = f"  - completed: {completed_date}\n"
                    else:
                        # 添加 completed（在 status 之后）
                        # 找到合适的插入位置
                        insert_idx = 1 if len(meta_block) > 0 else 0
                        for idx, line in enumerate(meta_block):
                            if line.strip().startswith('- status:'):
                                insert_idx = idx + 1
                                break
                        meta_block.insert(insert_idx, f"  - completed: {completed_date}\n")
                else:
                    # 如果状态不是 done，移除 completed 字段
                    meta_block = [
                        line for line in meta_block
                        if not re.match(r'^\s*-\s+completed:\s+', line)
                    ]

                # 6. 写回文件
                # 重构文件内容
                new_lines = lines[:task_line_idx + 1]  # 任务行及之前
                new_lines.extend(meta_block)  # 更新后的元数据

                # 找到下一个非空行或下一个任务
                remaining_start = meta_end
                while remaining_start < len(lines):
                    if lines[remaining_start].strip() and not lines[remaining_start].startswith('  - '):
                        break
                    remaining_start += 1

                # 添加空行（如果需要）和剩余内容
                if remaining_start < len(lines):
                    # 确保任务块之间有空行
                    if new_lines and new_lines[-1].strip():
                        new_lines.append('\n')
                    new_lines.extend(lines[remaining_start:])

                with open(self.parser.memory_path, 'w', encoding='utf-8') as f:
                    f.writelines(new_lines)

                logger.info(f"sync_to_memory({task_id}) success - state: {db_state}")
                return True

        except LockTimeoutError as e:
            logger.error(f"Failed to acquire write lock: {e}")
            return False
        except Exception as e:
            logger.error(f"sync_to_memory failed: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return False

    async def get_sync_status(self) -> dict:
        """
        获取同步状态

        使用读锁保护 MEMORY.md 读取。

        Returns:
            {
                "memory_path": str,
                "memory_exists": bool,
                "memory_tasks": int,
                "db_tasks": int,
                "last_sync": str,
                # 前端兼容字段
                "last_sync_at": str | null,
                "task_count": int,
                "sync_state": str,
                "error_message": str | null
            }
        """
        memory_exists = self.parser.memory_path.exists()

        try:
            with memory_read_lock(timeout=5.0):
                memory_tasks = len(self.parser.parse()) if memory_exists else 0
        except LockTimeoutError as e:
            logger.warning(f"Failed to acquire read lock: {e}")
            memory_tasks = 0

        # 获取 DB 中所有任务
        db_tasks = self.db.get_tasks(limit=1000)
        db_tasks_count = len(db_tasks) if db_tasks else 0

        # 前端兼容格式
        last_sync = None  # TODO: 记录最后同步时间

        return {
            # 原始字段
            "memory_path": str(self.parser.memory_path),
            "memory_exists": memory_exists,
            "memory_tasks": memory_tasks,
            "db_tasks": db_tasks_count,
            "last_sync": last_sync,
            # 前端兼容字段
            "last_sync_at": last_sync,
            "task_count": memory_tasks,
            "sync_state": "idle" if memory_exists else "error",
            "error_message": None,
        }

    async def check_overdue_tasks(self) -> list[dict]:
        """
        检查逾期任务

        使用读锁保护 MEMORY.md 读取。

        Returns:
            逾期任务列表（包含警告信息）
        """
        try:
            with memory_read_lock(timeout=5.0):
                overdue = self.parser.get_overdue_tasks()
        except LockTimeoutError as e:
            logger.error(f"Failed to acquire read lock: {e}")
            return []

        warnings = []

        for task in overdue:
            days_overdue = (datetime.now().date() - task.due).days
            warnings.append({
                "task_id": task.id,
                "title": task.title,
                "due": str(task.due),
                "days_overdue": days_overdue,
                "priority": task.priority,
                "message": f"⚠️ 任务 {task.id} 已逾期 {days_overdue} 天: {task.title}"
            })

        return warnings

    async def generate_daily_report(self) -> str:
        """
        生成每日任务报告

        使用读锁保护 MEMORY.md 读取。

        Returns:
            Markdown 格式的报告
        """
        try:
            with memory_read_lock(timeout=5.0):
                tasks = self.parser.parse()
                overdue = self.parser.get_overdue_tasks()
                upcoming = self.parser.get_upcoming_tasks(7)
        except LockTimeoutError as e:
            logger.error(f"Failed to acquire read lock: {e}")
            tasks, overdue, upcoming = [], [], []

        # 统计
        total = len(tasks)
        done = len([t for t in tasks if t.status == "done"])
        pending = len([t for t in tasks if t.status == "pending"])

        report = f"""# 📋 每日任务报告

**日期**: {datetime.now().strftime('%Y-%m-%d')}

## 统计

| 指标 | 数量 |
|------|------|
| 总任务 | {total} |
| 已完成 | {done} |
| 待处理 | {pending} |
| 逾期 | {len(overdue)} |
| 即将到期 | {len(upcoming)} |

"""

        if overdue:
            report += "## ⚠️ 逾期任务\n\n"
            for task in overdue:
                days = (datetime.now().date() - task.due).days
                report += f"- [{task.priority.upper()}] {task.id}: {task.title} (逾期 {days} 天)\n"
            report += "\n"

        if upcoming:
            report += "## 📅 即将到期（7天内）\n\n"
            for task in upcoming:
                report += f"- [{task.priority.upper()}] {task.id}: {task.title} (截止: {task.due})\n"
            report += "\n"

        report += """## 📝 今日建议

1. 优先处理逾期任务
2. 关注即将到期的高优先级任务
3. 回顾本周目标

---
*由 LinearClaw 自动生成*
"""

        return report


async def sync_memory_tasks() -> dict:
    """便捷函数：执行同步"""
    sync = MemoryTaskSync()
    return await sync.sync_from_memory()


async def check_overdue() -> list[dict]:
    """便捷函数：检查逾期任务"""
    sync = MemoryTaskSync()
    return await sync.check_overdue_tasks()


async def generate_report() -> str:
    """便捷函数：生成报告"""
    sync = MemoryTaskSync()
    return await sync.generate_daily_report()
