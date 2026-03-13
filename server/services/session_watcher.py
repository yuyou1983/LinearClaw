"""
Session Watcher - 监听 OpenClaw 所有 agents 的 sessions.json

实时监听 ~/.openclaw/agents/*/sessions/sessions.json 变化，
同步到 sessions_cache 表，通过 WebSocket 广播 sessions_updated 事件。
"""

import asyncio
import json
from pathlib import Path
from typing import Optional, Callable, Dict, Any, List
from datetime import datetime

from watchfiles import awatch

from services.database import DatabaseService, get_db
from services.websocket_manager import get_websocket_manager


AGENTS_DIR = Path.home() / ".openclaw" / "agents"


class SessionWatcher:
    """监听所有 OpenClaw agents 的 sessions.json"""

    def __init__(
        self,
        agents_dir: Optional[Path] = None,
        db: Optional[DatabaseService] = None,
        websocket_broadcast: Optional[Callable] = None,
        debounce_ms: int = 500,
    ):
        self.agents_dir = agents_dir or AGENTS_DIR
        self.db = db or get_db()
        self.websocket_broadcast = websocket_broadcast
        self.debounce_ms = debounce_ms
        
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._last_sync_times: Dict[str, float] = {}
        self._last_session_counts: Dict[str, int] = {}

    async def start(self):
        """启动监听"""
        if self._running:
            return
        
        self._running = True
        
        # 初始同步
        await self.sync_sessions()
        
        # 启动监听任务
        self._task = asyncio.create_task(self._watch_loop())
        
        print(f"[SessionWatcher] Started watching: {self.agents_dir}")

    async def stop(self):
        """停止监听"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        print("[SessionWatcher] Stopped")

    async def sync_sessions(self, force: bool = False) -> Dict[str, Any]:
        """同步所有 agents 的 sessions.json 到数据库"""
        all_added: List[str] = []
        all_updated: List[str] = []
        all_removed: List[str] = []
        total_sessions = 0
        
        if not self.agents_dir.exists():
            return {"added": [], "updated": [], "removed": [], "total": 0}
        
        for agent_dir in self.agents_dir.iterdir():
            if not agent_dir.is_dir():
                continue
            
            agent_name = agent_dir.name
            sessions_json = agent_dir / "sessions" / "sessions.json"
            
            if not sessions_json.exists():
                continue
            
            try:
                file_mtime = sessions_json.stat().st_mtime
                last_mtime = self._last_sync_times.get(agent_name, 0)
                
                if not force and file_mtime == last_mtime:
                    total_sessions += self._last_session_counts.get(agent_name, 0)
                    continue
                
                with open(sessions_json, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # 处理数据格式
                if isinstance(data, list):
                    sessions_dict = {s.get("sessionKey", s.get("session_key", f"unknown-{i}")): s for i, s in enumerate(data)}
                elif isinstance(data, dict):
                    sessions_dict = data
                else:
                    continue
                
                # 同步到数据库
                for session_key, session_data in sessions_dict.items():
                    session_data["session_key"] = session_key
                    session_data["agent_name"] = agent_name
                    self.db.upsert_session_cache(session_data)
                
                self._last_sync_times[agent_name] = file_mtime
                self._last_session_counts[agent_name] = len(sessions_dict)
                total_sessions += len(sessions_dict)
                all_updated.extend(list(sessions_dict.keys()))
                
            except Exception as e:
                print(f"[SessionWatcher] Error syncing {agent_name}: {e}")
                continue
        
        # 广播更新
        if all_added or all_updated or all_removed:
            await self._broadcast_sessions_updated(all_added, all_updated, all_removed)
        
        print(f"[SessionWatcher] Synced {total_sessions} sessions from {len(self._last_session_counts)} agents")
        
        return {
            "added": all_added,
            "updated": all_updated,
            "removed": all_removed,
            "total": total_sessions,
        }

    async def _broadcast_sessions_updated(self, added: List[str], updated: List[str], removed: List[str]):
        """广播 sessions_updated 事件"""
        event = {
            "type": "sessions_updated",
            "payload": {
                "added": added,
                "updated": updated,
                "removed": removed,
            }
        }
        manager = get_websocket_manager()
        await manager.broadcast(event)

    async def _watch_loop(self):
        """监听所有 agent 目录的变化"""
        watch_paths = [str(self.agents_dir)]
        
        async for changes in awatch(*watch_paths, debounce=self.debounce_ms):
            if not self._running:
                break
            
            # 检查是否有 sessions.json 变化
            sessions_changed = any("sessions.json" in path for _, path in changes)
            
            if sessions_changed:
                await self.sync_sessions()

    @property
    def is_running(self) -> bool:
        return self._running

    def get_status(self) -> dict:
        return {
            "last_sync": max(self._last_sync_times.values()) if self._last_sync_times else None,
            "total_sessions": sum(self._last_session_counts.values()),
            "watcher_running": self._running,
            "agents_path": str(self.agents_dir),
            "agents": list(self._last_session_counts.keys()),
        }

    async def force_sync(self) -> dict:
        """强制同步"""
        result = await self.sync_sessions(force=True)
        return {"success": True, **result}


if __name__ == "__main__":
    async def main():
        watcher = SessionWatcher()
        print(f"[SessionWatcher] Watching: {watcher.agents_dir}")
        await watcher.start()
        try:
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            await watcher.stop()
    
    asyncio.run(main())
