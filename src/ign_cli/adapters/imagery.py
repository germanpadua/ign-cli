# SPDX-License-Identifier: MIT
"""Fixed WMS endpoints and regional imagery conventions."""

import json
from dataclasses import dataclass, field
from importlib.resources import files
from urllib.parse import urlsplit

from ign_cli.adapters.maps import WMS_PNOA_HISTORICO_URL, WMS_PNOA_MA_URL, resolve_historic_layer
from ign_cli.errors import UsageError


@dataclass(frozen=True)
class Provider:
    url: str
    credit: str
    prefixes: tuple[str, ...] = ()
    default_layer: str | None = None

    verified: str = ""
    series: dict[str, tuple[str, str, tuple[float, float, float, float]]] = field(
        default_factory=dict
    )

    @property
    def host(self) -> str:
        return urlsplit(self.url).netloc

    def resolve(self, layer: str | None) -> tuple[str, str]:
        if self.series:
            if layer not in self.series or layer is None:
                raise UsageError("Indica un año disponible en --list-years con --year.")
            url, series_name, _ = self.series[layer]
            return url, series_name
        if self.url == WMS_PNOA_HISTORICO_URL:
            if not layer:
                return WMS_PNOA_MA_URL, "OI.OrthoimageCoverage"
            return self.url, resolve_historic_layer(layer)
        name = layer or self.default_layer
        if (
            not name
            or (self.prefixes and not name.lower().startswith(self.prefixes))
            or name.lower().endswith("_quickbird")
            or "," in name
        ):
            raise UsageError("Indica el identificador de capa de --list-years con --year.")
        return self.url, name


def _load() -> tuple[dict[str, Provider], dict[str, tuple[str, ...]], dict[str, dict[int, int]]]:
    registry = json.loads(files(__package__).joinpath("providers.json").read_text(encoding="utf-8"))
    providers = {}
    for name, item in registry["providers"].items():
        url = item["url"]
        if not url.startswith("https://") or not item["credit"].strip():
            raise ValueError(f"Invalid provider: {name}")
        providers[name] = Provider(
            url,
            item["credit"],
            tuple(item["prefixes"]),
            item["default_layer"],
            item["verified"],
            {
                y: (url + f["path"], f["layer"], tuple(f["extent"]))
                for y, f in item["series"].items()
            },
        )
    return (
        providers,
        {k: tuple(v) for k, v in registry["regions"].items()},
        {k: {int(y): last for y, last in v.items()} for k, v in registry["campaign_ends"].items()},
    )


PROVIDERS, REGIONS, LAST_YEAR = _load()
