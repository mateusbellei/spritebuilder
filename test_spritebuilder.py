import json
from pathlib import Path
from struct import pack, unpack_from
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image

from batch import plan
from compile1098 import build, encode
from things1098 import Catalog, decode


class ImportTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.out = self.base / "build"
        (self.base / "Tibia.otfi").write_text("""DatSpr
  extended: true
  transparency: true
  frame-durations: true
  frame-groups: true
  sprite-size: 32
  metadata-file: Tibia.dat
  sprites-file: Tibia.spr
""")
        # A single semi-transparent pixel at the start of sprite 1.
        block = bytes.fromhex("ff00ff 0800 0000 0100 11223380")
        (self.base / "Tibia.spr").write_bytes(pack("<IIII", 7, 2, 16, 0) + block)
        header = pack("<I4H", 8, 99, 1, 1, 1)
        pose = bytes([1, 1, 1, 4, 1, 1, 1]) + pack("<4I", 1, 0, 2, 0)
        outfit = bytes([255, 2, 0]) + pose + bytes([1]) + pose
        effect = bytes([25, 1, 0, 2, 0, 255, 2, 1, 64, 1, 1, 1, 1, 2])
        effect += pack("<BiB4I4I", 0, 1, 0, 40, 60, 40, 60, 1, 0, 0, 1)
        missile = bytes([255, 1, 1, 1, 3, 3, 1, 1]) + pack("<9I", *([1] * 9))
        (self.base / "Tibia.dat").write_bytes(header + outfit + effect + missile)
        self.catalog = Catalog(self.base)
        self.path = self.base / "batch.json"
        self.rows = []
        for kind in ("missile", "outfit", "effect"):
            image = self.catalog.render(self.catalog.objects[kind, 1])
            image.putpixel((4, 5), (7, 8, 9, 200))
            image.save(self.base / f"{kind}.png")
            self.rows.append(dict(kind=kind, template=1, name=kind, png=f"{kind}.png"))
        self.rows[-1]["ms"] = [80, 90]

    def entries(self):
        self.path.write_text(json.dumps(self.rows))
        return plan(self.catalog, self.path)

    def test_order_and_alpha(self):
        image = self.catalog.render(self.catalog.objects["effect", 1])
        self.assertEqual(image.getpixel((32, 0)), (17, 34, 51, 128))
        self.assertEqual(image.getpixel((0, 32)), (17, 34, 51, 128))
        self.assertEqual(image.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertEqual(self.catalog.objects["outfit", 1].layout()[0], (128, 64))

    def test_roundtrip(self):
        entries = self.entries()
        build(self.catalog, entries, self.out)
        result = Catalog(self.out)
        self.assertEqual(result.addresses[1], 0)
        self.assertEqual(result.signature, 7)
        self.assertEqual(Catalog(self.base).last, self.catalog.last)
        for entry in entries:
            before = self.catalog.objects[entry.kind, 1]
            after = result.objects[entry.kind, 1]
            self.assertEqual(
                self.catalog.dat[before.start : before.end],
                result.dat[after.start : after.end],
            )
            self.assertEqual(
                self.catalog.render(before).tobytes(), result.render(after).tobytes()
            )
            self.assertEqual(
                result.render(result.objects[entry.kind, 2]).tobytes(),
                entry.image.tobytes(),
            )
            self.assertIn(f'["{entry.name}"] = 2', (self.out / "ids.lua").read_text())
        timing = result.objects["effect", 2].groups[0].timing
        self.assertEqual(unpack_from("<4I", result.dat, timing), (80, 80, 90, 90))
        with self.assertRaises(FileExistsError):
            build(self.catalog, entries, self.out)

    def test_reject_invalid_manifest(self):
        for change in (
            {"name": "outfit"},
            {"kind": "item"},
            {"template": 12},
            {"ms": [1]},
            {"ms": [0, 10]},
            {"typo": 1},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.rows[-1].update(change)
                try:
                    self.entries()
                finally:
                    self.rows[-1] = dict(
                        kind="effect", template=1, name="effect", png="effect.png"
                    )

    def test_bad_png(self):
        for image in (
            Image.new("RGBA", (1, 1)),
            Image.new("RGBA", (64, 64)),
            Image.new("RGB", (64, 64)),
        ):
            image.save(self.base / "effect.png")
            with self.assertRaises(ValueError):
                self.entries()

    def test_rle(self):
        tile = Image.new("RGBA", (32, 32))
        self.assertEqual(encode(tile), b"")
        tile.putpixel((31, 31), (1, 2, 3, 4))
        self.assertEqual(encode(tile), bytes.fromhex("ff00ff 0800 ff03 0100 01020304"))
        with self.assertRaises(ValueError):
            decode(pack("<HH", 1024, 1) + bytes(4))

    def test_truncated_table(self):
        (self.base / "Tibia.spr").write_bytes(pack("<II", 7, 2))
        with self.assertRaises(ValueError):
            Catalog(self.base)

    def test_scan(self):
        from batch import scan

        folder = self.base / "art"
        folder.mkdir()
        (folder / "missile_fire_1_.png").write_bytes(
            (self.base / "missile.png").read_bytes()
        )
        (folder / "outfit_777_.png").touch()
        (folder / "extra.png").touch()
        result = scan(self.catalog, folder, self.path)
        self.assertEqual(result["included"], 1)
        self.assertEqual(len(result["skipped"]), 2)
        self.assertEqual(plan(self.catalog, self.path)[0].name, "missile_fire_1")
        with self.assertRaises(FileExistsError):
            scan(self.catalog, folder, self.path)

    def test_create_without_templates(self):
        self.rows = []
        for kind, layout, size in [
            (
                "outfit",
                dict(
                    layers=2,
                    addons=1,
                    groups=[dict(frames=1), dict(frames=2, loops=-1)],
                ),
                (256, 192),
            ),
            ("missile", {}, (96, 96)),
            (
                "effect",
                dict(width=2, height=2, offset=[-1, 3], groups=[dict(frames=2)]),
                (64, 128),
            ),
        ]:
            Image.new("RGBA", size, "red").save(self.base / f"{kind}.png")
            row = dict(kind=kind, name=kind, png=f"{kind}.png", layout=layout)
            if kind != "missile":
                row["ms"] = [75, 125]
            self.rows.append(row)
        build(self.catalog, self.entries(), self.out)
        result = Catalog(self.out)
        obj = result.objects["outfit", 2]
        self.assertEqual(len(obj.groups), 2)
        self.assertEqual(result.dat[obj.groups[1].timing - 6], 0)
        self.assertEqual(
            unpack_from("<4I", result.dat, obj.groups[1].timing), (75, 75, 125, 125)
        )
        start = result.objects["effect", 2].start
        self.assertEqual(result.dat[start : start + 5], pack("<Bhh", 25, -1, 3))

    def test_bad_layout(self):
        from studio1098.author import author

        for kind, layout in [
            ("outfit", {"groups": []}),
            ("effect", {"width": False}),
            ("missile", {"groups": [{"frames": 2}]}),
            ("effect", {"groups": [{"frames": 2, "start": 2}]}),
        ]:
            with self.assertRaises(ValueError):
                author(kind, layout)

    def test_preview(self):
        from studio1098.preview import animation, save_preview

        missile, outfit, effect = self.entries()
        frames, times = animation(self.catalog, missile, direction="nw", distance=4)
        self.assertEqual(sum(times), 357)
        self.assertEqual(frames[0].getpixel((132, 133)), (7, 8, 9, 200))
        self.assertEqual(frames[-1].getpixel((4, 5)), (7, 8, 9, 200))
        for d in ("n", "ne", "e", "se", "s", "sw", "w", "nw"):
            self.assertGreater(len(animation(self.catalog, missile, direction=d)[0]), 1)
        frames, times = animation(self.catalog, effect)
        self.assertEqual(times, [80, 90])
        path = self.base / "preview.apng"
        save_preview(path, frames, times)
        with Image.open(path) as image:
            self.assertEqual(image.n_frames, 2)
            image.seek(1)
            self.assertEqual(image.tobytes(), frames[1].tobytes())
        self.assertEqual(animation(self.catalog, outfit, 1, "n")[0][0].size, (32, 32))

    def test_pixellasso_pairs(self):
        from studio1098.exchange import convert

        sheet = dict(
            cell=32,
            anim_frames=3,
            include_mask=True,
            directions=["south", "east", "north", "west"],
        )
        data = dict(
            schema_version=1,
            config=dict(sheet=sheet, profile="ot"),
            profile=dict(id="ot"),
            validation=dict(ok=True),
            image="../ignored.png",
        )
        self.path.write_text(json.dumps(data))
        image = Image.new("RGBA", (256, 96))
        for x in range(8):
            image.paste((x, 1, 2, 255), (32 * x, 0, 32 * x + 32, 96))
        image.save(self.path.with_suffix(".png"))
        convert(self.catalog, self.path, self.out, idle=1, ms=125)
        entry = plan(self.catalog, self.out / "batch.json")[0]
        self.assertEqual(entry.times, [125, 125])
        self.assertEqual(
            [entry.image.getpixel((32 * x, 0))[0] for x in range(8)],
            [4, 5, 2, 3, 0, 1, 6, 7],
        )
        sheet["directions"][0] = "east"
        self.path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            convert(self.catalog, self.path, self.base / "bad")

    def test_dataset(self):
        from studio1098.exchange import extract

        result = extract(self.catalog, "outfit", [1], self.out)
        self.assertEqual(result, dict(objects=1, frames=2))
        labels = [
            json.loads(line)
            for line in (self.out / "frames.jsonl").read_text().splitlines()
        ]
        self.assertEqual(labels[1]["direction"], "north")
        self.assertEqual(labels[1]["group"], 1)
        self.assertTrue((self.out / labels[0]["file"]).exists())
        self.assertEqual(
            plan(self.catalog, self.out / "batch.json")[0].image.tobytes(),
            self.catalog.render(self.catalog.objects["outfit", 1]).tobytes(),
        )

    def test_mcp_workspace(self):
        from studio1098.mcp import inside

        for name in ("../bad.png", str(self.base.resolve()), "bad.json", ""):
            with self.assertRaises(ValueError):
                inside(self.base.resolve(), name, ".png")

    def test_mcp_stdio(self):
        import asyncio
        import sys

        try:
            from mcp import Client, StdioServerParameters
        except ImportError:
            self.skipTest("SDK opcional ausente")
        self.entries()

        Image.new("RGBA", (128, 32), "red").save(self.base / "art.png")
        (self.base / "art.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "profile": {"id": "ot"},
                    "validation": {"ok": True},
                    "config": {
                        "profile": "ot",
                        "sheet": {
                            "cell": 32,
                            "anim_frames": 1,
                            "include_mask": False,
                            "directions": ["south", "east", "north", "west"],
                        },
                    },
                }
            )
        )

        async def run():
            params = StdioServerParameters(
                command=sys.executable,
                args=[
                    "-m",
                    "studio1098.mcp",
                    "--client",
                    str(self.base),
                    "--workspace",
                    str(self.base),
                ],
            )
            async with Client(params) as client:
                result = await client.list_tools()
                self.assertEqual(len(result.tools), 6)
                for tool, args in [
                    ("inspect_catalog", {}),
                    ("import_pixellasso", dict(recipe="art.json", output="converted")),
                    ("validate_batch", dict(batch="converted/batch.json")),
                    ("validate_batch", dict(batch="batch.json")),
                    (
                        "preview",
                        dict(batch="batch.json", name="effect", output="view.png"),
                    ),
                    ("extract_dataset", dict(kind="outfit", ids=[1], output="sample")),
                    ("build_batch", dict(batch="batch.json", output="compiled")),
                ]:
                    response = await client.call_tool(tool, args)
                    self.assertFalse(response.is_error, str(response)[:500])
                self.rows[0]["png"] = "../outside.png"
                self.path.write_text(json.dumps(self.rows))
                self.assertTrue(
                    (
                        await client.call_tool(
                            "validate_batch", dict(batch="batch.json")
                        )
                    ).is_error
                )

        asyncio.run(run())

    def test_project_lifecycle(self):
        from studio1098.project import Project

        self.entries()
        p = Project(self.base)
        p.import_batch(self.path)
        self.assertTrue(p.dirty)
        p.history()
        self.assertFalse(p.dirty)
        p.history(True)
        file = self.base / "sample.sbproj"
        p.save(file)
        self.assertFalse(p.dirty)
        self.assertEqual(
            json.loads(file.read_text())["objects"][0]["png"], "missile.png"
        )
        reopened = Project.open(file)
        reopened.replace(reopened.rows[1:])
        reopened.save(file)
        self.assertEqual(len(Project.open(file).rows), 2)
        reopened.export_batch(self.base / "second.json")
        self.assertEqual(reopened.compile(self.out), {"outfit": 2, "effect": 2})
        with self.assertRaises(FileExistsError):
            reopened.compile(self.out)
        with self.assertRaises(FileExistsError):
            Project(self.base).save(file)

    def test_desktop(self):
        import os

        if os.name != "nt" and not os.environ.get("DISPLAY"):
            self.skipTest("Sem display")
        import time
        from studio1098.gui import Studio, Editor, tk
        from studio1098.project import Project

        self.entries()
        root = tk.Tk()
        root.withdraw()
        errors = []
        app = Studio(root, Project(self.base))
        root.report_callback_exception = lambda _, exc, tb: errors.append(exc)
        self.addCleanup(root.destroy)
        self.addCleanup(app.pool.shutdown)
        self.addCleanup(app.stop)
        app.load_batch(self.path)
        root.update()
        app.options["direction"].set("nw")
        app.animate()
        app.step()
        self.assertEqual(app.pos, 1)
        app.duplicate()
        app.move(1)
        app.remove()
        app.refresh(2)
        self.assertEqual(app.times, [80, 90])
        editor = Editor(root, app.project, 2, app.refresh)
        editor.vars["name"].set("impact")
        editor.apply()
        self.assertEqual(app.project.rows[2]["name"], "impact")
        app.undo()
        app.undo(True)
        dest = self.base / "gui.sbproj"
        app.project.save(dest)
        app.project = Project.open(dest)
        app.refresh()
        app.validate()
        future = app.compile_to(self.out)
        timeout = time.monotonic() + 10
        while app.busy and time.monotonic() < timeout:
            root.update()
            time.sleep(0.01)
        self.assertFalse(app.busy)
        self.assertEqual(future.result()["impact"], 2)
        self.assertFalse(errors)
        self.assertTrue((self.out / "Tibia.spr").is_file())
