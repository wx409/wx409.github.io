"""每日：重算口径基线 → 同步站点 → 提交推送（补齐「指数进大屏但档案层滞后」的缺口）

调用链：
  E:\\wx\\论文素材_王晰作传\\基线口径\\compute_baseline_v1.py   （内部会同步 data/archive_baseline.json）
  project_b\\build_calibers.py                                （登记口径数字）
  仅发布基线及口径文件

用法：python -X utf8 project_b/publish_baseline_daily.py [--no-push]
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = r"E:\wx\论文素材_王晰作传\基线口径\compute_baseline_v1.py"
PY = sys.executable


def run(args, cwd=None):
    print("→", " ".join(os.path.basename(a) if a.endswith(".py") else a for a in args)[:96])
    return subprocess.call(args, cwd=cwd or ROOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-push", action="store_true")
    a = ap.parse_args()

    rc = run([PY, "-X", "utf8", BASELINE])
    print("基线重算退出码", rc)
    if rc != 0:
        print("！基线重算失败，放弃发布")
        return 1

    if run([PY, "-X", "utf8", os.path.join(ROOT, "project_b", "build_calibers.py")]):return 1

    if a.no_push:return 0
    from publish_owned import publish
    return publish("baseline")


if __name__ == "__main__":
    raise SystemExit(main())
