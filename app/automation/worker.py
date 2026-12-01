"""Hilo que conduce el navegador (Playwright) por la cola de tickets.

Por cada ticket:
  1. Abre la liga del QR o el portal del proveedor.
  2. Llena automáticamente los campos que reconoce (datos del ticket y fiscales).
  3. El usuario revisa, resuelve el captcha (si lo hay) y genera la factura.
  4. Toda descarga de XML / PDF / ZIP, o PDF abierto en pestaña, se captura,
     se valida y se guarda en la carpeta del mes (MM-AAAA).
"""
from __future__ import annotations

import hashlib
import queue
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ..cfdi import CfdiError
from ..config import BROWSER_PROFILE_DIR, TMP_DIR
from ..organizer import Organizer, expand
from .autofill import AUTOFILL_JS
from .messages import DETECT_JS, classify


@dataclass
class Job:
    ticket_id: int
    url: str
    fecha: str
    basename: str
    label: str
    values: dict[str, str] = field(default_factory=dict)
    selectors: dict[str, str] = field(default_factory=dict)


class BrowserClosed(Exception):
    pass


CMD_DONE, CMD_SKIP, CMD_STOP, CMD_REFILL = "done", "skip", "stop", "refill"


class InvoiceWorker(QThread):
    log = Signal(str, str)                          # nivel, mensaje
    job_started = Signal(int, int, int)             # ticket_id, índice, total
    file_captured = Signal(int, str, str, object)   # ticket_id, tipo, ruta, CfdiInfo|None
    job_finished = Signal(int, str, str)            # ticket_id, estado, mensaje
    fields_filled = Signal(int, list)               # ticket_id, campos llenados
    portal_message = Signal(int, str, str, str)     # ticket_id, estado, motivo, texto del portal
    dialog_request = Signal(str, str)               # tipo (confirm/prompt), mensaje del portal

    def __init__(self, jobs: list[Job], output_dir: Path, browser: str = "msedge",
                 autofill: bool = True, auto_advance: bool = True, require_pdf: bool = True,
                 rfc_receptor: str = "", skip_unbillable: bool = True):
        super().__init__()
        self.jobs = jobs
        self.organizer = Organizer(output_dir)
        self.browser = browser
        self.autofill = autofill
        self.auto_advance = auto_advance
        self.require_pdf = require_pdf
        self.rfc_receptor = rfc_receptor.upper().strip()
        self.skip_unbillable = skip_unbillable
        self.commands: "queue.Queue[str]" = queue.Queue()
        self.dialog_answers: "queue.Queue[bool]" = queue.Queue()
        self._seen_msgs: set[str] = set()
        self._dialog_msgs: list[str] = []
        self._reject: tuple[str, str] | None = None   # (estado, motivo) de un rechazo definitivo
        self._downloads: list = []
        self._responses: list = []
        self._hashes: set[str] = set()
        self._captured: dict[str, str] = {}
        self._stop = False
        self._ctx = None
        self._ctx_closed = False

    # --------------------------------------------------------------- API UI --
    def send(self, cmd: str) -> None:
        self.commands.put(cmd)

    # ------------------------------------------------------------- internos --
    def _launch(self, pw):
        order = [self.browser, "msedge", "chrome", None]
        seen, last_exc = set(), None
        for channel in order:
            if channel in seen:
                continue
            seen.add(channel)
            try:
                ctx = pw.chromium.launch_persistent_context(
                    user_data_dir=str(BROWSER_PROFILE_DIR),
                    channel=channel if channel and channel != "chromium" else None,
                    headless=False,
                    accept_downloads=True,
                    downloads_path=str(TMP_DIR),
                    no_viewport=True,
                    locale="es-MX",
                    args=["--start-maximized"],
                )
                self.log.emit("info", f"Navegador iniciado ({channel or 'Chromium'}).")
                return ctx
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                self.log.emit("warn", f"No se pudo abrir {channel or 'Chromium'}: {str(exc).splitlines()[0]}")
        raise RuntimeError(f"No fue posible iniciar ningún navegador: {last_exc}")

    def answer_dialog(self, accept: bool) -> None:
        self.dialog_answers.put(accept)

    def _hook_page(self, page) -> None:
        page.on("download", lambda d: self._downloads.append(d))
        page.on("dialog", self._on_dialog)

    def _on_dialog(self, dialog) -> None:
        """Ventanas alert/confirm del portal. Sin este manejador, Playwright las cancela solo."""
        msg = (dialog.message or "").strip()
        if msg:
            self._dialog_msgs.append(msg)
        try:
            if dialog.type in ("alert", "beforeunload"):
                if msg:
                    self.log.emit("info", f"Mensaje del portal: «{msg}»")
                dialog.accept()
                return
            # confirm / prompt: decide el usuario desde la app
            self.dialog_request.emit(dialog.type, msg)
            try:
                ok = self.dialog_answers.get(timeout=600)
            except queue.Empty:
                ok = False
            if ok:
                dialog.accept(dialog.default_value) if dialog.type == "prompt" else dialog.accept()
            else:
                dialog.dismiss()
        except Exception:  # noqa: BLE001 - la página pudo cerrarse
            pass

    def _scan_messages(self, job: Job) -> None:
        """Busca mensajes de rechazo / error en el texto nuevo de las páginas y en las alertas."""
        texts: list[str] = self._dialog_msgs[:]
        self._dialog_msgs.clear()
        for page in list(self._ctx.pages):
            if page.is_closed() or self._is_internal(page):
                continue
            for frame in page.frames:
                try:
                    texts += frame.evaluate(DETECT_JS) or []
                except Exception:  # noqa: BLE001
                    continue
        for text in texts:
            if text in self._seen_msgs:
                continue
            self._seen_msgs.add(text)
            rule = classify(text)
            if not rule:
                continue
            self.log.emit("warn", f"El portal dice: «{text[:200]}» → {rule.motivo}")
            self.portal_message.emit(job.ticket_id, rule.estado, rule.motivo, text[:300])
            if rule.definitive and self._reject is None:
                self._reject = (rule.estado, f"{rule.motivo} (portal: «{text[:160]}»)")

    def _on_response(self, resp) -> None:
        try:
            if resp.status != 200:
                return
            h = resp.headers
            ct = h.get("content-type", "").lower()
            cd = h.get("content-disposition", "").lower()
            if "attachment" in cd:
                return  # lo maneja el evento download
            if any(x in ct for x in ("pdf", "xml", "zip", "octet-stream")):
                self._responses.append(resp)
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _is_internal(page) -> bool:
        """Páginas propias del navegador (p. ej. edge://downloads-hub) que no deben usarse ni cerrarse."""
        return page.url.startswith(("edge://", "chrome://", "devtools://", "chrome-extension://"))

    def _close_browser(self) -> None:
        # Cerrar primero las páginas normales: cerrar edge://downloads-hub bloquea Playwright.
        try:
            for p in list(self._ctx.pages):
                if not p.is_closed() and not self._is_internal(p):
                    p.close()
            self._ctx.close()
        except Exception:  # noqa: BLE001
            pass

    def _page(self):
        if self._ctx_closed:
            raise BrowserClosed()
        pages = [p for p in self._ctx.pages if not p.is_closed() and not self._is_internal(p)]
        if pages:
            return pages[-1]
        try:
            return self._ctx.new_page()
        except Exception as exc:  # noqa: BLE001
            raise BrowserClosed() from exc

    def _pump(self, ms: int = 350) -> None:
        try:
            self._page().wait_for_timeout(ms)
        except BrowserClosed:
            raise
        except Exception:  # noqa: BLE001
            if self._ctx_closed:
                raise BrowserClosed()
            time.sleep(ms / 1000)

    def _run_autofill(self, job: Job, reset: bool = False) -> None:
        filled_all: list[str] = []
        for page in list(self._ctx.pages):
            if page.is_closed() or self._is_internal(page):
                continue
            for frame in page.frames:
                try:
                    filled = frame.evaluate(AUTOFILL_JS, {"values": job.values, "selectors": job.selectors,
                                                          "reset": reset})
                    filled_all += filled or []
                except Exception:  # noqa: BLE001 - frames que navegan, cross-origin, etc.
                    continue
        if filled_all:
            self.fields_filled.emit(job.ticket_id, filled_all)

    def _store(self, job: Job, data: bytes, filename: str) -> None:
        for kind, content, name in expand(data, filename):
            digest = hashlib.sha1(content).hexdigest()
            if digest in self._hashes:
                continue
            self._hashes.add(digest)
            try:
                saved = self.organizer.save(kind, content, job.fecha, job.basename)
            except CfdiError as exc:
                self.log.emit("warn", f"Se ignoró un XML que no es CFDI ({name}): {exc}")
                continue
            if saved.cfdi and self.rfc_receptor and saved.cfdi.rfc_receptor.upper() != self.rfc_receptor:
                self.log.emit("warn", f"¡Atención! La factura está a nombre de {saved.cfdi.rfc_receptor}, "
                                      f"no de {self.rfc_receptor}.")
            self._captured[kind] = str(saved.path)
            extra = f" — UUID {saved.cfdi.uuid}" if saved.cfdi else ""
            self.log.emit("ok", f"{kind.upper()} guardado: {saved.path.name}{extra}")
            self.file_captured.emit(job.ticket_id, kind, str(saved.path), saved.cfdi)

    def _process_captures(self, job: Job) -> None:
        while self._downloads:
            d = self._downloads.pop(0)
            try:
                path = d.path()
                if d.failure() or not path:
                    self.log.emit("warn", f"Descarga fallida: {d.failure()}")
                    continue
                self._store(job, Path(path).read_bytes(), d.suggested_filename)
            except Exception as exc:  # noqa: BLE001
                self.log.emit("warn", f"No se pudo leer la descarga: {exc}")
        while self._responses:
            r = self._responses.pop(0)
            try:
                body = r.body()
            except Exception:  # noqa: BLE001 - cuerpo no disponible (redirecciones, descargas)
                continue
            name = r.url.split("?")[0].rsplit("/", 1)[-1]
            self._store(job, body, name)

    def _complete(self) -> bool:
        return "xml" in self._captured and ("pdf" in self._captured or not self.require_pdf)

    def _run_job(self, job: Job, index: int, total: int) -> None:
        self._captured, self._hashes = {}, set()
        self._downloads.clear()
        self._responses.clear()
        self._seen_msgs, self._reject = set(), None
        self._dialog_msgs.clear()
        self.job_started.emit(job.ticket_id, index, total)
        self.log.emit("info", f"[{index}/{total}] {job.label}")
        page = self._page()
        if job.url:
            try:
                # Página en blanco primero: si el ticket anterior usó la misma liga, el portal se recarga
                # desde cero y no quedan mensajes ni datos del ticket anterior.
                page.goto("about:blank")
                page.goto(job.url, wait_until="domcontentloaded", timeout=90000)
            except Exception as exc:  # noqa: BLE001
                self.log.emit("warn", f"El portal tardó en cargar: {str(exc).splitlines()[0]}")
        else:
            self.log.emit("warn", "El proveedor no tiene URL configurada: navega al portal manualmente.")
        try:
            page.bring_to_front()
        except Exception:  # noqa: BLE001
            pass
        self.log.emit("info", "Revisa los datos, resuelve el captcha si lo hay y genera la factura. "
                              "Los archivos se capturan solos.")

        last_fill, last_scan, complete_at, reject_at = 0.0, 0.0, None, None
        while True:
            try:
                cmd = self.commands.get_nowait()
            except queue.Empty:
                cmd = None
            if cmd == CMD_STOP:
                self._stop = True
                self._finish(job, interrupted=True)
                return
            if cmd == CMD_SKIP:
                if self._reject:
                    self.job_finished.emit(job.ticket_id, self._reject[0], self._reject[1])
                else:
                    self.job_finished.emit(job.ticket_id, "Omitido", "Omitido por el usuario")
                return
            if cmd == CMD_DONE:
                self._process_captures(job)
                self._finish(job, manual=True)
                return
            if cmd == CMD_REFILL:
                self._run_autofill(job, reset=True)
                last_fill = time.monotonic()

            if self.autofill and time.monotonic() - last_fill > 1.5:
                self._run_autofill(job)
                last_fill = time.monotonic()

            self._process_captures(job)

            if time.monotonic() - last_scan > 1.5:
                self._scan_messages(job)
                last_scan = time.monotonic()

            # Rechazo definitivo del portal (factura global, ya facturado, fuera de plazo)
            if self._reject and self.skip_unbillable and "xml" not in self._captured:
                if reject_at is None:
                    reject_at = time.monotonic()
                    self.log.emit("warn", "Ticket no facturable: se pasa al siguiente en 5 segundos…")
                elif time.monotonic() - reject_at > 5:
                    self.job_finished.emit(job.ticket_id, self._reject[0], self._reject[1])
                    return

            if self.auto_advance and self._complete():
                if complete_at is None:
                    complete_at = time.monotonic()
                    self.log.emit("ok", "XML y PDF recibidos. Pasando al siguiente ticket…")
                elif time.monotonic() - complete_at > 3:
                    self._finish(job)
                    return
            self._pump()

    def _finish(self, job: Job, manual: bool = False, interrupted: bool = False) -> None:
        if "xml" in self._captured:
            msg = "XML y PDF descargados" if "pdf" in self._captured else "XML descargado (sin PDF)"
            self.job_finished.emit(job.ticket_id, "Facturado", msg)
        elif manual:
            self.job_finished.emit(job.ticket_id, "Facturado",
                                   "Marcado como facturado manualmente (sin XML capturado)")
        elif self._reject:
            self.job_finished.emit(job.ticket_id, self._reject[0], self._reject[1])
        elif interrupted:
            self.job_finished.emit(job.ticket_id, "Pendiente", "Proceso detenido")
        else:
            self.job_finished.emit(job.ticket_id, "Error", "No se capturó la factura")

    # ------------------------------------------------------------------ run --
    def run(self) -> None:  # noqa: D401 - QThread entry point
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.log.emit("error", "Falta Playwright. Ejecuta: pip install playwright")
            return
        current: Job | None = None
        try:
            with sync_playwright() as pw:
                self._ctx = self._launch(pw)
                self._ctx.on("close", lambda *_: setattr(self, "_ctx_closed", True))
                self._ctx.on("page", self._hook_page)
                self._ctx.on("response", self._on_response)
                for p in self._ctx.pages:
                    self._hook_page(p)
                total = len(self.jobs)
                for i, job in enumerate(self.jobs, 1):
                    if self._stop:
                        break
                    current = job
                    self._run_job(job, i, total)
                    current = None
                if not self._ctx_closed:
                    self.log.emit("ok", "Cola terminada. Se cerró el navegador.")
                    self._close_browser()
        except BrowserClosed:
            self.log.emit("warn", "Se cerró el navegador; proceso detenido.")
            if current:
                self._finish(current, interrupted=True)
        except Exception as exc:  # noqa: BLE001
            self.log.emit("error", f"Error inesperado: {exc}")
            if current:
                self._finish(current, interrupted=True)


def build_job(ticket, provider, settings, provider_name: str) -> Job:
    """Construye el trabajo de automatización a partir de un ticket y su proveedor."""
    from ..organizer import Organizer
    from ..config import FORMAS_PAGO, REGIMENES_FISCALES, USOS_CFDI

    values = settings.fill_values()
    values.update(ticket.fill_values())
    # Alternativas para <select>: código | descripción
    values["regimen"] = f"{settings.regimen_fiscal}|{REGIMENES_FISCALES.get(settings.regimen_fiscal, '')}"
    values["uso_cfdi"] = f"{settings.uso_cfdi}|{USOS_CFDI.get(settings.uso_cfdi, '')}"
    fp = ticket.forma_pago or settings.forma_pago
    values["forma_pago"] = f"{fp}|{FORMAS_PAGO.get(fp, '')}"
    if ticket.fecha:
        fmt = provider.formato_fecha if provider and provider.formato_fecha != "auto" else "%d/%m/%Y"
        d = datetime.strptime(ticket.fecha[:10], "%Y-%m-%d")
        values["fecha"] = d.strftime(fmt)
        values["fecha_iso"] = d.strftime("%Y-%m-%d")
    url = ticket.url_factura or (provider.url if provider else "")
    ident = ticket.folio or ticket.webid or f"T{ticket.id}"
    return Job(
        ticket_id=ticket.id,
        url=url,
        fecha=ticket.fecha,
        basename=Organizer.ticket_basename(ticket.fecha, provider_name, ident),
        label=f"{provider_name} · folio {ident} · ${ticket.monto:,.2f}",
        values=values,
        selectors={k: v for k, v in (provider.campos if provider else {}).items() if v},
    )
