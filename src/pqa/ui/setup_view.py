"""Read-only active PQA configuration summary."""

from __future__ import annotations

from tkinter import ttk

from pqa.domain.settings import PQASettings


class SetupView(ttk.Frame):
    def __init__(self, parent: ttk.Misc, settings: PQASettings) -> None:
        super().__init__(parent, padding=16)
        ttk.Label(self, text="Active Configuration & Thresholds", style="PqaTitle.TLabel").pack(
            anchor="w", pady=(0, 12)
        )
        table = ttk.Treeview(
            self,
            columns=("setting", "value"),
            show="headings",
            height=20,
        )
        table.heading("setting", text="Setting")
        table.heading("value", text="Active Value")
        table.column("setting", width=420, anchor="w")
        table.column("value", width=260, anchor="w")
        table.pack(fill="both", expand=True)
        rows = (
            ("Nominal voltage", f"{settings.nominal.voltage_rms_l_n:g} V"),
            ("Nominal current", f"{settings.nominal.current_rms:g} A"),
            ("Nominal frequency", f"{settings.nominal.fundamental_frequency_hz:g} Hz"),
            ("Sample rate", f"{settings.sampling.sample_rate:g} Hz"),
            ("Block size", str(settings.sampling.block_size)),
            ("h_max", str(settings.features.h_max)),
            ("Pst interval", f"{settings.features.flicker.pst_interval_seconds:g} s"),
            ("Dip fraction", str(settings.thresholds.dip_fraction)),
            ("Swell fraction", str(settings.thresholds.swell_fraction)),
            ("Interruption fraction", str(settings.thresholds.interruption_fraction)),
            ("Hysteresis fraction", str(settings.thresholds.hysteresis_fraction)),
            ("Transient fraction", str(settings.thresholds.transient_fraction)),
            ("Inrush multiplier", str(settings.thresholds.inrush_multiplier)),
            ("Signaling frequencies", ", ".join(
                f"{frequency:g} Hz"
                for frequency in settings.features.signaling_frequencies_hz
            )),
            ("Enabled analyzers", ", ".join(settings.features.enabled_analyzers)),
        )
        for setting, value in rows:
            table.insert("", "end", values=(setting, value))
