"""MCP server for Fire Dynamics Simulator: stdio (default) or streamable HTTP."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from .config import Settings, execution_settings, package_version
from .http import TOKEN_ENV, check_token, run_http
from .tools import register_tools

WORKSPACE_ENV = "FDS_MCP_WORKSPACE"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
INSTRUCTIONS = (
    "Tools for Fire Dynamics Simulator (FDS, NIST): validate and summarise .fds input "
    "files, run FDS on them, read CHID_hrr.csv / CHID_devc.csv results and slice "
    "files. Usual order: fds_validate_input, fds_summarize_input, fds_run_simulation "
    "then fds_get_status until the run ends, then fds_read_results and fds_read_slice; "
    "fds_compare_results compares runs (mesh sensitivity, variants); "
    "fds_plot_results and fds_plot_slice show curves and slice maps as images; "
    "fds_check_tenability gives the ASET (visibility, temperature, radiant flux, "
    "FED, FEC) with the limits and assumptions used; fds_effect_distances gives "
    "thermal and toxic effect distances around an open-air fire, with a map; "
    "fds_write_report writes a study report (Markdown and charts) at the end. "
    "fds_run_simulation with target 'remote' runs on the compute server set up "
    "on this server (Slurm or SSH); status, stop and results work the same. "
    "fds_get_guide gives modelling help (topics: workflow, mesh_resolution, "
    "best_practices, common_errors, outputs, vehicle_fires, tenability). Clients without file "
    "access use fds_list_files, fds_read_input, fds_write_input and fds_edit_input to "
    "create and change input files; fds_build_case writes a room fire case from a "
    "description (a burner, burning cars of combustion or electric kind, or both) "
    "and fds_create_variant derives a variant (changed parameters, finer mesh). "
    "Relative paths are resolved against the server workspace."
)


def build_server(settings: Settings | None = None) -> MCPServer:
    """Create the MCP server with every tool registered."""
    mcp = MCPServer(
        "fds",
        version=package_version(),
        instructions=INSTRUCTIONS,
        log_level="WARNING",
    )
    register_tools(mcp, settings or Settings())
    return mcp


def _env_settings() -> Settings:
    value = os.environ.get(WORKSPACE_ENV)
    return execution_settings(Path(value) if value else None)


# Module-level server for `mcp dev src/fds_mcp/server.py` (MCP Inspector).
mcp = build_server(_env_settings())


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Command-line options."""
    parser = argparse.ArgumentParser(
        prog="fds-mcp-server",
        description="MCP server for Fire Dynamics Simulator (FDS). Default transport: stdio.",
    )
    parser.add_argument(
        "--http",
        action="store_true",
        help=f"serve streamable HTTP on /mcp (token in {TOKEN_ENV})",
    )
    parser.add_argument(
        "--host", default="127.0.0.1", help="HTTP bind address (default 127.0.0.1)"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="HTTP port (default 8000)"
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        default=None,
        help=f"only files inside this folder are accessible (env {WORKSPACE_ENV}); "
        "HTTP default: current folder; stdio default: no restriction",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {package_version()}"
    )
    return parser.parse_args(argv)


def resolve_workspace(args: argparse.Namespace) -> Path | None:
    """Workspace from the option, else the environment; mandatory (cwd) for HTTP."""
    workspace: Path | None = args.workspace
    if workspace is None and os.environ.get(WORKSPACE_ENV):
        workspace = Path(os.environ[WORKSPACE_ENV])
    if workspace is None and args.http:
        workspace = Path.cwd()
    if workspace is not None and not workspace.expanduser().is_dir():
        raise ValueError(f"workspace folder not found: {workspace}")
    return workspace


def main(argv: list[str] | None = None) -> None:
    """Console-script entry point."""
    args = parse_args(argv)
    try:
        settings = execution_settings(resolve_workspace(args))
        token = check_token(os.environ.get(TOKEN_ENV)) if args.http else ""
    except ValueError as error:
        sys.exit(f"fds-mcp-server: {error}")
    server = build_server(settings)
    if not args.http:
        server.run("stdio")
        return
    # stderr only: stdout belongs to the protocol in stdio mode, keep the habit.
    print(
        f"fds-mcp-server: http://{args.host}:{args.port}/mcp, workspace {settings.workspace}",
        file=sys.stderr,
    )
    if args.host not in LOCAL_HOSTS:
        print(
            "fds-mcp-server: warning: listening beyond this machine; use HTTPS (reverse proxy) on a network.",
            file=sys.stderr,
        )
    run_http(
        server, token, args.host, args.port
    )  # pragma: no cover - blocking server loop


if __name__ == "__main__":
    main()
