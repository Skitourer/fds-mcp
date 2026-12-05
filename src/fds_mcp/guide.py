"""Domain help for FDS users, served by the fds_get_guide tool (and as resources)."""

from __future__ import annotations

from importlib import resources
from typing import Literal, get_args

from .fires import RESOLUTION_THRESHOLDS, characteristic_diameter

GuideTopic = Literal[
    "workflow",
    "mesh_resolution",
    "best_practices",
    "common_errors",
    "outputs",
    "vehicle_fires",
    "tenability",
]
GUIDE_TOPICS: tuple[str, ...] = get_args(GuideTopic)

TABLE_HRR_KW = (50, 100, 250, 500, 1000, 2000, 5000, 10000)


def resolution_table() -> str:
    """Markdown table: D* and the cell size giving D*/dx = 4, 10 and 16."""
    header = (
        "| HRR (kW) | D* (m) | "
        + " | ".join(f"dx for D*/dx={int(t)} (m)" for t in RESOLUTION_THRESHOLDS)
        + " |"
    )
    rule = "|" + "---|" * (2 + len(RESOLUTION_THRESHOLDS))
    rows: list[str] = []
    for hrr in TABLE_HRR_KW:
        d_star = characteristic_diameter(hrr)
        cells = " | ".join(
            f"{d_star / threshold:.3f}" for threshold in RESOLUTION_THRESHOLDS
        )
        rows.append(f"| {hrr} | {d_star:.2f} | {cells} |")
    return "\n".join([header, rule, *rows])


def read_guide(topic: str) -> str:
    """Markdown text of one guide topic."""
    if topic not in GUIDE_TOPICS:
        raise ValueError(
            f"unknown guide topic '{topic}'; choose one of: {', '.join(GUIDE_TOPICS)}"
        )
    text = (
        resources.files("fds_mcp").joinpath(f"data/guide/{topic}.md").read_text("utf-8")
    )
    return text.replace("{resolution_table}", resolution_table())
