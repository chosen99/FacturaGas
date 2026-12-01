"""Pantalla principal: tickets del mes, captura y escaneo masivo de QR."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QMenu,
                               QMessageBox, QProgressDialog, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from ...db import CERRADOS, ESTADOS, FACTURADO, NO_FACTURABLE, OMITIDO, PENDIENTE
from ..common import MonthCombo, NumItem, money, month_label, open_path, reveal, setup_table
from ..icons import icon
from ..ticket_dialog import IMAGE_FILTER, TicketDialog, store_image
from ..widgets import Card, PageHeader, StatCard, StatusDelegate, button

COLS = ["Fecha", "Gasolinera", "Estación", "Folio / Web ID", "Monto", "Origen", "Estado", "Detalle"]


class TicketsPage(QWidget):
    invoiceRequested = Signal(list)   # ids de tickets a facturar

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._build()
        ctx.changed.connect(self.refresh)
        ctx.providers_changed.connect(self.refresh)

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(18)

        self.header = PageHeader("Tickets", "Captura tus tickets de gasolina y factúralos en lote.")
        self.month = MonthCombo()
        self.month.currentIndexChanged.connect(self.refresh)
        scan = button("Escanear fotos", "qr", tooltip="Crear tickets a partir de varias fotos con QR")
        scan.clicked.connect(self.scan_images)
        new = button("Nuevo ticket", "plus", "primary")
        new.clicked.connect(self.new_ticket)
        self.header.actions.addWidget(self.month)
        self.header.actions.addWidget(scan)
        self.header.actions.addWidget(new)
        root.addWidget(self.header)

        stats = QHBoxLayout()
        stats.setSpacing(16)
        self.s_total = StatCard("Tickets del mes", "ticket", "#2563eb")
        self.s_pend = StatCard("Por facturar", "clock", "#d97706")
        self.s_done = StatCard("Facturados", "check", "#16a34a")
        self.s_money = StatCard("Total facturado", "money", "#7c3aed")
        for s in (self.s_total, self.s_pend, self.s_done, self.s_money):
            stats.addWidget(s)
        root.addLayout(stats)

        card = Card(padding=0)
        bar = QHBoxLayout()
        bar.setContentsMargins(16, 14, 16, 4)
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar folio, estación, gasolinera…")
        self.search.addAction(icon("search", "#94a3b8"), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(280)
        self.search.setMaximumWidth(340)
        self.search.textChanged.connect(self.refresh)
        self.status = QComboBox()
        self.status.addItem("Todos los estados", None)
        for e in ESTADOS:
            self.status.addItem(e, e)
        self.status.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.search)
        bar.addWidget(self.status)
        bar.addStretch(1)
        self.b_edit = button("Editar", "edit")
        self.b_edit.clicked.connect(self.edit_selected)
        self.b_del = button("Eliminar", "trash", "danger")
        self.b_del.clicked.connect(self.delete_selected)
        self.b_inv = button("Facturar seleccionados", "play", "success")
        self.b_inv.clicked.connect(self.invoice_selected)
        for b in (self.b_edit, self.b_del, self.b_inv):
            bar.addWidget(b)
        card.layout_.addLayout(bar)

        self.table = QTableWidget()
        setup_table(self.table, COLS, stretch_col=7)
        self.table.setItemDelegateForColumn(6, StatusDelegate(self.table))
        self.table.doubleClicked.connect(self.edit_selected)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        self.table.itemSelectionChanged.connect(self._sel_changed)
        card.layout_.addWidget(self.table)
        root.addWidget(card, 1)
        self._sel_changed()

    # ---------------------------------------------------------------- datos --
    def refresh(self):
        self.month.set_months(self.ctx.db.months())
        mes = self.month.currentData()
        tickets = self.ctx.db.list_tickets(mes, self.status.currentData(), self.search.text().strip())
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(tickets))
        for r, t in enumerate(tickets):
            prov = self.ctx.providers.get(t.provider_id)
            ident = t.folio or "—"
            if t.webid:
                ident += f"  ·  {t.webid}"
            cells = [
                QTableWidgetItem(t.fecha[:10]),
                QTableWidgetItem(prov.nombre if prov else (t.provider_id or "—")),
                QTableWidgetItem(t.estacion or "—"),
                QTableWidgetItem(ident),
                NumItem(t.monto, money(t.monto)),
                QTableWidgetItem("QR" if t.qr_raw else "Manual"),
                QTableWidgetItem(t.estado),
                QTableWidgetItem(t.mensaje or (", ".join(t.missing_fields()) and
                                               "Falta: " + ", ".join(t.missing_fields())) or ""),
            ]
            cells[0].setData(Qt.UserRole, t.id)
            if prov:
                cells[1].setIcon(icon("fuel", prov.color, 16))
            cells[5].setIcon(icon("qr" if t.qr_raw else "edit", "#64748b", 14))
            cells[7].setForeground(QColor("#64748b"))
            for c, item in enumerate(cells):
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(True)
        self._stats(mes)
        sub = f"Carpeta de salida: {self.ctx.settings.output_path / mes}" if mes else \
            "Mostrando todos los meses."
        self.header.subtitle.setText(sub)

    def _stats(self, mes):
        if not mes:
            tickets = self.ctx.db.list_tickets()
            invs = self.ctx.db.list_invoices()
            st = {"tickets": len(tickets), "pendientes": sum(t.estado not in CERRADOS for t in tickets),
                  "facturados": sum(t.estado == FACTURADO for t in tickets),
                  "monto_tickets": sum(t.monto for t in tickets),
                  "facturas": len(invs), "total_facturado": sum(i.total for i in invs)}
        else:
            st = self.ctx.db.stats(mes)
        label = month_label(mes) if mes else "Histórico"
        self.s_total.set(str(st["tickets"]), f"{label} · {money(st['monto_tickets'])}")
        self.s_pend.set(str(st["pendientes"]), "pendientes, incompletos o con error")
        self.s_done.set(str(st["facturados"]), f"{st['facturas']} CFDI en carpeta")
        self.s_money.set(money(st["total_facturado"]), "según los XML descargados")

    def selected_ids(self) -> list[int]:
        rows = {i.row() for i in self.table.selectedIndexes()}
        return [self.table.item(r, 0).data(Qt.UserRole) for r in sorted(rows)]

    def _sel_changed(self):
        n = len(self.selected_ids())
        self.b_edit.setEnabled(n == 1)
        self.b_del.setEnabled(n > 0)
        self.b_inv.setText(f"Facturar seleccionados ({n})" if n else "Facturar pendientes")

    # ------------------------------------------------------------- acciones --
    def new_ticket(self):
        if TicketDialog(self.ctx, parent=self).exec():
            self.ctx.changed.emit()

    def edit_selected(self):
        ids = self.selected_ids()
        if len(ids) != 1:
            return
        t = self.ctx.db.get_ticket(ids[0])
        if t and TicketDialog(self.ctx, t, parent=self).exec():
            self.ctx.changed.emit()

    def delete_selected(self):
        ids = self.selected_ids()
        if not ids:
            return
        if QMessageBox.question(self, "Eliminar tickets",
                                f"¿Eliminar {len(ids)} ticket(s)? Las facturas ya descargadas se conservan.") \
                == QMessageBox.Yes:
            self.ctx.db.delete_tickets(ids)
            self.ctx.changed.emit()

    def invoice_selected(self):
        ids = self.selected_ids()
        if not ids:
            mes = self.month.currentData()
            ids = [t.id for t in self.ctx.db.list_tickets(mes) if t.estado not in CERRADOS]
        if not ids:
            QMessageBox.information(self, "Sin pendientes", "No hay tickets pendientes de facturar.")
            return
        self.invoiceRequested.emit(ids)

    def scan_images(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Fotos de tickets", str(Path.home()), IMAGE_FILTER)
        if not paths:
            return
        dlg = QProgressDialog("Leyendo códigos QR…", "Cancelar", 0, len(paths), self)
        dlg.setWindowTitle("Escaneo de tickets")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        with_qr, without_qr, dups = 0, 0, 0
        for i, p in enumerate(paths):
            if dlg.wasCanceled():
                break
            dlg.setValue(i)
            dlg.setLabelText(f"Leyendo {Path(p).name}…")
            QApplication.processEvents()
            ticket, ok = self.ctx.ticket_from_image(p, "")
            if ok and self.ctx.db.find_duplicate(ticket):
                dups += 1
                continue
            ticket.imagen = store_image(p)
            self.ctx.db.save_ticket(ticket)
            if ok:
                with_qr += 1
            else:
                without_qr += 1
        dlg.setValue(len(paths))
        self.ctx.changed.emit()
        msg = f"Tickets creados con QR: {with_qr}\nSin QR (completa los datos a mano): {without_qr}"
        if dups:
            msg += f"\nDuplicados omitidos: {dups}"
        QMessageBox.information(self, "Escaneo terminado", msg)

    def _menu(self, pos):
        ids = self.selected_ids()
        if not ids:
            return
        m = QMenu(self)
        m.addAction(icon("play"), "Facturar", self.invoice_selected)
        if len(ids) == 1:
            t = self.ctx.db.get_ticket(ids[0])
            m.addAction(icon("edit"), "Editar", self.edit_selected)
            if t and t.imagen:
                m.addAction(icon("image"), "Ver foto del ticket", lambda: open_path(t.imagen))
            inv = self.ctx.db.invoice_for_ticket(ids[0])
            if inv:
                m.addSeparator()
                if inv.pdf_path:
                    m.addAction(icon("file"), "Abrir PDF", lambda: open_path(inv.pdf_path))
                m.addAction(icon("folder"), "Mostrar XML en carpeta", lambda: reveal(inv.xml_path))
        m.addSeparator()
        sm = m.addMenu("Cambiar estado")
        for e in ESTADOS:
            sm.addAction(e, lambda e=e: self._set_state(ids, e))
        m.addAction(icon("trash", "#dc2626"), "Eliminar", self.delete_selected)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _set_state(self, ids, estado):
        for i in ids:
            self.ctx.db.set_ticket_state(i, estado, "Cambiado manualmente" if estado != PENDIENTE else "")
        self.ctx.changed.emit()
