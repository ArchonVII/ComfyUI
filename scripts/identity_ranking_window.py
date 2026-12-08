"""Windows window for the local ComfyUI identity ranking tool."""

from __future__ import annotations

import csv
import os
import tkinter as tk
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, ttk

from PIL import Image, ImageOps, ImageTk

from rank_identity_images import BatchResult, run_batch


INSTALL = Path(__file__).resolve().parents[1]
BACKGROUND = "#0a0c10"
PANEL = "#0d1116"
CONTROL = "#1a1f26"
TEXT = "#d8dde2"
MUTED = "#a1abb8"
ACCENT = "#5fb1ff"
FONT = ("Consolas", 11)


class RankingWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.mode = tk.StringVar(value="generate")
        self.reference = tk.StringVar()
        self.images = tk.StringVar()
        self.count = tk.StringVar(value="8")
        self.top = tk.StringVar(value="3")
        self.status = tk.StringVar(value="Choose a reference image to begin.")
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
        style.configure("TRadiobutton", indicatorbackground=CONTROL, indicatorforeground=ACCENT)
        style.map("TRadiobutton", background=[("active", CONTROL), ("focus", CONTROL)],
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
        for label, mode in (("Generate Flux edits", "generate"), ("Rank existing images", "rank")):
            ttk.Radiobutton(modes, text=label, value=mode, variable=self.mode, command=self.change_mode).pack(
                side="left", padx=(0, 20)
            )

        ttk.Label(form, text="Reference photo").grid(row=1, column=0, sticky="w", padx=(0, 12), pady=(0, 8))
        ttk.Entry(form, textvariable=self.reference).grid(row=1, column=1, sticky="ew", pady=(0, 8))
        ttk.Button(form, text="Browse…", command=self.choose_reference).grid(row=1, column=2, padx=(8, 0), pady=(0, 8))

        self.generate_form = ttk.Frame(form)
        self.generate_form.columnconfigure(1, weight=1)
        ttk.Label(self.generate_form, text="Edit prompt").grid(row=0, column=0, sticky="nw", padx=(0, 12))
        self.prompt = tk.Text(self.generate_form, height=3, wrap="word", font=FONT, bg=CONTROL, fg=TEXT,
                              insertbackground=TEXT, selectbackground="#223950", relief="flat", padx=6, pady=6,
                              highlightcolor=ACCENT, highlightbackground=CONTROL, highlightthickness=1)
        self.prompt.grid(row=0, column=1, sticky="ew")

        self.rank_form = ttk.Frame(form)
        self.rank_form.columnconfigure(1, weight=1)
        ttk.Label(self.rank_form, text="Image folder").grid(row=0, column=0, sticky="w", padx=(0, 12))
        ttk.Entry(self.rank_form, textvariable=self.images).grid(row=0, column=1, sticky="ew")
        ttk.Button(self.rank_form, text="Browse…", command=self.choose_folder).grid(row=0, column=2, padx=(8, 0))

        actions = ttk.Frame(form)
        actions.grid(row=3, columnspan=3, sticky="ew", pady=(10, 0))
        self.generation_count = ttk.Frame(actions)
        ttk.Label(self.generation_count, text="Images").pack(side="left", padx=(0, 6))
        ttk.Spinbox(self.generation_count, from_=1, to=float("inf"), width=5, textvariable=self.count).pack(side="left")
        self.keep_label = ttk.Label(actions, text="Keep top")
        self.keep_label.pack(side="left", padx=(0, 6))
        ttk.Spinbox(actions, from_=1, to=float("inf"), width=5, textvariable=self.top).pack(side="left")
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
        self.image_button.pack(side="left", padx=(0, 6))
        self.folder_button = ttk.Button(buttons, text="Open shortlist", command=self.open_folder, state="disabled")
        self.folder_button.pack(side="left")

    def change_mode(self):
        if self.mode.get() == "generate":
            self.rank_form.grid_remove()
            self.generate_form.grid(row=2, columnspan=3, sticky="ew")
            self.generation_count.pack(side="left", before=self.keep_label, padx=(0, 14))
            self.start.configure(text="Generate and rank", width=22)
        else:
            self.generate_form.grid_remove()
            self.rank_form.grid(row=2, columnspan=3, sticky="ew")
            self.generation_count.pack_forget()
            self.start.configure(text="Rank images", width=22)

    def choose_reference(self):
        photo = filedialog.askopenfilename(parent=self.root, title="Choose a reference photo",
                                          filetypes=[("Images", "*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.ppm"),
                                                     ("All files", "*.*")])
        if photo:
            self.reference.set(photo)

    def choose_folder(self):
        folder = filedialog.askdirectory(parent=self.root, title="Choose the folder containing your edits")
        if folder:
            self.images.set(folder)

    def start_batch(self):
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

        self.start.state(["disabled"])
        self.status.set("Preparing the batch…")
        Thread(target=self.process_batch, args=(reference.resolve(), images, instruction, count, top)).start()
        self.root.after(100, self.check_events)

    def process_batch(self, reference, images, instruction, count, top):
        try:
            result = run_batch(INSTALL, reference, images=images, instruction=instruction, count=count, top=top,
                               progress=self.events.put)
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
        with (result.folder / "ranking.csv").open(newline="", encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                filename = Path(row["original_file"]).name or "—"
                score = f"{float(row['face_similarity']):.3f}" if row["face_similarity"] else "Unavailable"
                item = self.table.insert("", "end", values=(row["rank"] or "—", score, row["seed"] or "—", filename))
                self.rows[item] = row
        items = self.table.get_children()
        if items:
            self.table.selection_set(items[0])
        self.status.set(f"Scored {result.scored} of {result.total} images. Shortlist and ranking.csv saved.")

    def selected_image(self) -> Path | None:
        selection = self.table.selection()
        if selection and (row := self.rows.get(selection[0])):
            if row["shortlist_file"]:
                return self.folder / row["shortlist_file"]
            if row["original_file"]:
                return Path(row["original_file"])
        return None

    def resize_preview(self, _event):
        if self.table.selection():
            self.show_selection()

    def show_selection(self, _event=None):
        selection = self.table.selection()
        row = self.rows.get(selection[0], {}) if selection else {}
        self.selected_status.set(row.get("issue", ""))
        image = self.selected_image()
        if image is None:
            self.preview.configure(image="", text="Preview unavailable." if selection else "Select a result to preview.")
            self.image_button.state(["disabled"])
            return
        self.image_button.state(["!disabled"])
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

    def open_folder(self):
        if self.folder:
            self.open_path(self.folder)

    def open_path(self, path):
        try:
            os.startfile(path)
        except OSError as error:
            self.status.set(str(error))


if __name__ == "__main__":
    root = tk.Tk()
    RankingWindow(root)
    root.mainloop()
