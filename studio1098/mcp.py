"""Optional local MCP server. The catalog is selected at startup, never by a tool."""

import argparse
import base64
import json
from pathlib import Path

from batch import lookup, prepare
from compile1098 import build
from things1098 import Catalog
from studio1098.exchange import describe, extract, convert
from studio1098.preview import animation, select, save_preview


def inside(root, name, suffix=None):
    path = Path(name)
    if not name or path.anchor or ".." in path.parts or ":" in name:
        raise ValueError("Use caminho relativo no workspace")
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root) or resolved == root:
        raise ValueError("Caminho externo ao workspace")
    if suffix and resolved.suffix.lower() != suffix:
        raise ValueError(f"Extensão esperada: {suffix}")
    return resolved


def create_server(client, workspace):
    from mcp.server import MCPServer
    from mcp.types import CallToolResult, TextContent, ImageContent

    root = workspace.resolve()
    root.mkdir(parents=True, exist_ok=True)
    catalog = Catalog(client)
    server = MCPServer(
        "Sprite Builder",
        instructions="Use relative workspace paths. Review the planned IDs before building into a fresh directory.",
    )

    from functools import wraps
    from mcp.server.mcpserver.exceptions import ToolError

    def expected_errors(fn):
        @wraps(fn)
        def run(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except (OSError, ValueError) as error:
                raise ToolError(str(error)) from error

        return run

    def entries(batch):
        path = inside(root, batch, ".json")
        rows = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(rows, list):
            raise ValueError("Lote inválido")
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("png"), str):
                raise ValueError("PNG ausente")
            png = inside(path.parent, row["png"], ".png")
            row["png"] = str(png)
        return prepare(catalog, rows, root)

    @server.tool()
    @expected_errors
    def inspect_catalog(kind: str = "", number: int = 0) -> dict:
        """List highest IDs or describe one outfit, effect or missile."""
        if not kind:
            return dict(**catalog.last, sprites=catalog.count)
        return describe(catalog, lookup(catalog, kind, number))

    @server.tool()
    @expected_errors
    def extract_dataset(kind: str, ids: list[int], output: str) -> dict:
        """Export selected sheets, labeled frames and a batch into a new directory."""
        return extract(catalog, kind, ids, inside(root, output))

    @server.tool()
    @expected_errors
    def import_pixellasso(
        recipe: str, output: str, name: str = "outfit", idle: int = 0, ms: int = 100
    ) -> dict:
        """Convert an OT recipe with adjacent PNG into a new reviewable batch."""
        path = inside(root, recipe, ".json")
        inside(root, str(path.with_suffix(".png").relative_to(root)), ".png")
        return convert(catalog, path, inside(root, output), name, idle, ms)

    @server.tool()
    @expected_errors
    def validate_batch(batch: str) -> dict:
        """Inspect planned IDs and dimensions without writing files."""
        return {
            e.name: dict(kind=e.kind, id=e.number, size=e.image.size)
            for e in entries(batch)
        }

    @server.tool()
    @expected_errors
    def preview(
        batch: str,
        name: str,
        output: str,
        direction: str = "s",
        group: int = 0,
        distance: int = 5,
        layer: int = 0,
    ) -> CallToolResult:
        """Save APNG as a new .png and return a still image plus timing."""
        path = inside(root, output, ".png")
        frames, times = animation(
            catalog, select(entries(batch), name), group, direction, distance, layer
        )
        save_preview(path, frames, times)
        import io

        buffer = io.BytesIO()
        frames[0].save(buffer, format="PNG")
        report = dict(file=output, frames=len(times), ms=sum(times))
        return CallToolResult(
            content=[
                TextContent(type="text", text=json.dumps(report)),
                ImageContent(
                    type="image",
                    mime_type="image/png",
                    data=base64.b64encode(buffer.getvalue()).decode("ascii"),
                ),
            ],
            structured_content=report,
        )

    @server.tool()
    @expected_errors
    def build_batch(batch: str, output: str) -> dict:
        """Compile a verified DAT/SPR copy and Lua IDs in a new directory."""
        planned = entries(batch)
        build(catalog, planned, inside(root, output))
        return dict(output=output, ids={e.name: e.number for e in planned})

    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--client", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    try:
        server = create_server(args.client, args.workspace)
    except ImportError:
        parser.error("Instale spritebuilder[mcp]")
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
