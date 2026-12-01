"""Pantalla de facturación asistida: cola de tickets + navegador automatizado."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
                               QProgressBar, QTextEdit, QVBoxLayout, QWidget)

from ...automation.worker import CMD_DONE, CMD_REFILL, CMD_SKIP, CMD_STOP, InvoiceWorker, build_job
from ...db import CERRADOS, EN_PROCESO, FACTURADO, NO_FACTURABLE
from ...providers import FILLABLE_FIELDS
from ..common import money, open_path
from ..icons import icon, pixmap
from ..widgets import Banner, Card, PageHeader, button

LOG_COLORS = {"info": "#334155", "ok": "#15803d", "warn": "#b45309", "error": "#b91c1c"}


class InvoicePage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.worker: InvoiceWorker | None = None
        self.current_id: int | None = None
        self._captured: dict[str, str] = {}
        self._build()
        self._set_running(False)

    # ------------------------------------------------------------------ UI --
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        header = PageHeader("Facturar", "El programa abre cada portal, llena tus datos y guarda el XML y PDF.")
        self.b_add = button("Agregar pendientes", "plus")
        self.b_add.clicked.connect(self.add_pending)
        self.b_start = button("Iniciar facturación", "play", "primary")
        self.b_start.clicked.connect(self.start)
        header.actions.addWidget(self.b_add)
        header.actions.addWidget(self.b_start)
        root.addWidget(header)

        self.banner = Banner(
            "<b>¿Cómo funciona?</b> Se abrirá un navegador con el portal de cada ticket y se llenarán "
            "automáticamente los campos que se reconozcan. Tú revisas, resuelves el captcha (si lo hay) y "
            "presionas <i>Facturar</i> en el portal. Las descargas de XML/PDF se guardan solas en la carpeta "
            "del mes y se pasa al siguiente ticket.")
        root.addWidget(self.banner)
        self.warn = Banner("", "alert", warn=True)
        root.addWidget(self.warn)

        body = QHBoxLayout()
        body.setSpacing(16)

        # Cola
        qcard = Card()
        t = QLabel("Cola de facturación")
        t.setObjectName("SectionTitle")
        qcard.layout_.addWidget(t)
        self.queue = QListWidget()
        self.queue.setSelectionMode(QListWidget.ExtendedSelection)
        qcard.layout_.addWidget(self.queue, 1)
        qrow = QHBoxLayout()
        self.b_remove = button("Quitar", "x")
        self.b_remove.clicked.connect(self.remove_selected)
        self.b_clear = button("Vaciar", "trash", "danger")
        self.b_clear.clicked.connect(self.queue.clear)
        qrow.addWidget(self.b_remove)
        qrow.addWidget(self.b_clear)
        qrow.addStretch(1)
        self.q_count = QLabel("")
        self.q_count.setObjectName("Muted")
        qrow.addWidget(self.q_count)
        qcard.layout_.addLayout(qrow)
        body.addWidget(qcard, 4)

        # Ticket en curso + bitácora
        right = QVBoxLayout()
        right.setSpacing(16)
        ccard = Card()
        top = QHBoxLayout()
        t2 = QLabel("Ticket en curso")
        t2.setObjectName("SectionTitle")
        top.addWidget(t2)
        top.addStretch(1)
        self.progress_lbl = QLabel("")
        self.progress_lbl.setObjectName("Muted")
        top.addWidget(self.progress_lbl)
        ccard.layout_.addLayout(top)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        ccard.layout_.addWidget(self.progress)

        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(4)
        self.c_prov = self._kv(grid, 0, 0, "Gasolinera")
        self.c_folio = self._kv(grid, 0, 1, "Folio / Web ID")
        self.c_monto = self._kv(grid, 0, 2, "Monto")
        self.c_filled = self._kv(grid, 2, 0, "Campos llenados automáticamente", span=3)
        ccard.layout_.addLayout(grid)

        files = QHBoxLayout()
        self.xml_chip = self._chip("XML")
        self.pdf_chip = self._chip("PDF")
        files.addWidget(self.xml_chip)
        files.addWidget(self.pdf_chip)
        files.addStretch(1)
        ccard.layout_.addLayout(files)

        actions = QHBoxLayout()
        self.b_refill = button("Rellenar de nuevo", "wand", tooltip="Vuelve a llenar los campos del portal")
        self.b_refill.clicked.connect(lambda: self._cmd(CMD_REFILL))
        self.b_done = button("Marcar facturado", "check", "success",
                             tooltip="Termina este ticket (útil si la factura llega por correo)")
        self.b_done.clicked.connect(lambda: self._cmd(CMD_DONE))
        self.b_skip = button("Omitir", "skip")
        self.b_skip.clicked.connect(lambda: self._cmd(CMD_SKIP))
        self.b_stop = button("Detener", "stop", "danger")
        self.b_stop.clicked.connect(lambda: self._cmd(CMD_STOP))
        for b in (self.b_refill, self.b_done, self.b_skip):
            actions.addWidget(b)
        actions.addStretch(1)
        actions.addWidget(self.b_stop)
        ccard.layout_.addLayout(actions)
        right.addWidget(ccard)

        lcard = Card()
        t3 = QLabel("Bitácora")
        t3.setObjectName("SectionTitle")
        lcard.layout_.addWidget(t3)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setStyleSheet("QTextEdit { border: none; background: #f8fafc; border-radius: 8px;"
                               " font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9pt; }")
        lcard.layout_.addWidget(self.log, 1)
        right.addWidget(lcard, 1)
        body.addLayout(right, 6)
        root.addLayout(body, 1)
        self._reset_current()

    def _kv(self, grid, r, c, label, span=1):
        lbl = QLabel(label.upper())
        lbl.setObjectName("StatLabel")
        val = QLabel("—")
        val.setStyleSheet("font-size: 11pt; font-weight: 600;")
        val.setWordWrap(True)
        grid.addWidget(lbl, r, c, 1, span)
        grid.addWidget(val, r + 1, c, 1, span)
        return val

    def _chip(self, text):
        b = button(text, "file")
        b.setEnabled(False)
        b.clicked.connect(lambda: open_path(self._captured.get(text.lower(), "")))
        return b

    def _set_chip(self, chip, kind, ok):
        chip.setEnabled(ok)
        chip.setIcon(icon("check" if ok else "file", "#16a34a" if ok else "#94a3b8", 16))
        chip.setText(f"{kind.upper()} {'guardado' if ok else 'pendiente'}")

    def _reset_current(self):
        self._captured = {}
        for w in (self.c_prov, self.c_folio, self.c_monto, self.c_filled):
            w.setText("—")
        self._set_chip(self.xml_chip, "xml", False)
        self._set_chip(self.pdf_chip, "pdf", False)

    def showEvent(self, e):
        super().showEvent(e)
        s = self.ctx.settings
        if not s.is_complete():
            self.warn.text.setText("<b>Faltan tus datos fiscales.</b> Ve a <i>Configuración</i> y captura RFC, "
                                   "razón social, código postal y correo para que se llenen en los portales.")
            self.warn.show()
        else:
            self.warn.hide()
        self._update_count()

    # ---------------------------------------------------------------- cola --
    def queue_tickets(self, ids: list[int]):
        existing = {self.queue.item(i).data(Qt.UserRole) for i in range(self.queue.count())}
        for tid in ids:
            if tid in existing:
                continue
            t = self.ctx.db.get_ticket(tid)
            if not t:
                continue
            item = QListWidgetItem(self._item_text(t))
            item.setData(Qt.UserRole, t.id)
            prov = self.ctx.providers.get(t.provider_id)
            item.setIcon(icon("fuel", prov.color if prov else "#64748b", 18))
            self.queue.addItem(item)
        self._update_count()

    def _item_text(self, t):
        name = self.ctx.providers.name(t.provider_id)
        ident = t.folio or t.webid or ("(desde QR)" if t.url_factura else "sin folio")
        return f"{name}\n{t.fecha}  ·  {ident}  ·  {money(t.monto)}"

    def add_pending(self):
        ids = [t.id for t in self.ctx.db.list_tickets() if t.estado not in CERRADOS]
        self.queue_tickets(ids)

    def remove_selected(self):
        for item in self.queue.selectedItems():
            if item.data(Qt.UserRole) != self.current_id:
                self.queue.takeItem(self.queue.row(item))
        self._update_count()

    def _update_count(self):
        n = self.queue.count()
        self.q_count.setText(f"{n} ticket(s)")
        self.b_start.setEnabled(n > 0 and self.worker is None)

    # ----------------------------------------------------------- ejecución --
    def _set_running(self, running: bool):
        for b in (self.b_refill, self.b_done, self.b_skip, self.b_stop):
            b.setEnabled(running)
        self.b_add.setEnabled(not running)
        self.b_clear.setEnabled(not running)
        self.b_start.setEnabled(not running and self.queue.count() > 0)

    def start(self):
        s = self.ctx.settings
        if not s.is_complete() and QMessageBox.question(
                self, "Datos fiscales incompletos",
                "No has capturado todos tus datos fiscales; los portales no se podrán llenar por completo.\n"
                "¿Continuar de todos modos?") != QMessageBox.Yes:
            return
        jobs = []
        for i in range(self.queue.count()):
            t = self.ctx.db.get_ticket(self.queue.item(i).data(Qt.UserRole))
            if not t:
                continue
            prov = self.ctx.providers.get(t.provider_id)
            jobs.append(build_job(t, prov, s, self.ctx.providers.name(t.provider_id)))
        if not jobs:
            return
        no_url = [j for j in jobs if not j.url]
        if no_url and QMessageBox.question(
                self, "Portales sin URL",
                f"{len(no_url)} ticket(s) no tienen liga de QR y su gasolinera no tiene URL configurada.\n"
                "Tendrás que navegar al portal manualmente. ¿Continuar?") != QMessageBox.Yes:
            return
        self.log.clear()
        self.progress.setRange(0, len(jobs))
        self.progress.setValue(0)
        self.worker = InvoiceWorker(jobs, s.output_path, s.browser, s.autofill, s.auto_advance,
                                    s.require_pdf, s.rfc, s.skip_unbillable)
        self.worker.portal_message.connect(self._portal_message)
        self.worker.dialog_request.connect(self._dialog_request)
        self.worker.log.connect(self._log)
        self.worker.job_started.connect(self._job_started)
        self.worker.file_captured.connect(self._file_captured)
        self.worker.job_finished.connect(self._job_finished)
        self.worker.fields_filled.connect(self._fields_filled)
        self.worker.finished.connect(self._worker_done)
        self._set_running(True)
        self._log("info", f"Iniciando facturación de {len(jobs)} ticket(s)…")
        self.worker.start()

    def _cmd(self, cmd):
        if self.worker:
            self.worker.send(cmd)
            if cmd == CMD_STOP:
                self._log("warn", "Deteniendo…")

    def _log(self, level, msg):
        color = LOG_COLORS.get(level, "#334155")
        ts = datetime.now().strftime("%H:%M:%S")
        self.log.append(f"<span style='color:#94a3b8'>{ts}</span>&nbsp; <span style='color:{color}'>{msg}</span>")

    def _find_item(self, tid):
        for i in range(self.queue.count()):
            if self.queue.item(i).data(Qt.UserRole) == tid:
                return self.queue.item(i)
        return None

    def _job_started(self, tid, idx, total):
        self.current_id = tid
        self._reset_current()
        self.progress.setValue(idx - 1)
        self.progress_lbl.setText(f"{idx} de {total}")
        t = self.ctx.db.get_ticket(tid)
        if t:
            self.c_prov.setText(self.ctx.providers.name(t.provider_id))
            self.c_folio.setText(" · ".join(x for x in (t.folio, t.webid) if x) or "desde QR")
            self.c_monto.setText(money(t.monto))
        self.ctx.db.set_ticket_state(tid, EN_PROCESO, "Abriendo portal…")
        self.ctx.changed.emit()
        item = self._find_item(tid)
        if item:
            item.setIcon(icon("play", "#7c3aed", 18))
            item.setBackground(QColor("#f5f3ff"))
            self.queue.scrollToItem(item)

    def _fields_filled(self, tid, keys):
        if tid != self.current_id:
            return
        prev = self.c_filled.text()
        names = [FILLABLE_FIELDS.get(k, k) for k in keys]
        current = [] if prev == "—" else prev.split(", ")
        for n in names:
            if n not in current:
                current.append(n)
        self.c_filled.setText(", ".join(current))
        self._log("info", "Campos llenados: " + ", ".join(names))

    def _file_captured(self, tid, kind, path, cfdi):
        self.ctx.record_capture(tid, kind, path, cfdi)
        if tid == self.current_id:
            self._captured[kind] = path
            self._set_chip(self.xml_chip if kind == "xml" else self.pdf_chip, kind, True)
            if cfdi:
                t = self.ctx.db.get_ticket(tid)
                if t and t.monto and abs(cfdi.total - t.monto) > 0.5:
                    self._log("warn", f"El total del CFDI ({money(cfdi.total)}) no coincide con el ticket "
                                      f"({money(t.monto)}).")

    def _portal_message(self, tid, estado, motivo, texto):
        """El portal mostró un rechazo o error reconocido."""
        if tid != self.current_id:
            return
        self.c_filled.setText(f"⚠ {motivo}")
        self.c_filled.setStyleSheet("font-size: 11pt; font-weight: 600; color: #9a3412;")
        self.ctx.db.set_ticket_state(tid, EN_PROCESO, motivo)
        self.ctx.changed.emit()

    def _dialog_request(self, kind, message):
        """El portal pide confirmar algo (ventana confirm/prompt del navegador)."""
        self.window().raise_()
        self.window().activateWindow()
        self._log("info", f"El portal pregunta: «{message}»")
        box = QMessageBox(self)
        box.setWindowTitle("El portal pregunta")
        box.setIcon(QMessageBox.Question)
        box.setText(message or "¿Continuar?")
        box.setInformativeText("Responde aquí; el navegador espera tu respuesta.")
        box.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        box.button(QMessageBox.Ok).setText("Aceptar")
        box.button(QMessageBox.Cancel).setText("Cancelar")
        ok = box.exec() == QMessageBox.Ok
        if self.worker:
            self.worker.answer_dialog(ok)
        self._log("info", f"Respuesta: {'Aceptar' if ok else 'Cancelar'}")

    def _job_finished(self, tid, estado, mensaje):
        self.ctx.finalize_ticket(tid, estado, mensaje)
        self.progress.setValue(self.progress.value() + 1)
        item = self._find_item(tid)
        if item:
            ok = estado == FACTURADO
            color = "#16a34a" if ok else "#ea580c" if estado == NO_FACTURABLE else "#94a3b8"
            item.setIcon(icon("check" if ok else "alert" if estado == NO_FACTURABLE else "x", color, 18))
            item.setBackground(QColor("#f0fdf4" if ok else "#fff7ed" if estado == NO_FACTURABLE else "#f8fafc"))
        level = "ok" if estado == FACTURADO else "warn"
        self._log(level, f"Ticket terminado: {estado} — {mensaje}")
        self.c_filled.setStyleSheet("font-size: 11pt; font-weight: 600;")

    def _worker_done(self):
        self.worker = None
        self.current_id = None
        self._set_running(False)
        # Quitar de la cola los tickets ya facturados u omitidos
        for i in reversed(range(self.queue.count())):
            t = self.ctx.db.get_ticket(self.queue.item(i).data(Qt.UserRole))
            if not t or t.estado in CERRADOS:
                self.queue.takeItem(i)
        self._update_count()
        self.ctx.changed.emit()

    def is_running(self) -> bool:
        return self.worker is not None

    def shutdown(self):
        if self.worker:
            self.worker.send(CMD_STOP)
            self.worker.wait(8000)
