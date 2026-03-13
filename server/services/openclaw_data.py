"""
OpenClaw 数据读取服务

负责读取和解析 sessions.json 及相关文件
"""

import json
import os
from pathlib import Path
from typing import Optional
from datetime import datetime

from models.session import Session, SessionSummary, SessionsRoot


class OpenClawDataError(Exception):
    """OpenClaw 数据读取错误"""
    pass


class OpenClawDataService:
    """OpenClaw 数据读取服务"""

    def __init__(self, base_path: Optional[str] = None):
        """
        初始化数据服务

        Args:
            base_path: OpenClaw 根目录，默认 ~/.openclaw
        """
        if base_path is None:
            base_path = os.path.expanduser("~/.openclaw")

        self.base_path = Path(base_path)
        self.sessions_dir = self.base_path / "agents" / "main" / "sessions"
        self.sessions_file = self.sessions_dir / "sessions.json"

        # 缓存
        self._cache: Optional[dict[str, Session]] = None
        self._cache_mtime: float = 0

    def _read_sessions_json(self) -> dict:
        """
        读取 sessions.json 文件

        Returns:
            解析后的 dict

        Raises:
            OpenClawDataError: 文件不存在或解析失败
        """
        if not self.sessions_file.exists():
            raise OpenClawDataError(f"sessions.json not found: {self.sessions_file}")

        try:
            with open(self.sessions_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            raise OpenClawDataError(f"Failed to parse sessions.json: {e}")

    def _parse_session(self, session_key: str, data: dict) -> Session:
        """
        解析单个 Session

        Args:
            session_key: Session 键
            data: Session 原始数据

        Returns:
            Session 对象
        """
        session = Session(**data)
        # 注入 sessionKey（从顶层键获取）
        session._sessionKey = session_key
        return session

    def _infer_status(self, session: Session) -> str:
        """
        推断 Session 状态

        Args:
            session: Session 对象

        Returns:
            状态字符串: running | idle | aborted
        """
        if session.abortedLastRun:
            return "aborted"

        # 5 分钟内有更新视为 running
        now = int(datetime.now().timestamp() * 1000)
        threshold_ms = 5 * 60 * 1000

        if (now - session.updatedAt) < threshold_ms:
            return "running"

        return "idle"

    def get_sessions(self, use_cache: bool = True) -> dict[str, Session]:
        """
        获取所有 Session

        Args:
            use_cache: 是否使用缓存（默认 True）

        Returns:
            session_key -> Session 的字典
        """
        # 检查文件 mtime
        file_mtime = self.sessions_file.stat().st_mtime

        if use_cache and self._cache is not None and file_mtime == self._cache_mtime:
            return self._cache

        # 读取并解析
        raw_data = self._read_sessions_json()
        sessions = {}

        for session_key, session_data in raw_data.items():
            try:
                sessions[session_key] = self._parse_session(session_key, session_data)
            except Exception as e:
                # 记录错误但继续处理其他 session
                print(f"Warning: Failed to parse session {session_key}: {e}")

        # 更新缓存
        self._cache = sessions
        self._cache_mtime = file_mtime

        return sessions

    def get_session(self, session_key: str) -> Optional[Session]:
        """
        获取单个 Session

        Args:
            session_key: Session 键

        Returns:
            Session 对象，不存在返回 None
        """
        sessions = self.get_sessions()
        return sessions.get(session_key)

    def get_jsonl_path(self, session_key: str) -> Optional[Path]:
        """
        获取 Session 的 JSONL 文件路径

        Args:
            session_key: Session 键

        Returns:
            JSONL 文件路径，不存在返回 None
        """
        session = self.get_session(session_key)
        if session is None or session.sessionFile is None:
            return None

        jsonl_path = Path(session.sessionFile)
        if not jsonl_path.is_absolute():
            # 相对路径，相对于 sessions_dir
            jsonl_path = self.sessions_dir / session.sessionFile

        return jsonl_path if jsonl_path.exists() else None

    def get_session_summaries(self) -> list[SessionSummary]:
        """
        获取所有 Session 的摘要列表

        Returns:
            SessionSummary 列表
        """
        sessions = self.get_sessions()
        summaries = []

        for session_key, session in sessions.items():
            # 获取 channel
            channel = session.lastChannel
            if channel is None and session.deliveryContext:
                channel = session.deliveryContext.channel
            if channel is None:
                channel = session.channel

            summary = SessionSummary(
                sessionKey=session_key,
                sessionId=session.sessionId,
                updatedAt=session.updatedAt,
                model=session.model,
                status=self._infer_status(session),
                channel=channel,
                sessionFile=session.sessionFile
            )
            summaries.append(summary)

        # 按更新时间倒序排列
        summaries.sort(key=lambda x: x.updatedAt, reverse=True)

        return summaries

    def read_jsonl_tail(self, session_key: str, lines: int = 200) -> list[str]:
        """
        读取 Session JSONL 文件的最后 N 行

        Args:
            session_key: Session 键
            lines: 行数（默认 200）

        Returns:
            JSONL 行列表
        """
        jsonl_path = self.get_jsonl_path(session_key)
        if jsonl_path is None:
            return []

        try:
            with open(jsonl_path, 'r', encoding='utf-8') as f:
                # 简单实现：读取全部然后取最后 N 行
                # 对于大文件可以优化为倒序读取
                all_lines = f.readlines()
                return all_lines[-lines:] if len(all_lines) > lines else all_lines
        except Exception as e:
            print(f"Warning: Failed to read JSONL for {session_key}: {e}")
            return []

    def invalidate_cache(self):
        """清除缓存"""
        self._cache = None
        self._cache_mtime = 0


# 单例实例
_service_instance: Optional[OpenClawDataService] = None


def get_service() -> OpenClawDataService:
    """获取单例服务实例"""
    global _service_instance
    if _service_instance is None:
        _service_instance = OpenClawDataService()
    return _service_instance
