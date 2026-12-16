#!/usr/bin/env python3
"""Repository entry point; the implementation travels inside the canonical skill."""
from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).resolve().parents[1] / ".agents/skills/office-agent/scripts/office_agent.py"), run_name="__main__")
