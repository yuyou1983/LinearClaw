"""
Session 同步服务

同步 OpenClaw sessions 到本地数据库
"""

import asyncio
import json
from typing import Optional

from services.data_collector import DataCollector
from services.database import DatabaseService, get_db


class SessionSync:
    """同步 OpenClaw sessions 到本地数据库"""

    def __init__(self, db: Optional[DatabaseService] = None):
        self.db = db or get_db()
        self.collector = DataCollector()

    async def sync_all(self) -> dict:
        """全量同步所有 sessions"""
        sessions = self.collector.get_sessions_for_sync()

        stats = {
            "total": len(sessions),
            "new": 0,
            "updated": 0,
            "errors": 0,
        }

        for session in sessions:
            try:
                result = self.db.upsert_session_cache(session)
                if result.get("is_new"):
                    stats["new"] += 1
                else:
                    stats["updated"] += 1
            except Exception as e:
                stats["errors"] += 1
                print(f"[ERROR] Failed to sync session {session.get('session_key')}: {e}")

        return stats

    async def sync_session(self, session: dict) -> bool:
        """同步单个 session 到 sessions_cache 表"""
        session_key = session.get("session_key")
        if not session_key:
            return False

        try:
            summary = self.collector.get_session_summary(session_key)
            raw_json = json.dumps(session, ensure_ascii=False)

            self.db.upsert_session_cache({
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
                "created_at": self.collector._format_timestamp(session.get("createdAt")),
                "updated_at": self.collector._format_timestamp(session.get("updatedAt")),
                "last_message_at": self.collector._format_timestamp(session.get("updatedAt")),
                "raw_json": raw_json,
            })

            return True
        except Exception as e:
            print(f"[ERROR] Failed to sync session {session_key}: {e}")
            return False

    async def watch(self, interval_seconds: int = 10):
        """监听 sessions.json 变化（轮询方式）"""
        sessions_json = self.collector.sessions_json
        last_mtime = 0

        print(f"[INFO] Starting session watcher, watching {sessions_json}")

        while True:
            try:
                if sessions_json.exists():
                    current_mtime = sessions_json.stat().st_mtime

                    if current_mtime != last_mtime:
                        print(f"[INFO] sessions.json changed, syncing...")
                        stats = await self.sync_all()
                        print(f"[INFO] Sync complete: {stats}")
                        last_mtime = current_mtime

            except Exception as e:
                print(f"[ERROR] Watch error: {e}")

            await asyncio.sleep(interval_seconds)


async def main():
    """测试入口"""
    sync = SessionSync()
    
    print("Starting full sync...")
    stats = await sync.sync_all()
    print(f"Sync complete: {stats}")
    
    db = get_db()
    cached = db.get_active_sessions(limit=10)
    print(f"\nCached sessions ({len(cached)}):")
    for s in cached:
        print(f"  - {s['session_key']}: {s['status']}, {s['channel']}")


if __name__ == "__main__":
    asyncio.run(main())
