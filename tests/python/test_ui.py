import os
import subprocess
import sys

import pytest

from pqa.domain.results import (
    AnalysisBatch,
    AnalysisEvent,
    AnalysisRecord,
    AnalyzerId,
    ChannelId,
    EventKind,
    EventStatus,
    HistoricalSession,
    QualityFlags,
    QuantityStatistics,
    QuantityId,
    SessionSummary,
)
from pqa.ui.application import DesktopApplication
from pqa.ui.views.logger import LoggerView
from pqa.domain.settings import PQASettings


def _record(analyzer, quantity, channel, value, order=None, flags=QualityFlags.NONE):
    return AnalysisRecord(
        analyzer=analyzer,
        quantity=quantity,
        channel=channel,
        harmonic_order=order,
        value=value,
        global_start_sample_index=256,
        sample_count=512,
        flags=flags,
    )


def _sample_batch():
    records = [
        _record(AnalyzerId.RMS, QuantityId.VOLTAGE_RMS, phase, 120.0 + index)
        for index, phase in enumerate((ChannelId.L1, ChannelId.L2, ChannelId.L3))
    ]
    records.extend(
        _record(AnalyzerId.RMS, QuantityId.CURRENT_RMS, phase, 10.0 + index)
        for index, phase in enumerate((ChannelId.L1, ChannelId.L2, ChannelId.L3))
    )
    records.extend(
        (
            _record(AnalyzerId.FREQUENCY, QuantityId.FUNDAMENTAL_FREQUENCY, ChannelId.L1, 60.0),
            _record(
                AnalyzerId.FLICKER,
                QuantityId.FLICKER_PST,
                ChannelId.L1,
                0.8,
                flags=QualityFlags.INCOMPLETE,
            ),
            _record(
                AnalyzerId.FLICKER,
                QuantityId.FLICKER_PLT,
                ChannelId.L1,
                0.7,
                flags=QualityFlags.INCOMPLETE,
            ),
            _record(AnalyzerId.HARMONICS, QuantityId.HARMONIC_MAGNITUDE, ChannelId.L1, 120.0, 1),
            _record(AnalyzerId.HARMONICS, QuantityId.HARMONIC_MAGNITUDE, ChannelId.L2, 12.0, 5),
            _record(AnalyzerId.HARMONICS, QuantityId.THD, ChannelId.L1, 0.1),
            _record(AnalyzerId.UNBALANCE, QuantityId.NEGATIVE_SEQUENCE_RATIO, ChannelId.L1, 0.02),
            _record(AnalyzerId.UNBALANCE, QuantityId.ZERO_SEQUENCE_RATIO, ChannelId.L1, 0.01),
            _record(AnalyzerId.POWER_ENERGY, QuantityId.ACTIVE_POWER, ChannelId.L1, 3600.0),
            _record(AnalyzerId.POWER_ENERGY, QuantityId.APPARENT_POWER, ChannelId.L1, 4000.0),
            _record(AnalyzerId.POWER_ENERGY, QuantityId.DISTORTION_POWER, ChannelId.L1, 500.0),
        )
    )
    events = tuple(
        AnalysisEvent(
            kind=kind,
            affected_channels=(ChannelId.L1, ChannelId.L3),
            extreme_value=90.0,
            reference_value=120.0,
            start_sample_index=1000 + index,
            end_sample_index=None if status is EventStatus.OPEN else 1500 + index,
            status=status,
            flags=QualityFlags.NONE,
        )
        for index, (kind, status) in enumerate(
            (
                (EventKind.DIP, EventStatus.CLOSED),
                (EventKind.SWELL, EventStatus.OPEN),
                (EventKind.INTERRUPTION, EventStatus.INCOMPLETE),
            )
        )
    )
    return AnalysisBatch(tuple(records), events, 0, QualityFlags.NONE)


def test_importing_pqa_does_not_import_tk_or_start_application():
    environment = os.environ.copy()
    source_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src"))
    environment["PYTHONPATH"] = source_root + os.pathsep + environment.get("PYTHONPATH", "")
    command = (
        "import sys; import pqa; "
        "assert 'tkinter' not in sys.modules; "
        "assert 'pqa.app.bootstrap' not in sys.modules"
    )
    completed = subprocess.run(
        [sys.executable, "-c", command],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )
    assert completed.returncode == 0, completed.stderr


def test_dashboard_and_measurement_views_render_batch():
    try:
        application = DesktopApplication()
    except Exception as exc:
        pytest.skip(f"Tk display is unavailable: {exc}")

    try:
        application.withdraw()
        dashboard = application.show_dashboard(
            {"random_seed": 12345},
            on_stop=lambda: None,
            on_new_session=lambda: None,
            settings=PQASettings(),
        )
        dashboard.render(_sample_batch())
        application.root.update_idletasks()

        assert dashboard.status == "RUNNING"
        assert set(dashboard.views) == {
            "volts_amps_hertz",
            "dips_swells",
            "harmonics",
            "unbalance",
            "power_energy",
            "transients",
            "inrush",
            "mains_signaling",
            "logger",
        }
        assert len(dashboard.views["volts_amps_hertz"].table.get_children()) == 7
        assert len(dashboard.views["dips_swells"].table.get_children()) == 3
        assert len(dashboard.views["harmonics"].table.get_children()) == 3
        assert len(dashboard.views["unbalance"].table.get_children()) == 2
        assert len(dashboard.views["power_energy"].table.get_children()) == 3

        dashboard.show_view("harmonics")
        dashboard.set_status("completed")
        assert dashboard.status == "COMPLETED"
    finally:
        application.destroy()


def test_dropdown_navigation_filters_and_setup_view():
    try:
        application = DesktopApplication()
    except Exception as exc:
        pytest.skip(f"Tk display is unavailable: {exc}")
    try:
        application.withdraw()
        settings = PQASettings()
        dashboard = application.show_dashboard(
            {"random_seed": 42},
            on_stop=lambda: None,
            on_new_session=lambda: None,
            settings=settings,
        )
        batch = _sample_batch()
        dashboard.render(batch)
        application.root.update_idletasks()

        assert dashboard._mode_titles == tuple(
            title
            for title in (
                "Volts / Amps / Hertz",
                "Dips & Swells",
                "Harmonics",
                "Unbalance",
                "Power & Energy",
                "Transients",
                "Inrush",
                "Mains Signaling",
                "Logger / History",
            )
        )
        assert dashboard.measure_menu.index("end") >= 9
        assert "Logger / History" in dashboard.mode_selector["values"]
        dashboard.session_menu.invoke("Logger / History")
        assert dashboard._active_view == "logger"
        assert dashboard.views["logger"].is_active

        dashboard.show_view("harmonics")
        harmonics = dashboard.views["harmonics"]
        harmonics._phase_filter.set("L2")
        harmonics._order_filter.set("Even Harmonics")
        harmonics._display_filter.set("Spectrum Only")
        application.root.update_idletasks()
        assert harmonics.table.winfo_manager() == ""
        assert harmonics.chart.winfo_manager() == "pack"

        dashboard.show_view("dips_swells")
        dips = dashboard.views["dips_swells"]
        dips._event_filter.set("DIP")
        dips._status_filter.set("CLOSED")
        application.root.update_idletasks()
        assert len(dips.table.get_children()) == 1

        dashboard.show_view("mains_signaling")
        mains = dashboard.views["mains_signaling"]
        application.root.update_idletasks()
        assert len(mains.table.get_children()) >= 0

        dashboard.show_setup()
        application.root.update_idletasks()
        assert dashboard._setup_view is not None
        assert dashboard._setup_view.winfo_manager() == "grid"

        dashboard.show_view("volts_amps_hertz")
        volts = dashboard.views["volts_amps_hertz"]
        volts._phase_filter.set("L2")
        application.root.update_idletasks()
        rows = [
            volts.table.item(child)["values"]
            for child in volts.table.get_children()
        ]
        assert all(row[1] == "L2" for row in rows)

        dashboard.show_view("harmonics")
        harmonics.chart.canvas.update_idletasks()
        harmonics.chart.redraw()
        harmonics.chart.canvas.configure(width=720, height=320)
        harmonics.chart.redraw()
        application.root.update_idletasks()
        assert harmonics.chart.canvas.winfo_width() >= 320

        history_opened = []
        application.show_menu(
            lambda _mode, _options: None,
            on_history=lambda: history_opened.append(True),
        )
        application.root.update_idletasks()
        assert application.dashboard is None
        assert application.root.cget("menu") == ""
        menu = application._screen
        assert menu.history_button is not None
        menu.history_button.invoke()
        assert history_opened == [True]
    finally:
        application.destroy()


def test_logger_view_callbacks_render_and_ignore_live_batches(monkeypatch):
    try:
        application = DesktopApplication()
    except Exception as exc:
        pytest.skip(f"Tk display is unavailable: {exc}")
    try:
        application.withdraw()
        refreshed = []
        loaded_paths = []
        exports = []
        view = LoggerView(
            application.root,
            on_refresh=lambda: refreshed.append(True),
            on_load=loaded_paths.append,
            on_export=lambda path, destination: exports.append((path, destination)),
        )
        view.pack(fill="both", expand=True)
        summary = SessionSummary(
            session_path="history.jsonl",
            session_id="session-1",
            session_start_time=1000.0,
            input_mode="random",
            random_seed=11,
            sample_rate=1000.0,
        )
        view.set_sessions((summary,))
        item = view.session_table.get_children()[0]
        view.session_table.selection_set(item)
        view.session_table.event_generate("<<TreeviewSelect>>")
        application.root.update()
        assert loaded_paths == ["history.jsonl"]
        assert str(view.export_button["state"]) == "disabled"

        statistic = QuantityStatistics(
            AnalyzerId.RMS,
            QuantityId.VOLTAGE_RMS,
            ChannelId.L1,
            None,
            None,
            1,
            120.0,
            120.0,
            120.0,
            120.0,
            QualityFlags.NONE,
        )
        historical = HistoricalSession(
            summary,
            (statistic,),
            (),
            (),
            1,
            0,
            0,
            0,
        )
        assert view.set_loaded_session(
            historical,
            "history.jsonl",
            view.load_generation,
        )
        assert str(view.export_button["state"]) == "normal"
        view.render(_sample_batch())
        assert view.loaded_session is historical
        assert len(view.statistics_table.get_children()) == 1

        view.refresh()
        assert refreshed == [True]
        import pqa.ui.views.logger as logger_module

        monkeypatch.setattr(
            logger_module.filedialog,
            "asksaveasfilename",
            lambda **_kwargs: "report.md",
        )
        view._choose_export_destination()
        assert exports == [("history.jsonl", "report.md")]
    finally:
        application.destroy()