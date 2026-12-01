"""Persistencia en SQLite: tickets y facturas (CFDI) descargadas."""
from __future__ import annotations

import sqlite3
from dataclasses import asdict, dataclass, field, fields
from datetime import date, datetime
from typing import Iterable

from .config import DB_PATH

# Estados de ticket
PENDIENTE = "Pendiente"
INCOMPLETO = "Incompleto"
EN_PROCESO = "En proceso"
FACTURADO = "Facturado"
ERROR = "Error"
OMITIDO = "Omitido"
NO_FACTURABLE = "No facturable"      # el portal lo rechazó: factura global, ya facturado, fuera de plazo
ESTADOS = [PENDIENTE, INCOMPLETO, EN_PROCESO, FACTURADO, ERROR, OMITIDO, NO_FACTURABLE]
CERRADOS = (FACTURADO, OMITIDO, NO_FACTURABLE)   # no se vuelven a meter a la cola


def month_key(fecha_iso: str | None) -> str:
    """'2026-11-15' -> '11-2026' (nombre de carpeta mensual)."""
    try:
        d = datetime.strptime((fecha_iso or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        d = date.today()
    return f"{d.month:02d}-{d.year}"


@dataclass
class Ticket:
    id: int | None = None
    provider_id: str = ""
    fecha: str = field(default_factory=lambda: date.today().isoformat())
    hora: str = ""                   # HH:MM:SS de la compra (lo piden algunos portales)
    estacion: str = ""
    folio: str = ""
    webid: str = ""
    monto: float = 0.0
    litros: float = 0.0
    producto: str = ""
    forma_pago: str = ""
    url_factura: str = ""
    qr_raw: str = ""
    imagen: str = ""
    notas: str = ""
    estado: str = PENDIENTE
    mensaje: str = ""
    created_at: str = ""
    updated_at: str = ""

    @property
    def mes(self) -> str:
        return month_key(self.fecha)

    def missing_fields(self) -> list[str]:
        missing = []
        if not self.provider_id:
            missing.append("proveedor")
        if not self.url_factura and not (self.folio or self.webid):
            missing.append("folio / web id")
        if not self.monto and not self.url_factura:
            missing.append("monto")
        return missing

    def fill_values(self) -> dict[str, str]:
        """Datos del ticket para el llenado automático del portal."""
        vals: dict[str, str] = {}
        if self.estacion:
            vals["estacion"] = self.estacion
        if self.folio:
            vals["folio"] = self.folio
        if self.webid:
            vals["webid"] = self.webid
        if self.monto:
            vals["monto"] = f"{self.monto:.2f}"
        if self.fecha:
            vals["fecha"] = self.fecha
        if self.hora:
            vals["hora"] = self.hora
        if self.forma_pago:
            vals["forma_pago"] = self.forma_pago
        return vals


@dataclass
class Invoice:
    id: int | None = None
    ticket_id: int | None = None
    uuid: str = ""
    fecha: str = ""
    serie: str = ""
    folio: str = ""
    rfc_emisor: str = ""
    nombre_emisor: str = ""
    rfc_receptor: str = ""
    subtotal: float = 0.0
    iva: float = 0.0
    total: float = 0.0
    xml_path: str = ""
    pdf_path: str = ""
    mes: str = ""
    created_at: str = ""


_SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_id TEXT, fecha TEXT, hora TEXT DEFAULT '', estacion TEXT, folio TEXT, webid TEXT,
    monto REAL DEFAULT 0, litros REAL DEFAULT 0, producto TEXT, forma_pago TEXT,
    url_factura TEXT, qr_raw TEXT, imagen TEXT, notas TEXT,
    estado TEXT DEFAULT 'Pendiente', mensaje TEXT,
    created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER REFERENCES tickets(id) ON DELETE SET NULL,
    uuid TEXT UNIQUE, fecha TEXT, serie TEXT, folio TEXT,
    rfc_emisor TEXT, nombre_emisor TEXT, rfc_receptor TEXT,
    subtotal REAL DEFAULT 0, iva REAL DEFAULT 0, total REAL DEFAULT 0,
    xml_path TEXT, pdf_path TEXT, mes TEXT, created_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_tickets_fecha ON tickets(fecha);
CREATE INDEX IF NOT EXISTS ix_invoices_mes ON invoices(mes);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    """Acceso a datos. Úsese sólo desde el hilo principal (UI)."""

    def __init__(self, path=DB_PATH):
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(_SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        """Agrega columnas nuevas a bases de datos creadas con versiones anteriores."""
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(tickets)")}
        if "hora" not in cols:
            self.conn.execute("ALTER TABLE tickets ADD COLUMN hora TEXT DEFAULT ''")

    # ------------------------------------------------------------- tickets --
    def save_ticket(self, t: Ticket) -> Ticket:
        t.updated_at = _now()
        data = asdict(t)
        data.pop("id")
        if t.id is None:
            t.created_at = data["created_at"] = _now()
            cols = ", ".join(data)
            marks = ", ".join("?" for _ in data)
            cur = self.conn.execute(f"INSERT INTO tickets ({cols}) VALUES ({marks})", list(data.values()))
            t.id = cur.lastrowid
        else:
            sets = ", ".join(f"{k}=?" for k in data)
            self.conn.execute(f"UPDATE tickets SET {sets} WHERE id=?", [*data.values(), t.id])
        self.conn.commit()
        return t

    def get_ticket(self, ticket_id: int) -> Ticket | None:
        row = self.conn.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        return _row_to(Ticket, row) if row else None

    def list_tickets(self, mes: str | None = None, estado: str | None = None, texto: str = "") -> list[Ticket]:
        sql, args = "SELECT * FROM tickets WHERE 1=1", []
        if mes:
            mm, yyyy = mes.split("-")
            sql += " AND substr(fecha,1,7)=?"
            args.append(f"{yyyy}-{mm}")
        if estado:
            sql += " AND estado=?"
            args.append(estado)
        if texto:
            sql += " AND (folio LIKE ? OR webid LIKE ? OR estacion LIKE ? OR provider_id LIKE ? OR notas LIKE ?)"
            args += [f"%{texto}%"] * 5
        sql += " ORDER BY fecha DESC, id DESC"
        return [_row_to(Ticket, r) for r in self.conn.execute(sql, args)]

    def set_ticket_state(self, ticket_id: int, estado: str, mensaje: str = "") -> None:
        self.conn.execute("UPDATE tickets SET estado=?, mensaje=?, updated_at=? WHERE id=?",
                          (estado, mensaje, _now(), ticket_id))
        self.conn.commit()

    def delete_tickets(self, ids: Iterable[int]) -> None:
        self.conn.executemany("DELETE FROM tickets WHERE id=?", [(i,) for i in ids])
        self.conn.commit()

    def find_duplicate(self, t: Ticket) -> Ticket | None:
        if t.qr_raw:
            row = self.conn.execute("SELECT * FROM tickets WHERE qr_raw=? AND id IS NOT ?", (t.qr_raw, t.id)).fetchone()
            if row:
                return _row_to(Ticket, row)
        if t.folio and t.provider_id:
            row = self.conn.execute(
                "SELECT * FROM tickets WHERE folio=? AND provider_id=? AND estacion=? AND id IS NOT ?",
                (t.folio, t.provider_id, t.estacion, t.id)).fetchone()
            if row:
                return _row_to(Ticket, row)
        return None

    def months(self) -> list[str]:
        """Meses con información, más recientes primero, en formato MM-YYYY."""
        rows = self.conn.execute(
            "SELECT DISTINCT substr(fecha,1,7) AS ym FROM tickets WHERE fecha IS NOT NULL "
            "UNION SELECT DISTINCT substr(fecha,1,7) FROM invoices WHERE fecha IS NOT NULL ORDER BY ym DESC"
        ).fetchall()
        out = []
        for r in rows:
            ym = r[0] or ""
            if len(ym) == 7:
                out.append(f"{ym[5:7]}-{ym[0:4]}")
        today = date.today()
        cur = f"{today.month:02d}-{today.year}"
        if cur not in out:
            out.insert(0, cur)
        return out

    # ------------------------------------------------------------ invoices --
    def save_invoice(self, inv: Invoice) -> Invoice:
        data = asdict(inv)
        data.pop("id")
        existing = None
        if inv.uuid:
            existing = self.conn.execute("SELECT id, ticket_id, pdf_path, xml_path FROM invoices WHERE uuid=?",
                                         (inv.uuid,)).fetchone()
        if existing:
            inv.id = existing["id"]
            data["ticket_id"] = inv.ticket_id or existing["ticket_id"]
            data["pdf_path"] = inv.pdf_path or existing["pdf_path"]
            data["xml_path"] = inv.xml_path or existing["xml_path"]
            data.pop("created_at")
            sets = ", ".join(f"{k}=?" for k in data)
            self.conn.execute(f"UPDATE invoices SET {sets} WHERE id=?", [*data.values(), inv.id])
        else:
            inv.created_at = data["created_at"] = _now()
            cols = ", ".join(data)
            marks = ", ".join("?" for _ in data)
            cur = self.conn.execute(f"INSERT INTO invoices ({cols}) VALUES ({marks})", list(data.values()))
            inv.id = cur.lastrowid
        self.conn.commit()
        return inv

    def invoice_for_ticket(self, ticket_id: int) -> Invoice | None:
        row = self.conn.execute("SELECT * FROM invoices WHERE ticket_id=? ORDER BY id DESC", (ticket_id,)).fetchone()
        return _row_to(Invoice, row) if row else None

    def set_invoice_pdf(self, ticket_id: int, pdf_path: str) -> bool:
        cur = self.conn.execute("UPDATE invoices SET pdf_path=? WHERE ticket_id=? AND (pdf_path IS NULL OR pdf_path='')",
                                (pdf_path, ticket_id))
        self.conn.commit()
        return cur.rowcount > 0

    def list_invoices(self, mes: str | None = None) -> list[Invoice]:
        if mes:
            rows = self.conn.execute("SELECT * FROM invoices WHERE mes=? ORDER BY fecha DESC", (mes,))
        else:
            rows = self.conn.execute("SELECT * FROM invoices ORDER BY fecha DESC")
        return [_row_to(Invoice, r) for r in rows]

    def delete_invoice(self, invoice_id: int) -> None:
        self.conn.execute("DELETE FROM invoices WHERE id=?", (invoice_id,))
        self.conn.commit()

    def match_ticket_for_invoice(self, total: float, fecha: str, rfc_emisor: str = "") -> Ticket | None:
        """Busca un ticket no facturado con el mismo monto y fecha cercana (±45 días)."""
        rows = self.conn.execute(
            "SELECT * FROM tickets WHERE estado != ? AND abs(monto - ?) < 0.02 "
            "AND abs(julianday(fecha) - julianday(?)) <= 45 ORDER BY abs(julianday(fecha) - julianday(?))",
            (FACTURADO, total, fecha[:10], fecha[:10])).fetchall()
        return _row_to(Ticket, rows[0]) if rows else None

    def stats(self, mes: str) -> dict[str, float]:
        tickets = self.list_tickets(mes)
        invoices = self.list_invoices(mes)
        return {
            "tickets": len(tickets),
            "pendientes": sum(1 for t in tickets if t.estado in (PENDIENTE, INCOMPLETO, ERROR, EN_PROCESO)),
            "facturados": sum(1 for t in tickets if t.estado == FACTURADO),
            "monto_tickets": sum(t.monto for t in tickets),
            "facturas": len(invoices),
            "total_facturado": sum(i.total for i in invoices),
        }


def _row_to(cls, row):
    valid = {f.name for f in fields(cls)}
    return cls(**{k: row[k] for k in row.keys() if k in valid})
