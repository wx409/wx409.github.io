#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FunASR 说话人 pilot（专用于 D:\\venvs\\diar）。

重要环境说明（2026-12-15）：
  · modelscope_hub 0.7.3 的 HubConfig 在 Python 3.10.0rc2 下会在 load_token
    报 `_logged_out`；设置 MODELSCOPE_API_TOKEN='' 可绕过（公开模型无需 token）。
  · 模型缓存默认在 D:\\venvs\\diar\\ms_cache。
  · 必须用 D:\\venvs\\diar\\Scripts\\python.exe 运行；funasr/modelscope 在
    该 venv 中，torch 目前复用全局 2.11.0+cu128（见 venv 的 global_torch.pth）。
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

os.environ.setdefault("MODELSCOPE_API_TOKEN", "")
os.environ.setdefault("MODELSCOPE_CACHE", r"D:\venvs\diar\ms_cache")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="待测音频（16k 单声道 wav）")
    ap.add_argument("output", help="输出 JSON")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--spk", default="cam++")
    args = ap.parse_args()

    from funasr import AutoModel  # noqa: E402
    model = AutoModel(
        model="paraformer-zh",
        vad_model="fsmn-vad",
        punc_model="ct-punc",
        spk_model=args.spk,
        device=args.device,
        disable_update=True,
    )
    res = model.generate(input=args.input, batch_size_s=300)
    speakers = sorted({s.get("spk") for r in res for s in r.get("sentence_info", [])})
    out = {"input": args.input, "speakers": speakers, "result": res}
    Path(args.output).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(len(r.get("sentence_info", [])) for r in res)
    print(f"speakers={speakers} sentences={n} output={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
