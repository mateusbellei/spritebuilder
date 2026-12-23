"""Project files keep editable batch rows and portable links to source images."""

from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from batch import prepare
from compile1098 import build
from things1098 import Catalog


def link(path, folder):
    try:
        return Path(os.path.relpath(path, folder)).as_posix()
    except ValueError:
        return Path(path).as_posix()


def absolute_rows(rows, folder):
    if not isinstance(rows, list):
        raise ValueError("Lista de objetos inválida")
    result = deepcopy(rows)
    for row in result:
        if not isinstance(row, dict) or not all(
            isinstance(row.get(key), str) for key in ("png", "name", "kind")
        ):
            raise ValueError("Objeto inválido")
        row["png"] = str((folder / row["png"]).resolve())
    return result


class Project:
    def __init__(self, client):
        self.catalog = Catalog(Path(client).resolve())
        self.path = None
        self.rows = []
        self.saved = []
        self.undo = []
        self.redo = []

    @property
    def dirty(self):
        return self.rows != self.saved

    @classmethod
    def open(cls, path, client=None):
        path = path.resolve()
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if (
            not isinstance(data, dict)
            or data.get("spritebuilder") != 1
            or not isinstance(data.get("client"), str)
        ):
            raise ValueError("Selecione um projeto .sbproj")
        project = cls(client or path.parent / data["client"])
        project.path = path
        project.rows = absolute_rows(data.get("objects"), path.parent)
        project.saved = deepcopy(project.rows)
        return project

    def replace(self, rows):
        if rows != self.rows:
            self.undo = (self.undo + [self.rows])[-100:]
            self.redo.clear()
            self.rows = deepcopy(rows)

    def history(self, reverse=False):
        past, future = (self.redo, self.undo) if reverse else (self.undo, self.redo)
        if past:
            future.append(self.rows)
            self.rows = past.pop()

    def import_batch(self, path):
        rows = absolute_rows(
            json.loads(path.read_text(encoding="utf-8-sig")), path.parent
        )
        self.validate(self.rows + rows)
        self.replace(self.rows + rows)

    def validate(self, rows=None):
        return prepare(self.catalog, self.rows if rows is None else rows, Path.cwd())

    def relative(self, folder):
        result = deepcopy(self.rows)
        for row in result:
            row["png"] = link(row["png"], folder)
        return result

    def export_batch(self, path):
        self.validate()
        with path.open("x", encoding="utf-8") as target:
            json.dump(self.relative(path.parent), target, indent=2, ensure_ascii=False)

    def save(self, path):
        path = path.resolve()
        if path.suffix.lower() != ".sbproj":
            raise ValueError("Use a extensão .sbproj")
        if path.exists() and path != self.path:
            raise FileExistsError("Escolha outro nome de projeto")
        data = dict(
            spritebuilder=1,
            client=link(self.catalog.folder, path.parent),
            objects=self.relative(path.parent),
        )
        payload = json.dumps(data, indent=2, ensure_ascii=False)
        with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            draft = Path(temp.name)
        try:
            draft.write_text(payload, encoding="utf-8")
            draft.replace(path)
        finally:
            draft.unlink(missing_ok=True)
        self.path = path
        self.saved = deepcopy(self.rows)

    def compile(self, output):
        entries = self.validate()
        build(self.catalog, entries, output)
        return {entry.name: entry.number for entry in entries}
