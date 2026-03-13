"""
File Lock - 文件读写锁机制

提供跨进程的文件读写锁，防止并发冲突。

实现原理：
- 使用 fcntl.flock() 进行文件锁定（Unix/Linux/macOS）
- 读锁（共享锁）：多个读取者可同时持有
- 写锁（排他锁）：只能有一个写入者，且不能有读取者
- 支持超时和自动释放（通过上下文管理器）

使用示例：
    from services.file_lock import FileLock

    # 读操作
    with FileLock.read_lock("/tmp/linearclaw_memory.lock"):
        data = read_memory_md()

    # 写操作
    with FileLock.write_lock("/tmp/linearclaw_memory.lock"):
        write_memory_md(data)

    # 带超时
    try:
        with FileLock.write_lock("/tmp/linearclaw_memory.lock", timeout=5.0):
            write_memory_md(data)
    except LockTimeoutError:
        print("获取锁超时")
"""

import fcntl
import os
import time
from pathlib import Path
from typing import Optional
from contextlib import contextmanager
import logging

logger = logging.getLogger(__name__)


class LockTimeoutError(Exception):
    """获取锁超时异常"""
    pass


class LockAcquireError(Exception):
    """获取锁失败异常"""
    pass


class FileLock:
    """
    文件读写锁管理器

    提供两种锁：
    1. 读锁（共享锁）- 多个读取者可同时持有
    2. 写锁（排他锁）- 只能有一个写入者

    特性：
    - 跨进程安全
    - 自动释放（使用 with 语句）
    - 支持超时
    - 锁文件自动创建
    """

    # 锁操作类型
    LOCK_SH = fcntl.LOCK_SH  # 共享锁（读锁）
    LOCK_EX = fcntl.LOCK_EX  # 排他锁（写锁）
    LOCK_NB = fcntl.LOCK_NB  # 非阻塞模式

    def __init__(
        self,
        lock_path: str,
        timeout: float = 10.0,
        poll_interval: float = 0.05
    ):
        """
        初始化文件锁

        Args:
            lock_path: 锁文件路径（如 /tmp/linearclaw_memory.lock）
            timeout: 获取锁的超时时间（秒），默认 10 秒
            poll_interval: 轮询间隔（秒），默认 0.05 秒
        """
        self.lock_path = Path(lock_path)
        self.timeout = timeout
        self.poll_interval = poll_interval
        self.lock_file: Optional[int] = None
        self._is_locked = False

    def _ensure_lock_file(self):
        """确保锁文件存在"""
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.lock_path.exists():
            # 创建空文件
            self.lock_path.touch()

    def acquire_read(self) -> "FileLock":
        """
        获取读锁（共享锁）

        Returns:
            self，支持 with 语句

        Raises:
            LockTimeoutError: 超时
        """
        self._ensure_lock_file()
        self.lock_file = os.open(str(self.lock_path), os.O_RDONLY)
        self._acquire(self.LOCK_SH)
        self._is_locked = True
        logger.debug(f"Acquired read lock: {self.lock_path}")
        return self

    def acquire_write(self) -> "FileLock":
        """
        获取写锁（排他锁）

        Returns:
            self，支持 with 语句

        Raises:
            LockTimeoutError: 超时
        """
        self._ensure_lock_file()
        self.lock_file = os.open(str(self.lock_path), os.O_RDWR)
        self._acquire(self.LOCK_EX)
        self._is_locked = True
        logger.debug(f"Acquired write lock: {self.lock_path}")
        return self

    def _acquire(self, lock_type: int):
        """
        获取锁（内部方法）

        Args:
            lock_type: 锁类型（LOCK_SH 或 LOCK_EX）

        Raises:
            LockTimeoutError: 超时
        """
        start_time = time.time()

        while True:
            try:
                # 尝试非阻塞获取锁
                fcntl.flock(self.lock_file, lock_type | self.LOCK_NB)
                return
            except (IOError, OSError):
                # 检查是否超时
                elapsed = time.time() - start_time
                if elapsed >= self.timeout:
                    self._cleanup()
                    raise LockTimeoutError(
                        f"Failed to acquire lock after {self.timeout}s: {self.lock_path}"
                    )
                # 等待后重试
                time.sleep(self.poll_interval)

    def release(self):
        """释放锁"""
        if self._is_locked and self.lock_file is not None:
            try:
                fcntl.flock(self.lock_file, fcntl.LOCK_UN)
                logger.debug(f"Released lock: {self.lock_path}")
            except Exception as e:
                logger.warning(f"Error releasing lock: {e}")
            finally:
                self._cleanup()

    def _cleanup(self):
        """清理资源"""
        if self.lock_file is not None:
            try:
                os.close(self.lock_file)
            except Exception:
                pass
            self.lock_file = None
        self._is_locked = False

    def __enter__(self):
        """支持 with 语句"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """退出上下文时自动释放锁"""
        self.release()
        return False  # 不抑制异常

    @classmethod
    @contextmanager
    def read_lock(cls, lock_path: str, timeout: float = 10.0):
        """
        读锁上下文管理器（类方法）

        Args:
            lock_path: 锁文件路径
            timeout: 超时时间

        Yields:
            FileLock 实例

        Example:
            with FileLock.read_lock("/tmp/memory.lock"):
                data = read_file()
        """
        lock = cls(lock_path, timeout)
        try:
            lock.acquire_read()
            yield lock
        finally:
            lock.release()

    @classmethod
    @contextmanager
    def write_lock(cls, lock_path: str, timeout: float = 10.0):
        """
        写锁上下文管理器（类方法）

        Args:
            lock_path: 锁文件路径
            timeout: 超时时间

        Yields:
            FileLock 实例

        Example:
            with FileLock.write_lock("/tmp/memory.lock"):
                write_file(data)
        """
        lock = cls(lock_path, timeout)
        try:
            lock.acquire_write()
            yield lock
        finally:
            lock.release()


# 默认锁路径
DEFAULT_LOCK_PATH = "/tmp/linearclaw_memory.lock"


def get_default_lock_path() -> Path:
    """获取默认锁文件路径"""
    return Path(DEFAULT_LOCK_PATH)


# 便捷函数
@contextmanager
def memory_read_lock(timeout: float = 10.0):
    """
    MEMORY.md 读锁

    Example:
        with memory_read_lock():
            content = memory_parser.parse()
    """
    with FileLock.read_lock(DEFAULT_LOCK_PATH, timeout):
        yield


@contextmanager
def memory_write_lock(timeout: float = 10.0):
    """
    MEMORY.md 写锁

    Example:
        with memory_write_lock():
            write_memory_md(content)
    """
    with FileLock.write_lock(DEFAULT_LOCK_PATH, timeout):
        yield


if __name__ == "__main__":
    # 测试代码
    import sys

    print("Testing FileLock...")

    # 测试读锁
    print("\n1. Testing read lock...")
    with FileLock.read_lock("/tmp/test_lock.lock"):
        print("   Read lock acquired ✓")
        time.sleep(0.5)
    print("   Read lock released ✓")

    # 测试写锁
    print("\n2. Testing write lock...")
    with FileLock.write_lock("/tmp/test_lock.lock"):
        print("   Write lock acquired ✓")
        time.sleep(0.5)
    print("   Write lock released ✓")

    # 测试便捷函数
    print("\n3. Testing convenience functions...")
    with memory_read_lock():
        print("   memory_read_lock() works ✓")
    with memory_write_lock():
        print("   memory_write_lock() works ✓")

    # 测试超时
    print("\n4. Testing timeout...")
    lock1 = FileLock("/tmp/test_lock.lock", timeout=1.0)
    lock1.acquire_write()
    try:
        lock2 = FileLock("/tmp/test_lock.lock", timeout=0.5)
        lock2.acquire_write()
        print("   ERROR: Should have timed out!")
    except LockTimeoutError as e:
        print(f"   Timeout works ✓ (error: {e})")
    finally:
        lock1.release()

    print("\n✅ All tests passed!")
