# SPDX-License-Identifier: MIT
"""Command discovery and a read-only MCP facade over the same Click commands."""

from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module
from io import StringIO
from typing import Any

import click

from ign_cli.commands._options import common_options
from ign_cli.config import Config
from ign_cli.errors import ExitCode, UsageError
from ign_cli.output import build_envelope, emit_success

READ_ONLY = {
    "parcel",
    "buildings",
    "elevation",
    "profile",
    "bounds",
    "search",
    "transform",
    "quakes",
    "geocode",
    "reverse",
    "landcover",
    "ortho",
    "timeline",
}
CONSTRAINTS = {
    "parcel": "Usa --ref o el par --lat y --lon.",
    "buildings": "Usa --ref, --bbox, --place o un punto --lat y --lon.",
    "landcover": "Usa --bbox o el par --lat y --lon.",
    "timeline": "Indica --place, --lat y --lon, o --bbox. --provider se puede repetir.",
    "atlas": "Indica --place, --lat y --lon, o --bbox. Requiere --out.",
    "profile": "--from LAT,LON + --to LAT,LON o --track. --distance en metros (5..5000).",
    "elevation": "--lat + --lon, --points o --bbox + --stats.",
    "ortho": "--list-providers, --list-years, --coverage + --bbox o descarga con --bbox y --out.",
    "transform": "X Y en el CRS de origen. Usa -- antes de coordenadas negativas.",
    "geocode": "--id requiere --type. --limit > 1 lista candidatos.",
}


def key(param: click.Parameter) -> str:
    return (
        next((opt for opt in param.opts if opt.startswith("--")), param.opts[0])
        .lstrip("-")
        .replace("-", "_")
    )


def schema(cmd: click.Command, remote: bool = False) -> dict[str, Any]:
    properties: dict[str, Any] = {}
    required = []
    for p in cmd.params:
        name = key(p)
        if remote and (
            (p.name or "").startswith("_opt")
            and name != "dry_run"
            or isinstance(p.type, click.Path)
            or name in {"force", "world_file"}
            or (
                cmd.name == "ortho"
                and name
                not in {"provider", "bbox", "coverage", "list_years", "list_providers", "dry_run"}
            )
        ):
            continue
        kind = {
            type(click.INT): "integer",
            type(click.FLOAT): "number",
            type(click.BOOL): "boolean",
        }.get(type(p.type), "string")
        spec: dict[str, Any] = {"type": kind}
        if isinstance(p.type, click.IntRange):
            spec = {"type": "integer", "minimum": p.type.min, "maximum": p.type.max}
        if isinstance(p.type, click.Choice):
            spec["enum"] = list(p.type.choices)
        if p.multiple:
            spec = dict(type="array", items=spec)
        if p.nargs > 1:
            spec = dict(type="array", items=spec, minItems=p.nargs, maxItems=p.nargs)
        if isinstance(p, click.Option) and p.help:
            spec["description"] = p.help
        if name == "bbox":
            spec["description"] = "minX,minY,maxX,maxY (longitud,latitud en WGS84)"
        if isinstance(p.default, (str, int, float, bool)):
            spec["default"] = p.default
        if not remote:
            spec["x-cli"] = p.opts
        properties[name] = spec
        if p.required:
            required.append(name)
    return dict(type="object", properties=properties, required=required, additionalProperties=False)


@click.command("describe")
@click.argument("command", required=False)
@common_options
def describe_cmd(config: Config, command: str | None) -> None:
    """Describe los parámetros y restricciones del CLI en JSON Schema."""
    from ign_cli.cli import main

    if command is not None and command not in main.commands:
        raise UsageError("Comando desconocido.")
    rows = [
        dict(
            name=k,
            description=v.help,
            inputSchema=schema(v),
            exit_codes={code.name: int(code) for code in ExitCode},
            constraints=CONSTRAINTS.get(k),
            mcp=k in READ_ONLY,
        )
        for k, v in sorted(main.commands.items())
        if not command or k == command
    ]
    emit_success(
        build_envelope("describe", rows, source="ign-cli", attribution="ign-cli MIT"), config.format
    )


def run_tool(name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
    from ign_cli.cli import main

    if name not in READ_ONLY:
        raise ValueError("Herramienta desconocida.")
    cmd = main.commands[name]
    allowed = schema(cmd, True)["properties"]
    if arguments.keys() - allowed.keys():
        raise ValueError("Parámetro no disponible por MCP.")
    if name == "ortho" and not any(
        arguments.get(k) for k in ("coverage", "list_years", "list_providers")
    ):
        raise ValueError("MCP solo permite consultar el catálogo de ortofotos.")
    args = ["--format", "json", "--no-cache", name]
    positional = []
    for p in cmd.params:
        k = key(p)
        if k not in arguments:
            continue
        value = arguments[k]
        if value is None:
            continue
        if p.multiple:
            if not isinstance(value, list):
                raise ValueError("Se esperaba una lista.")
            args.extend(f"{p.opts[0]}={item}" for item in value)
        elif isinstance(p, click.Argument):
            positional.append(str(value))
        elif isinstance(p, click.Option) and p.is_flag:
            if value:
                args.append(p.opts[0])
        else:
            args.append(f"{p.opts[0]}={value}")
    if positional:
        args.extend(["--", *positional])
    out, err = StringIO(), StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            main.main(args=args, prog_name="ign")
        except SystemExit as exc:
            if exc.code:
                return err.getvalue().strip(), True
    return out.getvalue().strip(), False


async def serve() -> None:
    from ign_cli.cli import main

    try:
        sdk = import_module("mcp.server")
        types = import_module("mcp.types")
        stdio = import_module("mcp.server.stdio")
    except ImportError as exc:
        raise UsageError("Instala ign-cli[mcp] para usar stdio.") from exc
    server = sdk.Server("ign-cli")

    descriptions = {
        "parcel": "Consulta la parcela estatal con ref o con lat y lon en WGS84.",
        "buildings": "Huellas públicas de edificios. Usa ref, bbox, place o lat y lon.",
        "timeline": "Indica place, lat y lon, o bbox. provider es una lista opcional.",
        "profile": "Perfil entre dos puntos LAT,LON con paso en metros entre 5 y 5000.",
        "elevation": "Usa lat y lon en grados o bbox con stats.",
        "landcover": "Cubiertas del suelo SIOSE AR / CODIIGE. Usa bbox o lat y lon en WGS84.",
        "ortho": "Solo catálogo. Elige list_providers, list_years o coverage con bbox.",
    }

    async def tools() -> list[Any]:
        return [
            types.Tool(
                name=k,
                description=descriptions.get(k, (v.short_help or v.help or "").split("\n")[0]),
                inputSchema=schema(v, True),
            )
            for k, v in main.commands.items()
            if k in READ_ONLY
        ]

    async def call(name: str, arguments: dict[str, Any]) -> Any:
        body, error = run_tool(name, arguments)
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=body)], isError=error
        )

    server.list_tools()(tools)
    server.call_tool()(call)
    async with stdio.stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


@click.command("mcp")
@common_options
def mcp_cmd(config: Config) -> None:
    """Inicia el servidor MCP de solo lectura por stdio."""
    import asyncio

    if config.dry_run:
        emit_success(
            build_envelope(
                "mcp",
                [dict(transport="stdio", tools=sorted(READ_ONLY))],
                source="ign-cli",
                attribution="ign-cli MIT",
            ),
            config.format,
        )
        return
    asyncio.run(serve())
