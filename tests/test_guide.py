from __future__ import annotations

import pytest

from fds_mcp.guide import GUIDE_TOPICS, read_guide, resolution_table


@pytest.mark.parametrize("topic", GUIDE_TOPICS)
def test_every_topic_is_shipped(topic: str) -> None:
    text = read_guide(topic)
    assert text.startswith("# ")
    assert "{" not in text


def test_resolution_table_values() -> None:
    table = resolution_table()
    # 1000 kW: D* = 0.959 m, so dx = 0.240 / 0.096 / 0.060 m for D*/dx = 4 / 10 / 16.
    assert "| 1000 | 0.96 | 0.240 | 0.096 | 0.060 |" in table


def test_unknown_topic() -> None:
    with pytest.raises(ValueError, match="choose one of"):
        read_guide("nope")
