"""
数据采集服务

从 OpenClaw 数据源采集数据，为后续 LLM 总结提供输入
"""

import json
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime

OPENCLAW_AGENTS_DIR = Path.home() / ".openclaw" / "agents"


class DataCollector:
    """采集 OpenClaw session 数据"""

    def __init__(self, agents_dir: Optional[Path] = None):
        self.agents_dir = agents_dir or OPENCLAW_AGENTS_DIR

    def get_all_agents(self) -> List[str]:
        """获取所有 agent 名称"""
        if not self.agents_dir.exists():
            return []
        return [d.name for d in self.agents_dir.iterdir() if d.is_dir()]

    def get_all_sessions(self) -> List[Dict]:
        """获取所有 agent 的 session 元数据"""
        all_sessions = []
        
        for agent_name in self.get_all_agents():
            sessions_json = self.agents_dir / agent_name / "sessions" / "sessions.json"
            if not sessions_json.exists():
                continue
            
            try:
                with open(sessions_json, "r", encoding="utf-8") as f:
                    raw_data = json.load(f)
                
                for session_key, session_data in raw_data.items():
                    session = dict(session_data)
                    session["session_key"] = session_key
                    session["agent_name"] = agent_name
                    all_sessions.append(session)
            except Exception as e:
                print(f"[DataCollector] Error reading {sessions_json}: {e}")
                continue

        # 按更新时间排序
        all_sessions.sort(key=lambda x: x.get("updatedAt", 0), reverse=True)
        return all_sessions

    def get_session_metadata(self, session_key: str) -> Optional[Dict]:
        """获取单个 session 的元数据"""
        # 从 session_key 提取 agent 名称
        # session_key 格式: "agent:{agent_name}:{rest}"
        parts = session_key.split(":")
        if len(parts) >= 2:
            agent_name = parts[1]
        else:
            agent_name = "main"
        
        sessions_json = self.agents_dir / agent_name / "sessions" / "sessions.json"
        if not sessions_json.exists():
            # 尝试搜索所有 agent
            for agent in self.get_all_agents():
                sj = self.agents_dir / agent / "sessions" / "sessions.json"
                if sj.exists():
                    with open(sj, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if session_key in data:
                        session = dict(data[session_key])
                        session["session_key"] = session_key
                        session["agent_name"] = agent
                        return session
            return None
        
        with open(sessions_json, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        if session_key in data:
            session = dict(data[session_key])
            session["session_key"] = session_key
            session["agent_name"] = agent_name
            return session
        return None

    def get_session_jsonl(self, session_key: str, lines: int = 100) -> List[Dict]:
        """读取 session 的 JSONL 日志尾部"""
        metadata = self.get_session_metadata(session_key)
        if metadata and metadata.get("sessionFile"):
            jsonl_path = Path(metadata["sessionFile"])
        else:
            # 从 session_key 提取 agent 和 session_id
            parts = session_key.split(":")
            if len(parts) >= 3:
                agent_name = parts[1]
                session_id = parts[-1]
            else:
                agent_name = "main"
                session_id = session_key.split(":")[-1]
            jsonl_path = self.agents_dir / agent_name / "sessions" / f"{session_id}.jsonl"

        if not jsonl_path.exists():
            return []

        try:
            with open(jsonl_path, "r", encoding="utf-8") as f:
                all_lines = f.readlines()
                tail_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines

            result = []
            for line in tail_lines:
                line = line.strip()
                if line:
                    try:
                        result.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
            return result
        except Exception as e:
            print(f"[ERROR] Failed to read JSONL for {session_key}: {e}")
            return []

    def get_session_messages(self, session_key: str) -> List[Dict]:
        """提取 session 的关键消息（用户输入 + assistant 回复摘要）"""
        jsonl_entries = self.get_session_jsonl(session_key, lines=500)
        messages = []

        # 过滤掉系统消息和元数据
        skip_patterns = [
            "A new session was started",
            "Sender (untrusted metadata)",
            "OpenClaw runtime context",
            "[Inter-session message]",
            "[Internal task completion",
            "This context is runtime-generated",
        ]

        for entry in jsonl_entries:
            if entry.get("type") != "message":
                continue

            msg_data = entry.get("message", {})
            role = msg_data.get("role")
            content = msg_data.get("content")

            text_content = None
            if isinstance(content, str):
                text_content = content
            elif isinstance(content, list):
                texts = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        text = part.get("text", "")
                        if not any(pattern in text[:100] for pattern in skip_patterns):
                            texts.append(text)
                if texts:
                    text_content = "\n".join(texts)

            # 跳过系统消息
            if text_content and any(pattern in text_content[:100] for pattern in skip_patterns):
                continue

            # 跳过 JSON 元数据
            if text_content and text_content.strip().startswith("{") and "untrusted" in text_content[:100]:
                continue

            if text_content and role in ["user", "assistant"]:
                messages.append({
                    "role": role,
                    "content": text_content[:1000],
                    "timestamp": entry.get("timestamp"),
                })

        return messages

    def get_session_summary(self, session_key: str) -> Dict:
        """获取 session 完整摘要（用于 LLM 总结）"""
        metadata = self.get_session_metadata(session_key)
        messages = self.get_session_messages(session_key)

        status = "idle"
        if metadata:
            if metadata.get("abortedLastRun"):
                status = "aborted"
            else:
                now = int(datetime.now().timestamp() * 1000)
                threshold_ms = 5 * 60 * 1000
                if (now - metadata.get("updatedAt", 0)) < threshold_ms:
                    status = "running"

        channel = None
        if metadata:
            channel = metadata.get("lastChannel") or metadata.get("channel")
            if not channel and metadata.get("deliveryContext"):
                channel = metadata["deliveryContext"].get("channel")

        input_tokens = metadata.get("inputTokens", 0) if metadata else 0
        output_tokens = metadata.get("outputTokens", 0) if metadata else 0

        return {
            "session_key": session_key,
            "session_id": metadata.get("sessionId") if metadata else None,
            "status": status,
            "channel": channel,
            "model": metadata.get("model") if metadata else None,
            "label": metadata.get("origin", {}).get("label") if metadata else None,
            "updated_at": metadata.get("updatedAt") if metadata else None,
            "created_at": metadata.get("createdAt") if metadata else None,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "messages_count": len(messages),
            "messages": messages[:20],
        }

    def get_sessions_for_sync(self) -> List[Dict]:
        """获取所有 session 的同步数据"""
        sessions = self.get_all_sessions()
        result = []

        for session in sessions:
            session_key = session.get("session_key")
            if not session_key:
                continue

            summary = self.get_session_summary(session_key)
            raw_json = json.dumps(session, ensure_ascii=False)

            result.append({
                "session_key": session_key,
                "session_id": summary.get("session_id"),
                "status": summary.get("status", "idle"),
                "agent_id": "main",
                "model": summary.get("model"),
                "label": summary.get("label"),
                "channel": summary.get("channel"),
                "input_tokens": summary.get("input_tokens", 0),
                "output_tokens": summary.get("output_tokens", 0),
                "total_tokens": summary.get("total_tokens", 0),
                "created_at": self._format_timestamp(session.get("createdAt")),
                "updated_at": self._format_timestamp(session.get("updatedAt")),
                "last_message_at": self._format_timestamp(session.get("updatedAt")),
                "raw_json": raw_json,
            })

        return result

    def _format_timestamp(self, ts: Optional[int]) -> Optional[str]:
        """格式化时间戳为 ISO 格式"""
        if ts is None:
            return None
        try:
            dt = datetime.fromtimestamp(ts / 1000)
            return dt.isoformat() + "Z"
        except (ValueError, TypeError):
            return None
