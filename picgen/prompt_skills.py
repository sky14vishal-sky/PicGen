"""Toggleable prompt skills.

A skill is a small JSON file with optional style text.  When "Apply skill"
is on, the style suffix and negative additions are appended; when it is off
the user's prompt is sent exactly as typed.  This is deliberately
deterministic and offline (no external LLM API).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    suffix: str = ""
    negative: str = ""
    description: str = ""


def _load_file(path: Path) -> Skill | None:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    skill_id = str(data.get("id") or path.stem)
    return Skill(
        id=skill_id,
        name=str(data.get("name") or skill_id.replace("-", " ").title()),
        suffix=str(data.get("suffix") or data.get("prompt_suffix") or "").strip(),
        negative=str(data.get("negative") or "").strip(),
        description=str(data.get("description") or "").strip(),
    )


def load_skills(directories) -> list[Skill]:
    found: dict[str, Skill] = {}
    for directory in directories:
        for path in sorted(Path(directory).glob("*.json")):
            skill = _load_file(path)
            if skill is not None:
                found[skill.id] = skill
    return sorted(found.values(), key=lambda skill: skill.name.lower())


def compose(
    prompt: str,
    negative: str,
    skill: Skill | None,
    apply_skill: bool,
) -> tuple[str, str]:
    """Return (final_prompt, final_negative) for a request."""
    prompt = (prompt or "").strip()
    negative = (negative or "").strip()

    if not apply_skill or skill is None:
        return prompt, negative

    parts = [prompt] if prompt else []
    if skill.suffix:
        suffix = skill.suffix.lstrip(", ")
        if suffix.lower() not in prompt.lower():
            parts.append(suffix)
    final_prompt = ", ".join(part for part in parts if part)

    final_negative = negative
    if skill.negative and skill.negative.lower() not in negative.lower():
        final_negative = ", ".join(
            part for part in (negative, skill.negative) if part
        )

    return final_prompt, final_negative
