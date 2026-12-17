"""scenes.json — the contract between the pipeline and the web viewer.

The TypeScript mirror of this schema lives in web/src/lib/manifest.ts; keep
the two in sync (bump MANIFEST_VERSION on breaking changes).

{
  "version": 1,
  "scenes": [
    {
      "id": "lab1",                       # URL slug: /view?scene=lab1
      "title": "Lab 1",
      "description": "",
      "url": "scenes/lab1/lab1.spz",      # relative to the site root, or absolute https://
      "thumbnail": "scenes/lab1/thumb.jpg",
      "format": "spz",
      "sizeBytes": 18234567,
      "gaussianCount": 812345,
      "createdAt": "2026-12-18T10:00:00+05:30",
      "transform": {"rotation": [-90, 0, 0], "position": [0, 0, 0], "scale": 1},
      "camera": null,                     # optional {"position": [...], "target": [...], "fov": 60}
      "hotspots": [],                     # optional, see web/src/lib/manifest.ts
      "tour": [],
      "metrics": {...}                    # copy of the headline numbers from metrics.json
    }
  ]
}
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

MANIFEST_VERSION = 1

# Fields the pipeline owns; anything else on an existing entry (hotspots,
# tour, a hand-edited title or camera) is preserved when a scene is re-published.
PIPELINE_FIELDS = {"url", "thumbnail", "format", "sizeBytes", "gaussianCount", "createdAt", "metrics"}


def empty_manifest() -> dict[str, Any]:
    return {"version": MANIFEST_VERSION, "scenes": []}


def load_manifest(path: Path) -> dict[str, Any]:
    if not path.exists():
        return empty_manifest()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("scenes"), list):
        raise ValueError(f"{path} is not a valid scenes manifest")
    data.setdefault("version", MANIFEST_VERSION)
    return data


def save_manifest(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def upsert_scene(path: Path, entry: dict[str, Any]) -> dict[str, Any]:
    """Insert or update a scene by id. Returns the stored entry."""
    if "id" not in entry:
        raise ValueError("scene entry needs an 'id'")
    data = load_manifest(path)
    scenes: list[dict[str, Any]] = data["scenes"]
    for i, existing in enumerate(scenes):
        if existing.get("id") == entry["id"]:
            merged = dict(existing)
            for key, value in entry.items():
                if key in PIPELINE_FIELDS or key not in existing:
                    merged[key] = value
            scenes[i] = merged
            break
    else:
        merged = {**entry}
        merged.setdefault("hotspots", [])
        merged.setdefault("tour", [])
        scenes.insert(0, merged)  # newest first in the gallery
    save_manifest(path, data)
    return merged


def remove_scene(path: Path, scene_id: str) -> bool:
    data = load_manifest(path)
    before = len(data["scenes"])
    data["scenes"] = [s for s in data["scenes"] if s.get("id") != scene_id]
    save_manifest(path, data)
    return len(data["scenes"]) != before
