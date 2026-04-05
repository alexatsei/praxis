#!/usr/bin/env python3
"""
Praxis project file validator.
Checks structural integrity, dependency cycles, and schema compliance.

Usage:
  python validate.py <path-to-project.json>
  python validate.py --all <path-to-.praxis/projects/>
"""

import json
import sys
import os
from pathlib import Path


def validate_project(data: dict) -> list[str]:
    """Validate a project file. Returns list of error strings (empty = valid)."""
    errors = []

    # Required top-level fields
    required = ["id", "version", "name", "goal", "domain", "status",
                "priority", "milestones", "tasks", "created_at"]
    for field in required:
        if field not in data:
            errors.append(f"Missing required field: {field}")

    if errors:
        return errors  # Can't continue without structure

    # Valid enums
    valid_status = {"active", "paused", "done", "blocked", "archived"}
    valid_priority = {"critical", "high", "medium", "low"}
    valid_task_type = {"autonomous", "manual", "hybrid"}
    valid_task_status = {"pending", "ready", "running", "done",
                         "blocked", "failed", "skipped"}

    if data.get("status") not in valid_status:
        errors.append(f"Invalid project status: {data.get('status')}")
    if data.get("priority") not in valid_priority:
        errors.append(f"Invalid priority: {data.get('priority')}")

    tasks = data.get("tasks", {})
    task_ids = set(tasks.keys())

    # Validate each task
    for tid, task in tasks.items():
        prefix = f"Task '{tid}'"

        if task.get("id") != tid:
            errors.append(f"{prefix}: id field doesn't match key")
        if task.get("type") not in valid_task_type:
            errors.append(f"{prefix}: invalid type '{task.get('type')}'")
        if task.get("status") not in valid_task_status:
            errors.append(f"{prefix}: invalid status '{task.get('status')}'")

        # Dependency references exist
        for dep in task.get("depends_on", []):
            if dep not in task_ids:
                errors.append(f"{prefix}: depends on non-existent task '{dep}'")

        # Required task fields
        resources = task.get("resources", {})
        if not resources.get("output_files"):
            errors.append(f"{prefix}: missing output_files in resources")
        if not task.get("acceptance_criteria"):
            errors.append(f"{prefix}: missing acceptance_criteria")
        if not task.get("deliverable"):
            errors.append(f"{prefix}: missing deliverable")

    # Cycle detection
    if _has_cycle(tasks):
        errors.append("CRITICAL: Dependency graph contains a cycle")

    # Entry point check
    entry_points = [t for t in tasks.values() if not t.get("depends_on")]
    if tasks and not entry_points:
        errors.append("No entry point: every task has dependencies (implies cycle or orphan)")

    # Milestone integrity
    for ms in data.get("milestones", []):
        for tid in ms.get("tasks", []):
            if tid not in task_ids:
                errors.append(f"Milestone '{ms.get('id')}' references non-existent task '{tid}'")
            elif tasks[tid].get("milestone_id") != ms.get("id"):
                errors.append(f"Task '{tid}' milestone_id doesn't match milestone '{ms.get('id')}'")

    return errors


def _has_cycle(tasks: dict) -> bool:
    """Detect cycles in the task dependency graph using DFS."""
    visited = set()
    path = set()

    def dfs(tid):
        if tid in path:
            return True
        if tid in visited:
            return False
        visited.add(tid)
        path.add(tid)
        for dep in tasks.get(tid, {}).get("depends_on", []):
            if dfs(dep):
                return True
        path.remove(tid)
        return False

    return any(dfs(t) for t in tasks)


def validate_file(filepath: str) -> tuple[bool, list[str]]:
    """Validate a project JSON file. Returns (is_valid, errors)."""
    try:
        with open(filepath) as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        return False, [f"Invalid JSON: {e}"]
    except FileNotFoundError:
        return False, [f"File not found: {filepath}"]

    errors = validate_project(data)
    return len(errors) == 0, errors


def main():
    if len(sys.argv) < 2:
        print("Usage: validate.py <project.json> | validate.py --all <projects-dir/>")
        sys.exit(1)

    if sys.argv[1] == "--all":
        if len(sys.argv) < 3:
            print("Usage: validate.py --all <projects-dir/>")
            sys.exit(1)
        projects_dir = Path(sys.argv[2])
        all_valid = True
        for f in sorted(projects_dir.glob("*.json")):
            if f.name.endswith(".bak.json") or f.name.endswith(".tmp.json"):
                continue
            valid, errors = validate_file(str(f))
            status = "✅" if valid else "❌"
            print(f"{status} {f.name}")
            for e in errors:
                print(f"   {e}")
            if not valid:
                all_valid = False
        sys.exit(0 if all_valid else 1)
    else:
        valid, errors = validate_file(sys.argv[1])
        if valid:
            print("✅ Valid")
        else:
            print("❌ Invalid:")
            for e in errors:
                print(f"   {e}")
        sys.exit(0 if valid else 1)


if __name__ == "__main__":
    main()
