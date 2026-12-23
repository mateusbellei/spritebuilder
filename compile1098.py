"""Append objects without renumbering the original DAT or SPR."""

import shutil
from struct import pack, pack_into
from tempfile import TemporaryDirectory
from pathlib import Path

from things1098 import Catalog, KINDS


def encode(tile):
    raw = tile.tobytes()
    alpha = raw[3::4]
    data = bytearray()
    i = 0
    while i < len(alpha):
        start = i
        while i < len(alpha) and not alpha[i]:
            i += 1
        if i == len(alpha):
            break
        first = i
        while i < len(alpha) and alpha[i]:
            i += 1
        data.extend(pack("<HH", first - start, i - first))
        data.extend(raw[first * 4 : i * 4])
    return pack("<3BH", 255, 0, 255, len(data)) + data if data else b""


def clone(catalog, entry, blocks):
    obj = entry.template
    record = bytearray(entry.record or catalog.dat[obj.start : obj.end])
    times = iter(entry.times or [])
    cells = iter(obj.layout()[1])
    for group in obj.groups:
        if entry.times and group.timing:
            for frame in range(group.shape[-1]):
                ms = next(times)
                pack_into("<II", record, group.timing - obj.start + frame * 8, ms, ms)
        for i in range(len(group.ids)):
            x, y = next(cells)
            block = encode(entry.image.crop((x, y, x + 32, y + 32)))
            sid = 0
            if block:
                sid = blocks.setdefault(block, catalog.count + len(blocks) + 1)
            pack_into("<I", record, group.offset - obj.start + i * 4, sid)
    return record


def write_spr(catalog, blocks, path):
    # Extending the address table shifts every nonzero absolute offset.
    shift = 4 * len(blocks)
    with (catalog.folder / "Tibia.spr").open("rb") as src, path.open("xb") as dst:
        offset = src.seek(0, 2) + shift
        src.seek(8 + 4 * catalog.count)
        dst.write(pack("<II", catalog.signature, catalog.count + len(blocks)))
        dst.write(
            b"".join(
                pack("<I", addr + shift if addr else 0) for addr in catalog.addresses
            )
        )
        for block in blocks:
            dst.write(pack("<I", offset))
            offset += len(block)
        if offset > 0xFFFFFFFF:
            raise ValueError("SPR excede 4 GiB")
        shutil.copyfileobj(src, dst)
        for block in blocks:
            dst.write(block)


def build(catalog, entries, output):
    if output.exists():
        raise FileExistsError(f"Escolha uma pasta nova: {output}")
    blocks = {}
    additions = {k: bytearray() for k in KINDS}
    last = catalog.last.copy()
    for entry in entries:
        additions[entry.kind].extend(clone(catalog, entry, blocks))
        last[entry.kind] = entry.number
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "result"
        stage.mkdir()
        with (stage / "Tibia.dat").open("xb") as dat:
            dat.write(catalog.dat[:4] + pack("<4H", *last.values()))
            start = 12
            for kind, end in catalog.ends.items():
                dat.write(catalog.dat[start:end])
                dat.write(additions[kind])
                start = end
        write_spr(catalog, blocks, stage / "Tibia.spr")
        shutil.copyfile(catalog.folder / "Tibia.otfi", stage / "Tibia.otfi")
        loaded = Catalog(stage)
        for e in entries:
            obj = loaded.objects[e.kind, e.number]
            if [g.shape for g in obj.groups] != [g.shape for g in e.template.groups]:
                raise ValueError(f"Grupos divergentes: {e.name}")
            if loaded.render(obj).tobytes() != e.image.tobytes():
                raise ValueError(f"Falha na verificação dos pixels: {e.name}")
        lua = ["return {"]
        for kind in KINDS[1:]:
            lua.append(f"  {kind} = {{")
            lua.extend(
                f'    ["{e.name}"] = {e.number},' for e in entries if e.kind == kind
            )
            lua.append("  },")
        (stage / "ids.lua").write_text("\n".join(lua + ["}", ""]), encoding="utf-8")
        stage.rename(output)
