"""
OpenClaw Summarizer - 使用 OpenClaw 自己的 session 来总结

不依赖外部 LLM API，而是启动一个 subagent 来处理
"""

import json
import asyncio
import httpx
from typing import Optional
from pathlib import Path

from services.data_collector import DataCollector
from services.database import get_db


# OpenClaw Gateway 配置
OPENCLAW_GATEWAY_URL = "http://localhost:3777"
# 如果 LinearClaw 运行在不同端口，需要通过内部通信


class OpenClawSummarizer:
    """使用 OpenClaw session 来总结"""
    
    def __init__(self):
        self.collector = DataCollector()
        self.db = get_db()
    
    async def summarize_via_spawn(self, session_key: str) -> dict:
        """
        通过 sessions_spawn 创建一个临时 session 来总结
        
        这个方法会：
        1. 启动一个 subagent，任务是"总结给定的 session"
        2. 等待结果
        3. 返回解析后的 Task 数据
        """
        # 获取 session 摘要
        summary = self.collector.get_session_summary(session_key)
        messages_text = self._format_messages(summary.get("messages", [])[:10])
        
        prompt = f"""分析以下 OpenClaw session，提取任务信息。

Session ID: {session_key}
状态: {summary.get('status', 'unknown')}
模型: {summary.get('model', 'unknown')}

最近的对话:
{messages_text}

请以 JSON 格式返回任务信息：
{{
  "title": "简短标题（不超过50字）",
  "goal": "用户目标（不超过100字）",
  "state": "backlog/ready/running/done",
  "priority": "high/medium/low"
}}

只返回 JSON，不要其他内容。"""

        # 这里需要调用 OpenClaw 的 sessions_spawn
        # 由于我们在 LinearClaw server 中，可以通过内部方式
        
        # 方案 A: 直接返回基于规则的结果（快速实现）
        return self._rule_based_summary(session_key, summary)
    
    def _rule_based_summary(self, session_key: str, summary: dict) -> dict:
        """
        基于规则的快速总结（不依赖 LLM）
        
        从 session 内容中提取关键信息
        """
        messages = summary.get("messages", [])
        
        # 提取第一条用户消息作为标题
        title = "Untitled Task"
        goal = None
        
        # 过滤掉系统消息和元数据
        skip_patterns = [
            "A new session",
            "Sender (untrusted metadata)",
            "OpenClaw runtime context",
            "[Inter-session message]",
            "[Internal task completion",
            "This context is runtime-generated",
            "System:",
        ]
        
        for msg in messages:
            if msg.get("role") == "user":
                content = msg.get("content", "")
                if not content:
                    continue
                # 跳过系统消息
                if any(pattern in content[:100] for pattern in skip_patterns):
                    continue
                # 跳过 JSON 格式的消息（通常是元数据）
                if content.strip().startswith("{") and "untrusted" in content[:100]:
                    continue
                # 提取有意义的标题
                # 清理换行和多余空格
                clean_content = " ".join(content.split())
                if len(clean_content) < 5:  # 太短，跳过
                    continue
                    
                # 取前 50 字作为标题
                title = clean_content[:50].strip()
                if len(clean_content) > 50:
                    title += "..."
                # 取前 100 字作为目标
                goal = clean_content[:100].strip()
                break
        
        # 推断状态
        status = summary.get("status", "idle")
        state_map = {
            "running": "running",
            "active": "running", 
            "idle": "ready",
            "terminated": "done",
        }
        state = state_map.get(status, "backlog")
        
        # 推断优先级（简单规则）
        priority = "medium"
        if any(kw in title.lower() for kw in ["紧急", "bug", "fix", "urgent", "重要"]):
            priority = "high"
        
        return {
            "title": title,
            "goal": goal,
            "state": state,
            "priority": priority,
            "session_key": session_key,
            "model": summary.get("model"),
            "confidence": 0.6,  # 规则方法的置信度较低
        }
    
    def _format_messages(self, messages: list) -> str:
        """格式化消息"""
        lines = []
        for msg in messages:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")[:200]  # 截断
            lines.append(f"[{role}]: {content}")
        return "\n".join(lines)


# 简化版：直接使用规则方法
async def summarize_session_simple(session_key: str) -> dict:
    """
    简单的 session 总结（基于规则，无需 LLM）
    """
    summarizer = OpenClawSummarizer()
    return summarizer._rule_based_summary(
        session_key, 
        summarizer.collector.get_session_summary(session_key)
    )


async def create_task_from_session(session_key: str) -> dict:
    """
    从 session 创建 Task
    """
    summarizer = OpenClawSummarizer()
    task_data = summarizer._rule_based_summary(
        session_key,
        summarizer.collector.get_session_summary(session_key)
    )
    
    db = get_db()
    return db.insert_task(task_data)
