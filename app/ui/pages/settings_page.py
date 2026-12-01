"""Configuración: datos fiscales del receptor y preferencias."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QScrollArea, QVBoxLayout, QWidget)

from ...config import FORMAS_PAGO, REGIMENES_FISCALES, USOS_CFDI
from ..widgets import Card, PageHeader, button, field_label

RFC_RX = re.compile(r"^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$")


class SettingsPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._build()
        self.load()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: #f1f5f9; }"
                             "QScrollArea > QWidget, QScrollArea > QWidget > QWidget#Content "
                             "{ background: #f1f5f9; }")
        inner = QWidget()
        inner.setObjectName("Content")
        inner.setAttribute(Qt.WA_StyledBackground, True)
        scroll.setWidget(inner)
        scroll.viewport().setObjectName("Content")
        scroll.viewport().setAttribute(Qt.WA_StyledBackground, True)
        outer.addWidget(scroll)

        root = QVBoxLayout(inner)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(18)
        header = PageHeader("Configuración", "Tus datos fiscales se usan para llenar todos los portales.")
        save = button("Guardar cambios", "check", "primary")
        save.clicked.connect(self.save)
        header.actions.addWidget(save)
        root.addWidget(header)

        # Datos fiscales
        c1 = Card(padding=22)
        t = QLabel("Datos fiscales (receptor)")
        t.setObjectName("SectionTitle")
        c1.layout_.addWidget(t)
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(6)
        self.rfc = QLineEdit()
        self.rfc.setPlaceholderText("XAXX010101000")
        self.rfc.setMaxLength(13)
        self.rfc.textChanged.connect(self._validate_rfc)
        self.razon = QLineEdit()
        self.razon.setPlaceholderText("Tal como aparece en tu Constancia de Situación Fiscal")
        self.cp = QLineEdit()
        self.cp.setMaxLength(5)
        self.cp.setPlaceholderText("Código postal fiscal")
        self.email = QLineEdit()
        self.email.setPlaceholderText("correo@ejemplo.com")
        self.regimen = QComboBox()
        for k, v in REGIMENES_FISCALES.items():
            self.regimen.addItem(f"{k} · {v}", k)
        self.uso = QComboBox()
        for k, v in USOS_CFDI.items():
            self.uso.addItem(f"{k} · {v}", k)
        self.forma = QComboBox()
        for k, v in FORMAS_PAGO.items():
            self.forma.addItem(f"{k} · {v}", k)
        items = [("RFC", self.rfc), ("Código postal", self.cp),
                 ("Razón social / nombre", self.razon), ("Correo para recibir facturas", self.email),
                 ("Régimen fiscal", self.regimen), ("Uso de CFDI", self.uso),
                 ("Forma de pago habitual", self.forma), None]
        for i, item in enumerate(items):
            if not item:
                continue
            r, c = divmod(i, 2)
            g.addWidget(field_label(item[0]), r * 2, c)
            g.addWidget(item[1], r * 2 + 1, c)
        c1.layout_.addLayout(g)
        root.addWidget(c1)

        # Preferencias
        c2 = Card(padding=22)
        t2 = QLabel("Carpetas y navegador")
        t2.setObjectName("SectionTitle")
        c2.layout_.addWidget(t2)
        g2 = QGridLayout()
        g2.setHorizontalSpacing(16)
        g2.setVerticalSpacing(6)
        self.out = QLineEdit()
        browse = button("Examinar…", "folder")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.out, 1)
        row.addWidget(browse)
        g2.addWidget(field_label("Carpeta donde se guardan las facturas"), 0, 0, 1, 2)
        g2.addLayout(row, 1, 0, 1, 2)
        self.example = QLabel("")
        self.example.setObjectName("Muted")
        g2.addWidget(self.example, 2, 0, 1, 2)
        self.out.textChanged.connect(self._update_example)
        self.browser = QComboBox()
        self.browser.addItem("Microsoft Edge (recomendado)", "msedge")
        self.browser.addItem("Google Chrome", "chrome")
        self.browser.addItem("Chromium de Playwright", "chromium")
        g2.addWidget(field_label("Navegador para los portales"), 3, 0)
        g2.addWidget(self.browser, 4, 0)
        c2.layout_.addLayout(g2)
        self.autofill = QCheckBox("Llenar automáticamente los formularios de los portales")
        self.auto_adv = QCheckBox("Pasar al siguiente ticket en cuanto se reciban los archivos")
        self.req_pdf = QCheckBox("Esperar también el PDF (no sólo el XML) antes de continuar")
        self.skip_bad = QCheckBox("Dejar como «No facturable» y pasar al siguiente cuando el portal rechace el "
                                  "ticket (factura global, ya facturado, fuera de plazo)")
        for cb in (self.autofill, self.auto_adv, self.req_pdf, self.skip_bad):
            c2.layout_.addWidget(cb)
        root.addWidget(c2)
        root.addStretch(1)

    def _validate_rfc(self, text):
        up = text.upper()
        if up != text:
            pos = self.rfc.cursorPosition()
            self.rfc.setText(up)
            self.rfc.setCursorPosition(pos)
            return
        bad = bool(up) and not RFC_RX.match(up)
        self.rfc.setProperty("invalid", bad and len(up) >= 12)
        self.rfc.style().unpolish(self.rfc)
        self.rfc.style().polish(self.rfc)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Carpeta de facturas", self.out.text())
        if d:
            self.out.setText(d)

    def _update_example(self):
        from datetime import date
        today = date.today()
        self.example.setText(f"Ejemplo: {self.out.text()}\\{today.month:02d}-{today.year}\\"
                             f"{today:%Y-%m-%d}_Gasolinera_123456.xml / .pdf")

    def load(self):
        s = self.ctx.settings
        self.rfc.setText(s.rfc)
        self.razon.setText(s.razon_social)
        self.cp.setText(s.codigo_postal)
        self.email.setText(s.email)
        self.regimen.setCurrentIndex(max(self.regimen.findData(s.regimen_fiscal), 0))
        self.uso.setCurrentIndex(max(self.uso.findData(s.uso_cfdi), 0))
        self.forma.setCurrentIndex(max(self.forma.findData(s.forma_pago), 0))
        self.out.setText(s.output_dir)
        self.browser.setCurrentIndex(max(self.browser.findData(s.browser), 0))
        self.autofill.setChecked(s.autofill)
        self.auto_adv.setChecked(s.auto_advance)
        self.req_pdf.setChecked(s.require_pdf)
        self.skip_bad.setChecked(s.skip_unbillable)
        self._update_example()

    def save(self):
        rfc = self.rfc.text().strip().upper()
        if rfc and not RFC_RX.match(rfc):
            QMessageBox.warning(self, "RFC", "El RFC no tiene un formato válido (12 o 13 caracteres).")
            return
        cp = self.cp.text().strip()
        if cp and not re.fullmatch(r"\d{5}", cp):
            QMessageBox.warning(self, "Código postal", "El código postal debe tener 5 dígitos.")
            return
        s = self.ctx.settings
        s.rfc = rfc
        s.razon_social = self.razon.text().strip().upper()
        s.codigo_postal = cp
        s.email = self.email.text().strip()
        s.regimen_fiscal = self.regimen.currentData()
        s.uso_cfdi = self.uso.currentData()
        s.forma_pago = self.forma.currentData()
        s.output_dir = self.out.text().strip() or s.output_dir
        s.browser = self.browser.currentData()
        s.autofill = self.autofill.isChecked()
        s.auto_advance = self.auto_adv.isChecked()
        s.require_pdf = self.req_pdf.isChecked()
        s.skip_unbillable = self.skip_bad.isChecked()
        s.save()
        self.razon.setText(s.razon_social)
        self.ctx.settings_changed.emit()
        self.ctx.changed.emit()
        QMessageBox.information(self, "Configuración", "Cambios guardados.")
