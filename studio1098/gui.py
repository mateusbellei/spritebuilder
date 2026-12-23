"""Sprite Builder desktop studio."""

import argparse
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog as fd, messagebox as mb, simpledialog as ask, ttk
from concurrent.futures import ThreadPoolExecutor
from PIL import ImageTk, Image

from batch import prepare, scan
from studio1098.editor import Editor, label, button, BG, PANEL, FORE, MUTED, ACCENT
from studio1098.exchange import convert, extract
from studio1098.preview import animation, save_preview, VECTORS
from studio1098.project import Project


def choice(parent, values, callback, width=5):
    box = ttk.Combobox(parent, values=values, width=width, state="readonly")
    box.current(0)
    box.bind("<<ComboboxSelected>>", lambda _: callback())
    return box


class Studio:
    def __init__(self, root, project=None):
        self.root = root
        self.project = project
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.timer = None
        self.frames = []
        self.play = True
        self.pos = 0
        self.selected = None
        root.configure(bg=BG)
        root.geometry("1140x740")
        root.minsize(960, 640)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.report_callback_exception = lambda t, e, tb: mb.showerror(
            "Sprite Builder", str(e), parent=root
        )
        root.option_add("*Font", ("Segoe UI", 10))
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=FORE,
            rowheight=34,
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading", background="#293243", foreground=MUTED, relief="flat"
        )
        style.map(
            "Treeview",
            background=[("selected", "#23594f")],
            foreground=[("selected", "white")],
        )
        style.map("Treeview.Heading", background=[("active", "#364154")])
        style.configure("TEntry", padding=4)
        style.configure(
            "TCombobox",
            padding=5,
            arrowsize=12,
            arrowcolor=ACCENT,
            bordercolor="#39485e",
            lightcolor="#39485e",
            darkcolor="#39485e",
            background="#293243",
            foreground=FORE,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("disabled", PANEL), ("readonly", "#293243")],
            foreground=[("disabled", "#8191a8"), ("readonly", FORE)],
            selectbackground=[("readonly", "#293243")],
            selectforeground=[("readonly", FORE)],
            arrowcolor=[("disabled", "#68758a"), ("active", BG)],
        )
        style.configure(
            "Vertical.TScrollbar",
            background="#354052",
            troughcolor=BG,
            arrowcolor=MUTED,
            bordercolor=PANEL,
            lightcolor=PANEL,
            darkcolor=PANEL,
        )
        style.configure(
            "Treeview", bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL
        )
        style.configure(
            "Treeview.Heading", bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL
        )
        menu = tk.Menu(root)
        root.config(menu=menu)
        for title, items in [
            (
                "Projeto",
                [
                    ("Novo…", self.new),
                    ("Abrir…", self.open),
                    ("Salvar", self.save),
                    ("Salvar como…", lambda: self.save(True)),
                    ("Exportar lote…", self.export_batch),
                    ("Sair", self.close),
                ],
            ),
            (
                "Editar",
                [
                    ("Desfazer", self.undo),
                    ("Refazer", lambda: self.undo(True)),
                    ("Duplicar", self.duplicate),
                    ("Remover", self.remove),
                ],
            ),
            (
                "Importar",
                [
                    ("Lote JSON…", self.load_batch),
                    ("Pasta de PNGs…", self.discover),
                    ("PixelLasso…", self.pixel),
                    ("Extrair catálogo…", self.dataset),
                ],
            ),
            (
                "Saída",
                [
                    ("Salvar animação…", self.export_preview),
                    ("Validar", self.validate),
                    ("Compilar…", self.compile),
                ],
            ),
        ]:
            sub = tk.Menu(menu, tearoff=False)
            for caption, fn in items:
                sub.add_command(label=caption, command=fn)
            menu.add_cascade(label=title, menu=sub)
        for key, fn in [
            ("s", self.save),
            ("o", self.open),
            ("n", self.new),
            ("z", self.undo),
            ("y", lambda: self.undo(True)),
        ]:
            root.bind("<Control-" + key + ">", lambda _, fn=fn: fn())
        top = tk.Frame(root, bg=BG, padx=18, pady=14)
        top.pack(fill="x")
        label(top, "▦  Sprite Builder", font=("Segoe UI", 17, "bold"), fg=ACCENT).pack(
            side="left", padx=(0, 20)
        )
        for title, fn in [
            ("Novo", self.new),
            ("Abrir", self.open),
            ("Salvar", self.save),
            ("Importar lote", self.load_batch),
            ("PixelLasso", self.pixel),
        ]:
            button(top, title, fn).pack(side="left", padx=3)
        button(top, "Compilar →", self.compile, True).pack(side="right")
        button(top, "Validar", self.validate).pack(side="right", padx=6)
        self.status = label(root, "", fg=MUTED, anchor="w", padx=20, pady=10)
        self.status.pack(side="bottom", fill="x")
        left = tk.Frame(root, bg=PANEL, padx=12, pady=12)
        left.pack(side="left", fill="y", padx=(16, 10))
        label(left, "OBJETOS", font=("Segoe UI", 10, "bold"), fg=ACCENT).pack(
            anchor="w", pady=(0, 10)
        )
        bar = tk.Frame(left, bg=PANEL)
        bar.pack(fill="x", side="bottom", pady=(10, 0))
        for text, fn in [
            ("+ Novo", lambda: self.edit(True)),
            ("Editar", self.edit),
            ("↑", lambda: self.move(-1)),
            ("↓", lambda: self.move(1)),
            ("×", self.remove),
        ]:
            button(bar, text, fn).pack(side="left", padx=2)
        self.tree = ttk.Treeview(
            left, columns=("name", "kind", "id"), show="headings", selectmode="browse"
        )
        for key, caption, width in [
            ("name", "Nome", 130),
            ("kind", "Tipo", 74),
            ("id", "ID", 56),
        ]:
            self.tree.heading(key, text=caption)
            self.tree.column(key, width=width, anchor="w")
        scroll = ttk.Scrollbar(left, command=self.tree.yview)
        scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.select())
        self.tree.bind("<Double-1>", lambda _: self.edit())
        panel = tk.Frame(root, bg=PANEL, padx=16, pady=14)
        panel.pack(fill="both", expand=True, padx=(0, 16))
        self.heading = label(panel, "", font=("Segoe UI", 15, "bold"), anchor="w")
        self.heading.pack(fill="x")
        self.subtitle = label(panel, "", fg=MUTED, anchor="w")
        self.subtitle.pack(fill="x", pady=(2, 12))
        footer = tk.Frame(panel, bg=PANEL)
        footer.pack(side="bottom", fill="x", pady=(10, 0))
        self.play_button = button(footer, "Pausar", self.toggle)
        self.play_button.pack(side="left")
        button(footer, "Avançar", self.step).pack(side="left", padx=5)
        self.counter = label(footer, "", fg=ACCENT, font=("Consolas", 10))
        self.counter.pack(side="left", padx=5)
        button(footer, "Exportar PNG", self.export_preview).pack(side="right")
        self.zoom = choice(footer, ["Auto", "1×", "2×", "4×", "8×"], self.draw, 5)
        self.zoom.pack(side="right", padx=6)
        control = tk.Frame(panel, bg=PANEL)
        control.pack(side="bottom", fill="x", pady=(10, 0))
        self.options = {}
        for idx, (key, title, values) in enumerate(
            [
                ("direction", "Rumo", ["s"] + list(d for d in VECTORS if d != "s")),
                ("group", "Grupo", [0]),
                ("layer", "Camada", [0]),
                ("addon", "Addon/Y", [0]),
                ("mount", "Z", [0]),
                ("pattern", "X", [0]),
                ("distance", "Passos", list(range(1, 21))),
            ]
        ):
            box = choice(control, values, self.animate, 4)
            label(control, title, fg=MUTED).grid(row=0, column=idx, sticky="w")
            box.grid(row=1, column=idx, sticky="ew", padx=(0, 6))
            control.columnconfigure(idx, weight=1)
            self.options[key] = box
        self.options["distance"].current(4)
        self.canvas = tk.Canvas(
            panel, bg="#10141c", highlightthickness=0, width=300, height=200
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.refresh()

    def require(self):
        if not self.project:
            raise ValueError(
                "Crie um projeto selecionando a pasta do catálogo 1098 ou abra um .sbproj."
            )
        return self.project

    def guard(self):
        if self.busy:
            self.status.config(
                text="Aguarde o término da compilação antes de fechar ou trocar de projeto."
            )
            return False
        if self.project and self.project.dirty:
            answer = mb.askyesnocancel(
                "Projeto", "Salvar alterações antes de continuar?"
            )
            if answer is None or (answer and not self.save()):
                return False
        return True

    def close(self):
        if self.guard():
            self.pool.shutdown(wait=False)
            self.stop()
            self.root.destroy()

    def new(self):
        if self.guard() and (
            folder := fd.askdirectory(
                title="Pasta com Tibia.dat, Tibia.spr e Tibia.otfi"
            )
        ):
            self.project = Project(folder)
            self.refresh()

    def open(self):
        if self.guard() and (
            file := fd.askopenfilename(filetypes=[("Projeto", "*.sbproj")])
        ):
            try:
                p = Project.open(Path(file))
            except FileNotFoundError:
                folder = fd.askdirectory(title="Catálogo ausente. Localize a base 1098")
                if not folder:
                    return
                p = Project.open(Path(file), folder)
            self.project = p
            self.refresh()

    def save(self, alternate=False):
        project = self.require()
        path = project.path
        if not path or alternate:
            dest = fd.asksaveasfilename(
                defaultextension=".sbproj", filetypes=[("Projeto", "*.sbproj")]
            )
            if not dest:
                return False
            path = Path(dest)
        project.save(path)
        self.title()
        self.status.config(text=f"Projeto salvo em {path}")
        return True

    def title(self):
        p = self.project
        name = p.path.name if p and p.path else "Novo projeto"
        self.root.title(
            ("* " if p and p.dirty else "") + name + "   /   Sprite Builder 1.0"
        )

    def refresh(self, index=0):
        self.title()
        self.stop()
        self.selected = None
        self.frames = []
        self.tree.delete(*self.tree.get_children())
        p = self.project
        self.status.config(
            text=f"{len(p.rows)} objetos   •   Base 1098   /   {p.catalog.folder}"
            if p
            else "Comece com Novo e selecione a pasta do catálogo 1098."
        )
        if p and p.rows:
            ids = p.catalog.last.copy()
            for i, row in enumerate(p.rows):
                k = row["kind"]
                ids[k] = ids.get(k, 0) + 1
                self.tree.insert("", "end", iid=str(i), values=(row["name"], k, ids[k]))
            current = str(min(max(0, index), len(p.rows) - 1))
            self.tree.selection_set(current)
            self.tree.see(current)
            self.select()
        else:
            self.heading.config(text="Área de prévia")
            self.subtitle.config(text="Outfits   /   Effects   /   Missiles")
            self.draw()

    def select(self):
        if not self.tree.selection():
            return
        i = int(self.tree.selection()[0])
        if i == self.selected:
            return
        self.selected = i
        row = self.project.rows[i]
        self.heading.config(text=row["name"])
        self.subtitle.config(text=Path(row["png"]).name)
        try:
            self.entry = prepare(self.project.catalog, [row], Path.cwd())[0]
        except (OSError, ValueError) as exc:
            self.entry = None
            self.stop()
            self.frames = []
            self.draw()
            self.status.config(text=str(exc))
            return
        g = self.options["group"]
        g.configure(values=list(range(len(self.entry.template.groups))))
        g.current(0)
        d = self.options["direction"]
        d.configure(
            values=list(VECTORS)
            if self.entry.kind == "missile"
            else ["n", "e", "s", "w"]
        )
        d.set("s")
        d.configure(state="disabled" if self.entry.kind == "effect" else "readonly")
        g.configure(
            state="disabled" if len(self.entry.template.groups) == 1 else "readonly"
        )
        self.options["distance"].configure(
            state="readonly" if self.entry.kind == "missile" else "disabled"
        )
        for key in ("layer", "addon", "mount", "pattern"):
            self.options[key].current(0)
        self.animate()

    def animate(self):
        if self.selected is None or self.entry is None:
            return
        self.stop()
        group = int(self.options["group"].get())
        w, h, layers, x, y, z, n = self.entry.template.groups[group].shape
        for key, count in [
            ("layer", layers),
            ("addon", y if self.entry.kind != "missile" else 1),
            ("mount", z),
            ("pattern", x if self.entry.kind == "effect" else 1),
        ]:
            box = self.options[key]
            index = max(0, min(box.current(), count - 1))
            box.configure(
                values=list(range(count)), state="readonly" if count > 1 else "disabled"
            )
            box.current(index)
        options = {
            k: (v.get() if k == "direction" else int(v.get()))
            for k, v in self.options.items()
        }
        self.frames = []
        self.canvas.delete("all")
        self.frames, self.times = animation(self.project.catalog, self.entry, **options)
        self.pos = 0
        self.subtitle.config(
            text=f"{self.entry.kind.upper()}    /    {w * 32} × {h * 32} px    /    {n} fases    /    {Path(self.project.rows[self.selected]['png']).name}"
        )
        self.draw()
        self.schedule()

    def draw(self):
        c = self.canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if not self.frames:
            self.counter.config(text="")
            title = (
                "Abra ou crie um projeto"
                if not self.project
                else (
                    "Edite o vínculo ou o layout do objeto"
                    if self.selected is not None
                    else "Adicione um objeto ou importe um lote"
                )
            )
            c.create_text(w / 2, h / 2, text=title, fill=MUTED, font=("Segoe UI", 14))
            return
        frame = self.frames[self.pos]
        fit = min((w - 40) / frame.width, (h - 40) / frame.height, 8)
        scale = (
            float(self.zoom.get()[:-1])
            if self.zoom.current() > 0
            else (max(1, int(fit)) if fit >= 1 else max(0.01, fit))
        )
        size = tuple(max(1, round(s * scale)) for s in frame.size)
        for i in range(0, w, 24):
            c.create_line(i, 0, i, h, fill="#1b222e")
        for i in range(0, h, 24):
            c.create_line(0, i, w, i, fill="#1b222e")
        self.photo = ImageTk.PhotoImage(frame.resize(size, Image.Resampling.NEAREST))
        c.create_image(w // 2, h // 2, image=self.photo)
        self.counter.config(
            text=f"{self.pos + 1}/{len(self.frames)}  {self.times[self.pos]} ms"
        )

    def stop(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None

    def schedule(self):
        self.stop()
        if self.play and len(self.frames) > 1:
            self.timer = self.root.after(self.times[self.pos], self.tick)

    def tick(self):
        self.timer = None
        self.pos = (self.pos + 1) % len(self.frames)
        self.draw()
        self.schedule()

    def toggle(self):
        self.play = not self.play
        self.play_button.config(text="Pausar" if self.play else "Reproduzir")
        self.schedule()

    def step(self):
        if self.play:
            self.toggle()
        if self.frames:
            self.tick()

    def edit(self, create=False):
        p = self.require()
        if create or self.selected is not None:
            Editor(self.root, p, None if create else self.selected, self.refresh)

    def undo(self, redo=False):
        self.require().history(redo)
        self.refresh(self.selected or 0)

    def remove(self):
        if self.selected is not None:
            rows = self.project.rows.copy()
            rows.pop(self.selected)
            self.project.replace(rows)
            self.refresh(self.selected)

    def duplicate(self):
        if self.selected is not None:
            rows = self.project.rows.copy()
            row = rows[self.selected].copy()
            names = {r["name"] for r in rows}
            while row["name"] in names:
                row["name"] += "_copy"
            rows.insert(self.selected + 1, row)
            self.project.replace(rows)
            self.refresh(self.selected + 1)

    def move(self, delta):
        i = self.selected
        if i is not None and 0 <= i + delta < len(self.project.rows):
            rows = self.project.rows.copy()
            rows.insert(i + delta, rows.pop(i))
            self.project.replace(rows)
            self.refresh(i + delta)

    def load_batch(self, path=None):
        p = self.require()
        if not path:
            path = fd.askopenfilename(filetypes=[("Lote JSON", "*.json")])
        if path:
            index = len(p.rows)
            p.import_batch(Path(path))
            self.refresh(index)

    def export_batch(self):
        p = self.require()
        if path := fd.asksaveasfilename(defaultextension=".json"):
            p.export_batch(Path(path))

    def export_preview(self):
        if self.frames and (
            path := fd.asksaveasfilename(
                defaultextension=".apng", filetypes=[("PNG animado", "*.apng")]
            )
        ):
            save_preview(Path(path), self.frames, self.times)

    def discover(self):
        p = self.require()
        folder = fd.askdirectory(title="Diretório das folhas")
        if folder and (path := fd.asksaveasfilename(defaultextension=".json")):
            info = scan(p.catalog, Path(folder), Path(path))
            if info["included"]:
                self.load_batch(path)
            mb.showinfo(
                "Varredura",
                str(info["included"])
                + " incluídos\n"
                + json.dumps(info["skipped"], ensure_ascii=False)[:500],
            )

    def pixel(self):
        p = self.require()
        file = fd.askopenfilename(
            title="Receita OT do PixelLasso", filetypes=[("Receita", "*.json")]
        )
        if not file:
            return
        name = ask.askstring("PixelLasso", "Nome Lua", initialvalue=Path(file).stem)
        if not name:
            return
        idle = ask.askinteger(
            "PixelLasso",
            "Linhas de repouso (0 para grupo único)",
            minvalue=0,
            initialvalue=0,
        )
        if idle is not None and (
            dest := self.destination("Nova pasta para a conversão")
        ):
            result = convert(p.catalog, Path(file), dest, name, idle)
            self.load_batch(dest / "batch.json")
            self.status.config(
                text=f"Revise direções e máscaras. Modelos compatíveis: {result['matching_templates'][:10]}"
            )

    def dataset(self):
        p = self.require()
        spec = ask.askstring(
            "Extrair dataset",
            "Categoria e IDs separados por espaço",
            initialvalue="outfit 1031",
        )
        if spec and (dest := self.destination("Nova pasta de dataset")):
            kind, *ids = spec.split()
            result = extract(p.catalog, kind, list(map(int, ids)), dest)
            self.status.config(text=f"{result['frames']} quadros exportados em {dest}")

    def validate(self):
        entries = self.require().validate()
        self.status.config(
            text=f"{len(entries)} objetos válidos. IDs previstos na lista à esquerda."
        )

    def destination(self, title):
        path = fd.asksaveasfilename(title=title, confirmoverwrite=False)
        return Path(path) if path else None

    def compile(self):
        p = self.require()
        if not p.rows:
            raise ValueError("Adicione ao menos um objeto antes de compilar.")
        if self.busy:
            return
        if dest := self.destination("Nome da nova pasta para DAT, SPR e Lua"):
            self.compile_to(dest)

    def compile_to(self, dest):
        from copy import copy

        snapshot = copy(self.require())
        self.busy = True
        self.status.config(text="Compilando uma cópia e conferindo os pixels…")
        job = self.pool.submit(snapshot.compile, dest)

        def poll():
            if not job.done():
                self.root.after(80, poll)
                return
            self.busy = False
            self.status.config(
                text="Compilação interrompida"
                if job.exception()
                else f"Cópia verificada em {dest}"
            )
            job.result()

        self.root.after(80, poll)
        return job


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", nargs="?", type=Path)
    parser.add_argument("--client", type=Path)
    args = parser.parse_args()
    project = (
        Project.open(args.project, args.client)
        if args.project
        else (Project(args.client) if args.client else None)
    )
    root = tk.Tk()
    Studio(root, project)
    root.mainloop()


if __name__ == "__main__":
    main()
