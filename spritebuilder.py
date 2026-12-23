import argparse
from studio1098.exchange import convert
from studio1098.preview import animation, save_preview, select, VECTORS
import json
import struct
from pathlib import Path

from compile1098 import build
from batch import lookup, plan, scan
from things1098 import Catalog, KINDS


def describe(catalog, obj):
    groups = []
    for g in obj.groups:
        info = dict(
            zip(("width", "height", "layers", "x", "y", "z", "frames"), g.shape)
        )
        if g.timing:
            info["ms"] = [
                struct.unpack_from("<II", catalog.dat, g.timing + i * 8)
                for i in range(g.shape[-1])
            ]
        groups.append(info)
    return {"size": obj.layout()[0], "groups": groups}


def main():
    parser = argparse.ArgumentParser(prog="spritebuilder")
    parser.add_argument(
        "client", type=Path, help="Pasta com Tibia.otfi, Tibia.dat e Tibia.spr"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("info", help="Listar últimos IDs")
    export = commands.add_parser("export", help="Exportar modelo PNG e mostrar grupos")
    export.add_argument("kind", choices=KINDS[1:])
    export.add_argument("number", type=int)
    export.add_argument("png", type=Path)
    discover = commands.add_parser("scan", help="Propor lote por nome e dimensões")
    discover.add_argument("folder", type=Path)
    discover.add_argument("output", type=Path)
    check = commands.add_parser("check", help="Validar lote e prever IDs sem gravar")
    check.add_argument("batch", type=Path)
    compile_cmd = commands.add_parser(
        "build", help="Compilar e conferir lote em pasta nova"
    )
    compile_cmd.add_argument("batch", type=Path)
    compile_cmd.add_argument("output", type=Path)
    preview = commands.add_parser("preview", help="Gerar PNG animado ou simular voo")
    preview.add_argument("batch", type=Path)
    preview.add_argument("name")
    preview.add_argument("output", type=Path)
    preview.add_argument("--direction", choices=VECTORS, default="s")
    for key in ("distance", "group", "layer", "addon", "mount", "pattern"):
        preview.add_argument(
            "--" + key, type=int, default=5 if key == "distance" else 0
        )
    pl = commands.add_parser(
        "pixellasso", help="Importar receita OT e reordenar direções"
    )
    pl.add_argument("recipe", type=Path)
    pl.add_argument("output", type=Path)
    pl.add_argument("--name", default="outfit")
    pl.add_argument("--idle", type=int, default=0)
    pl.add_argument("--ms", type=int, default=100)
    args = parser.parse_args()
    try:
        catalog = Catalog(args.client)
        if args.command == "info":
            result = {**catalog.last, "sprites": catalog.count}
        elif args.command == "pixellasso":
            result = convert(
                catalog, args.recipe, args.output, args.name, args.idle, args.ms
            )
        elif args.command == "scan":
            result = scan(catalog, args.folder, args.output)
        elif args.command == "export":
            obj = lookup(catalog, args.kind, args.number)
            image = catalog.render(obj)
            with args.png.open("xb") as out:
                image.save(out, format="PNG")
            result = describe(catalog, obj)
        else:
            entries = plan(catalog, args.batch)
            if args.command == "build":
                build(catalog, entries, args.output)
            if args.command == "preview":
                frames, times = animation(
                    catalog,
                    select(entries, args.name),
                    args.group,
                    args.direction,
                    args.distance,
                    args.layer,
                    args.addon,
                    args.mount,
                    args.pattern,
                )
                save_preview(args.output, frames, times)
                print(json.dumps(dict(frames=len(frames), duration_ms=sum(times))))
                return
            result = {e.name: {"kind": e.kind, "id": e.number} for e in entries}
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, struct.error, IndexError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
