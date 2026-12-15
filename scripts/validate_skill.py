#!/usr/bin/env python3
"""Validate the strengthen-agent skill bundle without third-party packages."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_PATH = ROOT / "SKILL.md"
EVALS_PATH = ROOT / "evals" / "evals.json"
NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_BODY_LINES = 500


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Read the simple key/value YAML subset used by this skill."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("SKILL.md must start with a YAML frontmatter fence")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration as exc:
        raise ValueError("SKILL.md frontmatter is missing its closing fence") from exc

    fields: dict[str, str] = {}
    for number, raw in enumerate(lines[1:end], start=2):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[:1].isspace() or ":" not in raw:
            raise ValueError(f"Unsupported frontmatter syntax at line {number}")
        key, _, value = raw.partition(":")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if not key:
            raise ValueError(f"Empty frontmatter key at line {number}")
        fields[key] = value

    return fields, "\n".join(lines[end + 1 :]).strip()


def validate_skill() -> tuple[list[str], dict[str, str]]:
    errors: list[str] = []
    if not SKILL_PATH.is_file():
        return [f"Missing {SKILL_PATH.name}"], {}

    try:
        raw = SKILL_PATH.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"Cannot read SKILL.md as UTF-8: {exc}"], {}

    if "\ufffd" in raw:
        errors.append("SKILL.md contains a Unicode replacement character")
    try:
        fields, body = parse_frontmatter(raw)
    except ValueError as exc:
        return errors + [str(exc)], {}

    name = fields.get("name", "")
    description = fields.get("description", "")
    if not NAME_PATTERN.fullmatch(name):
        errors.append("frontmatter name must be lowercase kebab-case")
    if name and ROOT.name != name:
        errors.append(f"skill directory '{ROOT.name}' does not match name '{name}'")
    if not description:
        errors.append("frontmatter description is required")
    elif not 20 <= len(description) <= 300:
        errors.append("description must contain 20-300 characters")

    body_lines = body.splitlines()
    if not any(line.startswith("# ") for line in body_lines):
        errors.append("skill body needs a top-level heading")
    if len(body_lines) > MAX_BODY_LINES:
        errors.append(f"skill body has {len(body_lines)} lines; keep it at or below {MAX_BODY_LINES}")
    if len(raw.encode("utf-8")) > 24_000:
        errors.append("SKILL.md is larger than 24 KB")

    return errors, fields


def validate_evals(skill_name: str) -> list[str]:
    errors: list[str] = []
    if not EVALS_PATH.is_file():
        return ["Missing evals/evals.json"]
    try:
        data = json.loads(EVALS_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"Cannot parse evals/evals.json: {exc}"]
    if not isinstance(data, dict):
        return ["evals/evals.json must contain a JSON object"]
    if data.get("skill_name") != skill_name:
        errors.append("evals.json skill_name must match the SKILL.md name")

    evals = data.get("evals")
    if not isinstance(evals, list) or len(evals) < 3:
        errors.append("evals.json needs at least three eval cases")
        return errors

    seen_ids: set[str] = set()
    for index, case in enumerate(evals):
        label = f"eval[{index}]"
        if not isinstance(case, dict):
            errors.append(f"{label} must be an object")
            continue
        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id.strip():
            errors.append(f"{label}.id must be a non-empty string")
        elif case_id in seen_ids:
            errors.append(f"duplicate eval id: {case_id}")
        else:
            seen_ids.add(case_id)
        for key in ("prompt", "expected_output"):
            value = case.get(key)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{label}.{key} must be a non-empty string")
        assertions = case.get("assertions")
        if not isinstance(assertions, list) or not assertions or not all(
            isinstance(item, str) and item.strip() for item in assertions
        ):
            errors.append(f"{label}.assertions must be a non-empty list of strings")
        files = case.get("files")
        if not isinstance(files, list) or not all(isinstance(item, str) for item in files):
            errors.append(f"{label}.files must be a list of paths")
    return errors


def main() -> int:
    errors, fields = validate_skill()
    skill_name = fields.get("name", "")
    if skill_name:
        errors.extend(validate_evals(skill_name))
    if errors:
        print("Validation failed:")
        for error in errors:
            print(f"  - {error}")
        return 1

    with EVALS_PATH.open(encoding="utf-8") as handle:
        eval_count = len(json.load(handle)["evals"])
    print(f"OK: {skill_name}")
    print(f"  SKILL.md: {len(SKILL_PATH.read_text(encoding='utf-8').splitlines())} lines")
    print(f"  description: {len(fields['description'])} characters")
    print(f"  eval cases: {eval_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
