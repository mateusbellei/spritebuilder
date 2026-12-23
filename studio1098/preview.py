"""Pixel-accurate sheet crops and timed APNG previews."""

from math import hypot, sqrt
from struct import unpack_from

from PIL import Image

from studio1098.author import integer

VECTORS = {
    "n": (0, -1),
    "ne": (1, -1),
    "e": (1, 0),
    "se": (1, 1),
    "s": (0, 1),
    "sw": (-1, 1),
    "w": (-1, 0),
    "nw": (-1, -1),
}
CARDINAL = ("n", "e", "s", "w")


def texture(entry, group, phase, x=0, y=0, z=0, layer=0):
    groups = entry.template.groups
    g = groups[integer(group, 0, len(groups) - 1, "group")]
    w, h, layers, nx, ny, nz, frames = g.shape
    index = integer(phase, 0, frames - 1, "phase")
    for key, value, limit in zip(
        ("mount", "addon", "direction", "layer"), (z, y, x, layer), (nz, ny, nx, layers)
    ):
        index = index * limit + integer(value, 0, limit - 1, key)
    cols = layers * nx * nz
    row, col = divmod(index, cols)
    row += sum(prev.shape[4] * prev.shape[6] for prev in groups[:group])
    left = 32 * col * max(t.shape[0] for t in groups)
    top = 32 * row * max(t.shape[1] for t in groups)
    return entry.image.crop((left, top, left + w * 32, top + h * 32))


def animation(
    catalog,
    entry,
    group=0,
    direction="s",
    distance=5,
    layer=0,
    addon=0,
    mount=0,
    pattern=0,
):
    groups = entry.template.groups
    g = groups[integer(group, 0, len(groups) - 1, "group")]
    if direction not in VECTORS:
        raise ValueError("Direção inválida")
    if entry.kind == "missile":
        dx, dy = VECTORS[direction]
        tile = texture(entry, 0, 0, dx + 1, dy + 1)
        steps = integer(distance, 1, 20, "distance")
        vx, vy = steps * dx, steps * dy
        duration = round(150 * sqrt(hypot(vx, vy)))
        count = max(2, round(duration / 25))
        size = tile.width + abs(vx) * 32, tile.height + abs(vy) * 32
        if size[0] * size[1] * count > 32_000_000:
            raise ValueError("Trajetória muito grande")
        frames = []
        for i in range(count):
            canvas = Image.new("RGBA", size)

            def coord(delta):
                return round(32 * (max(0, -delta) + delta * i / (count - 1)))

            canvas.paste(tile, (coord(vx), coord(vy)))
            frames.append(canvas)
        return frames, [
            round((i + 1) * duration / count) - round(i * duration / count)
            for i in range(count)
        ]
    if entry.kind == "outfit":
        if direction not in CARDINAL:
            raise ValueError("Outfit usa n, e, s ou w")
        pattern = CARDINAL.index(direction)
    n = g.shape[-1]
    if g.shape[0] * g.shape[1] * 1024 * n > 32_000_000:
        raise ValueError("Animação muito grande")
    frames = [texture(entry, group, i, pattern, addon, mount, layer) for i in range(n)]
    if n == 1:
        return frames, [1000]
    data = entry.record or catalog.dat
    offset = sum(t.shape[-1] for t in groups[:group] if t.timing)
    times = (
        entry.times[offset : offset + n]
        if entry.times
        else [
            max(1, round(sum(unpack_from("<II", data, g.timing + i * 8)) / 2))
            for i in range(n)
        ]
    )
    _, loops, start = unpack_from("<Bib", data, g.timing - 6)
    order = list(range(n))
    if loops < 0:
        order += order[-2:0:-1]
    start = max(0, start)
    order = order[start:] + order[:start]
    return [frames[i] for i in order], [times[i] for i in order]


def save_preview(path, frames, times):
    if path.suffix.lower() not in (".png", ".apng"):
        raise ValueError("Use .png ou .apng")
    with path.open("xb") as stream:
        frames[0].save(
            stream,
            format="PNG",
            save_all=True,
            append_images=frames[1:],
            duration=times,
            loop=0,
            blend=0,
            disposal=0,
        )


def select(entries, name):
    for entry in entries:
        if entry.name == name:
            return entry
    raise ValueError(f"Nome ausente no lote: {name}")
