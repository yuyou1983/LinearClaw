#!/usr/bin/env python3
"""
LinearClaw Task Sync v2 - 同步 MEMORY.md 到任务队列

这个脚本被 cron 调用，解析 MEMORY.md 中的任务，
更新 config/tasks.json，并生成变更报告。

使用方式:
    python task_sync.py [--dry-run] [--verbose]
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# 配置路径
BASE_DIR = Path(__file__).parent.parent
LIB_DIR = BASE_DIR / "lib"
sys.path.insert(0, str(BASE_DIR))

from lib.models import Task, SyncResult, Conflict
from lib.backup_manager import BackupManager, SAFETY_CONFIG
from lib.id_generator import IdGenerator
from lib.task_parser import TaskParser, ParsedMemory
from lib.sync_engine import SyncEngine
from lib.validator import MemoryValidator, validate_memory_content
from lib.logger import SyncLogger

# 配置路径 (在导入后定义，因为需要 BASE_DIR)
BASE_DIR = Path(__file__).parent.parent
MEMORY_FILE = BASE_DIR.parent / "MEMORY.md"
TASKS_FILE = BASE_DIR / "config" / "tasks.json"
REPORTS_DIR = BASE_DIR / "reports"


class TaskSync:
    """同步任务队列"""

    def __init__(self, backup_manager: Optional[BackupManager] = None, sync_engine: Optional[SyncEngine] = None):
        self.existing_tasks = self._load_tasks()
        self.backup_manager = backup_manager or BackupManager(BASE_DIR)
        self.sync_engine = sync_engine

    def _load_tasks(self) -> Dict:
        """加载现有任务"""
        if TASKS_FILE.exists():
            with open(TASKS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"tasks": {"p0": [], "p1": [], "p2": []}, "completed": [], "recurring": []}

    def _load_json_tasks_as_objects(self) -> List[Task]:
        """将 tasks.json 中的任务转换为 Task 对象列表"""
        tasks = []
        for priority in ['p0', 'p1', 'p2']:
            for task_data in self.existing_tasks.get('tasks', {}).get(priority, []):
                tasks.append(Task.from_dict(task_data))
        return tasks

    def sync(self, new_memory: ParsedMemory) -> SyncResult:
        """
        同步新旧任务（双向同步）
        
        Args:
            new_memory: 解析后的 MEMORY.md 内容
            
        Returns:
            SyncResult 同步结果
        """
        result = SyncResult()

        # 如果有 sync_engine，使用双向同步
        if self.sync_engine:
            return self._bidirectional_sync(new_memory)

        # 原有逻辑：单向同步（向后兼容）
        return self._unidirectional_sync(new_memory)

    def _bidirectional_sync(self, new_memory: ParsedMemory) -> SyncResult:
        """
        双向同步：MEMORY.md ↔ tasks.json
        
        规则:
        - 状态冲突时以 MEMORY.md 为准
        - 更新 tasks.json 时同步元数据
        - 检测状态变更并记录
        """
        result = SyncResult()

        # 获取 MEMORY.md 中的所有任务（不包括已完成）
        memory_tasks = []
        for priority in ['p0', 'p1', 'p2']:
            memory_tasks.extend(new_memory.tasks.get(priority, []))

        # 获取 tasks.json 中的所有任务
        json_tasks = self._load_json_tasks_as_objects()

        # 使用 SyncEngine 的 merge 方法
        merged_tasks, completed_tasks, conflicts = self.sync_engine.merge(memory_tasks, json_tasks)

        # 记录冲突
        result.conflicts = conflicts

        # 检测新增任务
        json_ids = {t.id for t in json_tasks}
        for task in memory_tasks:
            if task.id not in json_ids:
                result.added.append(task)

        # 检测完成的任务
        memory_completed_ids = {t.id for t in new_memory.completed}
        json_pending_ids = {t.id for t in json_tasks if t.status == "pending"}
        
        for task_id in memory_completed_ids:
            if task_id in json_pending_ids:
                task = next((t for t in json_tasks if t.id == task_id), None)
                if task:
                    result.completed.append(task)

        # 合并已完成的任务（包括 tasks.json 中已有的）
        existing_completed = [
            Task.from_dict(t) for t in self.existing_tasks.get('completed', [])
        ]
        all_completed_dict = {}
        
        for task in new_memory.completed:
            all_completed_dict[task.id] = task
        
        for task in existing_completed:
            if task.id not in all_completed_dict:
                all_completed_dict[task.id] = task

        return result

    def _unidirectional_sync(self, new_memory: ParsedMemory) -> SyncResult:
        """
        单向同步：MEMORY.md → tasks.json（原有逻辑）
        """
        result = SyncResult()

        # 构建现有任务 ID 集合
        existing_ids = set()
        existing_by_id = {}
        for priority in ['p0', 'p1', 'p2']:
            for task_data in self.existing_tasks.get('tasks', {}).get(priority, []):
                task = Task.from_dict(task_data)
                existing_ids.add(task.id)
                existing_by_id[task.id] = task

        # 收集新任务 ID
        new_ids = set()
        new_tasks_by_priority = new_memory.tasks
        
        # 检查新任务
        for priority in ['p0', 'p1', 'p2']:
            for task in new_tasks_by_priority.get(priority, []):
                new_ids.add(task.id)
                if task.id not in existing_ids:
                    result.added.append(task)
                else:
                    # 检查是否有字段更新
                    existing_task = existing_by_id.get(task.id)
                    if existing_task and self._task_updated(existing_task, task):
                        result.updated.append(task)

        # 检查移除的任务（存在于旧任务但不在新任务中）
        for priority in ['p0', 'p1', 'p2']:
            for task_data in self.existing_tasks.get('tasks', {}).get(priority, []):
                old_id = task_data.get('id')
                if old_id and old_id not in new_ids:
                    # 检查是否在 completed 列表中
                    if not any(t.id == old_id for t in new_memory.completed):
                        result.removed.append(Task.from_dict(task_data))

        # 检查完成的任务
        completed_ids = {t.id for t in new_memory.completed}
        for priority in ['p0', 'p1', 'p2']:
            for task_data in self.existing_tasks.get('tasks', {}).get(priority, []):
                task_id = task_data.get('id')
                if task_id and task_id in completed_ids:
                    result.completed.append(Task.from_dict(task_data))

        return result

    def _task_updated(self, old: Task, new: Task) -> bool:
        """检查任务是否有更新"""
        return (
            old.title != new.title or
            old.priority != new.priority or
            old.status != new.status
        )

    def save(
        self, 
        tasks: Dict[str, List[Task]], 
        completed: List[Task], 
        sync_result: SyncResult,
        id_injection_result: Optional[SyncResult] = None,
    ) -> Optional[Path]:
        """
        保存任务队列
        
        Args:
            tasks: 按优先级分组的任务
            completed: 已完成的任务
            sync_result: 同步结果
            id_injection_result: ID 注入结果（可选）
            
        Returns:
            备份文件路径
        """
        # 创建备份
        if MEMORY_FILE.exists():
            with open(MEMORY_FILE, 'r', encoding='utf-8') as f:
                memory_content = f.read()
            try:
                backup_path = self.backup_manager.backup(memory_content)
                sync_result.backup_path = backup_path
            except RuntimeError as e:
                # 备份限制，继续执行但不备份
                print(f"[LinearClaw] 警告: {e}")
                sync_result.backup_path = None

        # 合并 ID 注入结果
        if id_injection_result and id_injection_result.id_added:
            sync_result.id_added = id_injection_result.id_added

        # 合并已完成任务
        all_completed = completed + [
            Task.from_dict(t) for t in self.existing_tasks.get('completed', [])
        ]
        # 去重
        completed_dict = {}
        for task in all_completed:
            completed_dict[task.id] = task
        unique_completed = list(completed_dict.values())

        # 构建保存数据
        data = {
            "schema": "linearclaw.tasks.v2",
            "version": "2.0.0",
            "lastSync": datetime.now().isoformat(),
            "tasks": {
                "p0": [t.to_dict() for t in tasks.get('p0', [])],
                "p1": [t.to_dict() for t in tasks.get('p1', [])],
                "p2": [t.to_dict() for t in tasks.get('p2', [])],
            },
            "completed": [t.to_dict() for t in unique_completed],
            "recurring": self.existing_tasks.get('recurring', []),
            "statistics": self._calc_stats(tasks, unique_completed),
        }

        # 保存任务文件
        TASKS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(TASKS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        return sync_result.backup_path

    def _calc_stats(self, tasks: Dict, completed: List[Task]) -> Dict:
        """计算统计信息"""
        total = sum(len(tasks.get(p, [])) for p in ['p0', 'p1', 'p2'])
        return {
            "total": total,
            "pending": total,
            "completed": len(completed),
            "overdue": 0,
        }


def generate_report(sync_result: SyncResult, id_result: Optional[SyncResult] = None) -> str:
    """生成同步报告"""
    summary = sync_result.summary()
    
    report = f"""# LinearClaw Task Sync Report v2

**时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
**备份**: {sync_result.backup_path or '无'}

## 同步结果

| 状态 | 数量 |
|------|------|
| 新增 | {summary['added']} |
| 完成 | {summary['completed']} |
| 更新 | {summary['updated']} |
| 移除 | {summary['removed']} |
| ID添加 | {summary['id_added']} |
| 冲突 | {summary['conflicts']} |

"""

    if sync_result.added:
        report += "### 新增任务\n\n"
        for task in sync_result.added:
            report += f"- [{task.priority}] {task.title} `{{{task.id}}}`\n"

    if sync_result.id_added:
        report += "\n### 新添加 ID 的任务\n\n"
        for task in sync_result.id_added:
            report += f"- [{task.priority}] {task.title} `{{{task.id}}}`\n"

    if sync_result.completed:
        report += "\n### 已完成任务\n\n"
        for task in sync_result.completed:
            report += f"- ✅ {task.title}\n"

    if sync_result.conflicts:
        report += "\n### 冲突\n\n"
        for conflict in sync_result.conflicts:
            report += f"- {conflict.task_id}.{conflict.field}: {conflict.resolution}\n"

    return report


def main(dry_run: bool = False, verbose: bool = False) -> SyncResult:
    """
    主函数
    
    Args:
        dry_run: 是否为试运行
        verbose: 是否输出详细信息
        
    Returns:
        SyncResult 同步结果
    """
    if verbose:
        print(f"[LinearClaw] 读取 MEMORY.md: {MEMORY_FILE}")

    # 读取 MEMORY.md
    if not MEMORY_FILE.exists():
        print(f"[LinearClaw] 错误: MEMORY.md 不存在")
        return SyncResult()

    with open(MEMORY_FILE, 'r', encoding='utf-8') as f:
        memory_content = f.read()

    # 创建备份管理器
    backup_manager = BackupManager(BASE_DIR)

    # Step 1: ID 注入
    if verbose:
        print(f"[LinearClaw] 步骤 1: ID 注入")
    
    sync_engine = SyncEngine(
        base_dir=BASE_DIR,
        memory_file=MEMORY_FILE,
        tasks_file=TASKS_FILE,
        backup_manager=backup_manager,
    )
    
    id_result = sync_engine.sync(dry_run=dry_run)
    
    if verbose and id_result.id_added:
        print(f"[LinearClaw] 注入了 {len(id_result.id_added)} 个 ID:")
        for task in id_result.id_added:
            print(f"  - {task.title} → {task.id}")
    
    # 如果添加了新 ID，需要重新读取 MEMORY.md
    if id_result.id_added and not dry_run:
        with open(MEMORY_FILE, 'r', encoding='utf-8') as f:
            memory_content = f.read()

    # Step 2: 解析任务
    if verbose:
        print(f"[LinearClaw] 步骤 2: 解析任务")
    
    parser = TaskParser(memory_content)
    parsed = parser.parse()

    if verbose:
        print(f"[LinearClaw] 解析完成:")
        for p in ['p0', 'p1', 'p2']:
            print(f"  - {p.upper()}: {len(parsed.tasks.get(p, []))} 任务")
        print(f"  - 已完成: {len(parsed.completed)} 任务")

    # Step 3: 双向同步
    if verbose:
        print(f"[LinearClaw] 步骤 3: 双向同步状态和元数据")
    
    sync = TaskSync(backup_manager, sync_engine=sync_engine)
    sync_result = sync.sync(parsed)

    if verbose:
        summary = sync_result.summary()
        print(f"[LinearClaw] 同步结果:")
        print(f"  - 新增: {summary['added']}")
        print(f"  - 完成: {summary['completed']}")
        print(f"  - 更新: {summary['updated']}")
        print(f"  - 移除: {summary['removed']}")
        print(f"  - ID添加: {summary['id_added']}")
        print(f"  - 冲突: {summary['conflicts']}")

    # Step 4: 检测需要写回 MEMORY.md 的状态变更
    memory_status_updates: Dict[str, str] = {}
    
    if not dry_run and sync_result.conflicts:
        # 检查 json -> memory 的状态更新需求
        # 即 tasks.json 中已完成但 MEMORY.md 中未标记的任务
        json_tasks = sync._load_json_tasks_as_objects()
        for json_task in json_tasks:
            if json_task.status == "completed":
                # 检查 MEMORY.md 中对应任务的状态
                for pt in parser.parsed.parsed_tasks:
                    if pt.task.id == json_task.id and pt.task.status != "completed":
                        # tasks.json 标记完成但 MEMORY.md 未标记
                        # 注意：按照规则，以 MEMORY.md 为准，所以不更新
                        pass
    
    # Step 5: 写回状态变更到 MEMORY.md（如果有）
    if memory_status_updates and not dry_run:
        if verbose:
            print(f"[LinearClaw] 步骤 4: 写回状态变更到 MEMORY.md")
        
        updated_content = sync_engine.write_status_to_memory(memory_content, memory_status_updates)
        
        # 备份后写入
        with open(MEMORY_FILE, 'r', encoding='utf-8') as f:
            original_content = f.read()
        
        try:
            backup_path = backup_manager.backup(original_content)
            if not sync_result.backup_path:
                sync_result.backup_path = backup_path
        except RuntimeError as e:
            print(f"[LinearClaw] 警告: {e}")
        
        with open(MEMORY_FILE, 'w', encoding='utf-8') as f:
            f.write(updated_content)
        
        if verbose:
            print(f"[LinearClaw] 更新了 {len(memory_status_updates)} 个任务状态到 MEMORY.md")

    # 生成报告
    report = generate_report(sync_result, id_result)

    if dry_run:
        print("\n[DRY RUN] 报告预览:")
        print(report)
        print("\n[DRY RUN] 不会保存更改")
    else:
        # 保存
        backup_path = sync.save(parsed.tasks, parsed.completed, sync_result, id_result)

        # 清理过期备份
        deleted = backup_manager.cleanup()
        if deleted > 0 and verbose:
            print(f"[LinearClaw] 清理了 {deleted} 个过期备份")

        # 保存报告
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        report_file = REPORTS_DIR / f"sync-{datetime.now().strftime('%Y%m%d-%H%M%S')}.md"
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(report)
        sync_result.report_path = report_file

        if verbose:
            print(f"[LinearClaw] 已保存任务队列: {TASKS_FILE}")
            if sync_result.backup_path:
                print(f"[LinearClaw] 已创建备份: {sync_result.backup_path}")
            print(f"[LinearClaw] 已保存报告: {report_file}")

    # 合并结果
    if id_result.id_added:
        sync_result.id_added = id_result.id_added
    if id_result.backup_path and not sync_result.backup_path:
        sync_result.backup_path = id_result.backup_path

    return sync_result


if __name__ == "__main__":
    import argparse
    arg_parser = argparse.ArgumentParser(description="LinearClaw Task Sync v2")
    arg_parser.add_argument("--dry-run", action="store_true", help="试运行，不保存更改")
    arg_parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
    arg_parser.add_argument("--info", action="store_true", help="显示备份信息")
    arg_parser.add_argument("--rollback", action="store_true", help="回滚到最新备份")
    arg_parser.add_argument("--rollback-to", type=str, metavar="PATH", help="回滚到指定备份文件")
    arg_parser.add_argument("--diff", action="store_true", help="显示当前内容与最新备份的差异")
    arg_parser.add_argument("--validate", action="store_true", help="只验证格式，不同步")
    args = arg_parser.parse_args()

    if args.info:
        backup_manager = BackupManager(BASE_DIR)
        info = backup_manager.get_backup_info()
        print(f"\n[LinearClaw] 备份信息:")
        print(f"  备份目录: {info['backups_dir']}")
        print(f"  总备份数: {info['total_backups']}")
        print(f"  最新备份: {info['latest_backup'] or '无'}")
        print(f"  最旧备份: {info['oldest_backup'] or '无'}")
        if info['date_counts']:
            print(f"  按日统计:")
            for date, count in sorted(info['date_counts'].items(), reverse=True):
                print(f"    - {date}: {count} 个")
    elif args.rollback or args.rollback_to:
        # 回滚操作
        backup_manager = BackupManager(BASE_DIR)
        target_backup = Path(args.rollback_to) if args.rollback_to else None
        
        try:
            content, backup_path = backup_manager.rollback(
                target_backup=target_backup,
                memory_file=MEMORY_FILE,
                dry_run=args.dry_run
            )
            print(f"\n[LinearClaw] 回滚成功:")
            print(f"  备份文件: {backup_path}")
            if args.dry_run:
                print(f"  [DRY RUN] 未实际写入文件")
            else:
                print(f"  写入文件: {MEMORY_FILE}")
            print(f"\n内容预览 (前 10 行):")
            for i, line in enumerate(content.split('\n')[:10], 1):
                print(f"  {i}: {line}")
            if len(content.split('\n')) > 10:
                remaining_lines = len(content.splitlines()) - 10
            print(f"  ... ({remaining_lines} more lines)")
        except FileNotFoundError as e:
            print(f"[LinearClaw] 错误: {e}")
        except Exception as e:
            print(f"[LinearClaw] 回滚失败: {e}")
    elif args.diff:
        # 显示差异
        if not MEMORY_FILE.exists():
            print(f"[LinearClaw] 错误: MEMORY.md 不存在")
        else:
            backup_manager = BackupManager(BASE_DIR)
            try:
                with open(MEMORY_FILE, 'r', encoding='utf-8') as f:
                    current_content = f.read()
                
                differences = backup_manager.diff(current_content)
                
                if not differences:
                    print("[LinearClaw] 当前内容与最新备份相同")
                else:
                    print(f"\n[LinearClaw] 差异 ({len(differences)} 处):")
                    for diff_type, current_line, backup_line in differences[:20]:
                        if diff_type == 'added':
                            print(f"  + {current_line}")
                        elif diff_type == 'removed':
                            print(f"  - {backup_line}")
                    
                    if len(differences) > 20:
                        print(f"  ... ({len(differences) - 20} more differences)")
            except FileNotFoundError as e:
                print(f"[LinearClaw] 错误: {e}")
            except Exception as e:
                print(f"[LinearClaw] 比较失败: {e}")
    elif args.validate:
        # 只验证
        if not MEMORY_FILE.exists():
            print(f"[LinearClaw] 错误: MEMORY.md 不存在")
        else:
            with open(MEMORY_FILE, 'r', encoding='utf-8') as f:
                content = f.read()
            
            validator = MemoryValidator()
            is_valid, errors = validator.validate(content)
            
            if is_valid:
                print("[LinearClaw] 验证通过 ✓")
            else:
                print(f"[LinearClaw] 验证失败 ({len(errors)} 个错误):")
                for error in errors:
                    print(f"  - {error}")
    else:
        main(dry_run=args.dry_run, verbose=args.verbose)
