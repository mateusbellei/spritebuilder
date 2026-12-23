"""Synthesize a blank DAT record. The existing tile encoder fills its sprite IDs."""

from math import prod
from struct import pack

from things1098 import Group, Object


def integer(value, low, high, key):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{key}: inteiro entre {low} e {high}")
    return value


def author(kind, spec):
    if kind not in ("outfit", "effect", "missile") or not isinstance(spec, dict):
        raise ValueError("Categoria ou layout inválido")
    if spec.keys() - {
        "width",
        "height",
        "layers",
        "addons",
        "mounts",
        "groups",
        "offset",
        "exact_size",
        "x",
        "y",
    }:
        raise ValueError("Campo desconhecido no layout")

    def field(key, default, high=255):
        return integer(spec.get(key, default), 1, high, key)

    w, h = field("width", 1), field("height", 1)
    outfit = kind == "outfit"
    if outfit:
        layers = field("layers", 1, 2)
        x, y, z = (
            4,
            integer(spec.get("addons", 0), 0, 8, "addons") + 1,
            field("mounts", 1, 2),
        )
        if {"x", "y"} & spec.keys():
            raise ValueError("Outfits usam quatro direções")
    else:
        if {"layers", "addons", "mounts"} & spec.keys():
            raise ValueError("Camadas, addons e montarias exigem outfit")
        layers = z = 1
        if kind == "missile":
            if {"x", "y"} & spec.keys():
                raise ValueError("Missile usa grade fixa 3×3")
            x = y = 3
        else:
            x, y = field("x", 1), field("y", 1)
    raw = bytearray()
    if "offset" in spec:
        offsets = spec["offset"]
        if not isinstance(offsets, list) or len(offsets) != 2:
            raise ValueError("offset precisa de [x,y]")
        raw.extend(
            pack("<Bhh", 25, *(integer(v, -32768, 32767, "offset") for v in offsets))
        )
    raw.append(255)
    groups = spec.get("groups", [{"frames": 1}])
    if not isinstance(groups, list) or not 1 <= len(groups) <= 1 + int(outfit):
        raise ValueError("Um grupo por objeto ou até dois por outfit")
    if outfit:
        raw.append(len(groups))
    parsed = []
    total = 0
    for index, group in enumerate(groups):
        if not isinstance(group, dict) or group.keys() - {
            "frames",
            "loops",
            "start",
            "async",
        }:
            raise ValueError("Grupo inválido")
        frames = integer(group.get("frames"), 1, 255, "frames")
        total += frames
        if total > 255 or (kind == "missile" and frames != 1):
            raise ValueError("Limite de 255 fases, ou uma por missile")
        if outfit:
            raw.append(index)
        raw.extend([w, h])
        if w * h > 1:
            raw.append(
                field("exact_size", min(255, max(w, h) * 32), min(255, max(w, h) * 32))
            )
        elif "exact_size" in spec:
            raise ValueError("exact_size requer textura maior que um tile")
        shape = (w, h, layers, x, y, z, frames)
        count = prod(shape)
        if count > 65536:
            raise ValueError("Mais de 65536 sprites no grupo")
        raw.extend(shape[2:])
        timing = None
        if frames > 1:
            mode = group.get("async", True)
            if type(mode) is not bool:
                raise ValueError("async precisa ser booleano")
            loops = integer(group.get("loops", 0), -1, 2147483647, "loops")
            start = integer(group.get("start", 0), -1, min(127, frames - 1), "start")
            raw.extend(pack("<Bib", int(not mode), loops, start))
            timing = len(raw)
            raw.extend(pack("<II", 100, 100) * frames)
        elif len(group) > 1:
            raise ValueError("Grupo estático não aceita controle de animação")
        parsed.append(Group(shape, timing, len(raw), (0,) * count))
        raw.extend(bytes(4 * count))
    return Object(0, len(raw), parsed), bytes(raw)
