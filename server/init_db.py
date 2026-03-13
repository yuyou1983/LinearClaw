#!/usr/bin/env python3
"""
LinearClaw Database Initialization Script
初始化 SQLite 数据库并插入种子数据
"""

import sqlite3
import sys
from datetime import datetime
from pathlib import Path

# 配置
SCRIPT_DIR = Path(__file__).parent
DB_PATH = SCRIPT_DIR / "data" / "linearclaw.db"
SCHEMA_PATH = SCRIPT_DIR / "models" / "schema.sql"

# 种子数据
SEED_TASKS = [
    {
        "id": "TSK-001",
        "title": "修复登录页样式问题",
        "goal": "移动端登录按钮在 iOS 15 上显示异常",
        "state": "running",
        "priority": "high",
        "agent_id": "fs",
        "model": "gpt",
        "run_count": 2,
        "error_count": 0,
        "created_at": "2026-03-11T10:00:00Z",
        "updated_at": "2026-03-11T11:30:00Z",
    },
    {
        "id": "TSK-002",
        "title": "添加用户偏好设置页面",
        "goal": "用户可以自定义主题和通知偏好",
        "state": "backlog",
        "priority": "medium",
        "agent_id": None,
        "model": None,
        "run_count": 0,
        "error_count": 0,
        "created_at": "2026-03-11T09:00:00Z",
        "updated_at": "2026-03-11T09:00:00Z",
    },
    {
        "id": "TSK-003",
        "title": "优化数据库查询性能",
        "goal": "列表页加载时间从 3s 降到 500ms",
        "state": "ready",
        "priority": "high",
        "agent_id": "fs",
        "model": "gpt",
        "run_count": 1,
        "error_count": 1,
        "created_at": "2026-03-10T14:00:00Z",
        "updated_at": "2026-03-11T08:00:00Z",
    },
]


def init_database(reset: bool = False):
    """初始化数据库"""
    
    # 确保 data 目录存在
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    
    # 如果数据库已存在且需要重置
    if DB_PATH.exists() and reset:
        print(f"[INFO] Removing existing database: {DB_PATH}")
        DB_PATH.unlink()
    
    # 检查是否已初始化
    if DB_PATH.exists():
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='tasks'")
        if cursor.fetchone():
            print(f"[INFO] Database already initialized: {DB_PATH}")
            conn.close()
            return False
        conn.close()
    
    print(f"[INFO] Initializing database: {DB_PATH}")
    
    # 读取 schema
    if not SCHEMA_PATH.exists():
        print(f"[ERROR] Schema file not found: {SCHEMA_PATH}")
        sys.exit(1)
    
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    
    # 创建数据库和表
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 执行 schema（分割成单独的语句）
    cursor.executescript(schema_sql)
    print("[INFO] Tables created")
    
    # 插入种子数据
    insert_task_sql = """
        INSERT INTO tasks (id, title, goal, state, priority, agent_id, model, run_count, error_count, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    
    for task in SEED_TASKS:
        cursor.execute(insert_task_sql, (
            task["id"],
            task["title"],
            task["goal"],
            task["state"],
            task["priority"],
            task["agent_id"],
            task["model"],
            task["run_count"],
            task["error_count"],
            task["created_at"],
            task["updated_at"],
        ))
    
    conn.commit()
    print(f"[INFO] Inserted {len(SEED_TASKS)} seed tasks")
    
    # 验证
    cursor.execute("SELECT COUNT(*) FROM tasks")
    count = cursor.fetchone()[0]
    print(f"[INFO] Total tasks in database: {count}")
    
    conn.close()
    print(f"✅ Database initialized successfully: {DB_PATH}")
    return True


def verify_database():
    """验证数据库"""
    if not DB_PATH.exists():
        print(f"[ERROR] Database not found: {DB_PATH}")
        return False
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 检查表
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cursor.fetchall()]
    print(f"[INFO] Tables: {tables}")
    
    # 检查 tasks
    cursor.execute("SELECT id, title, state FROM tasks")
    tasks = cursor.fetchall()
    print(f"[INFO] Tasks ({len(tasks)}):")
    for task in tasks:
        print(f"       - {task[0]}: {task[1][:30]}... [{task[2]}]")
    
    conn.close()
    return True


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Initialize LinearClaw database")
    parser.add_argument("--reset", action="store_true", help="Reset database if exists")
    parser.add_argument("--verify", action="store_true", help="Verify database")
    
    args = parser.parse_args()
    
    if args.verify:
        verify_database()
    else:
        init_database(reset=args.reset)
