"""
LinearClaw Database Service
SQLite 数据库服务
"""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Any
from datetime import datetime


class DatabaseService:
    """SQLite 数据库服务"""

    def __init__(self, db_path: Optional[Path] = None):
        if db_path is None:
            db_path = Path(__file__).parent.parent / "data" / "linearclaw.db"
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def get_connection(self):
        """获取数据库连接（上下文管理器）"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def init_database(self, schema_path: Optional[Path] = None):
        """初始化数据库"""
        if schema_path is None:
            schema_path = Path(__file__).parent.parent / "models" / "schema.sql"
        
        if not schema_path.exists():
            raise FileNotFoundError(f"Schema file not found: {schema_path}")
        
        with open(schema_path, "r", encoding="utf-8") as f:
            schema_sql = f.read()
        
        with self.get_connection() as conn:
            conn.executescript(schema_sql)
            conn.commit()
        
        print(f"[INFO] Database initialized: {self.db_path}")

    def insert_task(self, task: dict) -> dict:
        """插入 Task"""
        now = datetime.utcnow().isoformat() + "Z"
        
        sql = """
            INSERT INTO tasks (id, title, goal, state, project, priority, agent_id, model, assignee, due, source, created_at, updated_at)
            VALUES (:id, :title, :goal, :state, :project, :priority, :agent_id, :model, :assignee, :due, :source, :created_at, :updated_at)
        """
        
        params = {
            "id": task.get("id") or f"TSK-{self._next_task_id():03d}",
            "title": task.get("title", "Untitled"),
            "goal": task.get("goal"),
            "state": task.get("state", "backlog"),
            "project": task.get("project"),
            "priority": task.get("priority", "medium"),
            "agent_id": task.get("agent_id"),
            "model": task.get("model"),
            "assignee": task.get("assignee"),
            "due": task.get("due"),
            "source": task.get("source"),
            "created_at": task.get("created_at") or now,
            "updated_at": task.get("updated_at") or now,
        }
        
        with self.get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()
        
        return params

    def get_task(self, task_id: str) -> Optional[dict]:
        """获取单个 Task"""
        sql = "SELECT * FROM tasks WHERE id = ?"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (task_id,))
            row = cursor.fetchone()
            if row:
                return dict(row)
        return None

    def get_tasks(
        self,
        state: Optional[str] = None,
        priority: Optional[str] = None,
        agent_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """获取 Task 列表"""
        sql = "SELECT * FROM tasks WHERE 1=1"
        params = []
        
        if state:
            sql += " AND state = ?"
            params.append(state)
        if priority:
            sql += " AND priority = ?"
            params.append(priority)
        if agent_id:
            sql += " AND agent_id = ?"
            params.append(agent_id)
        
        sql += " ORDER BY updated_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def count_tasks(
        self,
        state: Optional[str] = None,
        priority: Optional[str] = None,
        agent_id: Optional[str] = None,
    ) -> int:
        """统计 Task 数量"""
        sql = "SELECT COUNT(*) FROM tasks WHERE 1=1"
        params = []
        
        if state:
            sql += " AND state = ?"
            params.append(state)
        if priority:
            sql += " AND priority = ?"
            params.append(priority)
        if agent_id:
            sql += " AND agent_id = ?"
            params.append(agent_id)
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, params)
            return cursor.fetchone()[0]

    def update_task(self, task_id: str, updates: dict) -> Optional[dict]:
        """更新 Task"""
        if not updates:
            return self.get_task(task_id)
        
        # 构建 UPDATE 语句
        set_clauses = []
        params = []
        
        for key in ["title", "goal", "state", "state_reason", "project", "priority", "agent_id", "model", "checklist", "assignee", "due", "source"]:
            if key in updates:
                set_clauses.append(f"{key} = ?")
                params.append(updates[key])
        
        if not set_clauses:
            return self.get_task(task_id)
        
        set_clauses.append("updated_at = ?")
        params.append(datetime.utcnow().isoformat() + "Z")
        
        params.append(task_id)
        
        sql = f"UPDATE tasks SET {', '.join(set_clauses)} WHERE id = ?"
        
        with self.get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()
        
        return self.get_task(task_id)

    def delete_task(self, task_id: str) -> bool:
        """删除 Task"""
        sql = "DELETE FROM tasks WHERE id = ?"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (task_id,))
            conn.commit()
            return cursor.rowcount > 0

    def insert_run(self, run: dict) -> dict:
        """插入 Run"""
        now = datetime.utcnow().isoformat() + "Z"
        
        sql = """
            INSERT INTO runs (id, task_id, session_key, agent_id, model, status, created_at)
            VALUES (:id, :task_id, :session_key, :agent_id, :model, :status, :created_at)
        """
        
        params = {
            "id": run.get("id") or f"RUN-{self._next_run_id():03d}",
            "task_id": run["task_id"],
            "session_key": run.get("session_key"),
            "agent_id": run.get("agent_id"),
            "model": run.get("model"),
            "status": run.get("status", "pending"),
            "created_at": now,
        }
        
        with self.get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()
        
        return params

    def get_runs(self, task_id: str) -> list[dict]:
        """获取 Task 的 Runs"""
        sql = "SELECT * FROM runs WHERE task_id = ? ORDER BY created_at DESC"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (task_id,))
            return [dict(row) for row in cursor.fetchall()]

    def update_run_status(self, run_id: str, status: str, **extras) -> Optional[dict]:
        """更新 Run 状态"""
        sql = "UPDATE runs SET status = ? WHERE id = ?"
        params = [status, run_id]
        
        with self.get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()
        
        return self.get_run(run_id)

    def get_run(self, run_id: str) -> Optional[dict]:
        """获取单个 Run"""
        sql = "SELECT * FROM runs WHERE id = ?"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (run_id,))
            row = cursor.fetchone()
            if row:
                return dict(row)
        return None

    def insert_session_link(self, link: dict) -> dict:
        """插入 Task-Session 关联"""
        now = datetime.utcnow().isoformat() + "Z"
        
        sql = """
            INSERT INTO task_session_links (id, task_id, session_key, link_type, linked_at)
            VALUES (:id, :task_id, :session_key, :link_type, :linked_at)
        """
        
        params = {
            "id": link.get("id") or f"LINK-{self._next_link_id():03d}",
            "task_id": link["task_id"],
            "session_key": link["session_key"],
            "link_type": link.get("link_type", "manual"),
            "linked_at": now,
        }
        
        with self.get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()
        
        return params

    def get_session_links(self, task_id: str) -> list[dict]:
        """获取 Task 的 Session 关联"""
        sql = "SELECT * FROM task_session_links WHERE task_id = ? ORDER BY linked_at DESC"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (task_id,))
            return [dict(row) for row in cursor.fetchall()]

    def _next_task_id(self) -> int:
        """获取下一个 Task ID"""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM tasks")
            return cursor.fetchone()[0] + 1

    def _next_run_id(self) -> int:
        """获取下一个 Run ID"""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM runs")
            return cursor.fetchone()[0] + 1

    def _next_link_id(self) -> int:
        """获取下一个 Link ID"""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM task_session_links")
            return cursor.fetchone()[0] + 1

    # ============================================
    # Phase History 方法
    # ============================================

    def insert_phase_history(self, phase_data: dict) -> dict:
        """插入阶段历史记录"""
        now = datetime.utcnow().isoformat() + "Z"
        
        sql = """
            INSERT INTO phase_history (
                id, session_key, task_id, phase, previous_phase, 
                confidence, hints, tool_calls, started_at
            )
            VALUES (
                :id, :session_key, :task_id, :phase, :previous_phase,
                :confidence, :hints, :tool_calls, :started_at
            )
        """
        
        import json
        params = {
            "id": phase_data.get("id") or f"PH-{self._next_phase_id():03d}",
            "session_key": phase_data["session_key"],
            "task_id": phase_data.get("task_id"),
            "phase": phase_data["phase"],
            "previous_phase": phase_data.get("previous_phase"),
            "confidence": phase_data.get("confidence", 0.5),
            "hints": json.dumps(phase_data.get("hints", [])) if isinstance(phase_data.get("hints"), list) else phase_data.get("hints"),
            "tool_calls": json.dumps(phase_data.get("tool_calls", [])) if isinstance(phase_data.get("tool_calls"), list) else phase_data.get("tool_calls"),
            "started_at": phase_data.get("started_at") or now,
        }
        
        with self.get_connection() as conn:
            # 结束上一个阶段
            conn.execute(
                """
                UPDATE phase_history 
                SET ended_at = ?, duration_ms = ?
                WHERE session_key = ? AND ended_at IS NULL
                """,
                (now, 0, params["session_key"])  # duration_ms 暂时设为 0
            )
            
            # 插入新阶段
            conn.execute(sql, params)
            conn.commit()
        
        return params

    def get_current_phase(self, session_key: str) -> Optional[dict]:
        """获取 Session 当前阶段"""
        sql = """
            SELECT * FROM phase_history 
            WHERE session_key = ? AND ended_at IS NULL
            ORDER BY started_at DESC LIMIT 1
        """
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (session_key,))
            row = cursor.fetchone()
            if row:
                return dict(row)
        return None

    def get_phase_history(self, session_key: str, limit: int = 50) -> list[dict]:
        """获取 Session 的阶段历史"""
        sql = """
            SELECT * FROM phase_history 
            WHERE session_key = ? 
            ORDER BY started_at DESC LIMIT ?
        """
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (session_key, limit))
            return [dict(row) for row in cursor.fetchall()]

    def _next_phase_id(self) -> int:
        """获取下一个 Phase ID"""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM phase_history")
            return cursor.fetchone()[0] + 1

    # ============================================
    # Task Relations 方法
    # ============================================

    def insert_relation(self, relation: dict) -> dict:
        """
        插入任务关联

        Args:
            relation: {
                source_task_id: str,
                target_task_id: str,
                relation_type: str,
                weight: float,
                metadata: dict,
                detected_by: str
            }

        Returns:
            插入的关联数据
        """
        import json
        now = datetime.utcnow().isoformat() + "Z"
        
        sql = """
            INSERT OR REPLACE INTO task_relations (
                id, source_task_id, target_task_id, relation_type,
                weight, metadata, detected_by, created_at
            )
            VALUES (
                :id, :source_task_id, :target_task_id, :relation_type,
                :weight, :metadata, :detected_by, :created_at
            )
        """
        
        params = {
            "id": f"REL-{self._next_relation_id():03d}",
            "source_task_id": relation["source_task_id"],
            "target_task_id": relation["target_task_id"],
            "relation_type": relation["relation_type"],
            "weight": relation.get("weight", 1.0),
            "metadata": json.dumps(relation.get("metadata", {})) if isinstance(relation.get("metadata"), dict) else relation.get("metadata"),
            "detected_by": relation.get("detected_by", "automatic"),
            "created_at": now,
        }
        
        with self.get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()
        
        return params

    def get_relations(self, task_id: str, bidirectional: bool = True) -> list[dict]:
        """
        获取任务的关联

        Args:
            task_id: 任务 ID
            bidirectional: 是否双向查询（同时查询作为源和目标的关联）

        Returns:
            关联列表
        """
        with self.get_connection() as conn:
            if bidirectional:
                sql = """
                    SELECT * FROM task_relations 
                    WHERE source_task_id = ? OR target_task_id = ?
                    ORDER BY weight DESC
                """
                cursor = conn.execute(sql, (task_id, task_id))
            else:
                sql = """
                    SELECT * FROM task_relations 
                    WHERE source_task_id = ?
                    ORDER BY weight DESC
                """
                cursor = conn.execute(sql, (task_id,))
            
            return [dict(row) for row in cursor.fetchall()]

    def delete_relation(self, relation_id: str) -> bool:
        """删除关联"""
        sql = "DELETE FROM task_relations WHERE id = ?"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (relation_id,))
            conn.commit()
            return cursor.rowcount > 0

    def delete_task_relations(self, task_id: str) -> int:
        """删除任务的所有关联"""
        sql = "DELETE FROM task_relations WHERE source_task_id = ? OR target_task_id = ?"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (task_id, task_id))
            conn.commit()
            return cursor.rowcount

    def _next_relation_id(self) -> int:
        """获取下一个 Relation ID"""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM task_relations")
            return cursor.fetchone()[0] + 1

    # ============================================
    # Activity Stream 方法
    # ============================================

    def insert_activity(self, activity: dict) -> dict:
        """插入活动记录"""
        now = datetime.utcnow().isoformat() + "Z"
        
        import json
        sql = """
            INSERT INTO activity_stream (
                id, session_key, task_id, activity_type, title, detail,
                tool_name, tool_args, occurred_at, agent_id, model
            )
            VALUES (
                :id, :session_key, :task_id, :activity_type, :title, :detail,
                :tool_name, :tool_args, :occurred_at, :agent_id, :model
            )
        """
        
        params = {
            "id": f"ACT-{self._next_activity_id():03d}",
            "session_key": activity.get("session_key"),
            "task_id": activity.get("task_id"),
            "activity_type": activity["activity_type"],
            "title": activity["title"],
            "detail": activity.get("detail"),
            "tool_name": activity.get("tool_name"),
            "tool_args": json.dumps(activity.get("tool_args", {})) if isinstance(activity.get("tool_args"), dict) else activity.get("tool_args"),
            "occurred_at": activity.get("occurred_at") or now,
            "agent_id": activity.get("agent_id"),
            "model": activity.get("model"),
        }
        
        with self.get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()
        
        return params

    def get_activities(
        self, 
        session_key: Optional[str] = None,
        task_id: Optional[str] = None,
        limit: int = 50
    ) -> list[dict]:
        """获取活动记录"""
        sql = "SELECT * FROM activity_stream WHERE 1=1"
        params = []
        
        if session_key:
            sql += " AND session_key = ?"
            params.append(session_key)
        if task_id:
            sql += " AND task_id = ?"
            params.append(task_id)
        
        sql += " ORDER BY occurred_at DESC LIMIT ?"
        params.append(limit)
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def _next_activity_id(self) -> int:
        """获取下一个 Activity ID"""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM activity_stream")
            return cursor.fetchone()[0] + 1

    # ============================================
    # Sessions Cache 方法
    # ============================================

    def upsert_session_cache(self, session: dict) -> dict:
        """
        插入或更新 session 缓存
        
        接受原始 OpenClaw session 数据（驼峰命名）和额外字段
        """
        now = datetime.utcnow().isoformat() + "Z"
        
        session_key = session.get("session_key") or session.get("sessionKey")
        if not session_key:
            return {"error": "missing session_key"}
        
        # 检查是否存在
        existing = self.get_session_cache(session_key)
        is_new = existing is None
        
        sql = """
            INSERT OR REPLACE INTO sessions_cache (
                session_key, session_id, status, agent_id, agent_name, model,
                label, channel, linked_task_id,
                input_tokens, output_tokens, total_tokens,
                created_at, updated_at, last_message_at,
                synced_at, raw_json
            )
            VALUES (
                :session_key, :session_id, :status, :agent_id, :agent_name, :model,
                :label, :channel, :linked_task_id,
                :input_tokens, :output_tokens, :total_tokens,
                :created_at, :updated_at, :last_message_at,
                :synced_at, :raw_json
            )
        """
        
        # 处理驼峰命名和蛇形命名
        params = {
            "session_key": session_key,
            "session_id": session.get("session_id") or session.get("sessionId"),
            "status": session.get("status") or "idle",
            "agent_id": session.get("agent_id") or session.get("agentId"),
            "agent_name": session.get("agent_name"),  # 新字段：来自哪个 agent 目录
            "model": session.get("model"),
            "label": session.get("label"),
            "channel": session.get("channel") or session.get("lastChannel"),
            "linked_task_id": session.get("linked_task_id") or session.get("linkedTaskId"),
            "input_tokens": session.get("input_tokens") or session.get("inputTokens") or 0,
            "output_tokens": session.get("output_tokens") or session.get("outputTokens") or 0,
            "total_tokens": session.get("total_tokens") or session.get("totalTokens") or 0,
            "created_at": self._timestamp_to_iso(session.get("created_at") or session.get("createdAt")),
            "updated_at": self._timestamp_to_iso(session.get("updated_at") or session.get("updatedAt")),
            "last_message_at": self._timestamp_to_iso(session.get("last_message_at") or session.get("lastMessageAt")),
            "synced_at": now,
            "raw_json": json.dumps(session, ensure_ascii=False) if isinstance(session, dict) else session.get("raw_json"),
        }
        
        with self.get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()
        
        result = dict(params)
        result["is_new"] = is_new
        return result

    def _timestamp_to_iso(self, timestamp) -> Optional[str]:
        """将毫秒时间戳转换为 ISO 格式"""
        if timestamp is None:
            return None
        try:
            from datetime import datetime
            if isinstance(timestamp, (int, float)):
                dt = datetime.utcfromtimestamp(timestamp / 1000)
                return dt.isoformat() + "Z"
            return timestamp
        except (ValueError, TypeError):
            return None

    def get_session_cache(self, session_key: str) -> Optional[dict]:
        """获取单个 session 缓存"""
        sql = "SELECT * FROM sessions_cache WHERE session_key = ?"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (session_key,))
            row = cursor.fetchone()
            if row:
                return dict(row)
        return None

    def get_active_sessions(self, status: str = None, limit: int = 50) -> list[dict]:
        """
        获取活跃 sessions

        Args:
            status: 状态过滤（active/idle/archived），None 表示不过滤
            limit: 返回数量限制

        Returns:
            session 列表
        """
        sql = "SELECT * FROM sessions_cache WHERE 1=1"
        params = []
        
        if status:
            sql += " AND status = ?"
            params.append(status)
        
        sql += " ORDER BY updated_at DESC LIMIT ?"
        params.append(limit)
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, params)
            return [dict(row) for row in cursor.fetchall()]

    def count_sessions(self, status: str = None) -> int:
        """统计 sessions 数量"""
        sql = "SELECT COUNT(*) FROM sessions_cache WHERE 1=1"
        params = []
        
        if status:
            sql += " AND status = ?"
            params.append(status)
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, params)
            return cursor.fetchone()[0]

    def delete_session_cache(self, session_key: str) -> bool:
        """删除 session 缓存"""
        sql = "DELETE FROM sessions_cache WHERE session_key = ?"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (session_key,))
            conn.commit()
            return cursor.rowcount > 0

    def clear_session_cache(self) -> int:
        """清空所有 session 缓存"""
        sql = "DELETE FROM sessions_cache"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql)
            conn.commit()
            return cursor.rowcount

    # ============================================
    # Task Logs 操作
    # ============================================
    
    def insert_task_log(self, log: dict) -> dict:
        """
        插入 Task Log
        
        Args:
            log: {
                "id": "LOG-xxx",
                "task_id": "TSK-xxx",
                "phase": "planning|research|implementing|testing|completing",
                "phase_order": 1,
                "summary": "一句话总结",
                "detail": "详细 Markdown",
                "session_key": "xxx",
                "message_start_idx": 0,
                "message_end_idx": 10,
                "key_files": ["file1.ts"],
                "key_tools": ["read", "write"],
                "confidence": 0.8
            }
        """
        log_id = log.get("id") or f"LOG-{self._generate_id()}"
        
        sql = """
            INSERT INTO task_logs (
                id, task_id, phase, phase_order, summary, detail,
                session_key, message_start_idx, message_end_idx,
                jsonl_line_start, jsonl_line_end,
                started_at, ended_at, duration_ms,
                key_files, key_tools, confidence
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        params = [
            log_id,
            log.get("task_id"),
            log.get("phase"),
            log.get("phase_order"),
            log.get("summary"),
            log.get("detail"),
            log.get("session_key"),
            log.get("message_start_idx"),
            log.get("message_end_idx"),
            log.get("jsonl_line_start"),
            log.get("jsonl_line_end"),
            log.get("started_at"),
            log.get("ended_at"),
            log.get("duration_ms"),
            json.dumps(log.get("key_files", [])) if log.get("key_files") else None,
            json.dumps(log.get("key_tools", [])) if log.get("key_tools") else None,
            log.get("confidence"),
        ]
        
        with self.get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()
        
        return self.get_task_log(log_id)
    
    def get_task_log(self, log_id: str) -> Optional[dict]:
        """获取单个 Task Log"""
        sql = "SELECT * FROM task_logs WHERE id = ?"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (log_id,))
            row = cursor.fetchone()
            if row:
                return self._row_to_task_log(row)
        return None
    
    def get_task_logs(self, task_id: str) -> list[dict]:
        """获取 Task 的所有 Log（按 phase_order 排序）"""
        sql = "SELECT * FROM task_logs WHERE task_id = ? ORDER BY phase_order ASC"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (task_id,))
            return [self._row_to_task_log(row) for row in cursor.fetchall()]
    
    def update_task_log(self, log_id: str, updates: dict) -> Optional[dict]:
        """更新 Task Log"""
        # 构建动态 UPDATE
        fields = []
        params = []
        
        for key in ["summary", "detail", "confidence", "message_start_idx", "message_end_idx"]:
            if key in updates:
                fields.append(f"{key} = ?")
                params.append(updates[key])
        
        if not fields:
            return self.get_task_log(log_id)
        
        params.append(log_id)
        sql = f"UPDATE task_logs SET {', '.join(fields)} WHERE id = ?"
        
        with self.get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()
        
        return self.get_task_log(log_id)
    
    def delete_task_logs(self, task_id: str) -> int:
        """删除 Task 的所有 Log"""
        sql = "DELETE FROM task_logs WHERE task_id = ?"
        
        with self.get_connection() as conn:
            cursor = conn.execute(sql, (task_id,))
            conn.commit()
            return cursor.rowcount
    
    def _row_to_task_log(self, row: sqlite3.Row) -> dict:
        """转换数据库行到 Task Log dict"""
        log = dict(row)
        # 解析 JSON 字段
        if log.get("key_files"):
            try:
                log["key_files"] = json.loads(log["key_files"])
            except json.JSONDecodeError:
                log["key_files"] = []
        if log.get("key_tools"):
            try:
                log["key_tools"] = json.loads(log["key_tools"])
            except json.JSONDecodeError:
                log["key_tools"] = []
        return log


# 单例实例
_db_instance: Optional[DatabaseService] = None


def get_db() -> DatabaseService:
    """获取数据库服务单例"""
    global _db_instance
    if _db_instance is None:
        _db_instance = DatabaseService()
    return _db_instance
