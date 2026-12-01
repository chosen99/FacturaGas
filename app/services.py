"""Lógica de negocio compartida por las pantallas (hilo principal)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .cfdi import CfdiError, CfdiInfo, parse_cfdi
from .config import Settings
from .db import FACTURADO, INCOMPLETO, PENDIENTE, Database, Invoice, Ticket, month_key
from .organizer import Organizer, expand
from .providers import ProviderStore
from .qr import decode_qr_file, parse_qr

UUID_RX = re.compile(r"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}", re.I)


@dataclass
class ImportResult:
    xml_ok: int = 0
    pdf_ok: int = 0
    linked: int = 0
    duplicates: int = 0
    errors: list[str] = field(default_factory=list)
    orphan_pdfs: list[str] = field(default_factory=list)


class AppContext(QObject):
    """Estado global: base de datos, configuración y catálogo de proveedores."""
    changed = Signal()            # datos de tickets/facturas modificados
    settings_changed = Signal()
    providers_changed = Signal()

    def __init__(self):
        super().__init__()
        self.db = Database()
        self.settings = Settings.load()
        self.providers = ProviderStore()

    @property
    def organizer(self) -> Organizer:
        return Organizer(self.settings.output_path)

    # --------------------------------------------------- facturas capturadas --
    def record_capture(self, ticket_id: int, kind: str, path: str, cfdi: CfdiInfo | None) -> None:
        """Registra un archivo capturado por el navegador automático."""
        ticket = self.db.get_ticket(ticket_id)
        if kind == "xml" and cfdi:
            inv = self._invoice_from(cfdi, path, ticket)
            self.db.save_invoice(inv)
        elif kind == "pdf":
            if not self.db.set_invoice_pdf(ticket_id, path):
                # Aún no llega el XML: se registra cuando llegue (mismo nombre base)
                pass
        self.changed.emit()

    def finalize_ticket(self, ticket_id: int, estado: str, mensaje: str) -> None:
        inv = self.db.invoice_for_ticket(ticket_id)
        if inv and not inv.pdf_path:
            pdf = Path(inv.xml_path).with_suffix(".pdf")
            if pdf.exists():
                inv.pdf_path = str(pdf)
                self.db.save_invoice(inv)
        self.db.set_ticket_state(ticket_id, estado, mensaje)
        self.changed.emit()

    def _invoice_from(self, cfdi: CfdiInfo, xml_path: str, ticket: Ticket | None) -> Invoice:
        pdf = Path(xml_path).with_suffix(".pdf")
        return Invoice(
            ticket_id=ticket.id if ticket else None, uuid=cfdi.uuid, fecha=cfdi.fecha, serie=cfdi.serie,
            folio=cfdi.folio, rfc_emisor=cfdi.rfc_emisor, nombre_emisor=cfdi.nombre_emisor,
            rfc_receptor=cfdi.rfc_receptor, subtotal=cfdi.subtotal, iva=cfdi.iva, total=cfdi.total,
            xml_path=xml_path, pdf_path=str(pdf) if pdf.exists() else "",
            mes=month_key(ticket.fecha if ticket else cfdi.fecha))

    # ----------------------------------------------------------- importación --
    def import_files(self, paths: list[str]) -> ImportResult:
        """Importa XML/PDF/ZIP descargados a mano o recibidos por correo."""
        res = ImportResult()
        org = self.organizer
        entries: list[tuple[str, bytes, str]] = []
        for p in paths:
            try:
                entries += expand(Path(p).read_bytes(), Path(p).name)
            except OSError as exc:
                res.errors.append(f"{Path(p).name}: {exc}")

        xmls = [(n, d) for k, d, n in entries if k == "xml"]
        pdfs = {Path(n).stem.lower(): (n, d) for k, d, n in entries if k == "pdf"}
        used_pdfs: set[str] = set()

        for name, data in xmls:
            try:
                info = parse_cfdi(data)
            except CfdiError as exc:
                res.errors.append(f"{name}: {exc}")
                continue
            ticket = self.db.match_ticket_for_invoice(info.total, info.fecha)
            fecha = ticket.fecha if ticket else info.fecha
            base = (Organizer.ticket_basename(ticket.fecha, self.providers.name(ticket.provider_id),
                                              ticket.folio or ticket.webid or f"T{ticket.id}")
                    if ticket else Organizer.cfdi_basename(info))
            saved = org.save("xml", data, fecha, base)
            if saved.duplicate:
                res.duplicates += 1
            res.xml_ok += 1
            # PDF emparejado: mismo nombre o que contenga el UUID
            stem = Path(name).stem.lower()
            pdf_entry = pdfs.get(stem)
            if not pdf_entry:
                for k, v in pdfs.items():
                    if info.uuid and info.uuid.lower() in k:
                        pdf_entry = v
                        break
            pdf_path = ""
            if pdf_entry:
                used_pdfs.add(Path(pdf_entry[0]).stem.lower())
                pdf_path = str(org.save("pdf", pdf_entry[1], fecha, saved.path.stem).path)
                res.pdf_ok += 1
            inv = self._invoice_from(info, str(saved.path), ticket)
            inv.pdf_path = pdf_path or inv.pdf_path
            self.db.save_invoice(inv)
            if ticket:
                self.db.set_ticket_state(ticket.id, FACTURADO, "Factura importada")
                res.linked += 1

        # PDFs sueltos: intentar ligarlos a una factura existente por UUID en el nombre
        for stem, (name, data) in pdfs.items():
            if stem in used_pdfs:
                continue
            m = UUID_RX.search(name)
            inv = None
            if m:
                for i in self.db.list_invoices():
                    if i.uuid.lower() == m.group(0).lower():
                        inv = i
                        break
            if inv and inv.xml_path:
                saved = org.save("pdf", data, inv.fecha if not inv.ticket_id else
                                 (self.db.get_ticket(inv.ticket_id) or Ticket(fecha=inv.fecha)).fecha,
                                 Path(inv.xml_path).stem)
                inv.pdf_path = str(saved.path)
                self.db.save_invoice(inv)
                res.pdf_ok += 1
            else:
                res.orphan_pdfs.append(name)
        self.changed.emit()
        return res

    def rescan_month(self, mes: str) -> int:
        """Registra en la base los XML que estén en la carpeta del mes y no se conozcan."""
        folder = self.settings.output_path / mes
        if not folder.exists():
            return 0
        known = {i.uuid for i in self.db.list_invoices()}
        added = 0
        for xml in folder.glob("*.xml"):
            try:
                info = parse_cfdi(xml.read_bytes())
            except (CfdiError, OSError):
                continue
            if info.uuid in known:
                continue
            inv = self._invoice_from(info, str(xml), None)
            inv.mes = mes
            self.db.save_invoice(inv)
            added += 1
        if added:
            self.changed.emit()
        return added

    # ------------------------------------------------------- tickets por QR --
    def ticket_from_image(self, image_path: str, stored_image: str) -> tuple[Ticket, bool]:
        """Crea un ticket a partir de una foto. Devuelve (ticket, se_leyó_qr)."""
        t = Ticket(imagen=stored_image, provider_id="generico")
        texts = decode_qr_file(image_path)
        if texts:
            data = parse_qr(texts[0])
            t.qr_raw = data.raw
            t.url_factura = data.url
            t.estacion, t.folio, t.webid = data.estacion, data.folio, data.webid
            t.monto = data.monto
            t.hora = data.hora
            if data.fecha:
                t.fecha = data.fecha
            if data.nombre:
                t.notas = data.nombre
            prov = self.providers.for_qr(data)
            if prov:
                t.provider_id = prov.id
                self.providers_changed.emit()
        t.estado = PENDIENTE if (t.url_factura or (t.folio and t.monto)) else INCOMPLETO
        if t.estado == INCOMPLETO:
            t.mensaje = "Completa los datos del ticket"
        return t, bool(texts)
