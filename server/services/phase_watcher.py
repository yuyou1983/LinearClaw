"""
Phase Watcher - 文件变化监听器

用于监听 OpenClaw 数据文件的变化并触发回调
集成了 Phase 推断功能
"""

import asyncio
import json
from pathlib import Path
from typing import Callable, Optional, List, Dict, Any
from dataclasses import dataclass
from enum import Enum

from watchfiles import awatch

from services.phase_inference import (
    Phase, 
    infer_phase_from_strings, 
    PhaseInferenceResult,
    detect_phase_transition
)
from services.database import DatabaseService, get_db


class WatchEventType(str, Enum):
    """监听事件类型"""
    SESSIONS_JSON_CHANGED = "sessions_json_changed"
    JSONL_CHANGED = "jsonl_changed"
    PHASE_CHANGED = "phase_changed"  # 新增：阶段变更事件


@dataclass
class WatchEvent:
    """监听事件"""
    type: WatchEventType
    path: Path
    timestamp: int
    data: Optional[Dict] = None  # 附加数据


class PhaseWatcher:
    """
    Phase Watcher - 监听 OpenClaw 文件变化

    使用 watchfiles 库进行文件监听
    集成 Phase 推断逻辑
    """

    def __init__(
        self,
        openclaw_base: Optional[str] = None,
        debounce_ms: int = 500,
        db: Optional[DatabaseService] = None,
        websocket_broadcast: Optional[Callable] = None
    ):
        """
        初始化 Watcher

        Args:
            openclaw_base: OpenClaw 根目录
            debounce_ms: 防抖延迟（毫秒）
            db: 数据库服务实例
            websocket_broadcast: WebSocket 广播回调函数
        """
        from services.openclaw_data import OpenClawDataService

        self.service = OpenClawDataService(openclaw_base)
        self.debounce_ms = debounce_ms
        self.db = db or get_db()
        self.websocket_broadcast = websocket_broadcast

        # 监听路径
        self.sessions_file = self.service.sessions_file
        self.sessions_dir = self.service.sessions_dir

        # 回调注册
        self._callbacks: dict[WatchEventType, list[Callable]] = {
            WatchEventType.SESSIONS_JSON_CHANGED: [],
            WatchEventType.JSONL_CHANGED: [],
            WatchEventType.PHASE_CHANGED: [],
        }

        # 状态
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._current_phases: Dict[str, Phase] = {}  # session_key -> current phase

    def on(self, event_type: WatchEventType, callback: Callable):
        """
        注册回调

        Args:
            event_type: 事件类型
            callback: 回调函数，签名为 async (event: WatchEvent) -> None
        """
        self._callbacks[event_type].append(callback)

    def off(self, event_type: WatchEventType, callback: Callable):
        """移除回调"""
        if callback in self._callbacks[event_type]:
            self._callbacks[event_type].remove(callback)

    async def _emit(self, event: WatchEvent):
        """发射事件"""
        callbacks = self._callbacks.get(event.type, [])
        for callback in callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(event)
                else:
                    callback(event)
            except Exception as e:
                print(f"Warning: Callback error for {event.type}: {e}")

    def _extract_session_key(self, path: Path) -> Optional[str]:
        """从 JSONL 路径提取 session_key"""
        # JSONL 文件名格式: {session_key}.jsonl
        stem = path.stem
        if stem:
            return stem
        return None

    async def _infer_and_record_phase(self, session_key: str, jsonl_path: Path):
        """
        推断并记录阶段

        Args:
            session_key: Session 键
            jsonl_path: JSONL 文件路径
        """
        try:
            # 读取最近 50 行
            with open(jsonl_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()[-50:]
            
            if not lines:
                return
            
            # 推断阶段
            result = infer_phase_from_strings(lines)
            
            # 获取上一个阶段
            previous_phase = self._current_phases.get(session_key)
            
            # 检测是否发生转换
            if detect_phase_transition(previous_phase, result.phase, result.confidence):
                # 记录到数据库
                phase_data = {
                    "session_key": session_key,
                    "phase": result.phase.value,
                    "previous_phase": previous_phase.value if previous_phase else None,
                    "confidence": result.confidence,
                    "hints": result.hints,
                    "tool_calls": result.tool_calls
                }
                
                # 尝试获取关联的 task_id
                task_id = self._get_task_id_for_session(session_key)
                if task_id:
                    phase_data["task_id"] = task_id
                
                self.db.insert_phase_history(phase_data)
                
                # 更新缓存
                self._current_phases[session_key] = result.phase
                
                # 发射阶段变更事件
                event = WatchEvent(
                    type=WatchEventType.PHASE_CHANGED,
                    path=jsonl_path,
                    timestamp=int(asyncio.get_event_loop().time() * 1000),
                    data={
                        "session_key": session_key,
                        "phase": result.phase.value,
                        "previous_phase": previous_phase.value if previous_phase else None,
                        "confidence": result.confidence,
                        "hints": result.hints,
                        "task_id": task_id
                    }
                )
                await self._emit(event)
                
                # WebSocket 广播
                if self.websocket_broadcast:
                    try:
                        await self.websocket_broadcast({
                            "type": "phase_changed",
                            "session_key": session_key,
                            "phase": result.phase.value,
                            "confidence": result.confidence
                        })
                    except Exception as e:
                        print(f"Warning: WebSocket broadcast error: {e}")
                
                print(f"[PhaseWatcher] {session_key}: {previous_phase.value if previous_phase else 'N/A'} -> {result.phase.value} (confidence: {result.confidence:.2f})")
                
        except Exception as e:
            print(f"Warning: Phase inference error for {session_key}: {e}")

    def _get_task_id_for_session(self, session_key: str) -> Optional[str]:
        """获取 Session 关联的 Task ID"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.execute(
                    "SELECT task_id FROM task_session_links WHERE session_key = ? LIMIT 1",
                    (session_key,)
                )
                row = cursor.fetchone()
                if row:
                    return row["task_id"]
        except Exception:
            pass
        return None

    async def _do_phase_inference(self, session_key: str, jsonl_path: Path):
        """执行阶段推断的包装方法"""
        await self._infer_and_record_phase(session_key, jsonl_path)

    async def _watch_loop(self):
        """监听循环"""
        # 监听 sessions 目录下的所有文件变化
        async for changes in awatch(
            str(self.sessions_dir),
            debounce=self.debounce_ms
        ):
            if not self._running:
                break

            for change_type, path_str in changes:
                path = Path(path_str)

                # sessions.json 变化
                if path == self.sessions_file:
                    event = WatchEvent(
                        type=WatchEventType.SESSIONS_JSON_CHANGED,
                        path=path,
                        timestamp=int(asyncio.get_event_loop().time() * 1000)
                    )
                    await self._emit(event)

                # JSONL 文件变化
                elif path.suffix == '.jsonl':
                    session_key = self._extract_session_key(path)
                    if session_key:
                        # 发射变更事件
                        event = WatchEvent(
                            type=WatchEventType.JSONL_CHANGED,
                            path=path,
                            timestamp=int(asyncio.get_event_loop().time() * 1000),
                            data={"session_key": session_key}
                        )
                        await self._emit(event)
                        
                        # 执行阶段推断
                        await self._do_phase_inference(session_key, path)

    async def start(self):
        """启动监听"""
        if self._running:
            return

        self._running = True
        self._task = asyncio.create_task(self._watch_loop())
        
        # 初始化：对所有现有 session 执行一次推断
        await self._initial_inference()
        
        print(f"[PhaseWatcher] Started watching: {self.sessions_dir}")

    async def _initial_inference(self):
        """启动时对所有 session 执行初始推断"""
        try:
            sessions = self.service.get_sessions()
            for session_key, session in sessions.items():
                jsonl_path = self.service.get_jsonl_path(session_key)
                if jsonl_path and jsonl_path.exists():
                    await self._do_phase_inference(session_key, jsonl_path)
        except Exception as e:
            print(f"Warning: Initial phase inference error: {e}")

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
        print("[PhaseWatcher] Stopped")

    def get_current_phase(self, session_key: str) -> Optional[Phase]:
        """获取 Session 当前阶段"""
        # 优先从缓存获取
        if session_key in self._current_phases:
            return self._current_phases[session_key]
        
        # 从数据库获取
        phase_data = self.db.get_current_phase(session_key)
        if phase_data:
            phase = Phase(phase_data["phase"])
            self._current_phases[session_key] = phase
            return phase
        
        return None

    def force_infer(self, session_key: str) -> Optional[PhaseInferenceResult]:
        """
        强制推断指定 Session 的阶段

        Args:
            session_key: Session 键

        Returns:
            PhaseInferenceResult 或 None
        """
        jsonl_path = self.service.get_jsonl_path(session_key)
        if not jsonl_path or not jsonl_path.exists():
            return None
        
        try:
            with open(jsonl_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()[-50:]
            
            if lines:
                return infer_phase_from_strings(lines)
        except Exception as e:
            print(f"Warning: Force infer error for {session_key}: {e}")
        
        return None

    @property
    def is_running(self) -> bool:
        """是否正在运行"""
        return self._running


# 使用示例
if __name__ == "__main__":
    import asyncio

    async def main():
        watcher = PhaseWatcher()

        async def on_sessions_changed(event: WatchEvent):
            print(f"[Event] sessions.json changed at {event.path}")

        async def on_jsonl_changed(event: WatchEvent):
            print(f"[Event] JSONL changed at {event.path}")

        async def on_phase_changed(event: WatchEvent):
            print(f"[Event] Phase changed: {event.data}")

        watcher.on(WatchEventType.SESSIONS_JSON_CHANGED, on_sessions_changed)
        watcher.on(WatchEventType.JSONL_CHANGED, on_jsonl_changed)
        watcher.on(WatchEventType.PHASE_CHANGED, on_phase_changed)

        await watcher.start()

        try:
            # 持续运行
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            await watcher.stop()

    asyncio.run(main())
