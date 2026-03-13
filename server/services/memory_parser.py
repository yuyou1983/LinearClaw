"""
Memory Parser - 解析 MEMORY.md 中的任务

支持格式：

## 📋 Active Tasks

### 🔴 P0 - Critical
- [ ] TSK-20260312-001 任务标题
  - project: linearclaw
  - due: 2026-03-15
  - assignee: agent:linearclaw
  - status: pending
  - created: 2026-03-12
  - tags: [backend, cron]

### 🟡 P1 - High
- [x] TSK-20260311-001 已完成任务
  - completed: 2026-03-12
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, date
from pathlib import Path
from typing import Optional


@dataclass
class MemoryTask:
    """MEMORY.md 中的任务"""
    id: str                           # TSK-20260312-001
    title: str                        # 任务标题
    priority: str = "p2"              # p0, p1, p2
    status: str = "pending"           # pending, in_progress, done
    project: Optional[str] = None
    due: Optional[date] = None
    assignee: Optional[str] = None
    tags: list[str] = field(default_factory=list)
    created: Optional[date] = None
    completed: Optional[date] = None
    metadata: dict = field(default_factory=dict)
    line_number: int = 0              # 在文件中的行号
    section: str = ""                 # 所属章节（P0, P1, P2）


class MemoryParser:
    """解析 MEMORY.md 文件"""

    # 正则表达式
    TASK_PATTERN = re.compile(
        r'^-\s+\[([ xX])\]\s+([A-Z]+-\d{8}-\d{3})\s+(.+)$'
    )
    METADATA_PATTERN = re.compile(
        r'^\s+-\s+(\w+):\s+(.+)$'
    )
    SECTION_PATTERN = re.compile(
        r'^###\s+[🔴🟡🟢🔵⚪]\s+(P[012])\s*-'
    )

    def __init__(self, memory_path: str = None):
        """
        初始化解析器

        Args:
            memory_path: MEMORY.md 文件路径，默认为 workspace/MEMORY.md
        """
        if memory_path:
            self.memory_path = Path(memory_path)
        else:
            # 默认路径：workspace/MEMORY.md
            self.memory_path = Path(__file__).parent.parent.parent / "workspace" / "MEMORY.md"

    def parse(self) -> list[MemoryTask]:
        """
        解析 MEMORY.md 文件

        Returns:
            任务列表
        """
        if not self.memory_path.exists():
            return []

        tasks = []
        current_section = ""
        current_priority = "p2"
        current_task = None

        with open(self.memory_path, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.rstrip('\n')

                # 检查章节标题（P0, P1, P2）
                section_match = self.SECTION_PATTERN.match(line)
                if section_match:
                    current_section = section_match.group(1)
                    current_priority = current_section.lower()
                    continue

                # 检查任务行
                task_match = self.TASK_PATTERN.match(line)
                if task_match:
                    # 保存上一个任务
                    if current_task:
                        tasks.append(current_task)

                    # 解析新任务
                    checked = task_match.group(1).lower() == 'x'
                    task_id = task_match.group(2)
                    title = task_match.group(3).strip()

                    current_task = MemoryTask(
                        id=task_id,
                        title=title,
                        priority=current_priority,
                        status="done" if checked else "pending",
                        line_number=line_num,
                        section=current_section,
                    )
                    continue

                # 检查元数据行
                if current_task:
                    meta_match = self.METADATA_PATTERN.match(line)
                    if meta_match:
                        key = meta_match.group(1)
                        value = meta_match.group(2).strip()
                        self._parse_metadata(current_task, key, value)

        # 保存最后一个任务
        if current_task:
            tasks.append(current_task)

        return tasks

    def _parse_metadata(self, task: MemoryTask, key: str, value: str):
        """解析元数据"""
        # 标准字段
        if key == "project":
            task.project = value
        elif key == "due":
            task.due = self._parse_date(value)
        elif key == "assignee":
            task.assignee = value
        elif key == "status":
            task.status = value
        elif key == "created":
            task.created = self._parse_date(value)
        elif key == "completed":
            task.completed = self._parse_date(value)
        elif key == "tags":
            # 解析列表格式：[tag1, tag2]
            if value.startswith('[') and value.endswith(']'):
                task.tags = [t.strip() for t in value[1:-1].split(',') if t.strip()]
            else:
                task.tags = [t.strip() for t in value.split(',')]
        else:
            # 其他字段存入 metadata
            task.metadata[key] = value

    def _parse_date(self, value: str) -> Optional[date]:
        """解析日期"""
        for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"]:
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                continue
        return None

    def get_task_by_id(self, task_id: str) -> Optional[MemoryTask]:
        """根据 ID 获取任务"""
        for task in self.parse():
            if task.id == task_id:
                return task
        return None

    def get_tasks_by_status(self, status: str) -> list[MemoryTask]:
        """根据状态获取任务"""
        return [t for t in self.parse() if t.status == status]

    def get_tasks_by_priority(self, priority: str) -> list[MemoryTask]:
        """根据优先级获取任务"""
        return [t for t in self.parse() if t.priority == priority]

    def get_overdue_tasks(self) -> list[MemoryTask]:
        """获取逾期任务"""
        today = date.today()
        return [
            t for t in self.parse()
            if t.due and t.due < today and t.status != "done"
        ]

    def get_upcoming_tasks(self, days: int = 7) -> list[MemoryTask]:
        """获取即将到期的任务"""
        today = date.today()
        future = date.fromordinal(today.toordinal() + days)
        return [
            t for t in self.parse()
            if t.due and today <= t.due <= future and t.status != "done"
        ]


def parse_memory_tasks(memory_path: str = None) -> list[MemoryTask]:
    """便捷函数：解析 MEMORY.md 中的任务"""
    parser = MemoryParser(memory_path)
    return parser.parse()


if __name__ == "__main__":
    # 测试
    parser = MemoryParser()
    tasks = parser.parse()

    print(f"Found {len(tasks)} tasks:")
    for task in tasks:
        status_icon = "✅" if task.status == "done" else "⬜"
        print(f"  {status_icon} [{task.priority.upper()}] {task.id}: {task.title}")
        if task.due:
            print(f"      Due: {task.due}")
        if task.tags:
            print(f"      Tags: {task.tags}")
