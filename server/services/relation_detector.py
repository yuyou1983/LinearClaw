"""
Task Relation Detector - 任务关联检测

检测任务之间的关联关系：
1. 共享文件：两个任务的 runs 操作过相同文件
2. Agent 相关：同一 agent 执行的任务
3. 时间相关：相近时间创建的任务
"""

from typing import List, Dict, Optional
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
import json

from services.database import DatabaseService


@dataclass
class Relation:
    """任务关联"""
    source_task_id: str
    target_task_id: str
    relation_type: str  # same_files / same_agent / temporal / semantic
    weight: float  # 0.0 - 1.0
    metadata: Dict


# 关联类型常量
RELATION_TYPE_SAME_FILES = "same_files"
RELATION_TYPE_SAME_AGENT = "same_agent"
RELATION_TYPE_TEMPORAL = "temporal"
RELATION_TYPE_SEMANTIC = "semantic"

# 权重配置
WEIGHT_CONFIG = {
    RELATION_TYPE_SAME_FILES: 0.8,   # 共享文件权重较高
    RELATION_TYPE_SAME_AGENT: 0.5,   # 同 Agent 中等权重
    RELATION_TYPE_TEMPORAL: 0.3,      # 时间相关权重较低
    RELATION_TYPE_SEMANTIC: 0.6,     # 语义相关（预留）
}

# 时间窗口配置
TEMPORAL_WINDOW_HOURS = 24  # 24小时内创建的任务视为时间相关


def detect_relations(
    db: DatabaseService,
    task_id: str,
    min_weight: float = 0.3
) -> List[Relation]:
    """
    检测任务关联

    规则：
    1. 共享文件：两个任务的 runs 操作过相同文件
    2. Agent 相关：同一 agent 执行的任务
    3. 时间相关：相近时间创建的任务

    Args:
        db: 数据库服务实例
        task_id: 源任务 ID
        min_weight: 最小关联权重阈值

    Returns:
        Relation 列表
    """
    relations: Dict[str, List[Relation]] = {}  # target_task_id -> relations
    
    # 获取源任务信息
    source_task = db.get_task(task_id)
    if not source_task:
        return []
    
    # 1. 检测共享文件关联
    file_relations = _detect_file_relations(db, task_id)
    for r in file_relations:
        if r.target_task_id not in relations:
            relations[r.target_task_id] = []
        relations[r.target_task_id].append(r)
    
    # 2. 检测同 Agent 关联
    agent_relations = _detect_agent_relations(db, task_id, source_task)
    for r in agent_relations:
        if r.target_task_id not in relations:
            relations[r.target_task_id] = []
        relations[r.target_task_id].append(r)
    
    # 3. 检测时间关联
    temporal_relations = _detect_temporal_relations(db, task_id, source_task)
    for r in temporal_relations:
        if r.target_task_id not in relations:
            relations[r.target_task_id] = []
        relations[r.target_task_id].append(r)
    
    # 合并同一目标的多个关联，计算总权重
    result: List[Relation] = []
    for target_id, target_relations in relations.items():
        if target_id == task_id:
            continue  # 排除自关联
        
        # 合并权重（取最大）
        total_weight = max(r.weight for r in target_relations)
        
        if total_weight >= min_weight:
            metadata = {
                "relation_types": [r.relation_type for r in target_relations],
                "count": len(target_relations)
            }
            result.append(Relation(
                source_task_id=task_id,
                target_task_id=target_id,
                relation_type="composite",
                weight=total_weight,
                metadata=metadata
            ))
    
    # 按权重降序
    result.sort(key=lambda x: x.weight, reverse=True)
    return result


def _detect_file_relations(db: DatabaseService, task_id: str) -> List[Relation]:
    """检测共享文件关联"""
    relations = []
    
    # 获取该任务涉及的文件
    task_files = _get_task_files(db, task_id)
    if not task_files:
        return relations
    
    # 查找其他任务是否涉及相同文件
    with db.get_connection() as conn:
        # 查询所有其他任务
        cursor = conn.execute(
            "SELECT id FROM tasks WHERE id != ?",
            (task_id,)
        )
        other_tasks = [row["id"] for row in cursor.fetchall()]
    
    for other_task_id in other_tasks:
        other_files = _get_task_files(db, other_task_id)
        
        # 计算文件重叠
        if other_files:
            shared_files = task_files & other_files
            if shared_files:
                # 重叠比例
                overlap_ratio = len(shared_files) / max(len(task_files), len(other_files))
                weight = min(WEIGHT_CONFIG[RELATION_TYPE_SAME_FILES] * overlap_ratio * 2, 1.0)
                
                relations.append(Relation(
                    source_task_id=task_id,
                    target_task_id=other_task_id,
                    relation_type=RELATION_TYPE_SAME_FILES,
                    weight=weight,
                    metadata={
                        "shared_files": list(shared_files)[:10],  # 最多 10 个
                        "overlap_count": len(shared_files)
                    }
                ))
    
    return relations


def _detect_agent_relations(
    db: DatabaseService,
    task_id: str,
    source_task: Dict
) -> List[Relation]:
    """检测同 Agent 关联"""
    relations = []
    
    agent_id = source_task.get("agent_id")
    if not agent_id:
        return relations
    
    with db.get_connection() as conn:
        # 查询同一 agent 的其他任务
        cursor = conn.execute(
            "SELECT id FROM tasks WHERE id != ? AND agent_id = ?",
            (task_id, agent_id)
        )
        other_tasks = [row["id"] for row in cursor.fetchall()]
    
    for other_task_id in other_tasks:
        relations.append(Relation(
            source_task_id=task_id,
            target_task_id=other_task_id,
            relation_type=RELATION_TYPE_SAME_AGENT,
            weight=WEIGHT_CONFIG[RELATION_TYPE_SAME_AGENT],
            metadata={
                "agent_id": agent_id
            }
        ))
    
    return relations


def _detect_temporal_relations(
    db: DatabaseService,
    task_id: str,
    source_task: Dict
) -> List[Relation]:
    """检测时间相关关联"""
    relations = []
    
    created_at_str = source_task.get("created_at")
    if not created_at_str:
        return relations
    
    try:
        # 解析创建时间
        created_at = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return relations
    
    # 时间窗口
    window_start = (created_at - timedelta(hours=TEMPORAL_WINDOW_HOURS)).isoformat()
    window_end = (created_at + timedelta(hours=TEMPORAL_WINDOW_HOURS)).isoformat()
    
    with db.get_connection() as conn:
        # 查询时间窗口内的其他任务
        cursor = conn.execute(
            """
            SELECT id, created_at FROM tasks 
            WHERE id != ? 
            AND created_at >= ? 
            AND created_at <= ?
            ORDER BY created_at DESC
            """,
            (task_id, window_start, window_end)
        )
        other_tasks = cursor.fetchall()
    
    for row in other_tasks:
        other_task_id = row["id"]
        other_created_at_str = row["created_at"]
        
        try:
            other_created_at = datetime.fromisoformat(other_created_at_str.replace("Z", "+00:00"))
            # 计算时间差
            hours_diff = abs((created_at - other_created_at).total_seconds() / 3600)
            # 时间越近，权重越高
            proximity_score = 1.0 - (hours_diff / TEMPORAL_WINDOW_HOURS)
            weight = WEIGHT_CONFIG[RELATION_TYPE_TEMPORAL] * proximity_score
            
            if weight >= 0.1:
                relations.append(Relation(
                    source_task_id=task_id,
                    target_task_id=other_task_id,
                    relation_type=RELATION_TYPE_TEMPORAL,
                    weight=weight,
                    metadata={
                        "hours_diff": round(hours_diff, 1)
                    }
                ))
        except (ValueError, TypeError):
            continue
    
    return relations


def _get_task_files(db: DatabaseService, task_id: str) -> set:
    """
    获取任务涉及的文件集合

    从 runs 和活动日志中提取
    """
    files = set()
    
    # 从 runs 获取
    runs = db.get_runs(task_id)
    for run in runs:
        # 检查 output_preview 是否包含文件路径
        output_preview = run.get("output_preview", "")
        if output_preview:
            # 简单提取路径模式
            import re
            paths = re.findall(r'(/[a-zA-Z0-9_\-./]+\.[a-zA-Z0-9]+)', output_preview)
            files.update(paths)
    
    # 从 activity_stream 获取工具调用参数
    with db.get_connection() as conn:
        cursor = conn.execute(
            """
            SELECT tool_args FROM activity_stream 
            WHERE task_id = ? AND tool_name IN ('read', 'write', 'edit')
            """,
            (task_id,)
        )
        for row in cursor.fetchall():
            tool_args = row["tool_args"]
            if tool_args:
                try:
                    args = json.loads(tool_args) if isinstance(tool_args, str) else tool_args
                    for key in ["path", "file_path", "url"]:
                        if key in args:
                            files.add(args[key])
                except (json.JSONDecodeError, TypeError):
                    continue
    
    return files


def detect_all_relations(
    db: DatabaseService,
    min_weight: float = 0.3
) -> List[Relation]:
    """
    检测所有任务间的关联

    Args:
        db: 数据库服务实例
        min_weight: 最小关联权重阈值

    Returns:
        Relation 列表
    """
    all_relations: List[Relation] = []
    
    # 获取所有任务
    with db.get_connection() as conn:
        cursor = conn.execute("SELECT id FROM tasks")
        task_ids = [row["id"] for row in cursor.fetchall()]
    
    # 对每个任务检测关联
    for task_id in task_ids:
        relations = detect_relations(db, task_id, min_weight)
        all_relations.extend(relations)
    
    return all_relations
