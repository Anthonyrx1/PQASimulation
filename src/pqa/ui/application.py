"""Tk application window and screen switching."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from tkinter import Tk, messagebox, ttk

from pqa.ui.dashboard import Dashboard
from pqa.ui.menu import StartupMenu, StartCallback
from pqa.ui.views.logger import LoggerView
from pqa.domain.settings import PQASettings


class DesktopApplication:
    """Owns the Tk root and keeps infrastructure callbacks outside the UI."""

    def __init__(self) -> None:
        self.root = Tk()
        self.root.title("Power Quality Analyzer")
        self.root.geometry("1120x700")
        self.root.minsize(900, 580)
        style = ttk.Style(self.root)
        style.configure("PqaTitle.TLabel", font=("Segoe UI", 18, "bold"))
        style.configure(
            "PqaMenuTitle.TLabel",
            font=("Segoe UI", 18, "bold"),
            foreground="#16364b",
        )
        style.configure("PqaHeader.TFrame", background="#15384e")
        style.configure(
            "PqaHeaderTitle.TLabel",
            background="#15384e",
            foreground="#ffffff",
            font=("Segoe UI", 16, "bold"),
        )
        style.configure(
            "PqaMeta.TLabel",
            background="#15384e",
            foreground="#d9e7ee",
        )
        style.configure("PqaNav.TFrame", background="#e4eaee")
        style.configure("PqaNav.TButton", font=("Segoe UI", 9, "bold"), padding=(8, 9))
        style.configure("PqaSubheading.TLabel", font=("Segoe UI", 11))
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"))
        style.configure(
            "Status.TLabel",
            font=("Segoe UI", 10, "bold"),
            foreground="#15384e",
            background="#f4c542",
        )
        style.configure("Treeview", rowheight=28)
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        self._screen: ttk.Frame | None = None
        self.dashboard: Dashboard | None = None
        self.history_view: LoggerView | None = None

    def show_menu(
        self,
        on_start: StartCallback,
        on_history: Callable[[], None] | None = None,
    ) -> None:
        self._replace_screen()
        self.dashboard = None
        self.history_view = None
        try:
            self.root.config(menu="")
        except Exception:
            pass
        self._screen = StartupMenu(self.root, on_start, on_history)
        self._screen.pack(fill="both", expand=True)

    def show_dashboard(
        self,
        metadata: Mapping[str, object],
        on_stop: Callable[[], None],
        on_new_session: Callable[[], None],
        settings: PQASettings | None = None,
        on_exit: Callable[[], None] | None = None,
        on_history_refresh: Callable[[], None] | None = None,
        on_history_load: Callable[[str], None] | None = None,
        on_history_export: Callable[[str, str], None] | None = None,
    ) -> Dashboard:
        self._replace_screen()
        dashboard = Dashboard(
            self.root,
            metadata,
            on_stop,
            on_new_session,
            settings,
            on_exit,
            on_history_refresh,
            on_history_load,
            on_history_export,
        )
        self.dashboard = dashboard
        logger = dashboard.views.get("logger")
        self.history_view = logger if isinstance(logger, LoggerView) else None
        self._screen = dashboard
        dashboard.pack(fill="both", expand=True)
        return dashboard

    def show_history(
        self,
        on_refresh: Callable[[], None],
        on_load: Callable[[str], None],
        on_export: Callable[[str, str], None],
        on_back: Callable[[], None],
    ) -> LoggerView:
        self._replace_screen()
        self.dashboard = None
        try:
            self.root.config(menu="")
        except Exception:
            pass
        view = LoggerView(
            self.root,
            on_refresh=on_refresh,
            on_load=on_load,
            on_export=on_export,
            on_back=on_back,
        )
        self.history_view = view
        self._screen = view
        view.pack(fill="both", expand=True)
        return view

    def show_error(self, title: str, message: str) -> None:
        messagebox.showerror(title, message, parent=self.root)

    def run(self) -> None:
        self.root.mainloop()

    def destroy(self) -> None:
        self.root.destroy()

    def withdraw(self) -> None:
        self.root.withdraw()

    def _replace_screen(self) -> None:
        if self._screen is not None:
            self._screen.destroy()
            self._screen = None
