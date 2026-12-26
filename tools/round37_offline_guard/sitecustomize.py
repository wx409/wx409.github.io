"""Round37 offline audit guard (loaded automatically via PYTHONPATH).

When WX409_OFFLINE_GUARD=1:
  * every write attempt under forbidden roots (production site repo / E master tree)
    raises PermissionError and is logged as JSONL;
  * all socket connects / DNS lookups / urllib requests are denied and logged;
  * subprocess launches are logged (so the runner can audit them).

Reads from production / E sources remain allowed. The guard is intentionally
process-local and inherited by Python children via environment variables.
"""
import os
import sys

if os.environ.get("WX409_OFFLINE_GUARD") == "1":
    import datetime
    import json

    _log_path = os.environ.get("WX409_OFFLINE_GUARD_LOG", "")
    _fd = None
    if _log_path:
        try:
            _fd = os.open(_log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0), 0o644)
        except Exception:
            _fd = None

    def _LOG(event, **kw):
        if _fd is None:
            return
        try:
            row = {"ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                   "pid": os.getpid(), "event": event}
            row.update(kw)
            os.write(_fd, (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8", "replace"))
        except Exception:
            pass

    def _norm(p):
        try:
            if isinstance(p, bytes):
                p = p.decode("utf-8", "surrogateescape")
            if isinstance(p, int) or p is None:
                return None
            s = os.fspath(p)
            if isinstance(s, bytes):
                s = s.decode("utf-8", "surrogateescape")
            if not isinstance(s, str) or not s:
                return None
            return os.path.normcase(os.path.abspath(s))
        except Exception:
            return None

    _roots = []
    for x in os.environ.get("WX409_OFFLINE_FORBIDDEN_ROOTS", "").split(";"):
        n = _norm(x.strip()) if x.strip() else None
        if n:
            _roots.append(n.rstrip("\\/"))

    def _under(path, root):
        return path == root or path.startswith(root + os.sep)

    def _forbidden(p):
        n = _norm(p)
        if not n:
            return None
        for root in _roots:
            if _under(n, root):
                return n
        return None

    def _deny(event, action, target, **kw):
        _LOG("DENY", action=action, target=str(target), audit_event=event, **kw)
        raise PermissionError(f"WX409_OFFLINE_GUARD denied {action}: {target}")

    _WRITE_FLAGS = 0
    for _n in ("O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND"):
        _WRITE_FLAGS |= getattr(os, _n, 0)

    _orig_import = __builtins__["__import__"] if isinstance(__builtins__, dict) else __builtins__.__import__

    def _hook(event, args):
        if event == "open":
            path, mode, flags = args
            write = False
            if isinstance(mode, str) and any(ch in mode for ch in "wax+"):
                write = True
            if isinstance(flags, int) and flags & _WRITE_FLAGS:
                write = True
            if write:
                hit = _forbidden(path)
                if hit:
                    _deny(event, "write_open", hit, mode=str(mode), flags=int(flags) if isinstance(flags, int) else None)
        elif event in ("os.mkdir", "os.rmdir", "os.remove", "os.truncate", "os.chmod", "os.utime"):
            for a in args[:2]:
                hit = _forbidden(a)
                if hit:
                    _deny(event, event, hit)
        elif event in ("os.rename", "os.replace", "os.link", "os.symlink"):
            for a in args[:2]:
                hit = _forbidden(a)
                if hit:
                    _deny(event, event, hit)
        elif event in ("socket.connect", "socket.getaddrinfo"):
            _deny(event, "network", str(args[0])[:200] if args else "")
        elif event == "urllib.Request":
            _deny(event, "network", str(args[0])[:300] if args else "")
        elif event == "subprocess.Popen":
            cmd = args[1] if len(args) > 1 else args
            try:
                if isinstance(cmd, (str, bytes)):
                    shown = os.fsdecode(cmd)[:700]
                else:
                    parts = []
                    for x in cmd:
                        try:
                            parts.append(os.fsdecode(x))
                        except TypeError:
                            parts.append(str(x))
                    shown = " ".join(parts)[:700]
            except Exception:
                shown = str(cmd)[:700]
            try:
                _cwd = os.getcwd()
            except Exception:
                _cwd = ""
            _LOG("LOG", action="subprocess", target=shown, cwd=_cwd)

    _LOG("LOG", action="guard_start", cwd=os.getcwd(), forbidden=_roots, log=_log_path)
    sys.addaudithook(_hook)
