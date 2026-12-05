"""fds_get_guide tool, also published as fds://guide/{topic} resources (optional)."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from ..guide import GUIDE_TOPICS, GuideTopic, read_guide
from .common import READ_ONLY, tool


def register_guide(mcp: MCPServer) -> None:
    """Register fds_get_guide and the matching resources."""

    @tool(mcp, title="FDS modelling guide", annotations=READ_ONLY)
    def fds_get_guide(topic: GuideTopic = "workflow") -> dict[str, object]:
        """Get practical help on FDS modelling, as Markdown text.

        Args:
            topic: "workflow" (how to use these tools, in which order),
                "mesh_resolution" (D*/dx, cell size for a given fire),
                "best_practices" (set-up checklist), "common_errors" (FDS
                error messages, causes and fixes), "outputs" (FDS output files) or
                "vehicle_fires" (car fire curve, HF from batteries, sources and
                limits) or "tenability" (ASET criteria, default limits and their
                sources, FED/FEC formulas, assumptions).

        Returns:
            `topic`, `content` (Markdown) and `other_topics`.
        """
        return {
            "topic": topic,
            "content": read_guide(topic),
            "other_topics": [name for name in GUIDE_TOPICS if name != topic],
        }

    for topic in GUIDE_TOPICS:
        _register_resource(mcp, topic)


def _register_resource(mcp: MCPServer, topic: str) -> None:
    @mcp.resource(
        f"fds://guide/{topic}",
        name=f"fds-guide-{topic}",
        title=f"FDS guide: {topic.replace('_', ' ')}",
        mime_type="text/markdown",
    )
    def guide_resource() -> str:
        return read_guide(topic)
