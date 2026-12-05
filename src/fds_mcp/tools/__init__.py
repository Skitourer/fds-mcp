"""MCP tool registration: every tool is prefixed ``fds_`` and works with any MCP client."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from ..config import Settings
from ..remoterunner import RemoteRunner, SshCluster
from ..runner import JobManager
from .builder import register_builder_tools
from .comparison import register_comparison_tools
from .effects import register_effect_tools
from .files import register_file_tools
from .guide import register_guide
from .inputs import register_input_tools
from .paths import PathPolicy
from .plots import register_plot_tools
from .report import register_report_tools
from .results import register_result_tools
from .simulation import register_simulation_tools
from .slices import register_slice_tools
from .tenability import register_tenability_tools
from .variants import register_variant_tools


def register_tools(mcp: MCPServer, settings: Settings) -> None:
    """Register every tool (and the guide resources) on the server."""
    paths = PathPolicy(settings)
    manager = JobManager(
        settings.fds_command,
        settings.mpiexec_command,
        settings.max_jobs,
        settings.workspace,
    )
    register_input_tools(mcp, paths)
    register_file_tools(mcp, paths, manager)
    register_builder_tools(mcp, paths, manager)
    register_variant_tools(mcp, paths, manager)
    register_result_tools(mcp, paths)
    register_comparison_tools(mcp, paths)
    register_slice_tools(mcp, paths)
    register_plot_tools(mcp, paths)
    register_tenability_tools(mcp, paths)
    register_effect_tools(mcp, paths)
    register_report_tools(mcp, paths)
    remote = (
        RemoteRunner(settings.remote, SshCluster(settings.remote))
        if settings.remote is not None
        else None
    )
    register_simulation_tools(mcp, paths, manager, remote)
    register_guide(mcp)
