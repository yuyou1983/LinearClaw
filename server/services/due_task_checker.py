"""
Due Task Checker - 任务到期检测服务

定时检测到期任务，生成警告消息，触发通知。
"""

from datetime import datetime, date, timedelta
from typing import Optional
import logging

from services.memory_parser import MemoryParser
from services.database import get_db
from services.file_lock import memory_read_lock, LockTimeoutError

logger = logging.getLogger(__name__)


class DueTaskChecker:
    """任务到期检测器"""

    def __init__(self, memory_path: str = None, use_db: bool = True):
        """
        初始化检测器

        Args:
            memory_path: MEMORY.md 文件路径
            use_db: 是否从数据库读取（默认 True）
        """
        self.parser = MemoryParser(memory_path)
        self.db = get_db()
        self.use_db = use_db

    def check_overdue_tasks(self) -> list[dict]:
        """
        检查逾期任务

        Returns:
            逾期任务列表，每项包含:
            - task_id: 任务 ID
            - title: 任务标题
            - due: 截止日期
            - days_overdue: 逾期天数
            - priority: 优先级
            - status: 状态
            - message: 警告消息
        """
        warnings = []
        today = date.today()

        if self.use_db:
            # 从数据库读取
            all_tasks = self.db.get_tasks(limit=1000)
            for task in all_tasks:
                # 跳过已完成的任务
                if task.get("state") == "done":
                    continue
                
                # 检查截止日期
                due_str = task.get("due")
                if not due_str:
                    continue
                
                try:
                    # 解析日期
                    if isinstance(due_str, str):
                        due_date = datetime.strptime(due_str[:10], "%Y-%m-%d").date()
                    else:
                        continue
                except (ValueError, TypeError):
                    continue
                
                # 检查是否逾期
                if due_date < today:
                    days_overdue = (today - due_date).days
                    
                    # 映射状态：DB state -> 显示用 status
                    state_to_status = {
                        "backlog": "pending",
                        "ready": "pending",
                        "running": "running",
                        "blocked": "running",
                        "waiting": "pending",
                        "done": "done",
                    }
                    status = state_to_status.get(task.get("state", "backlog"), "pending")
                    
                    warnings.append({
                        "task_id": task["id"],
                        "title": task["title"],
                        "due": due_str[:10] if due_str else None,
                        "days_overdue": days_overdue,
                        "priority": task.get("priority", "p2"),
                        "status": status,
                        "message": f"⚠️ 任务 {task['id']} 已逾期 {days_overdue} 天: {task['title']}",
                    })
        else:
            # 从 MEMORY.md 读取（兼容旧逻辑）
            try:
                with memory_read_lock(timeout=5.0):
                    overdue = self.parser.get_overdue_tasks()
            except LockTimeoutError as e:
                logger.error(f"Failed to acquire read lock: {e}")
                return []

            for task in overdue:
                if task.due:
                    days_overdue = (today - task.due).days
                else:
                    days_overdue = 0

                warnings.append({
                    "task_id": task.id,
                    "title": task.title,
                    "due": str(task.due) if task.due else None,
                    "days_overdue": days_overdue,
                    "priority": task.priority,
                    "status": task.status,
                    "message": f"⚠️ 任务 {task.id} 已逾期 {days_overdue} 天: {task.title}",
                })

        # 按优先级和逾期天数排序
        priority_order = {"p0": 0, "p1": 1, "p2": 2}
        warnings.sort(
            key=lambda x: (priority_order.get(x["priority"], 2), -x["days_overdue"])
        )

        return warnings

    def check_upcoming_tasks(self, days: int = 1) -> list[dict]:
        """
        检查即将到期任务

        Args:
            days: 未来几天内到期的任务

        Returns:
            即将到期任务列表，每项包含:
            - task_id: 任务 ID
            - title: 任务标题
            - due: 截止日期
            - days_remaining: 剩余天数
            - priority: 优先级
            - status: 状态
            - message: 提醒消息
        """
        reminders = []
        today = date.today()
        future = today + timedelta(days=days)

        if self.use_db:
            # 从数据库读取
            all_tasks = self.db.get_tasks(limit=1000)
            for task in all_tasks:
                # 跳过已完成的任务
                if task.get("state") == "done":
                    continue
                
                # 检查截止日期
                due_str = task.get("due")
                if not due_str:
                    continue
                
                try:
                    # 解析日期
                    if isinstance(due_str, str):
                        due_date = datetime.strptime(due_str[:10], "%Y-%m-%d").date()
                    else:
                        continue
                except (ValueError, TypeError):
                    continue
                
                # 检查是否在范围内
                if today <= due_date <= future:
                    days_remaining = (due_date - today).days
                    
                    # 映射状态：DB state -> 显示用 status
                    state_to_status = {
                        "backlog": "pending",
                        "ready": "pending",
                        "running": "running",
                        "blocked": "running",
                        "waiting": "pending",
                        "done": "done",
                    }
                    status = state_to_status.get(task.get("state", "backlog"), "pending")
                    
                    reminders.append({
                        "task_id": task["id"],
                        "title": task["title"],
                        "due": due_str[:10] if due_str else None,
                        "days_remaining": days_remaining,
                        "priority": task.get("priority", "p2"),
                        "status": status,
                        "message": f"📅 任务 {task['id']} 将在 {days_remaining} 天后到期: {task['title']}",
                    })
        else:
            # 从 MEMORY.md 读取（兼容旧逻辑）
            try:
                with memory_read_lock(timeout=5.0):
                    upcoming = self.parser.get_upcoming_tasks(days)
            except LockTimeoutError as e:
                logger.error(f"Failed to acquire read lock: {e}")
                return []

            for task in upcoming:
                if task.due:
                    days_remaining = (task.due - today).days
                else:
                    days_remaining = 0

                reminders.append({
                    "task_id": task.id,
                    "title": task.title,
                    "due": str(task.due) if task.due else None,
                    "days_remaining": days_remaining,
                    "priority": task.priority,
                    "status": task.status,
                    "message": f"📅 任务 {task.id} 将在 {days_remaining} 天后到期: {task.title}",
                })

        # 按优先级和剩余天数排序
        priority_order = {"p0": 0, "p1": 1, "p2": 2}
        reminders.sort(
            key=lambda x: (priority_order.get(x["priority"], 2), x["days_remaining"])
        )

        return reminders

    def generate_alert(self, tasks: list[dict], alert_type: str = "overdue") -> str:
        """
        生成警告消息

        Args:
            tasks: 任务列表（来自 check_overdue_tasks 或 check_upcoming_tasks）
            alert_type: 警告类型 ("overdue" 或 "upcoming")

        Returns:
            Markdown 格式的警告消息
        """
        if not tasks:
            return ""

        if alert_type == "overdue":
            return self._generate_overdue_alert(tasks)
        elif alert_type == "upcoming":
            return self._generate_upcoming_alert(tasks)
        else:
            return self._generate_combined_alert(tasks)

    def _generate_overdue_alert(self, tasks: list[dict]) -> str:
        """生成逾期任务警告"""
        lines = [
            "## ⚠️ 逾期任务警告",
            "",
            f"**检测时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            f"**逾期任务数**: {len(tasks)}",
            "",
        ]

        # 按优先级分组
        p0_tasks = [t for t in tasks if t["priority"] == "p0"]
        p1_tasks = [t for t in tasks if t["priority"] == "p1"]
        p2_tasks = [t for t in tasks if t["priority"] == "p2"]

        if p0_tasks:
            lines.append("### 🔴 P0 - Critical")
            for t in p0_tasks:
                lines.append(f"- **{t['task_id']}**: {t['title']} (逾期 {t['days_overdue']} 天)")
            lines.append("")

        if p1_tasks:
            lines.append("### 🟡 P1 - High")
            for t in p1_tasks:
                lines.append(f"- **{t['task_id']}**: {t['title']} (逾期 {t['days_overdue']} 天)")
            lines.append("")

        if p2_tasks:
            lines.append("### 🟢 P2 - Normal")
            for t in p2_tasks:
                lines.append(f"- **{t['task_id']}**: {t['title']} (逾期 {t['days_overdue']} 天)")
            lines.append("")

        lines.extend([
            "---",
            "*请尽快处理逾期任务*",
        ])

        return "\n".join(lines)

    def _generate_upcoming_alert(self, tasks: list[dict]) -> str:
        """生成即将到期任务提醒"""
        lines = [
            "## 📅 即将到期任务提醒",
            "",
            f"**检测时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            f"**即将到期任务数**: {len(tasks)}",
            "",
        ]

        # 按剩余天数分组
        today_tasks = [t for t in tasks if t["days_remaining"] == 0]
        tomorrow_tasks = [t for t in tasks if t["days_remaining"] == 1]
        later_tasks = [t for t in tasks if t["days_remaining"] > 1]

        if today_tasks:
            lines.append("### 🔥 今天到期")
            for t in today_tasks:
                lines.append(f"- **{t['task_id']}**: {t['title']} (优先级: {t['priority'].upper()})")
            lines.append("")

        if tomorrow_tasks:
            lines.append("### ⏰ 明天到期")
            for t in tomorrow_tasks:
                lines.append(f"- **{t['task_id']}**: {t['title']} (优先级: {t['priority'].upper()})")
            lines.append("")

        if later_tasks:
            lines.append("### 📆 即将到期")
            for t in later_tasks:
                lines.append(f"- **{t['task_id']}**: {t['title']} (还剩 {t['days_remaining']} 天)")
            lines.append("")

        lines.extend([
            "---",
            "*请合理安排时间，按时完成任务*",
        ])

        return "\n".join(lines)

    def _generate_combined_alert(self, tasks: list[dict]) -> str:
        """生成综合警告（同时包含逾期和即将到期）"""
        overdue = [t for t in tasks if t.get("days_overdue", 0) > 0]
        upcoming = [t for t in tasks if t.get("days_remaining", 0) >= 0]

        lines = [
            "## 📋 任务状态报告",
            "",
            f"**检测时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "",
        ]

        if overdue:
            lines.append(f"### ⚠️ 逾期任务 ({len(overdue)})")
            for t in overdue[:10]:  # 最多显示 10 个
                lines.append(f"- **{t['task_id']}**: {t['title']} (逾期 {t['days_overdue']} 天)")
            if len(overdue) > 10:
                lines.append(f"- ... 还有 {len(overdue) - 10} 个逾期任务")
            lines.append("")

        if upcoming:
            lines.append(f"### 📅 即将到期 ({len(upcoming)})")
            for t in upcoming[:10]:  # 最多显示 10 个
                lines.append(f"- **{t['task_id']}**: {t['title']} (还剩 {t['days_remaining']} 天)")
            if len(upcoming) > 10:
                lines.append(f"- ... 还有 {len(upcoming) - 10} 个即将到期任务")
            lines.append("")

        return "\n".join(lines)

    async def run_check(self) -> dict:
        """
        执行完整检查，返回检查结果

        Returns:
            {
                "overdue": list[dict],
                "upcoming": list[dict],
                "overdue_alert": str,
                "upcoming_alert": str,
                "has_issues": bool,
                "checked_at": str,
            }
        """
        overdue = self.check_overdue_tasks()
        upcoming = self.check_upcoming_tasks(days=1)

        overdue_alert = self.generate_alert(overdue, "overdue") if overdue else ""
        upcoming_alert = self.generate_alert(upcoming, "upcoming") if upcoming else ""

        return {
            "overdue": overdue,
            "upcoming": upcoming,
            "overdue_alert": overdue_alert,
            "upcoming_alert": upcoming_alert,
            "has_issues": len(overdue) > 0 or len(upcoming) > 0,
            "checked_at": datetime.now().isoformat(),
            "overdue_count": len(overdue),
            "upcoming_count": len(upcoming),
        }


# 便捷函数
def check_overdue() -> list[dict]:
    """便捷函数：检查逾期任务"""
    checker = DueTaskChecker()
    return checker.check_overdue_tasks()


def check_upcoming(days: int = 1) -> list[dict]:
    """便捷函数：检查即将到期任务"""
    checker = DueTaskChecker()
    return checker.check_upcoming_tasks(days)


def generate_alert_message(tasks: list[dict], alert_type: str = "overdue") -> str:
    """便捷函数：生成警告消息"""
    checker = DueTaskChecker()
    return checker.generate_alert(tasks, alert_type)


async def run_due_check() -> dict:
    """便捷函数：执行完整检查"""
    checker = DueTaskChecker()
    return await checker.run_check()
