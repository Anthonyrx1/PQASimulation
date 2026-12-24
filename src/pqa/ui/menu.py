"""Startup input selection screen."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from tkinter import filedialog, StringVar, ttk


StartCallback = Callable[[str, Mapping[str, str]], None]


class StartupMenu(ttk.Frame):
    """Choose a waveform file or a seeded randomized simulation."""

    def __init__(
        self,
        parent: ttk.Misc,
        on_start: StartCallback,
        on_history: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent, padding=28)
        self._on_start = on_start
        self._on_history = on_history
        self._mode = StringVar(value="random")
        self._file_path = StringVar()
        self._duration = StringVar(value="2.0")
        self._seed = StringVar()

        ttk.Label(
            self,
            text="POWER QUALITY ANALYZER",
            style="PqaMenuTitle.TLabel",
        ).pack(anchor="w", pady=(0, 6))
        ttk.Label(
            self,
            text="Select a measurement input to begin a session.",
            style="PqaSubheading.TLabel",
        ).pack(anchor="w", pady=(0, 22))

        self._build_file_mode()
        self._build_random_mode()
        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=(24, 0))
        self.history_button: ttk.Button | None = None
        if self._on_history is not None:
            self.history_button = ttk.Button(
                actions,
                text="Logger / History",
                command=self._on_history,
            )
            self.history_button.pack(side="left")
        ttk.Button(
            actions,
            text="Start Session",
            style="Accent.TButton",
            command=self._start,
        ).pack(side="right", ipadx=16, ipady=6)

    def _build_file_mode(self) -> None:
        frame = ttk.LabelFrame(self, text="User waveform file input", padding=16)
        frame.pack(fill="x", pady=(0, 16))
        ttk.Radiobutton(
            frame,
            text="Load CSV, JSON, or COMTRADE waveform",
            variable=self._mode,
            value="file",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        ttk.Entry(frame, textvariable=self._file_path, state="readonly").grid(
            row=1, column=0, sticky="ew", padx=(0, 12)
        )
        ttk.Button(frame, text="Browse...", command=self._browse).grid(
            row=1, column=1, sticky="e"
        )
        frame.columnconfigure(0, weight=1)

    def _build_random_mode(self) -> None:
        frame = ttk.LabelFrame(
            self,
            text="Randomized standards-informed simulation",
            padding=16,
        )
        frame.pack(fill="x")
        ttk.Radiobutton(
            frame,
            text="Generate a finite reproducible scenario",
            variable=self._mode,
            value="random",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        ttk.Label(frame, text="Duration (seconds)").grid(
            row=1, column=0, sticky="w", padx=(0, 12), pady=4
        )
        ttk.Entry(frame, textvariable=self._duration, width=18).grid(
            row=1, column=1, sticky="w", pady=4
        )
        ttk.Label(frame, text="Seed (optional; blank generates one)").grid(
            row=2, column=0, sticky="w", padx=(0, 12), pady=4
        )
        ttk.Entry(frame, textvariable=self._seed, width=18).grid(
            row=2, column=1, sticky="w", pady=4
        )

    def _browse(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self,
            title="Select waveform input",
            filetypes=(
                ("Supported waveforms", "*.csv *.json *.cfg *.dat"),
                ("CSV waveforms", "*.csv"),
                ("JSON waveforms", "*.json"),
                ("COMTRADE configuration", "*.cfg"),
                ("COMTRADE data", "*.dat"),
                ("All files", "*.*"),
            ),
        )
        if selected:
            self._file_path.set(selected)
            self._mode.set("file")

    def _start(self) -> None:
        options = {
            "path": self._file_path.get().strip(),
            "duration_seconds": self._duration.get().strip(),
            "seed": self._seed.get().strip(),
        }
        self._on_start(self._mode.get(), options)