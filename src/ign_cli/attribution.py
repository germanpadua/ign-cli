# SPDX-License-Identifier: MIT
"""Literal CC BY 4.0 attribution strings per IGN/CNIG/SCNE product."""

from __future__ import annotations

DEFAULT_ATTRIBUTION = "CC-BY 4.0 scne.es"
SOURCE_IGN_CNIG = (
    "Instituto Geográfico Nacional (IGN) / Centro Nacional de Información Geográfica (CNIG)"
)


def pnoa_attribution(year: int | str | None = None) -> str:
    """Return literal CC BY 4.0 attribution for PNOA or historic orthoimagery."""
    if year is None:
        return "PNOA CC-BY 4.0 scne.es"
    if isinstance(year, int) or (isinstance(year, str) and year.isdigit() and len(year) == 4):
        return f"PNOA {year} CC-BY 4.0 scne.es"
    return f"{year} CC-BY 4.0 scne.es"


def dem_attribution(product: str, resolution: int | None = None) -> str:
    """Return literal CC BY 4.0 attribution for MDT/MDS WCS products."""
    prod = product.strip().lower()
    if prod == "mdt" and resolution == 25:
        return "MDT25-cob2 2015-2021 CC-BY 4.0 scne.es"
    if prod == "mdt" and resolution == 5:
        return "MDT05-cob1 2008-2015 CC-BY 4.0 scne.es"
    if prod == "mds":
        return "MDS05 2008-2015 CC-BY 4.0 scne.es"
    return DEFAULT_ATTRIBUTION


def default_attribution() -> str:
    """Return the fallback SCNE CC BY 4.0 attribution string."""
    return DEFAULT_ATTRIBUTION
