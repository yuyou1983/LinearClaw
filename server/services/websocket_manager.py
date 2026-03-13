"""
WebSocket Manager - 管理活跃的 WebSocket 连接

提供连接管理和广播功能
"""

import asyncio
import json
from typing import List
from fastapi import WebSocket


class ConnectionManager:
    """
    WebSocket 连接管理器
    
    管理所有活跃连接并提供广播功能
    """
    
    def __init__(self):
        """初始化连接管理器"""
        self.active_connections: List[WebSocket] = []
        self._lock = asyncio.Lock()
    
    async def connect(self, websocket: WebSocket):
        """
        接受新连接并加入列表
        
        Args:
            websocket: WebSocket 连接对象
        """
        await websocket.accept()
        async with self._lock:
            self.active_connections.append(websocket)
        print(f"[WebSocket] Connected. Total: {len(self.active_connections)}")
    
    async def disconnect(self, websocket: WebSocket):
        """
        移除断开的连接
        
        Args:
            websocket: 要移除的 WebSocket 连接
        """
        async with self._lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)
        print(f"[WebSocket] Disconnected. Total: {len(self.active_connections)}")
    
    async def broadcast(self, event: dict):
        """
        向所有活跃连接广播事件
        
        Args:
            event: 要广播的事件字典，会被序列化为 JSON
        """
        if not self.active_connections:
            return
        
        message = json.dumps(event, ensure_ascii=False)
        
        # 收集需要移除的连接（发送失败）
        disconnected = []
        
        async with self._lock:
            connections = list(self.active_connections)
        
        for connection in connections:
            try:
                await connection.send_text(message)
            except Exception as e:
                print(f"[WebSocket] Send error: {e}")
                disconnected.append(connection)
        
        # 移除断开的连接
        for conn in disconnected:
            await self.disconnect(conn)
    
    @property
    def connection_count(self) -> int:
        """当前活跃连接数"""
        return len(self.active_connections)


# 单例实例
_manager_instance: ConnectionManager | None = None


def get_websocket_manager() -> ConnectionManager:
    """获取 WebSocket 管理器单例"""
    global _manager_instance
    if _manager_instance is None:
        _manager_instance = ConnectionManager()
    return _manager_instance
