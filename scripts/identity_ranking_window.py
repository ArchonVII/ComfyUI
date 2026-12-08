"""Windows window for the local ComfyUI identity ranking tool."""

from __future__ import annotations

import csv
import math
import os
import shutil
import subprocess
import tkinter as tk
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk

from rank_identity_images import BatchResult, available_loras, run_batch


INSTALL = Path(__file__).resolve().parents[1]
BACKGROUND = "#0a0c10"
PANEL = "#0d1116"
CONTROL = "#1a1f26"
TEXT = "#d8dde2"
MUTED = "#a1abb8"
ACCENT = "#5fb1ff"
FONT = ("Consolas", 11)


def recycle_file(path: Path) -> None:
    """Use Windows' Recycle Bin support for a single, literal file path."""
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    command = """
    $ErrorActionPreference = 'Stop'
    if (-not [Environment]::UserInteractive) { throw 'The Windows Recycle Bin requires an interactive session.' }
    $path = $env:COMFY_FACE_RANKING_RECYCLE_FILE
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($path))
    if ($drive.DriveType -ne 'Fixed') { throw 'Use Explorer to remove photos on this drive.' }
    Add-Type -AssemblyName Microsoft.VisualBasic
    [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($path, 'OnlyErrorDialogs', 'SendToRecycleBin', 'ThrowException')
    """
    env = dict(os.environ, COMFY_FACE_RANKING_RECYCLE_FILE=str(path.absolute()))
    result = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", command],
                            env=env, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or path.exists():
        raise OSError("Windows could not recycle this photo. Check that the file is available and the Recycle Bin is enabled.")


class LoraPicker(tk.Toplevel):
    def __init__(self, parent: tk.Tk, available: list[str], selected: tuple[tuple[str, float], ...]):
        super().__init__(parent)
        self.title("Flux LoRAs")
        self.transient(parent)
        self.configure(bg=BACKGROUND, padx=12, pady=12)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self.minsize(640, 360)
        self.available = available
        self.selected = dict(selected)
        self.result = None
        self.search = tk.StringVar()
        self.strength = tk.StringVar(value="1.0")
        self.status = tk.StringVar()

        search_row = ttk.Frame(self)
        search_row.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        search_row.columnconfigure(1, weight=1)
        ttk.Label(search_row, text="Search installed LoRAs").grid(row=0, column=0, sticky="w", padx=(0, 8))
        search_box = ttk.Entry(search_row, textvariable=self.search)
        search_box.grid(row=0, column=1, sticky="ew")
        self.search.trace_add("write", self.filter_names)

        input_row = ttk.Frame(self)
        input_row.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        input_row.columnconfigure(0, weight=1)
        self.name = ttk.Combobox(input_row, values=self.available, state="readonly")
        self.name.grid(row=0, column=0, sticky="ew")
        ttk.Label(input_row, text="Strength").grid(row=0, column=1, padx=(8, 6))
        ttk.Entry(input_row, width=6, textvariable=self.strength).grid(row=0, column=2)
        ttk.Button(input_row, text="Add / update", command=self.add).grid(row=0, column=3, padx=(8, 0))

        self.stack = ttk.Treeview(self, columns=("lora", "strength"), show="headings", selectmode="browse", height=5)
        self.stack.heading("lora", text="LoRAs in this batch", anchor="w")
        self.stack.heading("strength", text="Strength", anchor="w")
        self.stack.column("strength", width=90, stretch=False)
        self.stack.grid(row=2, column=0, sticky="nsew")
        self.stack.bind("<<TreeviewSelect>>", self.select)
        ttk.Label(self, textvariable=self.status, style="Muted.TLabel").grid(row=3, column=0, sticky="ew", pady=(6, 0))

        actions = ttk.Frame(self)
        actions.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        ttk.Button(actions, text="Remove selected", command=self.remove).pack(side="left")
        ttk.Button(actions, text="Use LoRAs", style="Run.TButton", command=self.apply).pack(side="right")
        ttk.Button(actions, text="Cancel", command=self.destroy).pack(side="right", padx=(0, 8))
        self.refresh_stack()
        if rows := self.stack.get_children():
            self.stack.selection_set(rows[0])
            self.select()
        self.update_idletasks()
        width = max(self.winfo_reqwidth(), 640)
        height = max(self.winfo_reqheight(), 360)
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.bind("<Escape>", lambda _event: self.destroy())
        search_box.focus_set()
        self.grab_set()

    def filter_names(self, *_args):
        query = self.search.get().strip().casefold()
        names = [name for name in self.available if query in name.casefold()]
        self.name.configure(values=names)
        if self.name.get() not in names:
            self.name.set(names[0] if names else "")

    def refresh_stack(self):
        self.stack.delete(*self.stack.get_children())
        for name, strength in self.selected.items():
            self.stack.insert("", "end", values=(name, strength))

    def select(self, _event=None):
        if selection := self.stack.selection():
            name, strength = self.stack.item(selection[0], "values")
            self.search.set("")
            self.name.set(name)
            self.strength.set(strength)

    def add(self):
        name = self.name.get()
        if name not in self.available:
            self.status.set("Choose an installed Flux/Klein LoRA.")
            return
        try:
            strength = float(self.strength.get())
            if not math.isfinite(strength):
                raise ValueError
        except ValueError:
            self.status.set("Enter a finite strength, such as 0.7.")
            return
        self.selected[name] = strength
        self.refresh_stack()
        self.status.set("")

    def remove(self):
        if selection := self.stack.selection():
            name = self.stack.item(selection[0], "values")[0]
            del self.selected[name]
            self.refresh_stack()

    def apply(self):
        self.result = tuple(self.selected.items())
        self.destroy()


class RankingWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.mode = tk.StringVar(value="generate")
        self.reference = tk.StringVar()
        self.body = tk.StringVar()
        self.identity = tk.StringVar()
        self.whole_head = tk.BooleanVar(value=False)
        self.images = tk.StringVar()
        self.count = tk.StringVar(value="8")
        self.top = tk.StringVar(value="3")
        self.loras = ()
        self.lora_summary = tk.StringVar(value="None selected")
        self.status = tk.StringVar(value="Choose a photo to begin.")
        self.selected_status = tk.StringVar()
        self.events = Queue()
        self.folder = None
        self.rows = {}
        self.preview_photo = None
        self.closing = False

        root.title("ComfyUI Face Ranking")
        root.geometry("960x660")
        root.minsize(740, 580)
        root.configure(bg=BACKGROUND)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.configure_style()

        header = ttk.Frame(root, style="Panel.TFrame", padding=(14, 9))
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="FACE RANKING", style="Panel.TLabel", font=("Consolas", 13, "bold")).pack(side="left")
        ttk.Label(header, text="ComfyUI 8192  /  Local", style="Muted.TLabel").pack(side="right")
        self.build_controls()
        self.build_results()
        ttk.Label(root, textvariable=self.status, style="Muted.TLabel", padding=(14, 8)).grid(row=3, sticky="ew")
        self.change_mode()

    def configure_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", background=BACKGROUND, foreground=TEXT, font=FONT)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("Panel.TLabel", background=PANEL)
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED)
        style.configure("TButton", background=CONTROL, bordercolor=CONTROL, padding=(9, 5))
        style.map("TButton", background=[("active", "#232a33")], foreground=[("disabled", MUTED)])
        style.configure("Run.TButton", background=ACCENT, foreground=BACKGROUND, bordercolor=ACCENT)
        style.map("Run.TButton", background=[("disabled", CONTROL), ("active", "#93caff")],
                  foreground=[("disabled", MUTED)])
        for control in ("TEntry", "TSpinbox"):
            style.configure(control, fieldbackground=CONTROL, insertcolor=TEXT, bordercolor=CONTROL,
                            lightcolor=CONTROL, darkcolor=CONTROL, arrowcolor=TEXT, padding=(5, 4))
            style.map(control, bordercolor=[("focus", ACCENT)])
        style.configure("TCombobox", fieldbackground=CONTROL, arrowcolor=TEXT, padding=(5, 4), bordercolor=CONTROL)
        style.map("TCombobox", fieldbackground=[("readonly", CONTROL)], foreground=[("readonly", TEXT)],
                  selectbackground=[("readonly", CONTROL)], selectforeground=[("readonly", TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", CONTROL)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        style.configure("TRadiobutton", indicatorbackground=CONTROL, indicatorforeground=ACCENT)
        for control in ("TRadiobutton", "TCheckbutton"):
            style.map(control, background=[("active", CONTROL), ("focus", CONTROL)],
                      foreground=[("active", TEXT), ("focus", TEXT)])
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, rowheight=29, borderwidth=0)
        style.configure("Treeview.Heading", background=CONTROL, foreground=MUTED, relief="flat", font=FONT)
        style.map("Treeview", background=[("selected", "#223950")], foreground=[("selected", "#e9f3fd")])
        style.configure("Vertical.TScrollbar", background=CONTROL, troughcolor=PANEL, arrowcolor=TEXT,
                        bordercolor=PANEL, lightcolor=CONTROL, darkcolor=CONTROL)

    def build_controls(self):
        form = ttk.Frame(self.root, padding=(14, 12))
        form.grid(row=1, sticky="ew")
        form.columnconfigure(1, weight=1)
        modes = ttk.Frame(form)
        modes.grid(row=0, columnspan=3, sticky="w", pady=(0, 10))
        for label, mode in (("Generate Flux edits", "generate"), ("Swap with SAM3", "swap"), ("Rank existing images", "rank")):
            ttk.Radiobutton(modes, text=label, value=mode, variable=self.mode, command=self.change_mode).pack(
                side="left", padx=(0, 20)
            )

        self.reference_label = ttk.Label(form, text="Reference photo", width=15)
        self.reference_label.grid(row=1, column=0, sticky="w", padx=(0, 12), pady=(0, 8))
        self.reference_entry = ttk.Entry(form, textvariable=self.reference)
        self.reference_entry.grid(row=1, column=1, sticky="ew", pady=(0, 8))
        ttk.Button(form, text="Browse…", command=self.choose_reference).grid(row=1, column=2, padx=(8, 0), pady=(0, 8))

        self.generate_form = ttk.Frame(form)
        self.generate_form.columnconfigure(1, weight=1)
        ttk.Label(self.generate_form, text="Edit prompt").grid(row=0, column=0, sticky="nw", padx=(0, 12))
        self.prompt = tk.Text(self.generate_form, height=3, wrap="word", font=FONT, bg=CONTROL, fg=TEXT,
                              insertbackground=TEXT, selectbackground="#223950", relief="flat", padx=6, pady=6,
                              highlightcolor=ACCENT, highlightbackground=CONTROL, highlightthickness=1)
        self.prompt.grid(row=0, column=1, sticky="ew")
        lora_row = ttk.Frame(self.generate_form)
        lora_row.grid(row=1, column=1, sticky="ew", pady=(6, 0))
        ttk.Button(lora_row, text="Add LoRAs…", command=self.choose_loras).pack(side="left", padx=(0, 8))
        ttk.Label(lora_row, textvariable=self.lora_summary).pack(side="left")

        self.rank_form = ttk.Frame(form)
        self.rank_form.columnconfigure(1, weight=1)
        ttk.Label(self.rank_form, text="Image folder").grid(row=0, column=0, sticky="w", padx=(0, 12))
        ttk.Entry(self.rank_form, textvariable=self.images).grid(row=0, column=1, sticky="ew")
        ttk.Button(self.rank_form, text="Browse…", command=self.choose_folder).grid(row=0, column=2, padx=(8, 0))

        self.swap_form = ttk.Frame(form)
        self.swap_form.columnconfigure(1, weight=1)
        ttk.Label(self.swap_form, text="Identity photo", width=15).grid(row=0, column=0, sticky="w", padx=(0, 12))
        ttk.Entry(self.swap_form, textvariable=self.identity).grid(row=0, column=1, sticky="ew")
        ttk.Button(self.swap_form, text="Browse…", command=lambda: self.choose_photo(self.identity, "Choose the identity photo")).grid(
            row=0, column=2, padx=(8, 0)
        )
        ttk.Checkbutton(self.swap_form, text="Replace whole head, including hair", variable=self.whole_head).grid(
            row=1, column=1, sticky="w", pady=(7, 0)
        )

        actions = ttk.Frame(form)
        actions.grid(row=3, columnspan=3, sticky="ew", pady=(10, 0))
        self.generation_count = ttk.Frame(actions)
        ttk.Label(self.generation_count, text="Images").pack(side="left", padx=(0, 6))
        ttk.Spinbox(self.generation_count, from_=1, to=float("inf"), width=5, textvariable=self.count).pack(side="left")
        self.keep = ttk.Frame(actions)
        ttk.Label(self.keep, text="Keep top").pack(side="left", padx=(0, 6))
        ttk.Spinbox(self.keep, from_=1, to=float("inf"), width=5, textvariable=self.top).pack(side="left")
        self.start = ttk.Button(actions, style="Run.TButton", command=self.start_batch)
        self.start.pack(side="right")

    def build_results(self):
        split = ttk.Panedwindow(self.root, orient="horizontal")
        split.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 4))

        viewer = ttk.Frame(split, style="Panel.TFrame", padding=8)
        split.add(viewer, weight=1)
        viewer.columnconfigure(0, weight=1)
        viewer.rowconfigure(1, weight=1)
        ttk.Label(viewer, text="SELECTED IMAGE", style="Muted.TLabel").grid(row=0, sticky="ew")
        self.preview = ttk.Label(viewer, text="Select a result to preview.", width=30,
                                 anchor="center", style="Panel.TLabel")
        self.preview.grid(row=1, sticky="nsew", pady=5)
        self.preview.bind("<Configure>", self.resize_preview)

        results = ttk.Frame(split, style="Panel.TFrame", padding=8)
        split.add(results, weight=2)
        results.columnconfigure(0, weight=1)
        results.rowconfigure(1, weight=1)
        ttk.Label(results, text="RESULTS  /  Highest face score first", style="Muted.TLabel").grid(row=0, sticky="ew")
        columns = ("rank", "score", "seed", "file")
        self.table = ttk.Treeview(results, columns=columns, show="headings", selectmode="browse", height=4)
        for column, title, width in zip(columns, ("Rank", "Face score", "Seed", "Original image"), (53, 101, 132, 192)):
            self.table.heading(column, text=title, anchor="w")
            self.table.column(column, width=width, minwidth=50, stretch=column == "file")
        self.table.grid(row=1, column=0, sticky="nsew", pady=5)
        scrollbar = ttk.Scrollbar(results, orient="vertical", command=self.table.yview)

        def scroll_range(first, last):
            scrollbar.set(first, last)
            if float(first) == 0 and float(last) == 1:
                scrollbar.grid_remove()
            else:
                scrollbar.grid(row=1, column=1, sticky="ns", pady=5)

        self.table.configure(yscrollcommand=scroll_range)
        self.table.bind("<<TreeviewSelect>>", self.show_selection)
        self.table.bind("<Double-1>", self.open_image)
        self.table.bind("<Return>", self.open_image)
        ttk.Label(results, textvariable=self.selected_status, style="Muted.TLabel", wraplength=360).grid(
            row=2, column=0, sticky="ew"
        )

        buttons = ttk.Frame(results, style="Panel.TFrame")
        buttons.grid(row=3, column=0, sticky="ew", pady=(7, 0))
        self.image_button = ttk.Button(buttons, text="Open image", command=self.open_image, state="disabled")
        self.image_button.grid(row=0, column=0, sticky="w", padx=(0, 6))
        self.save_button = ttk.Button(buttons, text="Save photo…", command=self.save_photo, state="disabled")
        self.save_button.grid(row=0, column=1, sticky="w", padx=(0, 6))
        self.recycle_button = ttk.Button(buttons, text="Recycle photo…", command=self.recycle_photo, state="disabled")
        self.recycle_button.grid(row=0, column=2, sticky="w")
        self.folder_button = ttk.Button(buttons, text="Open shortlist", command=self.open_folder, state="disabled")
        self.folder_button.grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.mask_button = ttk.Button(buttons, text="Open SAM3 masks", command=self.open_masks)
        self.mask_button.grid(row=1, column=1, sticky="w", pady=(4, 0))
        self.mask_button.grid_remove()

    def change_mode(self):
        mode = self.mode.get()
        forms = {"generate": self.generate_form, "rank": self.rank_form, "swap": self.swap_form}
        for form in forms.values():
            form.grid_remove()
        forms[mode].grid(row=2, columnspan=3, sticky="ew")
        self.reference_label.configure(text="Body photo" if mode == "swap" else "Reference photo")
        self.reference_entry.configure(textvariable=self.body if mode == "swap" else self.reference)
        self.generation_count.pack_forget()
        self.keep.pack_forget()
        if mode != "swap":
            self.keep.pack(side="left")
        if mode == "generate":
            self.generation_count.pack(side="left", before=self.keep, padx=(0, 14))
        labels = {"generate": "Generate and rank", "rank": "Rank images", "swap": "Swap and score"}
        self.start.configure(text=labels[mode], width=22)

    def choose_reference(self):
        if self.mode.get() == "swap":
            self.choose_photo(self.body, "Choose the body photo")
        else:
            self.choose_photo(self.reference, "Choose a reference photo")

    def choose_photo(self, value, title):
        photo = filedialog.askopenfilename(parent=self.root, title=title,
                                          filetypes=[("Images", "*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.ppm"),
                                                     ("All files", "*.*")])
        if photo:
            value.set(photo)

    def choose_folder(self):
        folder = filedialog.askdirectory(parent=self.root, title="Choose the folder containing your edits")
        if folder:
            self.images.set(folder)

    def choose_loras(self):
        try:
            names = available_loras()
        except (OSError, ValueError, RuntimeError) as error:
            self.status.set(f"Could not load LoRAs. Check that ComfyUI 8192 is running. {error}")
            return
        if not names:
            self.status.set("ComfyUI 8192 has no installed LoRAs.")
            return
        picker = LoraPicker(self.root, names, self.loras)
        self.root.wait_window(picker)
        if picker.result is not None:
            self.loras = picker.result
            count = len(self.loras)
            label = "None selected" if not count else f"{count} {'LoRA' if count == 1 else 'LoRAs'} selected"
            self.lora_summary.set(label)

    def start_batch(self):
        if self.mode.get() == "swap":
            self.start_head_swap()
            return
        reference = Path(self.reference.get().strip())
        if not reference.is_file():
            self.status.set("Choose a reference photo first.")
            return
        try:
            top = int(self.top.get())
            count = int(self.count.get()) if self.mode.get() == "generate" else 1
            if top < 1 or count < 1:
                raise ValueError
        except ValueError:
            self.status.set("Images and Keep top must be positive whole numbers.")
            return

        images = None
        instruction = ""
        if self.mode.get() == "rank":
            folder = self.images.get().strip()
            if not folder or not Path(folder).is_dir():
                self.status.set("Choose the folder containing your output images.")
                return
            images = Path(folder).resolve()
        else:
            instruction = self.prompt.get("1.0", "end-1c").strip()
            if not instruction:
                self.status.set("Enter an edit prompt first.")
                return

        self.start_operation(run_batch, reference.resolve(), images=images, instruction=instruction, count=count, top=top,
                             loras=self.loras)

    def start_head_swap(self):
        body = Path(self.body.get().strip())
        identity = Path(self.identity.get().strip())
        if not body.is_file() or not identity.is_file():
            self.status.set("Choose a body photo and an identity photo first.")
            return
        from head_swap import swap_head

        self.start_operation(swap_head, body.resolve(), identity.resolve(), whole_head=self.whole_head.get())

    def start_operation(self, operation, *args, **options):
        self.start.state(["disabled"])
        self.status.set("Preparing images…")
        Thread(target=self.process, args=(operation, *args), kwargs=options).start()
        self.root.after(100, self.check_events)

    def process(self, operation, *args, **options):
        try:
            result = operation(INSTALL, *args, progress=self.events.put, **options)
        except Exception as error:
            self.events.put(error)
        else:
            self.events.put(result)

    def check_events(self):
        while True:
            try:
                event = self.events.get_nowait()
            except Empty:
                self.root.after(100, self.check_events)
                return
            if isinstance(event, str):
                self.status.set(event)
                continue
            if self.closing:
                self.root.destroy()
                return
            self.start.state(["!disabled"])
            if isinstance(event, BatchResult):
                self.show_results(event)
            else:
                self.status.set(str(event))
            return

    def close(self):
        if self.start.instate(["disabled"]):
            self.closing = True
            self.root.withdraw()
        else:
            self.root.destroy()

    def show_results(self, result: BatchResult):
        self.table.delete(*self.table.get_children())
        self.rows.clear()
        self.folder = result.folder
        self.folder_button.state(["!disabled"])
        if (result.folder.parent / "masks").is_dir():
            self.table.configure(displaycolumns=("rank", "score", "file"))
            self.mask_button.grid()
        else:
            self.table.configure(displaycolumns="#all")
            self.mask_button.grid_remove()
        with (result.folder / "ranking.csv").open(newline="", encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                filename = Path(row["original_file"]).name or "—"
                score = f"{float(row['face_similarity']):.3f}" if row["face_similarity"] else "Unavailable"
                item = self.table.insert("", "end", values=(row["rank"] or "—", score, row["seed"] or "—", filename))
                self.rows[item] = row
        items = self.table.get_children()
        if items:
            self.table.selection_set(items[0])
        self.status.set(f"Scored {result.scored} of {result.total} images. Results and ranking.csv saved.")

    def selected_files(self) -> tuple[Path, ...]:
        selection = self.table.selection()
        if selection and (row := self.rows.get(selection[0])):
            paths = []
            if row["shortlist_file"]:
                paths.append(self.folder / row["shortlist_file"])
            if row["original_file"]:
                paths.append(Path(row["original_file"]))
            return tuple(path for path in dict.fromkeys(paths) if path.is_file())
        return ()

    def selected_image(self) -> Path | None:
        files = self.selected_files()
        return files[0] if files else None

    def resize_preview(self, _event):
        if self.table.selection():
            self.show_selection()

    def show_selection(self, _event=None):
        selection = self.table.selection()
        row = self.rows.get(selection[0], {}) if selection else {}
        self.selected_status.set(row.get("issue", ""))
        image = self.selected_image()
        for button in (self.image_button, self.save_button, self.recycle_button):
            button.state(["!disabled" if image is not None else "disabled"])
        if image is None:
            self.preview.configure(image="", text="Preview unavailable." if selection else "Select a result to preview.")
            return
        try:
            with Image.open(image) as opened:
                frame = ImageOps.exif_transpose(opened).convert("RGB")
                frame.thumbnail((max(1, self.preview.winfo_width() - 4), max(1, self.preview.winfo_height() - 4)))
                self.preview_photo = ImageTk.PhotoImage(frame)
        except OSError:
            self.preview.configure(image="", text="Preview unavailable.")
        else:
            self.preview.configure(image=self.preview_photo, text="")

    def open_image(self, _event=None):
        if image := self.selected_image():
            self.open_path(image)

    def save_photo(self):
        image = self.selected_image()
        if image is None:
            return
        destination = filedialog.asksaveasfilename(parent=self.root, title="Save a copy of this photo",
                                                   initialfile=image.name, defaultextension=image.suffix,
                                                   filetypes=[("Image", f"*{image.suffix}")])
        if not destination:
            return
        target = Path(destination)
        if target.suffix.lower() != image.suffix.lower():
            self.status.set(f"Use {image.suffix} to save a copy in the original format.")
            return
        try:
            shutil.copyfile(image, target)
        except OSError as error:
            self.status.set(str(error))
        else:
            self.status.set(f"Saved {target.name}")

    def recycle_photo(self):
        files = self.selected_files()
        if not files:
            return
        selection = self.table.selection()[0]
        details = "\n\n".join(str(path) for path in files)
        if not messagebox.askyesno("Recycle photo", f"Move these files to the Windows Recycle Bin?\n\n{details}",
                                   parent=self.root, icon="warning", default="no"):
            return
        try:
            for path in files:
                recycle_file(path)
        except OSError as error:
            self.status.set(str(error))
            self.show_selection()
        else:
            del self.rows[selection]
            self.table.delete(selection)
            if remaining := self.table.get_children():
                self.table.selection_set(remaining[0])
            self.show_selection()
            self.status.set("Photo moved to the Windows Recycle Bin.")

    def open_folder(self):
        if self.folder:
            self.open_path(self.folder)

    def open_masks(self):
        if self.folder:
            self.open_path(self.folder.parent / "masks")

    def open_path(self, path):
        try:
            os.startfile(path)
        except OSError as error:
            self.status.set(str(error))


if __name__ == "__main__":
    root = tk.Tk()
    RankingWindow(root)
    root.mainloop()
