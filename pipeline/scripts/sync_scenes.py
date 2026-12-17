#!/usr/bin/env python3
"""Copy every exported scene in results/ into web/public/scenes and update scenes.json.

Use this after training on Colab: download results/<name>/ into this repo's
results/ folder, then run

    python scripts/sync_scenes.py            # all scenes with an export
    python scripts/sync_scenes.py lab1 room  # just these
    python scripts/sync_scenes.py --remove old-scene
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from splatscape.config import load_config  # noqa: E402
from splatscape.context import SceneContext  # noqa: E402
from splatscape.manifest import remove_scene  # noqa: E402
from splatscape.stages.publish import publish_scene  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="*")
    p.add_argument("--remove", metavar="NAME", help="remove a scene from scenes.json and web/public/scenes")
    p.add_argument("--set", dest="overrides", action="append", default=[], metavar="KEY=VALUE")
    args = p.parse_args()
    cfg = load_config(overrides=args.overrides)

    if args.remove:
        removed = remove_scene(cfg.resolve(cfg.paths.manifest), args.remove)
        shutil.rmtree(cfg.resolve(cfg.paths.web_scenes) / args.remove, ignore_errors=True)
        print(f"{'removed' if removed else 'not in manifest:'} {args.remove}")
        return 0

    results = cfg.resolve(cfg.paths.results)
    names = args.names or sorted(p.name for p in results.iterdir() if (p / "export" / f"{p.name}.spz").exists())
    if not names:
        print(f"No exported scenes found in {results}")
        return 1
    for name in names:
        ctx = SceneContext(name=name, config=cfg)
        ctx.load_state()
        if not (ctx.export_dir / f"{name}.spz").exists():
            print(f"skip {name}: no export/{name}.spz")
            continue
        info = publish_scene(ctx)
        print(f"synced {name} → {info['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
