"""Diálogo para capturar / editar un ticket, con lectura de QR desde foto."""
from __future__ import annotations

import shutil
import uuid
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDoubleSpinBox, QFileDialog,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QTimeEdit, QVBoxLayout)

from ..config import FORMAS_PAGO, IMAGES_DIR, PRODUCTOS, TMP_DIR
from ..db import INCOMPLETO, PENDIENTE, Ticket
from ..qr import decode_qr_file, parse_qr
from .icons import pixmap
from .widgets import Card, ImageDrop, button, field_label

IMAGE_FILTER = "Imágenes (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)"


def store_image(src: str | Path) -> str:
    """Copia la foto del ticket a la carpeta de datos de la app."""
    src = Path(src)
    if not src.exists():
        return ""
    if IMAGES_DIR in src.parents:
        return str(src)
    dst = IMAGES_DIR / f"{date.today():%Y%m%d}_{uuid.uuid4().hex[:8]}{src.suffix.lower() or '.png'}"
    shutil.copy2(src, dst)
    return str(dst)


class TicketDialog(QDialog):
    def __init__(self, ctx, ticket: Ticket | None = None, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.ticket = ticket or Ticket()
        self._image_path = self.ticket.imagen
        self.setWindowTitle("Editar ticket" if ticket and ticket.id else "Nuevo ticket")
        self.resize(980, 640)
        self._build()
        self._load()
        QShortcut(QKeySequence.Paste, self, activated=self.paste_image)

    # ------------------------------------------------------------------ UI --
    def _build(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(18)

        # Columna izquierda: imagen
        left = Card(padding=14)
        self.image = ImageDrop()
        self.image.imageDropped.connect(self.load_image)
        left.layout_.addWidget(self.image, 1)
        self.qr_status = QLabel("")
        self.qr_status.setWordWrap(True)
        self.qr_status.setObjectName("Muted")
        left.layout_.addWidget(self.qr_status)
        row = QHBoxLayout()
        b1 = button("Cargar foto", "image")
        b1.clicked.connect(self.pick_image)
        b2 = button("Pegar", "paste", tooltip="Pegar imagen del portapapeles (Ctrl+V)")
        b2.clicked.connect(self.paste_image)
        b3 = button("Leer QR", "qr")
        b3.clicked.connect(lambda: self.read_qr(force=True))
        for b in (b1, b2, b3):
            row.addWidget(b)
        left.layout_.addLayout(row)
        root.addWidget(left, 5)

        # Columna derecha: formulario
        right = Card(padding=22)
        title = QLabel("Datos del ticket")
        title.setObjectName("SectionTitle")
        right.layout_.addWidget(title)
        hint = QLabel("Si el ticket tiene QR de facturación, al cargar la foto se llenan los datos automáticamente.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        right.layout_.addWidget(hint)

        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(6)

        self.provider = QComboBox()
        for p in self.ctx.providers.all():
            self.provider.addItem(p.nombre, p.id)
        self.fecha = QDateEdit()
        self.fecha.setCalendarPopup(True)
        self.fecha.setDisplayFormat("dd/MM/yyyy")
        self.hora = QLineEdit()
        self.hora.setInputMask("99:99:99;_")
        self.hora.setToolTip("Hora de la compra impresa en el ticket (algunos portales la piden)")
        self.estacion = QLineEdit()
        self.estacion.setPlaceholderText("Ej. E12345 / 5432")
        self.folio = QLineEdit()
        self.folio.setPlaceholderText("Número de ticket / folio")
        self.webid = QLineEdit()
        self.webid.setPlaceholderText("Web ID / código de facturación")
        self.monto = QDoubleSpinBox()
        self.monto.setRange(0, 1_000_000)
        self.monto.setDecimals(2)
        self.monto.setPrefix("$ ")
        self.monto.setGroupSeparatorShown(True)
        self.litros = QDoubleSpinBox()
        self.litros.setRange(0, 10_000)
        self.litros.setDecimals(3)
        self.litros.setSuffix(" L")
        self.producto = QComboBox()
        self.producto.addItem("—", "")
        for p in PRODUCTOS:
            self.producto.addItem(p, p)
        self.forma_pago = QComboBox()
        self.forma_pago.addItem("Usar la predeterminada", "")
        for k, v in FORMAS_PAGO.items():
            self.forma_pago.addItem(f"{k} · {v}", k)
        self.url = QLineEdit()
        self.url.setPlaceholderText("Liga de facturación (se llena desde el QR)")
        self.notas = QPlainTextEdit()
        self.notas.setPlaceholderText("Notas (vehículo, viaje, centro de costos…)")
        self.notas.setFixedHeight(64)

        rows = [
            [("Gasolinera / portal", self.provider), ("Fecha del ticket", self.fecha)],
            [("No. de estación", self.estacion), ("Folio / ticket", self.folio)],
            [("Web ID", self.webid), ("Monto total", self.monto)],
            [("Litros", self.litros), ("Producto", self.producto)],
            [("Forma de pago", self.forma_pago), ("Hora de compra (hh:mm:ss)", self.hora)],
        ]
        r = 0
        for pair in rows:
            for c, item in enumerate(pair):
                if item:
                    g.addWidget(field_label(item[0]), r, c)
                    g.addWidget(item[1], r + 1, c)
            r += 2
        g.addWidget(field_label("URL de facturación (QR)"), r, 0, 1, 2)
        g.addWidget(self.url, r + 1, 0, 1, 2)
        g.addWidget(field_label("Notas"), r + 2, 0, 1, 2)
        g.addWidget(self.notas, r + 3, 0, 1, 2)
        right.layout_.addLayout(g)
        right.layout_.addStretch(1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = button("Cancelar")
        cancel.clicked.connect(self.reject)
        save = button("Guardar ticket", "check", "primary")
        save.clicked.connect(self.accept_ticket)
        save.setDefault(True)
        btns.addWidget(cancel)
        btns.addWidget(save)
        right.layout_.addLayout(btns)
        root.addWidget(right, 6)

    def _load(self):
        t = self.ticket
        idx = self.provider.findData(t.provider_id or "generico")
        self.provider.setCurrentIndex(max(idx, 0))
        self.fecha.setDate(QDate.fromString(t.fecha[:10], "yyyy-MM-dd") if t.fecha else QDate.currentDate())
        self.estacion.setText(t.estacion)
        self.folio.setText(t.folio)
        self.webid.setText(t.webid)
        self.monto.setValue(t.monto or 0)
        self.litros.setValue(t.litros or 0)
        self.producto.setCurrentIndex(max(self.producto.findData(t.producto), 0))
        self.forma_pago.setCurrentIndex(max(self.forma_pago.findData(t.forma_pago), 0))
        self.url.setText(t.url_factura)
        self.hora.setText(t.hora)
        self.notas.setPlainText(t.notas)
        if t.imagen and Path(t.imagen).exists():
            self.image.set_image(t.imagen)
        if t.qr_raw:
            self._set_qr_status(True, "Ticket con QR de facturación rápida.")

    # ------------------------------------------------------------- imagen --
    def pick_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Foto del ticket", str(Path.home()), IMAGE_FILTER)
        if path:
            self.load_image(path)

    def paste_image(self):
        cb = QGuiApplication.clipboard()
        md = cb.mimeData()
        if md.hasUrls() and md.urls() and md.urls()[0].isLocalFile():
            self.load_image(md.urls()[0].toLocalFile())
            return
        img = cb.image()
        if img.isNull():
            self._set_qr_status(False, "El portapapeles no contiene una imagen.")
            return
        tmp = TMP_DIR / f"pegado_{uuid.uuid4().hex[:8]}.png"
        img.save(str(tmp), "PNG")
        self.load_image(str(tmp))

    def load_image(self, path: str):
        self._image_path = path
        self.image.set_image(path)
        self.read_qr()

    def _set_qr_status(self, ok: bool, text: str):
        color = "#15803d" if ok else "#b45309"
        self.qr_status.setText(f"<span style='color:{color}; font-weight:600'>{'✔' if ok else '•'} {text}</span>")

    def read_qr(self, force: bool = False):
        if not self._image_path:
            self._set_qr_status(False, "Primero carga la foto del ticket.")
            return
        texts = decode_qr_file(self._image_path)
        if not texts:
            self._set_qr_status(False, "No se detectó un código QR. Captura los datos manualmente "
                                       "(tip: recorta la foto o tómala más de cerca).")
            return
        self.apply_qr(texts[0])

    def apply_qr(self, text: str):
        data = parse_qr(text)
        self.ticket.qr_raw = data.raw
        if data.url:
            self.url.setText(data.url)
        prov = self.ctx.providers.for_qr(data)
        if prov:
            if self.provider.findData(prov.id) < 0:
                self.provider.addItem(prov.nombre, prov.id)
            self.provider.setCurrentIndex(self.provider.findData(prov.id))
        if data.hora:
            self.hora.setText(data.hora[:8])
        if data.nombre and not self.notas.toPlainText().strip():
            self.notas.setPlainText(data.nombre)
        if data.estacion:
            self.estacion.setText(data.estacion)
        if data.folio:
            self.folio.setText(data.folio)
        if data.webid:
            self.webid.setText(data.webid)
        if data.monto:
            self.monto.setValue(data.monto)
        if data.fecha:
            self.fecha.setDate(QDate.fromString(data.fecha, "yyyy-MM-dd"))
        found = [n for n, v in (("gasolinera", prov.nombre if prov else ""), ("liga", data.url),
                                ("estación", data.estacion), ("ticket", data.folio), ("web id", data.webid),
                                ("monto", data.monto), ("fecha", data.fecha), ("hora", data.hora)) if v]
        self._set_qr_status(True, "QR leído: " + (", ".join(found) if found else "texto sin campos reconocidos")
                            + ". Verifica fecha y monto.")

    # ------------------------------------------------------------- guardar --
    def accept_ticket(self):
        t = self.ticket
        t.provider_id = self.provider.currentData() or ""
        t.fecha = self.fecha.date().toString("yyyy-MM-dd")
        t.estacion = self.estacion.text().strip()
        t.folio = self.folio.text().strip()
        t.webid = self.webid.text().strip()
        t.monto = round(self.monto.value(), 2)
        t.litros = self.litros.value()
        t.producto = self.producto.currentData() or ""
        t.forma_pago = self.forma_pago.currentData() or ""
        t.url_factura = self.url.text().strip()
        t.notas = self.notas.toPlainText().strip()
        hora = self.hora.text().replace("_", "").strip()
        t.hora = hora if len(hora) == 8 else ""
        prov = self.ctx.providers.get(t.provider_id)
        if prov and "hora" in prov.campos and not t.hora:
            QMessageBox.warning(self, "Falta la hora", f"{prov.nombre} pide la hora de compra del ticket.")
            return

        if not (t.url_factura or t.folio or t.webid):
            QMessageBox.warning(self, "Faltan datos", "Captura al menos el folio, el Web ID o la liga del QR.")
            return
        dup = self.ctx.db.find_duplicate(t)
        if dup and QMessageBox.question(
                self, "Ticket duplicado",
                f"Ya existe un ticket con esos datos (folio {dup.folio or dup.webid}, {dup.fecha}, "
                f"estado: {dup.estado}).\n¿Guardar de todos modos?") != QMessageBox.Yes:
            return
        if self._image_path and self._image_path != t.imagen:
            t.imagen = store_image(self._image_path)
        if t.estado in (PENDIENTE, INCOMPLETO):
            t.estado = INCOMPLETO if t.missing_fields() else PENDIENTE
        self.ctx.db.save_ticket(t)
        self.accept()
