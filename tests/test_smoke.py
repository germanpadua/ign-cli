# SPDX-License-Identifier: MIT
"""Smoke tests for package metadata, exit codes, errors, and CLI entrypoint."""

from __future__ import annotations

import json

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


def test_cli_version_help_and_invalid_global_option() -> None:
    runner = CliRunner()
    res_ver = runner.invoke(main, ["--version"])
    assert res_ver.exit_code == 0
    assert __version__ in res_ver.output
    assert CONTRACTS_VERIFIED_AT in res_ver.output

    res_help = runner.invoke(main, ["--help"])
    assert res_help.exit_code == 0
    assert "IGN, CNIG, IDEE" in res_help.output

    res_no_args = runner.invoke(main, [])
    assert res_no_args.exit_code == 0
    assert "IGN, CNIG, IDEE" in res_no_args.output
    assert res_no_args.stderr == ""

    # Verify global option validation emits JSON error on stderr and exit code 2
    @main.command("_ping_test")
    def _ping_test() -> None:
        pass

    try:
        res_bad = runner.invoke(main, ["--crs", "INVALID", "_ping_test"])
        assert res_bad.exit_code == 2
        assert res_bad.stdout == ""
        err_payload = json.loads(res_bad.stderr)
        assert err_payload["error"]["code"] == "USAGE"
    finally:
        main.commands.pop("_ping_test", None)

    @main.command("_boom_test")
    def _boom_test() -> None:
        raise RuntimeError("boom")

    try:
        res_boom = runner.invoke(main, ["_boom_test"])
        assert res_boom.exit_code == 1
        assert res_boom.stdout == ""
        boom_payload = json.loads(res_boom.stderr)
        assert boom_payload["error"]["code"] == "INTERNAL"
        assert "RuntimeError: boom" in boom_payload["error"]["detail"]
    finally:
        main.commands.pop("_boom_test", None)
