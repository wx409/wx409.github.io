# -*- coding: utf-8 -*-
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
py = sys.executable
steps = [
    "project_b/build_upcoming.py",
    "project_b/build_today.py",
    "project_b/build_danmaku_timeline.py",
    "project_b/build_moments.py",
    "project_b/make_quote_cards.py",
    "project_b/build_content_calendar.py",
    "project_b/build_llms_pages.py",
    "project_b/inject_analytics.py",
    "project_b/build_ammo.py",  # restore strict redirect after HTML writers
]
for s in steps:
    r = subprocess.run([py, "-X", "utf8", str(ROOT / s)], cwd=str(ROOT))
    print(s, "rc", r.returncode, flush=True)
    if s == "project_b/build_ammo.py":
        r.check_returncode()
        from quarantine_legacy_acoustic_pages import STUB
        if (ROOT/"ammo.html").read_text(encoding="utf8") != STUB.format():
            raise SystemExit("Refusing to publish unreviewed ammo.html")
files = ["data/upcoming.json", "data/danmaku_timeline.json", "data/moments.json", "data/content_calendar.json",
         "moments.html", "ammo.html", "assets/share/quotes"]
subprocess.run(["git", "-C", str(ROOT), "add"] + files)
r = subprocess.run(["git", "-C", str(ROOT), "commit", "-m", "自动刷新：瞬间库/金句卡/内容日历/弹药库"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
print("commit", r.returncode, (r.stdout or "").strip()[:120])
if r.returncode == 0:
    subprocess.run(["git", "-C", str(ROOT), "push", "origin", "main"])
