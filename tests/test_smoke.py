# SPDX-License-Identifier: MIT
"""Smoke tests for package metadata, exit codes, errors, and CLI entrypoint."""

from __future__ import annotations

from click.testing import CliRunner

from ign_cli import CONTRACTS_VERIFIED_AT, __version__
from ign_cli.cli import main
from ign_cli.errors import ExitCode, IgnCliError


def test_version_and_contracts_date() -> None:
    assert __version__ == "0.1.0.dev0"
    assert CONTRACTS_VERIFIED_AT == "2026-12-17"


def test_exit_codes() -> None:
    assert ExitCode.OK == 0
    assert ExitCode.USAGE == 2
    assert ExitCode.NO_DATA == 3
    assert ExitCode.NETWORK == 4
    assert ExitCode.UPSTREAM == 5
    assert ExitCode.BLOCKED == 6
    assert ExitCode.SCHEMA_CHANGED == 7
    assert ExitCode.INTERRUPTED == 130


def test_error_serialization() -> None:
    err = IgnCliError(
        code="UPSTREAM_ERROR",
        message="El servicio rechazó la petición",
        exit_code=ExitCode.UPSTREAM,
        detail="InvalidParameterValue",
        hint="Usa formato=wkt",
        upstream={"http_status": 200, "service": "api-processes.idee.es"},
    )
    payload = err.to_error_dict()
    assert payload == {
        "error": {
            "code": "UPSTREAM_ERROR",
            "message": "El servicio rechazó la petición",
            "detail": "InvalidParameterValue",
            "hint": "Usa formato=wkt",
            "upstream": {"http_status": 200, "service": "api-processes.idee.es"},
        }
    }


def test_cli_version_and_help() -> None:
    runner = CliRunner()
    res_ver = runner.invoke(main, ["--version"])
    assert res_ver.exit_code == 0
    assert __version__ in res_ver.output
    assert CONTRACTS_VERIFIED_AT in res_ver.output

    res_help = runner.invoke(main, ["--help"])
    assert res_help.exit_code == 0
    assert "IGN, CNIG, IDEE" in res_help.output
