# SPDX-License-Identifier: MIT
"""Shared pytest configuration for ign-cli."""

from __future__ import annotations

import os

import pytest


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip @pytest.mark.live tests unless IGN_CLI_LIVE=1 is set."""
    if os.environ.get("IGN_CLI_LIVE") == "1":
        return
    skip_live = pytest.mark.skip(reason="Live tests require IGN_CLI_LIVE=1")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)
