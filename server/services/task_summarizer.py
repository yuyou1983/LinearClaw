"""
Task Summarizer - 用 LLM 总结 Session 生成 Task

分析 OpenClaw session，自动提取任务信息
"""

import json
from typing import Optional

from services.llm_client import get_llm_client, LLMClientError
from services.data_collector import DataCollector
from services.database import get_db


class TaskSummarizerError(Exception):
    """Task Summarizer 错误"""
    pass


class TaskSummarizer:
    """用 LLM 总结 session 生成 Task"""

    def __init__(self):
        self.llm = get_llm_client()
        self.collector = DataCollector()
        self.db = get_db()

    def _format_messages(self, messages: list[dict]) -> str:
        """格式化消息列表"""
        lines = []
        for msg in messages:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            lines.append(f"[{role}]: {content}")
        return "\n\n".join(lines)

    def _build_prompt(self, session_key: str, summary: dict) -> str:
        """构建 LLM prompt"""
        metadata = summary.get("metadata", {})
        messages = summary.get("messages", [])
        phase_history = summary.get("phase_history", [])
        
        # 当前阶段
        current_phase = "unknown"
        if phase_history:
            latest = phase_history[0]
            current_phase = latest.get("phase", "unknown")
        
        prompt = f"""分析以下 OpenClaw session，提取任务信息。

Session ID: {session_key}
状态: {metadata.get('status', 'unknown')}
模型: {metadata.get('model', 'unknown')}
渠道: {metadata.get('channel', 'unknown')}
当前阶段: {current_phase}

最近的对话消息:
{self._format_messages(messages[:5])}

请分析这个 session，提取以下信息：

1. **title**: 简短的任务标题（不超过50字，概括用户想要做什么）
2. **goal**: 用户的目标描述（不超过100字，具体要完成什么）
3. **state**: 任务状态，选择以下之一：
   - backlog: 任务尚未开始
   - ready: 任务已准备好执行
   - running: 任务正在执行中
   - done: 任务已完成
4. **phase**: 任务阶段，选择以下之一：
   - planning: 规划阶段（理解需求、制定计划）
   - research: 研究阶段（搜索、阅读文档）
   - implementing: 实现阶段（编写代码、创建文件）
   - testing: 测试阶段（验证、调试）

请以 JSON 格式返回，只返回 JSON，不要其他内容：
{{
  "title": "任务标题",
  "goal": "任务目标",
  "state": "backlog|ready|running|done",
  "phase": "planning|research|implementing|testing",
  "priority": "high|medium|low",
  "confidence": 0.0-1.0
}}
"""
        return prompt

    async def summarize_session(self, session_key: str) -> dict:
        """
        总结单个 session，生成 Task 数据

        Args:
            session_key: Session 键

        Returns:
            Task 数据 dict

        Raises:
            TaskSummarizerError: LLM 调用或解析失败
        """
        # 1. 获取 session 摘要
        try:
            summary = self.collector.get_session_summary(session_key)
        except Exception as e:
            raise TaskSummarizerError(f"Failed to get session summary: {e}")

        # 2. 构建 prompt
        prompt = self._build_prompt(session_key, summary)

        # 3. 调用 LLM
        try:
            result = await self.llm.chat_json(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,  # 低温度，更确定性
                max_tokens=500,
            )
        except LLMClientError as e:
            raise TaskSummarizerError(f"LLM call failed: {e}")

        # 4. 验证并填充默认值
        task_data = {
            "title": result.get("title", "Untitled Task"),
            "goal": result.get("goal"),
            "state": self._validate_state(result.get("state", "backlog")),
            "phase": result.get("phase"),
            "priority": result.get("priority", "medium"),
            "confidence": result.get("confidence", 0.5),
            "session_key": session_key,
            "model": summary.get("metadata", {}).get("model"),
        }

        return task_data

    def _validate_state(self, state: str) -> str:
        """验证并规范化 state"""
        valid_states = {"backlog", "ready", "running", "done"}
        if state in valid_states:
            return state
        # 尝试模糊匹配
        state_lower = state.lower()
        for valid in valid_states:
            if valid in state_lower or state_lower in valid:
                return valid
        return "backlog"

    async def create_task_from_session(self, session_key: str) -> dict:
        """
        从 session 创建 Task

        Args:
            session_key: Session 键

        Returns:
            创建的 Task 数据

        Raises:
            TaskSummarizerError: 创建失败
        """
        task_data = await self.summarize_session(session_key)
        
        # 插入数据库
        try:
            inserted = self.db.insert_task(task_data)
            return inserted
        except Exception as e:
            raise TaskSummarizerError(f"Failed to insert task: {e}")

    async def update_task_from_session(self, task_id: str, session_key: str) -> dict:
        """
        根据 session 更新 Task 状态

        Args:
            task_id: Task ID
            session_key: Session 键

        Returns:
            更新后的 Task 数据

        Raises:
            TaskSummarizerError: 更新失败
        """
        task_data = await self.summarize_session(session_key)
        
        # 移除 session_key（不更新）
        task_data.pop("session_key", None)
        
        try:
            updated = self.db.update_task(task_id, task_data)
            return updated
        except Exception as e:
            raise TaskSummarizerError(f"Failed to update task: {e}")

    async def sync_sessions(self, limit: int = 10) -> dict:
        """
        同步未处理的 sessions，为其创建 Tasks

        Args:
            limit: 最大处理数量

        Returns:
            同步结果统计
        """
        sessions = self.collector.get_all_sessions()
        unprocessed = [s.get("session_key") for s in sessions if s.get("session_key")]
        
        results = {
            "processed": 0,
            "created": 0,
            "failed": 0,
            "errors": [],
        }

        for session_key in unprocessed[:limit]:
            try:
                task = await self.create_task_from_session(session_key)
                results["created"] += 1
                
                # 创建关联
                self.db.insert_session_link({
                    "task_id": task["id"],
                    "session_key": session_key,
                    "link_type": "automatic",
                })
                
            except TaskSummarizerError as e:
                results["failed"] += 1
                results["errors"].append({
                    "session_key": session_key,
                    "error": str(e),
                })
            
            results["processed"] += 1

        return results
