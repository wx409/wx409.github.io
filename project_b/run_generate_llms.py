#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compatibility entry for llms.txt generation (deploy_all step name kept).

llms.txt is now owned by the repository-versioned strict generator
`project_b/generate_llms_strict.py` (new museum first + acoustic v1.0 strict
boundaries). It no longer reads or wraps the stale E: baseline template.
"""
from __future__ import annotations
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import generate_llms_strict  # noqa: E402


def main() -> int:
    return generate_llms_strict.main()


if __name__ == "__main__":
    raise SystemExit(main())
