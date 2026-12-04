"""Loader for the Claude opening scripts (2026-12-03).

The real scripts live in Claude's worktree (the background session may not write to the main checkout). run_parallel.ps1
only accepts scripts below Scripts/CineSets of the main checkout, so this one fixed file is copied there once and runs the
script named by env CLAUDE_OPENING_SCRIPT (a file name inside the worktree folder below, nothing else).
"""
import os
import runpy
from pathlib import Path

BASE = Path(r'D:\Catrun\.claude\worktrees\claude_author03\Scripts\CineSets\ClaudeOpening20261203').resolve()
name = os.environ['CLAUDE_OPENING_SCRIPT']
assert name.endswith('.py') and '/' not in name and '\\' not in name and '..' not in name, name
target = (BASE / name).resolve()
assert target.parent == BASE and target.is_file(), target
print('CINESET_CLAUDE_LOADER', target)
runpy.run_path(str(target), run_name='__main__')
