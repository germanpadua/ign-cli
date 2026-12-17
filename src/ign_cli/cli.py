# SPDX-License-Identifier: MIT
"""Root Click CLI group and global options for ign-cli."""

from __future__ import annotations

import click

from ign_cli import CONTRACTS_VERIFIED_AT, __version__


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(
    version=__version__,
    prog_name="ign",
    message=f"%(prog)s %(version)s (contracts verified {CONTRACTS_VERIFIED_AT})",
)
def main() -> None:
    """Agent-first CLI for official Spanish geospatial services (IGN, CNIG, IDEE)."""
