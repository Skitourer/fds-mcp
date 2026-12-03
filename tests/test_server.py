"""Command line: transports, workspace and token handling."""

from __future__ import annotations

from pathlib import Path

import pytest

from fds_mcp import server as server_module
from fds_mcp.server import main, parse_args, resolve_workspace


def test_defaults_to_stdio_without_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FDS_MCP_WORKSPACE", raising=False)
    args = parse_args([])
    assert args.http is False
    assert resolve_workspace(args) is None


def test_http_defaults_workspace_to_current_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("FDS_MCP_WORKSPACE", raising=False)
    monkeypatch.chdir(tmp_path)
    assert resolve_workspace(parse_args(["--http"])) == tmp_path


def test_workspace_from_environment_and_missing_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FDS_MCP_WORKSPACE", str(tmp_path))
    assert resolve_workspace(parse_args([])) == tmp_path
    with pytest.raises(ValueError, match="workspace folder not found"):
        resolve_workspace(parse_args(["--workspace", str(tmp_path / "absent")]))


def test_http_without_token_exits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("FDS_MCP_TOKEN", raising=False)
    with pytest.raises(SystemExit, match="FDS_MCP_TOKEN"):
        main(["--http", "--workspace", str(tmp_path)])


def test_main_starts_the_selected_transport(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    started: list[str] = []

    def fake_run(self: object, transport: str) -> None:
        started.append(transport)

    def fake_run_http(server: object, token: str) -> None:
        started.append(f"http:{token}")

    monkeypatch.setattr(server_module.FastMCP, "run", fake_run)
    monkeypatch.setattr(server_module, "run_http", fake_run_http)
    main(["--workspace", str(tmp_path)])
    monkeypatch.setenv("FDS_MCP_TOKEN", "x" * 20)
    main(["--http", "--host", "0.0.0.0", "--workspace", str(tmp_path)])  # noqa: S104 - not bound, run_http is mocked
    assert started == ["stdio", "http:" + "x" * 20]


def test_version_option(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        parse_args(["--version"])
    assert capsys.readouterr().out.startswith("fds-mcp ")
