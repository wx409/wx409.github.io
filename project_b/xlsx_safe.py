#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""xlsx_safe.py —— 给 openpyxl 的 save 打补丁：加文件锁 + 失败重试 + 原子替换

为什么需要：多个夜间任务会同时写 `data/最优音频清单.xlsx`，
并发写会报 `PermissionError: [Errno 13] Permission denied`，整轮任务白跑。

用法：任何脚本开头 `import xlsx_safe` 即可（导入即生效，无需改调用点）。
"""
from __future__ import annotations

import os
import time
from pathlib import Path

LOCK = Path(r"D:\wx409.github.io\temp\.xlsx.lock")
_INSTALLED = False


def _acquire(timeout=45, poll=1.0):
    start = time.time()
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    while time.time() - start < timeout:
        try:
            fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return True
        except FileExistsError:
            # 陈旧锁（>10 分钟）自动清理
            try:
                if time.time() - LOCK.stat().st_mtime > 600:
                    LOCK.unlink()
                    continue
            except Exception:
                pass
            time.sleep(poll)
    return False


def _release():
    try:
        LOCK.unlink()
    except Exception:
        pass


_ORIG_SAVE = None


def save_xlsx(wb, path, retries=6):
    path = Path(path)
    _acquire()
    try:
        for i in range(retries):
            tmp = path.with_name(f"{path.stem}.tmp{os.getpid()}.xlsx")
            try:
                if _ORIG_SAVE is not None:
                    _ORIG_SAVE(wb, tmp)      # 绕开补丁，避免递归
                else:
                    wb.save(tmp)
                os.replace(tmp, path)
                return True
            except Exception as e:
                try:
                    tmp.unlink()
                except Exception:
                    pass
                print(f"    xlsx 保存失败（{type(e).__name__}）第 {i+1} 次，稍后重试", flush=True)
                time.sleep(2 * (i + 1))
        return False
    finally:
        _release()


def load_xlsx(path, retries=5):
    """带重试地打开 xlsx：另一个进程正在原子替换时会短暂读到非 zip，重试即可。"""
    from openpyxl import load_workbook
    import time as _t
    last = None
    for i in range(retries):
        try:
            return load_workbook(path)
        except Exception as e:
            last = e
            _t.sleep(1 + i)
    raise last


def install():
    """把 Workbook.save 包一层：拿锁 + 重试 + 原子替换。"""
    global _INSTALLED
    if _INSTALLED:
        return
    try:
        from openpyxl.workbook.workbook import Workbook
        global _ORIG_SAVE
        _ORIG_SAVE = Workbook.save
        orig = Workbook.save

        def patched(self, filename):
            return save_xlsx(self, filename)

        Workbook.save = patched
        _INSTALLED = True
    except Exception as e:
        print("xlsx_safe 安装失败:", e, flush=True)


install()
