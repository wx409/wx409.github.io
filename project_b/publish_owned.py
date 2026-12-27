"""Scheduled publishers. Collection and generation stay outside publish.lock."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sys
from publish_lock import publish_lock
from publish_guard import _git, _resolve, ensure_remote_main, push_checked

ROOT = Path(__file__).resolve().parents[1]
OWNERS = {
    "listener_now": ["data/listener_now.json"],
    "setlists_refresh": ["data/setlists.json","data/site_facts.json","live/setlists.html","why.html","ammo.html","stories.html"],
    "voice_refresh": ["data/vocal_measurements.json","data/verify_ledger.json","data/voice_sources_status.json","voice.html"],
    "catalog_scan": ["data/catalog_index_scan.json","data/catalog_index_scan.md"],
    "index_watch": ["data/external_stats.json","data/index_watch_state.json","data/notifications.json"],
    "baseline": ["data/archive_baseline.json","data/calibers.json","data/calibers.md"],
    "music_index": ["data/music-index.md","data/music-index.html"],
    "metrics": ["data/platform_metrics_latest.json","data/platform_metrics_changes.json","data/platform_event_effects.json","songs.html"],
    "monthly": ["data/platform_catalog.json","data/platform_catalog_summary.json","data/qishui_seed_ids.json","data/music_platforms.json","songs.html"],
}


def publish(owner):
    paths = list(OWNERS[owner])
    new = []
    if owner == "metrics":
        latest = (ROOT/paths[0]).read_bytes()
        day = dt.date.fromisoformat(json.loads(latest)["date"])
        daily = f"data/platform_metrics/{day.isoformat()}.json"
        if day != dt.date.today() or (ROOT/daily).read_bytes()!=latest:
            raise ValueError("metrics date or mirror mismatch")
        new.append(daily)
        paths.append(daily)

    def hashes():
        result = {}
        for name in paths:
            p = ROOT/name
            if p.resolve()!=p or p.stat().st_nlink!=1 or not p.is_file():
                raise ValueError("non-regular output")
            result[name] = hashlib.sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
        return result

    expected = hashes()
    if owner in {"index_watch","baseline","music_index"}:
        from build_snapshot_from_official import retry, SOURCE, PRIVATE
        if retry(ROOT,SOURCE,PRIVATE):
            print("QQ publication remains pending",flush=True)
    with publish_lock("scheduled:"+owner,wait=120):
        def git(*args):
            return _git(ROOT,*args).stdout
        if git("symbolic-ref","HEAD").strip()!=b"refs/heads/main" or git("diff","--cached","--name-only"):
            raise RuntimeError("branch or index unsafe")
        parent = _resolve(ROOT,"HEAD")
        ensure_remote_main(ROOT,{parent})
        git("ls-files","--error-unmatch","--",*OWNERS[owner])
        if hashes()!=expected:
            raise RuntimeError("writer overlap")
        if owner in {"monthly","catalog_scan"}:
            from operational_raw import require_current_projection
            require_current_projection("platform_catalog" if owner=="monthly" else "catalog_scan", ROOT)
        if new:
            git("add","--",*new)
        changed = git("diff","--name-only","-z","HEAD","--",*paths).decode().strip("\0").split("\0")
        if changed == [""]:
            return 0
        if not set(changed)<=set(paths):
            raise RuntimeError("outside owner")
        git("commit","--only","-m","data: scheduled "+owner,"--",*changed)
        tip = _resolve(ROOT,"HEAD")
        if _resolve(ROOT,"HEAD^")!=parent or hashes()!=expected:
            raise RuntimeError("writer changed during commit")
        for k in paths:
            if hashlib.sha256(git("show",tip+":"+k).replace(b"\r\n",b"\n")).hexdigest()!=expected[k]:
                raise RuntimeError("unexpected committed bytes")
        push_checked(ROOT,parent,tip,paths,new_files=new)
    return 0


if __name__=="__main__":
    sys.exit(publish(sys.argv[1]))
