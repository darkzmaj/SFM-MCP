"""Persistent animation skill library.

Each skill is one JSON file, so the library survives restarts, is diff-friendly
under git, and can be edited by hand. The `provenance` field is reserved for
future learning from reference videos; NO video analysis exists yet. Today a
skill is only what a user or agent writes into it.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class SkillError(ValueError):
    pass


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not slug:
        raise SkillError("skill name must contain letters or digits")
    return slug[:64]


@dataclass
class Skill:
    id: str
    name: str
    description: str
    steps: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    parameters: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=lambda: {"source": "manual"})
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def __post_init__(self) -> None:
        if not _ID_RE.match(self.id):
            raise SkillError(f"invalid skill id {self.id!r}")
        if not self.name.strip():
            raise SkillError("skill name is required")
        self.tags = sorted({t.strip().lower() for t in self.tags if t.strip()})


class SkillLibrary:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def _path(self, skill_id: str) -> Path:
        if not _ID_RE.match(skill_id):
            raise SkillError(f"invalid skill id {skill_id!r}")
        return self.root / f"{skill_id}.json"

    def add(self, skill: Skill, overwrite: bool = False) -> Skill:
        path = self._path(skill.id)
        if path.exists() and not overwrite:
            raise SkillError(f"skill {skill.id!r} already exists")
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(skill), indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(path)
        return skill

    def create(self, name: str, description: str, steps: list[str] | None = None,
               tags: list[str] | None = None, parameters: dict[str, Any] | None = None,
               overwrite: bool = False) -> Skill:
        return self.add(Skill(slugify(name), name, description, list(steps or []),
                              list(tags or []), dict(parameters or {})), overwrite)

    def get(self, skill_id: str) -> Skill:
        path = self._path(skill_id)
        if not path.exists():
            raise SkillError(f"skill {skill_id!r} not found")
        return Skill(**json.loads(path.read_text(encoding="utf-8")))

    def delete(self, skill_id: str) -> None:
        path = self._path(skill_id)
        if not path.exists():
            raise SkillError(f"skill {skill_id!r} not found")
        path.unlink()

    def list(self) -> list[Skill]:
        if not self.root.exists():
            return []
        return [Skill(**json.loads(p.read_text(encoding="utf-8")))
                for p in sorted(self.root.glob("*.json"))]

    def search(self, query: str, limit: int = 10) -> list[tuple[float, Skill]]:
        """Keyword search. Tag matches weigh most, then name, then description/steps."""
        terms = [t for t in re.split(r"\W+", query.lower()) if t]
        if not terms:
            return []
        scored: list[tuple[float, Skill]] = []
        for s in self.list():
            score = 0.0
            for t in terms:
                score += 3.0 * (t in s.tags)
                score += 2.0 * (t in s.name.lower())
                score += 1.0 * (t in s.description.lower())
                score += 0.5 * sum(t in step.lower() for step in s.steps)
            if score > 0:
                scored.append((score, s))
        scored.sort(key=lambda pair: (-pair[0], pair[1].id))
        return scored[:limit]
