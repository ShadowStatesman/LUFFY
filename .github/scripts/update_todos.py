#!/usr/bin/env python3
"""Temporary helper to update README TODO entries for main-to-dev Python changes."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)


def run(cmd: list[str], check: bool = True) -> str:
    proc = subprocess.run(cmd, text=True, capture_output=True, timeout=180)
    if check and proc.returncode != 0:
        print("COMMAND FAILED:", " ".join(cmd))
        print(proc.stdout)
        print(proc.stderr)
        raise SystemExit(proc.returncode)
    return proc.stdout


def extract_todos(text: str) -> list[tuple[int, str]]:
    items: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        hash_pos = line.find("#")
        if hash_pos < 0:
            continue
        comment = line[hash_pos + 1 :]
        todo_pos = comment.find("TODO")
        if todo_pos < 0:
            continue
        message = comment[todo_pos + 4 :]
        message = re.sub(r"^\s*:?\s*", "", message).strip()
        items.append((lineno, message))
    return items


all_py_files = [path for path in run(["git", "ls-files"]).splitlines() if path.endswith(".py")]
print("TRACKED_PY_FILES", len(all_py_files))
total_todos = 0
for path in all_py_files:
    todos = extract_todos(Path(path).read_text(encoding="utf-8"))
    total_todos += len(todos)
    print(f"PY_TODOS {path} {len(todos)}")
print("TOTAL_PY_TODOS", total_todos)

status_output = run(["git", "diff", "--name-status", "origin/main...HEAD"])
changed_paths: list[tuple[str, str]] = []
for raw_line in status_output.splitlines():
    if not raw_line.strip():
        continue
    parts = raw_line.split("\t")
    status = parts[0]
    if status.startswith("R") or status.startswith("C"):
        old_path, new_path = parts[1], parts[2]
        changed_paths.append(("D", old_path))
        changed_paths.append(("A", new_path))
    elif status == "D":
        changed_paths.append(("D", parts[1]))
    else:
        changed_paths.append(("A", parts[1]))

changed_py_files = [
    (status, path)
    for status, path in changed_paths
    if path.endswith(".py") and not path.startswith(".github/")
]
print("CHANGED_PY_FILES", changed_py_files)
if not changed_py_files:
    print("No project Python files changed between main and dev; README unchanged.")
    sys.exit(0)

readme_path = Path("README.md")
readme_text = readme_path.read_text(encoding="utf-8")
lines = readme_text.splitlines()

title = "### 📝 Complete TODO List"
try:
    title_index = next(i for i, line in enumerate(lines) if line.strip() == title)
except StopIteration:
    raise SystemExit("TODO section title was not found")

section_end = next(
    (i for i in range(title_index + 1, len(lines)) if lines[i].startswith("## ")),
    len(lines),
)
section = lines[title_index + 1 : section_end]

bullet_re = re.compile(r"^- \[ \] \*\*(?P<path>.+):(?P<line>\d+)\*\* - (?P<message>.*)$")
old_groups: dict[str, list[int]] = {}
for index, line in enumerate(section):
    match = bullet_re.match(line)
    if match:
        old_groups.setdefault(match.group("path"), []).append(index)

new_groups: dict[str, list[str]] = {}
for status, path in changed_py_files:
    if status == "D":
        new_groups[path] = []
        continue
    dev_text = Path(path).read_text(encoding="utf-8")
    todos = extract_todos(dev_text)
    new_groups[path] = [
        f"- [ ] **{path}:{line_number}** - {message}"
        for line_number, message in todos
    ]
    print("UPDATED_GROUP", path, len(todos))
    for bullet in new_groups[path]:
        print("FINAL_BULLET", bullet)

output_section: list[str] = []
emitted: set[str] = set()
for line in section:
    match = bullet_re.match(line)
    if match and match.group("path") in new_groups:
        path = match.group("path")
        if path not in emitted:
            output_section.extend(new_groups[path])
            emitted.add(path)
        continue
    output_section.append(line)

for path, bullets in new_groups.items():
    if path not in old_groups:
        insert_at = len(output_section)
        for index, line in enumerate(output_section):
            match = bullet_re.match(line)
            if match and match.group("path") > path:
                insert_at = index
                break
        output_section[insert_at:insert_at] = bullets

previous_path: str | None = None
previous_line = -1
for line in output_section:
    match = bullet_re.match(line)
    if not match:
        continue
    path = match.group("path")
    line_number = int(match.group("line"))
    if previous_path is not None:
        if path < previous_path or (path == previous_path and line_number <= previous_line):
            raise SystemExit(
                f"TODO ordering validation failed at {path}:{line_number} "
                f"after {previous_path}:{previous_line}"
            )
    previous_path = path
    previous_line = line_number

lines[title_index + 1 : section_end] = output_section
readme_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
print("README_UPDATED")
