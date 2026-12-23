"""Extended DAT/SPR with RGBA, durations and frame groups."""

from dataclasses import dataclass
from math import prod
from struct import unpack_from

from PIL import Image

KINDS = ("item", "outfit", "effect", "missile")
PAYLOAD = {0: 2, 8: 2, 9: 2, 22: 4, 25: 4, 26: 2, 29: 2, 30: 2, 33: 2, 35: 2}


@dataclass
class Group:
    shape: tuple
    timing: int | None
    offset: int
    ids: tuple


@dataclass
class Object:
    start: int
    end: int
    groups: list

    def layout(self):
        # Object Builder stacks groups vertically, with a shared cell size.
        w = max(g.shape[0] for g in self.groups)
        h = max(g.shape[1] for g in self.groups)
        cols = max(g.shape[2] * g.shape[3] * g.shape[5] for g in self.groups)
        rows = 0
        cells = []
        for g in self.groups:
            a, b, layers, x, y, z, f = g.shape
            for i in range(len(g.ids)):
                texture, tile = divmod(i, a * b)
                row, col = divmod(texture, layers * x * z)
                dy, dx = divmod(tile, a)
                cells.append(
                    (32 * (col * w + a - 1 - dx), 32 * ((row + rows) * h + b - 1 - dy))
                )
            rows += y * f
        return (cols * w * 32, rows * h * 32), cells


class Catalog:
    def __init__(self, folder):
        self.folder = folder
        config = (folder / "Tibia.otfi").read_text(encoding="utf-8-sig")
        fields = dict(
            line.strip().split(": ", 1) for line in config.splitlines() if ": " in line
        )
        for key, expected in {
            "extended": "true",
            "transparency": "true",
            "frame-durations": "true",
            "frame-groups": "true",
            "sprite-size": "32",
            "metadata-file": "Tibia.dat",
            "sprites-file": "Tibia.spr",
        }.items():
            if fields.get(key) != expected:
                raise ValueError(f"OTFI incompatível: {key}")
        self.dat = (folder / "Tibia.dat").read_bytes()
        with (folder / "Tibia.spr").open("rb") as stream:
            self.signature, self.count = unpack_from("<II", stream.read(8))
            length = stream.seek(0, 2)
            if 8 + self.count * 4 > length:
                raise ValueError("Tabela SPR truncada")
            stream.seek(8)
            self.addresses = unpack_from(f"<{self.count}I", stream.read(4 * self.count))
            if any(
                p and not 8 + 4 * self.count <= p <= length - 5 for p in self.addresses
            ):
                raise ValueError("Endereço SPR inválido")
        self.last = dict(zip(KINDS, unpack_from("<4H", self.dat, 4)))
        self.objects, self.ends = {}, {}
        pos = 12
        for kind in KINDS:
            for number in range(100 if kind == "item" else 1, self.last[kind] + 1):
                obj = self.parse(kind, pos)
                self.objects[kind, number] = obj
                pos = obj.end
            self.ends[kind] = pos
        if pos != len(self.dat):
            raise ValueError(f"DAT não consumido: {pos}/{len(self.dat)}")

    def parse(self, kind, pos):
        data, start = self.dat, pos
        while data[pos] != 255:
            flag = data[pos]
            if flag > 38 and flag != 254:
                raise ValueError(f"Atributo DAT {flag} desconhecido em {pos}")
            pos += 1
            pos += (
                12 + unpack_from("<H", data, pos + 6)[0]
                if flag == 34
                else PAYLOAD.get(flag, 0)
            )
        pos += 1
        outfit = kind == "outfit"
        count = data[pos] if outfit else 1
        pos += int(outfit)
        if count not in (1, 2):
            raise ValueError(f"Grupos inválidos em {pos}")
        groups = []
        for _ in range(count):
            pos += int(outfit)
            w, h = data[pos : pos + 2]
            pos += 2 + int(w * h > 1)
            shape = (w, h, *data[pos : pos + 5])
            pos += 5
            n = prod(shape)
            if not 0 < n <= 65536:
                raise ValueError(f"Dimensões inválidas em {pos}: {shape}")
            timing = None
            if shape[-1] > 1:
                timing = pos + 6
                pos = timing + shape[-1] * 8
            ids = unpack_from(f"<{n}I", data, pos)
            if max(ids) > self.count:
                raise ValueError(f"ID SPR inválido em {pos}")
            groups.append(Group(shape, timing, pos, ids))
            pos += 4 * n
        return Object(start, pos, groups)

    def render(self, obj):
        size, cells = obj.layout()
        if prod(size) > 64_000_000:
            raise ValueError("Folha muito grande")
        image = Image.new("RGBA", size)
        with (self.folder / "Tibia.spr").open("rb") as stream:
            for sid, xy in zip(
                (i for g in obj.groups for i in g.ids), cells, strict=True
            ):
                if sid and (address := self.addresses[sid - 1]):
                    stream.seek(address + 3)
                    (length,) = unpack_from("<H", stream.read(2))
                    block = stream.read(length)
                    if len(block) != length:
                        raise ValueError("SPR truncado")
                    image.paste(decode(block), xy)
        return image


def decode(data):
    pixels = bytearray(4096)
    pos = dest = 0
    while pos < len(data):
        skip, run = unpack_from("<HH", data, pos)
        pos += 4
        dest += skip * 4
        if dest + run * 4 > 4096 or pos + run * 4 > len(data):
            raise ValueError("Bloco RGBA inválido")
        pixels[dest : dest + run * 4] = data[pos : pos + run * 4]
        pos += run * 4
        dest += run * 4
    return Image.frombytes("RGBA", (32, 32), bytes(pixels))
