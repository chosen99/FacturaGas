"""Archivo de facturas: consulta por mes, importación y exportación a Excel."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QMenu, QMessageBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ...export import export_month
from ..common import MonthCombo, NumItem, money, month_label, open_path, reveal, setup_table
from ..icons import icon
from ..widgets import Card, PageHeader, StatCard, button

COLS = ["Fecha", "Emisor", "RFC emisor", "Serie/Folio", "UUID", "Subtotal", "IVA", "Total", "PDF"]


class FilesPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._build()
        ctx.changed.connect(self.refresh)

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(18)
        self.header = PageHeader("Facturas", "XML y PDF organizados en una carpeta por mes (MM-AAAA).")
        self.month = MonthCombo()
        self.month.currentIndexChanged.connect(self.refresh)
        b_imp = button("Importar XML/PDF", "upload",
                       tooltip="Agrega facturas recibidas por correo o descargadas a mano (XML, PDF o ZIP)")
        b_imp.clicked.connect(self.import_files)
        b_open = button("Abrir carpeta", "folder")
        b_open.clicked.connect(self.open_folder)
        b_xls = button("Exportar Excel", "excel", "primary")
        b_xls.clicked.connect(self.export_excel)
        for w in (self.month, b_imp, b_open, b_xls):
            self.header.actions.addWidget(w)
        root.addWidget(self.header)

        stats = QHBoxLayout()
        stats.setSpacing(16)
        self.s_count = StatCard("Facturas", "file", "#2563eb")
        self.s_sub = StatCard("Subtotal", "money", "#0891b2")
        self.s_iva = StatCard("IVA acreditable", "money", "#d97706")
        self.s_total = StatCard("Total", "money", "#16a34a")
        for s in (self.s_count, self.s_sub, self.s_iva, self.s_total):
            stats.addWidget(s)
        root.addLayout(stats)

        card = Card(padding=0)
        bar = QHBoxLayout()
        bar.setContentsMargins(16, 14, 16, 4)
        bar.addStretch(1)
        b_rescan = button("Reescanear carpeta", "refresh",
                          tooltip="Registra XML que copiaste directamente a la carpeta del mes")
        b_rescan.clicked.connect(self.rescan)
        bar.addWidget(b_rescan)
        card.layout_.addLayout(bar)
        self.table = QTableWidget()
        setup_table(self.table, COLS, stretch_col=1)
        self.table.doubleClicked.connect(self._open_row)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        card.layout_.addWidget(self.table)
        root.addWidget(card, 1)

    def refresh(self):
        self.month.set_months(self.ctx.db.months())
        mes = self.month.currentData()
        invs = self.ctx.db.list_invoices(mes)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(invs))
        for r, inv in enumerate(invs):
            has_pdf = bool(inv.pdf_path and Path(inv.pdf_path).exists())
            cells = [
                QTableWidgetItem(inv.fecha[:10]),
                QTableWidgetItem(inv.nombre_emisor or "—"),
                QTableWidgetItem(inv.rfc_emisor),
                QTableWidgetItem(f"{inv.serie}{inv.folio}" or "—"),
                QTableWidgetItem(inv.uuid),
                NumItem(inv.subtotal, money(inv.subtotal)),
                NumItem(inv.iva, money(inv.iva)),
                NumItem(inv.total, money(inv.total)),
                QTableWidgetItem("Sí" if has_pdf else "Falta"),
            ]
            cells[0].setData(Qt.UserRole, inv.id)
            cells[1].setIcon(icon("file", "#2563eb", 15))
            cells[1].setToolTip(inv.nombre_emisor)
            cells[4].setForeground(QColor("#64748b"))
            cells[7].setForeground(QColor("#0f172a"))
            f = cells[7].font()
            f.setBold(True)
            cells[7].setFont(f)
            cells[8].setIcon(icon("check" if has_pdf else "alert", "#16a34a" if has_pdf else "#d97706", 14))
            for c, it in enumerate(cells):
                self.table.setItem(r, c, it)
        self.table.setSortingEnabled(True)
        self._invoices = {i.id: i for i in invs}
        self.s_count.set(str(len(invs)), month_label(mes) if mes else "Histórico")
        self.s_sub.set(money(sum(i.subtotal for i in invs)))
        self.s_iva.set(money(sum(i.iva for i in invs)))
        self.s_total.set(money(sum(i.total for i in invs)),
                         f"{sum(1 for i in invs if not i.pdf_path)} sin PDF" if invs else "")
        folder = self.ctx.settings.output_path / mes if mes else self.ctx.settings.output_path
        self.header.subtitle.setText(f"Carpeta: {folder}")

    def _selected(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self._invoices.get(self.table.item(r, 0).data(Qt.UserRole)) for r in rows]

    def _open_row(self):
        sel = self._selected()
        if sel:
            inv = sel[0]
            open_path(inv.pdf_path if inv.pdf_path and Path(inv.pdf_path).exists() else inv.xml_path)

    def _menu(self, pos):
        sel = [s for s in self._selected() if s]
        if not sel:
            return
        inv = sel[0]
        m = QMenu(self)
        if inv.pdf_path:
            m.addAction(icon("file"), "Abrir PDF", lambda: open_path(inv.pdf_path))
        m.addAction(icon("file"), "Abrir XML", lambda: open_path(inv.xml_path))
        m.addAction(icon("folder"), "Mostrar en carpeta", lambda: reveal(inv.xml_path))
        m.addAction(icon("paste"), "Copiar UUID", lambda: QGuiApplication.clipboard().setText(inv.uuid))
        m.addSeparator()
        m.addAction(icon("trash", "#dc2626"), "Quitar del registro (no borra archivos)",
                    lambda: self._remove(sel))
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _remove(self, invs):
        for i in invs:
            self.ctx.db.delete_invoice(i.id)
        self.ctx.changed.emit()

    def import_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Importar facturas", str(Path.home() / "Downloads"),
            "Facturas (*.xml *.pdf *.zip);;Todos los archivos (*.*)")
        if not paths:
            return
        res = self.ctx.import_files(paths)
        lines = [f"XML importados: {res.xml_ok}", f"PDF importados: {res.pdf_ok}",
                 f"Ligados a tickets: {res.linked}"]
        if res.duplicates:
            lines.append(f"Ya existían: {res.duplicates}")
        if res.orphan_pdfs:
            lines.append("\nPDF sin XML correspondiente (no se importaron):\n  • " + "\n  • ".join(res.orphan_pdfs))
        if res.errors:
            lines.append("\nErrores:\n  • " + "\n  • ".join(res.errors))
        QMessageBox.information(self, "Importación terminada", "\n".join(lines))

    def open_folder(self):
        mes = self.month.currentData()
        folder = self.ctx.settings.output_path / mes if mes else self.ctx.settings.output_path
        folder.mkdir(parents=True, exist_ok=True)
        open_path(folder)

    def rescan(self):
        mes = self.month.currentData()
        if not mes:
            QMessageBox.information(self, "Reescanear", "Selecciona un mes.")
            return
        n = self.ctx.rescan_month(mes)
        QMessageBox.information(self, "Reescanear", f"Se registraron {n} factura(s) nuevas de {mes}.")

    def export_excel(self):
        mes = self.month.currentData()
        invs = self.ctx.db.list_invoices(mes)
        if not invs:
            QMessageBox.information(self, "Exportar", "No hay facturas para exportar.")
            return
        name = f"Resumen_{mes or 'historico'}.xlsx"
        folder = self.ctx.settings.output_path / mes if mes else self.ctx.settings.output_path
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / name
        try:
            export_month(invs, target, mes or "Histórico")
        except PermissionError:
            QMessageBox.warning(self, "Exportar", f"No se pudo escribir {target}.\n¿Está abierto en Excel?")
            return
        reveal(target)
