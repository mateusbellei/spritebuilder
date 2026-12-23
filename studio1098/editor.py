"""Modal editor for one batch row, including an advanced DAT layout editor."""

import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from batch import prepare
from things1098 import KINDS

BG = "#151921"
PANEL = "#202631"
FORE = "#edf2fa"
MUTED = "#aab6c8"
ACCENT = "#6ce2bb"


def label(parent, text, **kwargs):
    return tk.Label(
        parent,
        text=text,
        bg=parent["bg"],
        fg=kwargs.pop("fg", FORE),
        font=kwargs.pop("font", ("Segoe UI", 10)),
        **kwargs,
    )


def button(parent, text, command, primary=False):
    return tk.Button(
        parent,
        text=text,
        command=command,
        relief="flat",
        bd=0,
        cursor="hand2",
        font=("Segoe UI", 10, "bold" if primary else "normal"),
        bg=ACCENT if primary else "#303a4b",
        fg=BG if primary else FORE,
        activebackground="#98eed3",
        activeforeground=BG,
        padx=10,
        pady=5,
    )


class Editor(tk.Toplevel):
    def __init__(self, root, project, index, callback):
        super().__init__(root, bg=PANEL, padx=20, pady=14)
        self.title("Sprite Builder  /  Objeto")
        self.transient(root)
        self.project = project
        self.index = index
        self.callback = callback
        row = project.rows[index] if index is not None else {}
        layout = row.get("layout", {})
        self.vars = {}
        self.columnconfigure(1, weight=1, minsize=330)
        label(
            self,
            "Editar objeto" if row else "Novo objeto",
            font=("Segoe UI", 15, "bold"),
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 12))
        groups = layout.get("groups", [{"frames": 1}])

        def csv(numbers):
            return ", ".join(map(str, numbers))

        fields = [
            ("name", "Nome Lua", row.get("name", "")),
            ("kind", "Categoria", row.get("kind", "outfit")),
            ("png", "Arte RGBA", row.get("png", "")),
            ("template", "ID modelo · opcional", row.get("template", "")),
            ("width", "Largura em tiles", layout.get("width", 1)),
            ("height", "Altura em tiles", layout.get("height", 1)),
            ("layers", "Camadas de outfit", layout.get("layers", 1)),
            ("frames", "Fases por grupo", csv([g["frames"] for g in groups])),
            ("ms", "Durações em ms", csv(row.get("ms", []))),
        ]
        self.custom = []
        for idx, (key, title, value) in enumerate(fields, 1):
            label(self, title, fg=MUTED).grid(
                row=idx, column=0, sticky="w", pady=5, padx=(0, 16)
            )
            var = self.vars[key] = tk.StringVar(self, value)
            if key == "kind":
                widget = ttk.Combobox(
                    self, textvariable=var, values=KINDS[1:], state="readonly"
                )
            else:
                widget = ttk.Entry(self, textvariable=var)
            widget.grid(row=idx, column=1, sticky="ew", pady=4)
            if key in ("width", "height", "layers", "frames"):
                self.custom.append(widget)
        button(self, "PNG…", self.browse).grid(row=3, column=2, padx=(6, 0))
        label(
            self,
            "Fases: 1, 3 para repouso + caminhada. Separe tempos por vírgula.",
            fg=MUTED,
        ).grid(row=10, column=0, columnspan=3, sticky="w", pady=6)
        label(
            self,
            "Layout avançado · JSON opcional, prevalece sobre os campos de layout",
            fg=ACCENT,
        ).grid(row=11, column=0, columnspan=3, sticky="w")
        self.raw = tk.Text(
            self,
            height=5,
            width=58,
            bg=BG,
            fg=FORE,
            insertbackground=FORE,
            bd=0,
            padx=8,
            pady=6,
            font=("Consolas", 10),
        )
        self.raw.grid(row=12, column=0, columnspan=3, sticky="ew", pady=6)
        if layout.keys() - {"groups", "width", "height", "layers"} or any(
            len(g) > 1 for g in groups
        ):
            self.raw.insert("1.0", json.dumps(layout))
        for key in ("template", "kind"):
            self.vars[key].trace_add("write", self.update_fields)
        self.raw.bind("<KeyRelease>", self.update_fields)
        self.update_fields()
        actions = tk.Frame(self, bg=PANEL)
        actions.grid(row=13, column=0, columnspan=3, sticky="e", pady=6)
        button(actions, "Cancelar", self.destroy).pack(side="left", padx=6)
        button(actions, "Aplicar", self.apply, True).pack(side="left")
        self.bind("<Escape>", lambda _: self.destroy())
        self.grab_set()

    def update_fields(self, *_):
        model = bool(self.vars["template"].get().strip())
        self.raw.configure(state="disabled" if model else "normal")
        custom = not model and not self.raw.get("1.0", "end").strip()
        for i, widget in enumerate(self.custom):
            enabled = custom and (i != 2 or self.vars["kind"].get() == "outfit")
            widget.configure(state="normal" if enabled else "disabled")

    def browse(self):
        value = filedialog.askopenfilename(
            parent=self, filetypes=[("Arte PNG", "*.png")]
        )
        if value:
            self.vars["png"].set(value)
            if not self.vars["name"].get():
                self.vars["name"].set(Path(value).stem)

    def row(self):
        fields = {k: v.get().strip() for k, v in self.vars.items()}
        row = dict(
            name=fields["name"],
            kind=fields["kind"],
            png=str(Path(fields["png"]).resolve()),
        )
        raw = self.raw.get("1.0", "end").strip()
        if fields["template"]:
            row["template"] = int(fields["template"])
        elif raw:
            row["layout"] = json.loads(raw)
        else:
            layout = dict(
                width=int(fields["width"]),
                height=int(fields["height"]),
                groups=[dict(frames=int(n)) for n in fields["frames"].split(",")],
            )
            if row["kind"] == "outfit":
                layout["layers"] = int(fields["layers"])
            row["layout"] = layout
        if fields["ms"]:
            row["ms"] = [int(n) for n in fields["ms"].split(",")]
        return row

    def apply(self):
        try:
            row = self.row()
            rows = self.project.rows.copy()
            i = self.index if self.index is not None else len(rows)
            if any(r["name"] == row["name"] for j, r in enumerate(rows) if i != j):
                raise ValueError("Nome em uso")
            prepare(self.project.catalog, [row], Path.cwd())
            rows[i : i + 1] = [row]
            self.project.replace(rows)
        except (ValueError, OSError) as error:
            messagebox.showerror("Confira os campos", str(error), parent=self)
            return
        self.destroy()
        self.callback(i)
