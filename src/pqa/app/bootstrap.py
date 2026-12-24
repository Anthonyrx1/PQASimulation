"""Application composition root for configuration, sessions, and UI callbacks."""

from __future__ import annotations

import logging
import queue
import sys
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from pqa.app.session import Session, SessionState
from pqa.config.loader import load_settings
from pqa.domain.ports import EnginePort, SinkPort
from pqa.domain.results import HistoricalSession, SessionSummary
from pqa.domain.settings import PQASettings
from pqa.engine_bridge.native_engine import NativeEngine
from pqa.recording.history import SessionHistoryReader
from pqa.recording.report import SessionReportBuilder
from pqa.recording.session_log import SessionLog
from pqa.sources.file_source import FileSource
from pqa.sources.random_scenario import RandomScenarioSource
from pqa.ui.application import DesktopApplication
from pqa.ui.views.logger import LoggerView


_LOGGER = logging.getLogger("pqa")
_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True, slots=True)
class _HistoryWorkerError:
    message: str


def load_application_settings(config_dir: str | Path | None = None) -> PQASettings:
    """Load validated settings from the repository config directory by default."""
    location = Path(config_dir) if config_dir is not None else _REPOSITORY_ROOT / "config"
    return load_settings(location)


def build_engine_config(settings: PQASettings) -> dict[str, Any]:
    """Translate domain settings into the native engine's public config keys."""
    return {
        "nominal_frequency_hz": settings.nominal.fundamental_frequency_hz,
        "u_din": settings.nominal.voltage_rms_l_n,
        "nominal_current": settings.nominal.current_rms,
        "sample_rate": settings.sampling.sample_rate,
        "block_size": settings.sampling.block_size,
        "h_max": settings.features.h_max,
        "output_capacity": settings.features.output_capacity,
        "enabled_analyzers": list(settings.features.enabled_analyzers),
        "tracking_minimum_amplitude": (
            settings.features.tracking_minimum_fraction_of_u_din
            * settings.nominal.voltage_rms_l_n
        ),
        "thresholds": {
            "dip_fraction": settings.thresholds.dip_fraction,
            "swell_fraction": settings.thresholds.swell_fraction,
            "interruption_fraction": settings.thresholds.interruption_fraction,
            "hysteresis_fraction": settings.thresholds.hysteresis_fraction,
            "transient_fraction": settings.thresholds.transient_fraction,
            "inrush_multiplier": settings.thresholds.inrush_multiplier,
        },
        "signaling_frequencies_hz": list(settings.features.signaling_frequencies_hz),
        "flicker": {
            "pst_interval_seconds": settings.features.flicker.pst_interval_seconds,
            "plt_window_seconds": settings.features.flicker.plt_window_seconds,
            "nominal_voltage_v": settings.features.flicker.nominal_voltage_v,
            "nominal_frequency_hz": settings.features.flicker.nominal_frequency_hz,
        },
    }


def create_source(
    settings: PQASettings,
    mode: str,
    options: Mapping[str, object] | None = None,
) -> FileSource | RandomScenarioSource:
    """Create the selected finite source from validated application settings."""
    options = options or {}
    if mode == "file":
        path = str(options.get("path", "")).strip()
        if not path:
            raise ValueError("Select a waveform file before starting the session.")
        return FileSource(path, settings)
    if mode == "random":
        try:
            duration = float(options.get("duration_seconds", 2.0))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Duration must be a positive number of seconds.") from exc
        raw_seed = options.get("seed")
        if raw_seed is None or str(raw_seed).strip() == "":
            seed = None
        else:
            try:
                seed = int(str(raw_seed).strip())
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("Seed must be an integer or left blank.") from exc
            if str(raw_seed).strip() not in (str(seed), f"+{seed}"):
                raise ValueError("Seed must be an integer or left blank.")
        return RandomScenarioSource(settings, duration_seconds=duration, seed=seed)
    raise ValueError(f"Unknown input mode: {mode!r}")


def create_session(
    settings: PQASettings,
    mode: str,
    options: Mapping[str, object] | None = None,
    *,
    log_directory: str | Path = "logs",
    engine_factory: Callable[[dict[str, Any]], EnginePort] | None = None,
    sink_factory: Callable[..., SinkPort] | None = None,
) -> Session:
    """Build a fresh source, native engine, and log sink for one session."""
    source = create_source(settings, mode, options)
    make_engine = engine_factory or NativeEngine
    make_sink = sink_factory or SessionLog
    engine = make_engine(build_engine_config(settings))
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    log_path = Path(log_directory) / f"session_{timestamp}.jsonl"
    sink = make_sink(
        log_path,
        {
            "input_mode": mode,
            "sample_rate": settings.sampling.sample_rate,
        },
    )
    return Session(source, engine, sink)


def main() -> None:
    """Start the desktop application without import-time GUI side effects."""
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        application = DesktopApplication()
    except (ImportError, OSError, RuntimeError):
        _LOGGER.exception("Unable to initialize the PQA application")
        return
    try:
        settings = load_application_settings()
    except (OSError, TypeError, ValueError) as exc:
        _LOGGER.exception("Unable to load PQA configuration")
        application.show_error("PQA startup error", str(exc))
        application.destroy()
        return

    active_session: Session | None = None
    active_logger: LoggerView | None = None
    poll_scheduled = False
    history_poll_scheduled = False
    history_pending = 0
    history_refresh_generation = 0
    close_requested = False
    menu_requested = False
    reported_session_error = False
    history_reader = SessionHistoryReader()
    report_builder = SessionReportBuilder()
    history_results: queue.Queue[tuple[str, LoggerView, int, object]] = queue.Queue()

    def show_menu() -> None:
        nonlocal active_logger
        active_logger = None
        application.show_menu(start_session, open_history)

    def schedule_history_poll() -> None:
        nonlocal history_poll_scheduled
        if not history_poll_scheduled and not close_requested:
            history_poll_scheduled = True
            application.root.after(50, poll_history)

    def launch_history_worker(
        kind: str,
        target: LoggerView,
        generation: int,
        operation: Callable[[], object],
    ) -> None:
        nonlocal history_pending
        history_pending += 1

        def run() -> None:
            try:
                result: object = operation()
            except Exception as exc:
                _LOGGER.exception("Logger / History %s operation failed", kind)
                result = _HistoryWorkerError(str(exc))
            history_results.put((kind, target, generation, result))

        threading.Thread(
            target=run,
            name=f"pqa-history-{kind}",
            daemon=True,
        ).start()
        schedule_history_poll()

    def refresh_history() -> None:
        nonlocal history_refresh_generation
        target = active_logger
        if target is None:
            return
        history_refresh_generation += 1
        launch_history_worker(
            "list",
            target,
            history_refresh_generation,
            history_reader.list_sessions,
        )

    def load_history(session_path: str) -> None:
        target = active_logger
        if target is None:
            return
        generation = target.load_generation
        launch_history_worker(
            "load",
            target,
            generation,
            lambda: (session_path, history_reader.load_session(session_path)),
        )

    def export_history(session_path: str, destination: str) -> None:
        target = active_logger
        if target is None:
            return
        generation = target.load_generation

        def export() -> tuple[str, str]:
            history = history_reader.load_session(session_path)
            report_builder.export(history, destination)
            return session_path, destination

        launch_history_worker("export", target, generation, export)

    def poll_history() -> None:
        nonlocal history_poll_scheduled, history_pending
        history_poll_scheduled = False
        if close_requested:
            return
        while True:
            try:
                kind, target, generation, result = history_results.get_nowait()
            except queue.Empty:
                break
            history_pending = max(0, history_pending - 1)
            try:
                current = (
                    target is active_logger
                    and target is application.history_view
                    and target.is_active
                )
                if not current:
                    continue
                if isinstance(result, _HistoryWorkerError):
                    if kind == "load" and generation == target.load_generation:
                        target.show_error(result.message, "Unable to load session")
                    elif (
                        kind == "list"
                        and generation == history_refresh_generation
                    ):
                        target.show_error(result.message, "Unable to refresh logs")
                    elif (
                        kind == "export"
                        and generation == target.load_generation
                    ):
                        target.show_error(result.message, "Unable to export report")
                    continue
                if kind == "list" and generation == history_refresh_generation:
                    if isinstance(result, tuple) and all(
                        isinstance(item, SessionSummary) for item in result
                    ):
                        target.set_sessions(result)
                elif kind == "load":
                    if (
                        isinstance(result, tuple)
                        and len(result) == 2
                        and isinstance(result[0], str)
                        and isinstance(result[1], HistoricalSession)
                    ):
                        target.set_loaded_session(result[1], result[0], generation)
                elif kind == "export" and generation == target.load_generation:
                    if (
                        isinstance(result, tuple)
                        and len(result) == 2
                        and isinstance(result[1], str)
                    ):
                        target.show_export_confirmation(result[1])
            finally:
                history_results.task_done()
        if history_pending:
            schedule_history_poll()

    def open_history() -> None:
        nonlocal active_logger
        view = application.show_history(
            on_refresh=refresh_history,
            on_load=load_history,
            on_export=export_history,
            on_back=show_menu,
        )
        active_logger = view
        view.set_active(True)
        view.refresh()

    def start_session(mode: str, options: Mapping[str, str]) -> None:
        nonlocal active_session, active_logger, reported_session_error
        if active_session is not None and active_session.is_alive:
            application.show_error(
                "Session is still running",
                "Stop and finish the current session before starting another.",
            )
            return
        try:
            session = create_session(settings, mode, options)
            session.start()
        except (ImportError, OSError, OverflowError, RuntimeError, TypeError, ValueError) as exc:
            _LOGGER.exception("Unable to start PQA session")
            application.show_error("Unable to start session", str(exc))
            return
        active_session = session
        reported_session_error = False
        dashboard = application.show_dashboard(
            getattr(session.source, "session_metadata", {}),
            on_stop=session.stop,
            on_new_session=request_new_session,
            settings=settings,
            on_exit=close_window,
            on_history_refresh=refresh_history,
            on_history_load=load_history,
            on_history_export=export_history,
        )
        active_logger = dashboard.views.get("logger")
        if not isinstance(active_logger, LoggerView):
            active_logger = None
        schedule_poll()

    def report_session_error(session: Session) -> None:
        nonlocal reported_session_error
        if session.state is SessionState.FAILED and not reported_session_error:
            reported_session_error = True
            error = session.error
            _LOGGER.error(
                "PQA session failed",
                exc_info=(
                    (type(error), error, error.__traceback__)
                    if error is not None
                    else None
                ),
            )
            application.show_error(
                "Session failed",
                str(error) if error is not None else "An unknown session error occurred.",
            )

    def poll_session() -> None:
        nonlocal poll_scheduled, active_session, menu_requested
        poll_scheduled = False
        session = active_session
        if session is None:
            if close_requested:
                application.destroy()
            return

        dashboard = application.dashboard
        while True:
            try:
                batch = session.ui_updates.get_nowait()
            except queue.Empty:
                break
            if dashboard is not None:
                dashboard.render(batch)
            session.ui_updates.task_done()
        while True:
            try:
                capture_batch = session.capture_updates.get_nowait()
            except queue.Empty:
                break
            if dashboard is not None:
                dashboard.render(capture_batch)
            session.capture_updates.task_done()

        if dashboard is not None:
            dashboard.set_status(session.state.value)

        if session.is_alive:
            schedule_poll()
            return

        try:
            session.join(timeout=0)
        except RuntimeError:
            report_session_error(session)

        if close_requested:
            application.destroy()
            return
        if menu_requested:
            active_session = None
            menu_requested = False
            show_menu()

    def schedule_poll() -> None:
        nonlocal poll_scheduled
        if not poll_scheduled:
            poll_scheduled = True
            application.root.after(50, poll_session)

    def request_new_session() -> None:
        nonlocal menu_requested
        menu_requested = True
        if active_session is None:
            menu_requested = False
            show_menu()
        elif active_session.is_alive:
            active_session.stop()
            schedule_poll()
        else:
            poll_session()

    def close_window() -> None:
        nonlocal close_requested
        close_requested = True
        if active_session is None or not active_session.is_alive:
            if active_session is not None:
                try:
                    active_session.join(timeout=0)
                except RuntimeError:
                    report_session_error(active_session)
            application.destroy()
            return
        active_session.stop()
        schedule_poll()

    application.root.protocol("WM_DELETE_WINDOW", close_window)
    show_menu()
    application.run()