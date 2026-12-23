"""Local, non-overwriting exchanges with PixelLasso and dataset consumers."""

from contextlib import contextmanager
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from batch import prepare, Entry, lookup
from studio1098.preview import texture
from studio1098.author import integer

DIRECTIONS = ["north", "east", "south", "west"]


@contextmanager
def staging(output):
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Destino ocupado: {output}")
    with TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / "result"
        stage.mkdir()
        yield stage
        stage.rename(output)


def write_json(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def convert(catalog, recipe, output, name="outfit", idle=0, ms=100):
    if recipe.suffix.lower() != ".json":
        raise ValueError("Escolha a receita JSON")
    data = json.loads(recipe.read_text(encoding="utf-8-sig"))
    try:
        if (
            data["schema_version"] != 1
            or data["profile"]["id"] != "ot"
            or data["config"]["profile"] != "ot"
            or data["validation"]["ok"] is not True
        ):
            raise ValueError("Requer receita v1 do perfil ot com validação aprovada")
        sheet = data["config"]["sheet"]
        directions = sheet["directions"]
        mask = sheet["include_mask"]
        cell = integer(sheet["cell"], 32, 256, "cell")
        frames = integer(sheet["anim_frames"], 1, 64, "anim_frames")
    except (KeyError, TypeError) as exc:
        raise ValueError("Receita PixelLasso incompleta") from exc
    if (
        cell % 32
        or type(mask) is not bool
        or not isinstance(directions, list)
        or len(directions) != 4
        or not all(d in directions for d in DIRECTIONS)
    ):
        raise ValueError("Use quatro direções OT distintas e células múltiplas de 32")
    integer(idle, 0, frames - 1, "idle")
    integer(ms, 1, 60000, "ms")
    width = cell * (2 if mask else 1)
    with Image.open(recipe.with_suffix(".png"), formats=["PNG"]) as src:
        if (
            src.mode != "RGBA"
            or src.size != (width * 4, cell * frames)
            or src.n_frames != 1
        ):
            raise ValueError("PNG divergente da receita")
        image = Image.new("RGBA", src.size)
        for i, direction in enumerate(DIRECTIONS):
            left = directions.index(direction) * width
            for f in range(frames):
                if not src.crop(
                    (left, f * cell, left + cell, (f + 1) * cell)
                ).getbbox():
                    raise ValueError(f"Base vazia em {direction}, fase {f}")
            image.paste(src.crop((left, 0, left + width, src.height)), (i * width, 0))
    counts = [idle, frames - idle] if idle else [frames]
    layout = dict(
        width=cell // 32,
        height=cell // 32,
        layers=width // cell,
        groups=[{"frames": n} for n in counts],
    )
    row = dict(name=name, kind="outfit", png="outfit.png", layout=layout)
    times = [ms] * sum(n for n in counts if n > 1)
    if times:
        row["ms"] = times
    with staging(output) as stage:
        image.save(stage / "outfit.png")
        entry = prepare(catalog, [row], stage)[0]
        shapes = [g.shape for g in entry.template.groups]
        matches = [
            number
            for (kind, number), obj in catalog.objects.items()
            if kind == "outfit" and [g.shape for g in obj.groups] == shapes
        ]
        report = dict(
            source_order=directions,
            target_order=DIRECTIONS,
            matching_templates=matches,
            review_required=True,
            procedural=data.get("backend") == "mock",
        )
        write_json(stage / "batch.json", [row])
        write_json(stage / "conversion.json", report)
    return report


def describe(catalog, obj):
    groups = []
    for g in obj.groups:
        info = dict(
            zip(("width", "height", "layers", "x", "y", "z", "frames"), g.shape)
        )
        if g.timing:
            mode, loops, start = struct.unpack_from("<Bib", catalog.dat, g.timing - 6)
            info.update({"async": mode == 0, "loops": loops, "start": start})
            info["ms"] = [
                struct.unpack_from("<II", catalog.dat, g.timing + i * 8)
                for i in range(g.shape[-1])
            ]
        groups.append(info)
    return {"size": obj.layout()[0], "groups": groups}


def extract(catalog, kind, ids, output):
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Escolha IDs distintos")
    objects = [(i, lookup(catalog, kind, i)) for i in ids]
    records = []
    batch = []
    total = 0
    with staging(output) as stage:
        with (stage / "frames.jsonl").open("x", encoding="utf-8") as labels:
            for number, obj in objects:
                name = f"{kind}_{number}"
                folder = stage / name
                folder.mkdir()
                image = catalog.render(obj)
                image.save(folder / "sheet.png")
                entry = Entry(name, kind, number, obj, image, None)
                record = dict(
                    kind=kind,
                    id=number,
                    sheet=f"{name}/sheet.png",
                    **describe(catalog, obj),
                )
                records.append(record)
                if image.getbbox():
                    batch.append(
                        dict(name=name, kind=kind, template=number, png=record["sheet"])
                    )
                for gi, g in enumerate(obj.groups):
                    w, h, layers, nx, ny, nz, frames = g.shape
                    for index in range(len(g.ids) // (w * h)):
                        rest, layer = divmod(index, layers)
                        rest, x = divmod(rest, nx)
                        rest, y = divmod(rest, ny)
                        phase, z = divmod(rest, nz)
                        tile = texture(entry, gi, phase, x, y, z, layer)
                        if not tile.getbbox():
                            continue
                        filename = f"g{gi}_{index:04}.png"
                        tile.save(folder / filename)
                        item = dict(
                            file=f"{name}/{filename}",
                            kind=kind,
                            id=number,
                            group=gi,
                            phase=phase,
                            x=x,
                            y=y,
                            z=z,
                            layer=layer,
                        )
                        if kind == "outfit" and nx == 4:
                            item.update(direction=DIRECTIONS[x], mask=layer == 1)
                        if kind == "missile" and (nx, ny) == (3, 3):
                            item["direction"] = "nw n ne w center e sw s se".split()[
                                y * 3 + x
                            ]
                        labels.write(json.dumps(item) + "\n")
                        total += 1
        write_json(
            stage / "manifest.json",
            dict(schema_version=1, objects=records, frames=total),
        )
        if batch:
            write_json(stage / "batch.json", batch)
    return dict(objects=len(records), frames=total)
