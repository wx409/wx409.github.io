# -*- coding: utf-8 -*-
"""Cross-process publish lock shared by CORE auto_update/deploy_all and the QQ dashboard publisher.

The lock is an OS advisory/mandatory byte-range lock on byte 0 of temp/publish.lock.
It is NOT a file-exists / is_locked TOCTOU check:
  * Windows: msvcrt.locking(fd, LK_NBLCK, 1)
  * POSIX: fcntl.flock(fd, LOCK_EX | LOCK_NB)
The OS releases it automatically if the holder crashes. Metadata written into the
file is diagnostic only and never used to decide ownership. Do not delete the file:
keeping the inode stable avoids open/delete races.
"""
from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DEFAULT_LOCK = Path(__file__).resolve().parent.parent / "temp" / "publish.lock"


class PublishLockBusy(RuntimeError):
    pass


def lock_path(path: str | os.PathLike | None = None) -> Path:
    if path:
        return Path(path)
    env = os.environ.get("WX409_PUBLISH_LOCK_PATH")
    if env:
        return Path(env)
    return DEFAULT_LOCK


class PublishLock:
    def __init__(self, owner: str, path=None):
        self.owner = owner
        self.path = lock_path(path)
        self._file = None
        self.held = False

    def acquire(self, wait: float = 0.0, poll: float = 0.1) -> "PublishLock":
        if self.held:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        f = open(self.path, "a+b")
        deadline = time.monotonic() + max(0.0, float(wait))
        try:
            while True:
                try:
                    f.seek(0)
                    if os.name == "nt":
                        import msvcrt
                        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if float(wait) <= 0.0 or time.monotonic() >= deadline:
                        raise PublishLockBusy(f"publish lock busy: {self.path} (owner={self.owner})")
                    time.sleep(poll)
            self._file = f
            self.held = True
            try:
                meta = json.dumps(
                    {"owner": self.owner, "pid": os.getpid(),
                     "acquired_at": datetime.now().astimezone().isoformat(timespec="seconds")},
                    ensure_ascii=False,
                ).encode("utf-8")
                f.seek(0)
                f.truncate(0)
                f.write(meta)
                f.flush()
            except Exception:
                # Metadata is diagnostic only; the OS lock is already held.
                pass
            return self
        except BaseException:
            try:
                f.close()
            except Exception:
                pass
            raise

    def release(self) -> None:
        f = self._file
        self._file = None
        self.held = False
        if f is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        except Exception:
            pass
        finally:
            try:
                f.close()
            except Exception:
                pass

    def __enter__(self) -> "PublishLock":
        return self.acquire(wait=0.0)

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()


def try_acquire(owner: str, path=None) -> PublishLock | None:
    lock = PublishLock(owner, path)
    try:
        return lock.acquire(wait=0.0)
    except PublishLockBusy:
        return None


@contextmanager
def publish_lock(owner: str, wait: float = 0.0, path=None):
    """Context manager acquiring the real OS lock; raises PublishLockBusy on timeout."""
    lock = PublishLock(owner, path)
    lock.acquire(wait=wait)
    try:
        yield lock
    finally:
        lock.release()


if __name__ == "__main__":
    # Tiny diagnostic helper: python publish_lock.py status
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        p = lock_path()
        inst = PublishLock("__status_probe__")
        try:
            inst.acquire(wait=0.0)
        except PublishLockBusy:
            print("BUSY", p)
            raise SystemExit(0)
        inst.release()
        print("FREE", p)
