"""Manual demo for FileLock.

Run:
    python3 server/tests/file_lock_demo.py

This does not require pytest.
"""

import os
import tempfile
import time

import sys
from pathlib import Path

# ensure project root on sys.path
ROOT = Path(__file__).resolve().parents[2]
# Add both project root and server/ to sys.path so `services` package resolves
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "server"))

# Import file_lock directly without importing services/__init__.py (which has extra deps)
import importlib.util

file_lock_path = ROOT / "server" / "services" / "file_lock.py"
spec = importlib.util.spec_from_file_location("file_lock", file_lock_path)
file_lock = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(file_lock)

FileLock = file_lock.FileLock
LockTimeoutError = file_lock.LockTimeoutError


def main():
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        lock_path = tmp.name

    print(f"Using lock file: {lock_path}")

    # Shared read locks
    print("\n1) Shared read locks")
    l1 = FileLock(lock_path, timeout=1.0)
    l2 = FileLock(lock_path, timeout=1.0)
    l1.acquire_read()
    print("  acquired read lock #1")
    l2.acquire_read()
    print("  acquired read lock #2 (should succeed)")
    l2.release()
    l1.release()
    print("  released both")

    # Exclusive write lock
    print("\n2) Exclusive write lock")
    l1 = FileLock(lock_path, timeout=1.0)
    l1.acquire_write()
    print("  acquired write lock #1")
    l2 = FileLock(lock_path, timeout=0.3, poll_interval=0.05)
    try:
        l2.acquire_write()
        print("  ERROR: acquired write lock #2 unexpectedly")
    except LockTimeoutError as e:
        print(f"  expected timeout for writer #2: {e}")
    finally:
        l1.release()
        l2.release()

    # Writer blocks reader
    print("\n3) Writer blocks reader")
    l1 = FileLock(lock_path, timeout=1.0)
    l1.acquire_write()
    print("  acquired write lock")
    l2 = FileLock(lock_path, timeout=0.3, poll_interval=0.05)
    try:
        l2.acquire_read()
        print("  ERROR: acquired read lock while writer held")
    except LockTimeoutError as e:
        print(f"  expected timeout for reader: {e}")
    finally:
        l1.release()
        l2.release()

    os.unlink(lock_path)
    print("\nDone.")


if __name__ == "__main__":
    main()
