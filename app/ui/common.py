"""Utilidades de interfaz compartidas."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QHeaderView, QTableWidget, QTableWidgetItem

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre",
         "Octubre", "Noviembre", "Diciembre"]


def month_label(mes: str) -> str:
    """'11-2026' -> 'Noviembre 2026  (11-2026)'"""
    try:
        mm, yyyy = mes.split("-")
        return f"{MESES[int(mm) - 1]} {yyyy}"
    except (ValueError, IndexError):
        return mes


def money(v: float) -> str:
    return f"${v:,.2f}"


def open_path(path: str | Path) -> None:
    path = str(path)
    if os.path.exists(path):
        os.startfile(path)  # noqa: S606 - Windows


def reveal(path: str | Path) -> None:
    path = str(path)
    if os.path.isfile(path):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    elif os.path.isdir(path):
        os.startfile(path)  # noqa: S606


class MonthCombo(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(190)
        self.setToolTip("Mes (carpeta MM-AAAA)")

    def set_months(self, months: list[str], keep: str | None = None) -> None:
        current = keep or self.currentData()
        self.blockSignals(True)
        self.clear()
        self.addItem("Todos los meses", None)
        for m in months:
            self.addItem(f"{month_label(m)}  ·  {m}", m)
        idx = self.findData(current) if current else 1
        self.setCurrentIndex(idx if idx >= 0 else 1)
        self.blockSignals(False)


def setup_table(table: QTableWidget, headers: list[str], stretch_col: int | None = None) -> None:
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(40)
    table.setSelectionBehavior(QTableWidget.SelectRows)
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setSortingEnabled(True)
    table.setWordWrap(False)
    h = table.horizontalHeader()
    h.setHighlightSections(False)
    h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    h.setSectionResizeMode(QHeaderView.ResizeToContents)
    if stretch_col is not None:
        h.setSectionResizeMode(stretch_col, QHeaderView.Stretch)


class NumItem(QTableWidgetItem):
    """Celda que ordena por valor numérico."""

    def __init__(self, value: float, text: str):
        super().__init__(text)
        self._v = value
        self.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

    def __lt__(self, other):
        if isinstance(other, NumItem):
            return self._v < other._v
        return super().__lt__(other)
