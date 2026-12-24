"""Compatibility entry point for the canonical FAQ generator."""
from pathlib import Path
import runpy
if __name__=="__main__":runpy.run_path(str(Path(__file__).resolve().parents[1]/"tools/build_qa_page.py"),run_name="__main__")
