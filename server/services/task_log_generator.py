"""
Task Log Generator - 生成 Task 过程日志

使用 oracle CLI 做阶段总结（复用 OpenClaw token）
"""

import json
import subprocess
import os
import tempfile
from typing import Optional
from datetime import datetime

from services.data_collector import DataCollector
from services.database import get_db


class TaskLogGenerator:
    """生成 Task 过程日志"""

    def __init__(self):
        self.collector = DataCollector()
        self.db = get_db()

    async def generate_logs_for_task(
        self, 
        task_id: str, 
        session_key: str
    ) -> list[dict]:
        """
        为 Task 生成过程日志
        
        流程：
        1. 获取 session 的 phase_history
        2. 对每个阶段：
           - 提取该阶段的消息范围
           - 调用 oracle 生成 summary/detail
           - 存入 task_logs 表
        
        Returns:
            生成的 logs 列表
        """
        # 获取 session 摘要
        summary = self.collector.get_session_summary(session_key)
        messages = summary.get("messages", [])
        
        if not messages:
            return []
        
        # 获取 JSONL 条目（包含工具调用等信息）
        jsonl_entries = self.collector.get_session_jsonl(session_key, lines=500)
        
        # 检测分割点（复用 TaskSplitter 的逻辑）
        from services.task_splitter import TaskSplitter
        splitter = TaskSplitter()
        split_points = splitter._detect_split_points(messages, jsonl_entries)
        
        # 如果没有分割点，整个 session 作为一个阶段
        if not split_points:
            split_points = [len(messages)]
        
        # 生成 logs
        logs = []
        prev_end = 0
        phase_order = 1
        
        for split_idx in split_points:
            if split_idx <= prev_end:
                continue
            
            # 推断阶段类型
            phase = self._infer_phase(messages, jsonl_entries, prev_end, split_idx)
            
            # 提取该阶段的消息
            segment_messages = messages[prev_end:split_idx]
            
            if not segment_messages:
                continue
            
            # 调用 oracle 生成总结
            summary_text, detail_text = self._call_oracle_for_phase(
                phase, segment_messages, jsonl_entries
            )
            
            # 提取关键信息
            key_files = splitter._extract_key_files(
                messages, jsonl_entries, prev_end, split_idx - 1
            )
            key_tools = splitter._extract_key_tools(
                jsonl_entries, prev_end, split_idx - 1
            )
            
            # 计算时间
            started_at = segment_messages[0].get("timestamp") if segment_messages else None
            ended_at = segment_messages[-1].get("timestamp") if segment_messages else None
            duration_ms = None
            if started_at and ended_at:
                # 确保 timestamp 是数字
                if isinstance(started_at, str):
                    try:
                        from datetime import datetime
                        dt = datetime.fromisoformat(started_at.replace('Z', '+00:00'))
                        started_at = int(dt.timestamp() * 1000)
                    except (ValueError, TypeError):
                        pass
                if isinstance(ended_at, str):
                    try:
                        from datetime import datetime
                        dt = datetime.fromisoformat(ended_at.replace('Z', '+00:00'))
                        ended_at = int(dt.timestamp() * 1000)
                    except (ValueError, TypeError):
                        pass
                if isinstance(started_at, (int, float)) and isinstance(ended_at, (int, float)):
                    duration_ms = int(ended_at) - int(started_at)
            
            # 创建 log
            log = self.db.insert_task_log({
                "task_id": task_id,
                "phase": phase,
                "phase_order": phase_order,
                "summary": summary_text,
                "detail": detail_text,
                "session_key": session_key,
                "message_start_idx": prev_end,
                "message_end_idx": split_idx - 1,
                "started_at": datetime.fromtimestamp(started_at / 1000).isoformat() if started_at and isinstance(started_at, (int, float)) else None,
                "ended_at": datetime.fromtimestamp(ended_at / 1000).isoformat() if ended_at and isinstance(ended_at, (int, float)) else None,
                "duration_ms": duration_ms,
                "key_files": key_files,
                "key_tools": key_tools,
                "confidence": 0.7,
            })
            
            logs.append(log)
            prev_end = split_idx
            phase_order += 1
        
        return logs

    def _infer_phase(
        self, 
        messages: list, 
        jsonl_entries: list,
        start_idx: int, 
        end_idx: int
    ) -> str:
        """推断阶段类型"""
        segment = messages[start_idx:end_idx]
        
        # 关键词检测
        content = " ".join([
            msg.get("content", "") 
            for msg in segment 
            if msg.get("content")
        ]).lower()
        
        # 工具调用检测
        tools_used = set()
        for entry in jsonl_entries[start_idx:end_idx]:
            tool_name = entry.get("tool_name") or entry.get("name")
            if tool_name:
                tools_used.add(tool_name)
        
        # 规则推断
        if any(kw in content for kw in ["计划", "规划", "plan", "design", "设计"]):
            return "planning"
        
        if any(kw in content for kw in ["搜索", "查找", "search", "read", "文档", "document"]):
            return "research"
        
        if any(kw in content for kw in ["测试", "test", "验证", "verify", "调试", "debug"]):
            return "testing"
        
        if any(kw in content for kw in ["完成", "finish", "done", "成功", "success"]):
            return "completing"
        
        # 基于工具推断
        if tools_used & {"read", "web_search", "web_fetch"}:
            return "research"
        
        if tools_used & {"write", "edit", "exec"}:
            return "implementing"
        
        return "implementing"

    def _call_oracle_for_phase(
        self, 
        phase: str, 
        messages: list,
        jsonl_entries: list
    ) -> tuple[str, str]:
        """
        调用 oracle CLI 生成阶段总结
        
        Returns:
            (summary, detail) 元组
        """
        # 格式化消息
        msg_text = self._format_messages_for_oracle(messages[:20])  # 最多 20 条
        
        prompt = f"""分析以下 {phase} 阶段的对话和操作，生成简洁总结。

阶段：{phase}
对话内容：
{msg_text}

要求：
1. summary: 一句话总结（不超过50字，用于列表展示）
2. detail: 详细总结（Markdown 格式，包含关键操作、产出、遇到的问题）

只返回 JSON：
{{"summary": "一句话总结", "detail": "详细 Markdown 总结"}}
"""
        
        try:
            # 尝试使用 oracle CLI
            output = self._run_oracle_sync(prompt)
            parsed = json.loads(output)
            return parsed.get("summary", "处理中"), parsed.get("detail", "")
        except Exception as e:
            print(f"[TaskLogGenerator] oracle failed: {e}")
            # 降级：简单总结
            return self._simple_summary(phase, messages)

    def _run_oracle_sync(self, prompt: str) -> str:
        """同步执行 oracle CLI"""
        # 优先使用 OpenAI（因为 OPENAI_API_KEY 已配置）
        cmd = [
            "oracle",
            "--engine", "api",
            "--model", "gpt-4o-mini",
            "-p", prompt,
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60,
        )
        
        if result.returncode != 0:
            raise RuntimeError(f"oracle failed: {result.stderr}")
        
        output = result.stdout.strip()
        
        # 清理可能的 markdown 代码块
        if "```" in output:
            import re
            match = re.search(r'```(?:json)?\s*\n(.*?)\n```', output, re.DOTALL)
            if match:
                return match.group(1).strip()
        
        return output

    def _format_messages_for_oracle(self, messages: list) -> str:
        """格式化消息供 oracle 分析"""
        lines = []
        for i, msg in enumerate(messages):
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            # 截取
            content = " ".join(content.split())[:300]
            lines.append(f"[{role}]: {content}")
        return "\n".join(lines)

    def _simple_summary(self, phase: str, messages: list) -> tuple[str, str]:
        """简单总结（降级方案）"""
        phase_labels = {
            "planning": "规划阶段",
            "research": "研究阶段",
            "implementing": "实现阶段",
            "testing": "测试阶段",
            "completing": "完成阶段",
        }
        
        summary = f"{phase_labels.get(phase, phase)}：处理了 {len(messages)} 条消息"
        
        # 提取用户消息作为 detail
        user_msgs = [
            msg.get("content", "")[:200]
            for msg in messages
            if msg.get("role") == "user" and msg.get("content")
        ][:3]
        
        detail = "### 用户请求\n" + "\n".join([f"- {m}" for m in user_msgs]) if user_msgs else "无详细信息"
        
        return summary, detail


async def generate_task_logs(task_id: str, session_key: str) -> list[dict]:
    """
    为 Task 生成过程日志（便捷函数）
    """
    generator = TaskLogGenerator()
    return await generator.generate_logs_for_task(task_id, session_key)
