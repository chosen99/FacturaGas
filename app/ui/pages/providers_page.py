"""Catálogo de gasolineras / portales de facturación."""
from __future__ import annotations

import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QColorDialog, QComboBox, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ...providers import DATE_FORMATS, FILLABLE_FIELDS, Provider
from ..icons import icon
from ..widgets import Banner, Card, PageHeader, button, field_label


class ProvidersPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.current: Provider | None = None
        self._color = "#2563eb"
        self._build()
        ctx.providers_changed.connect(self.refresh)

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        header = PageHeader("Gasolineras", "Portales de facturación de cada gasolinera.")
        b_new = button("Nueva gasolinera", "plus", "primary")
        b_new.clicked.connect(self.new)
        header.actions.addWidget(b_new)
        root.addWidget(header)
        root.addWidget(Banner(
            "Cuando escaneas un QR de una gasolinera nueva, se agrega aquí automáticamente. Para tickets sin QR, "
            "captura la <b>URL del portal</b> (viene impresa en el ticket). Si algún campo no se llena solo, "
            "puedes indicar su <b>selector CSS</b> en la tabla de abajo."))

        body = QHBoxLayout()
        body.setSpacing(16)
        lcard = Card()
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._select)
        lcard.layout_.addWidget(self.list)
        body.addWidget(lcard, 3)

        fcard = Card(padding=22)
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(6)
        self.nombre = QLineEdit()
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://facturacion.ejemplo.com")
        self.dominios = QLineEdit()
        self.dominios.setPlaceholderText("dominios del QR separados por coma, ej. factura.ejemplo.com")
        self.prefijos = QLineEdit()
        self.prefijos.setPlaceholderText("QR sin liga: texto inicial, ej. EGAS")
        self.fecha = QComboBox()
        for k, v in DATE_FORMATS.items():
            self.fecha.addItem(v, k)
        self.color_btn = button("Color")
        self.color_btn.clicked.connect(self._pick_color)
        self.notas = QPlainTextEdit()
        self.notas.setFixedHeight(60)
        b_open = button("Abrir", "external")
        b_open.clicked.connect(lambda: self.url.text() and webbrowser.open(self.url.text()))
        urlrow = QHBoxLayout()
        urlrow.addWidget(self.url, 1)
        urlrow.addWidget(b_open)

        g.addWidget(field_label("Nombre"), 0, 0)
        g.addWidget(field_label("Formato de fecha del portal"), 0, 1)
        g.addWidget(self.nombre, 1, 0)
        frow = QHBoxLayout()
        frow.addWidget(self.fecha, 1)
        frow.addWidget(self.color_btn)
        g.addLayout(frow, 1, 1)
        g.addWidget(field_label("URL del portal de facturación"), 2, 0, 1, 2)
        g.addLayout(urlrow, 3, 0, 1, 2)
        g.addWidget(field_label("Dominios del QR (con liga)"), 4, 0)
        g.addWidget(field_label("Prefijos del QR (sin liga)"), 4, 1)
        g.addWidget(self.dominios, 5, 0)
        g.addWidget(self.prefijos, 5, 1)
        g.addWidget(field_label("Notas"), 6, 0, 1, 2)
        g.addWidget(self.notas, 7, 0, 1, 2)
        fcard.layout_.addLayout(g)

        t = QLabel("Selectores CSS (opcional, avanzado)")
        t.setObjectName("SectionTitle")
        fcard.layout_.addWidget(t)
        hint = QLabel("Déjalo vacío para usar la detección automática. Ejemplo: <code>#txtFolio</code> o "
                      "<code>input[name='rfc']</code> (clic derecho → Inspeccionar en el portal).")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        fcard.layout_.addWidget(hint)
        self.sel = QTableWidget(len(FILLABLE_FIELDS), 2)
        self.sel.setHorizontalHeaderLabels(["Campo", "Selector CSS"])
        self.sel.verticalHeader().setVisible(False)
        self.sel.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.sel.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.sel.verticalHeader().setDefaultSectionSize(32)
        for r, (k, label) in enumerate(FILLABLE_FIELDS.items()):
            it = QTableWidgetItem(label)
            it.setData(Qt.UserRole, k)
            it.setFlags(Qt.ItemIsEnabled)
            self.sel.setItem(r, 0, it)
            self.sel.setItem(r, 1, QTableWidgetItem(""))
        fcard.layout_.addWidget(self.sel, 1)

        btns = QHBoxLayout()
        self.b_del = button("Eliminar", "trash", "danger")
        self.b_del.clicked.connect(self.delete)
        btns.addWidget(self.b_del)
        btns.addStretch(1)
        b_save = button("Guardar", "check", "primary")
        b_save.clicked.connect(self.save)
        btns.addWidget(b_save)
        fcard.layout_.addLayout(btns)
        body.addWidget(fcard, 6)
        root.addLayout(body, 1)

    def refresh(self, select_id: str | None = None):
        keep = select_id or (self.current.id if self.current else None)
        self.list.blockSignals(True)
        self.list.clear()
        for p in self.ctx.providers.all():
            it = QListWidgetItem(icon("fuel", p.color, 18), f"{p.nombre}\n{p.url or 'sin URL'}")
            it.setData(Qt.UserRole, p.id)
            self.list.addItem(it)
        self.list.blockSignals(False)
        row = 0
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == keep:
                row = i
        self.list.setCurrentRow(row)
        self._select(self.list.currentItem(), None)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def _select(self, item, _prev):
        if not item:
            return
        p = self.ctx.providers.get(item.data(Qt.UserRole))
        if p:
            self._show(p)

    def _show(self, p: Provider):
        self.current = p
        self.nombre.setText(p.nombre)
        self.url.setText(p.url)
        self.dominios.setText(", ".join(p.dominios))
        self.prefijos.setText(", ".join(p.prefijos_qr))
        self.fecha.setCurrentIndex(max(self.fecha.findData(p.formato_fecha), 0))
        self.notas.setPlainText(p.notas)
        self._set_color(p.color)
        for r in range(self.sel.rowCount()):
            key = self.sel.item(r, 0).data(Qt.UserRole)
            self.sel.item(r, 1).setText(p.campos.get(key, ""))
        self.b_del.setEnabled(bool(p.id) and p.id != "generico")

    def _set_color(self, c):
        self._color = c
        self.color_btn.setIcon(icon("fuel", c, 16))

    def _pick_color(self):
        from PySide6.QtGui import QColor
        c = QColorDialog.getColor(QColor(self._color), self, "Color de la gasolinera")
        if c.isValid():
            self._set_color(c.name())

    def new(self):
        self._show(Provider(id="", nombre="Nueva gasolinera"))
        self.list.clearSelection()
        self.nombre.setFocus()
        self.nombre.selectAll()

    def save(self):
        if not self.nombre.text().strip():
            QMessageBox.warning(self, "Gasolinera", "Escribe un nombre.")
            return
        p = self.current or Provider(id="", nombre="")
        p.nombre = self.nombre.text().strip()
        p.url = self.url.text().strip()
        if p.url and "://" not in p.url:
            p.url = "https://" + p.url
        p.dominios = [d.strip().lower() for d in self.dominios.text().split(",") if d.strip()]
        if p.url and not p.dominios:
            from urllib.parse import urlparse
            host = (urlparse(p.url).hostname or "").removeprefix("www.")
            if host:
                p.dominios = [host]
        p.prefijos_qr = [x.strip().upper() for x in self.prefijos.text().split(",") if x.strip()]
        p.formato_fecha = self.fecha.currentData()
        p.notas = self.notas.toPlainText().strip()
        p.color = self._color
        p.campos = {}
        for r in range(self.sel.rowCount()):
            v = self.sel.item(r, 1).text().strip()
            if v:
                p.campos[self.sel.item(r, 0).data(Qt.UserRole)] = v
        p = self.ctx.providers.upsert(p)
        self.current = p
        self.ctx.providers_changed.emit()
        self.refresh(p.id)

    def delete(self):
        if not self.current or self.current.id in ("", "generico"):
            return
        if QMessageBox.question(self, "Eliminar", f"¿Eliminar «{self.current.nombre}»?") == QMessageBox.Yes:
            self.ctx.providers.delete(self.current.id)
            self.current = None
            self.ctx.providers_changed.emit()
