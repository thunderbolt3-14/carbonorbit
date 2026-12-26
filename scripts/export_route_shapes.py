"""Export simplified route shapes for the dashboard map from the pinned GTFS archive."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from carbonorbit.config import load_config  # noqa: E402
from carbonorbit.gtfs import load_gtfs  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "config" / "simulation.yaml"))
    parser.add_argument("--output", default=str(ROOT / "dashboard" / "routes.json"))
    args = parser.parse_args()
    config = load_config(args.config)
    project = config["project"]
    gtfs_path = Path(project["gtfs_path"])
    if not gtfs_path.is_absolute():
        gtfs_path = ROOT / gtfs_path
    feed = load_gtfs(gtfs_path, project["route_ids"], project.get("gtfs_revision", "unknown"))
    shapes_by_route: dict[str, list[list[float]]] = {}
    for trip in feed.trips:
        if trip.route_id in shapes_by_route:
            continue
        shape = feed.shapes.get(trip.shape_id, [])
        if not shape:
            continue
        stride = max(1, len(shape) // 250)
        sampled = shape[::stride]
        if sampled[-1] != shape[-1]:
            sampled.append(shape[-1])
        shapes_by_route[trip.route_id] = [[round(lat, 6), round(lon, 6)] for lat, lon in sampled]
    payload = {
        "available": True,
        "source": "Derived from the pinned Vonter BMTC GTFS snapshot; schematic geometry, not live.",
        "routes": [
            {
                "route_id": route_id,
                "short_name": meta.get("short_name", ""),
                "long_name": meta.get("long_name", ""),
                "points": shapes_by_route.get(route_id, []),
            }
            for route_id, meta in sorted(feed.routes.items())
        ],
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"routes_file={output} routes={len(payload['routes'])} bytes={output.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
