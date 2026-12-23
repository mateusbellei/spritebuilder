"""Local, non-overwriting exchanges with PixelLasso and dataset consumers."""

from contextlib import contextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from batch import prepare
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
