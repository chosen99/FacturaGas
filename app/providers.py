"""Catálogo editable de portales de facturación (gasolineras)."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, fields
from urllib.parse import urlparse

from .config import PROVIDERS_PATH

# Campos del ticket/receptor que se pueden mapear a selectores CSS del portal
FILLABLE_FIELDS = {
    "estacion": "No. de estación",
    "folio": "Folio / No. de ticket",
    "webid": "Web ID / Código de facturación",
    "monto": "Monto total",
    "fecha": "Fecha del ticket",
    "hora": "Hora de la compra",
    "rfc": "RFC receptor",
    "razon_social": "Razón social / Nombre",
    "cp": "Código postal",
    "email": "Correo electrónico",
    "regimen": "Régimen fiscal",
    "uso_cfdi": "Uso de CFDI",
    "forma_pago": "Forma de pago",
}

DATE_FORMATS = {
    "auto": "Automático",
    "%d/%m/%Y": "dd/mm/aaaa",
    "%Y-%m-%d": "aaaa-mm-dd",
    "%d-%m-%Y": "dd-mm-aaaa",
    "%m/%d/%Y": "mm/dd/aaaa",
}


@dataclass
class Provider:
    id: str
    nombre: str
    url: str = ""
    dominios: list[str] = field(default_factory=list)
    prefijos_qr: list[str] = field(default_factory=list)   # QR sin liga, p. ej. "EGAS|..."
    formato_fecha: str = "auto"
    campos: dict[str, str] = field(default_factory=dict)   # campo -> selector CSS
    notas: str = ""
    color: str = "#2563eb"


_SEED = [
    Provider(
        id="generico", nombre="Genérico (otra gasolinera)",
        notas="Úsalo cuando el QR trae la liga directa o para capturar el URL a mano.",
        color="#64748b"),
    Provider(
        id="efectifactura", nombre="Efectifactura (EGAS)",
        url="https://efectifactura.com.mx", dominios=["efectifactura.com.mx"], prefijos_qr=["EGAS"],
        campos={
            "folio": "#ticketNumber", "estacion": "#stationNumber", "hora": "#time",
            "rfc": "#rfc", "razon_social": "#nombre", "cp": "#domicilioFiscalReceptor, #codigoPostal",
            "email": "#email", "regimen": "#regimenFiscalReceptor", "uso_cfdi": "#usoCfdi",
            "forma_pago": "#idformaPago",
        },
        notas="Pide N° ticket (14 dígitos), N° estación y hora de compra. Sin captcha. "
              "1) Clic en «Buscar». 2) Si pide CUC, marca «No gracias, usaré mi RFC». "
              "3) Revisa los datos y genera la factura. El sitio es lento: ten paciencia. "
              "Pide facturar el mismo día de la compra.",
        color="#ea580c"),
    Provider(
        id="facturatugasolina", nombre="Factura Tu Gasolina (Digital Pump)",
        url="https://facturatugasolina.mx", dominios=["facturatugasolina.mx"],
        notas="Portal multiestación: pide folio del ticket y monto total.", color="#0ea5e9"),
]

_PALETTE = ["#2563eb", "#16a34a", "#dc2626", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#4d7c0f"]


def _make_id(nombre: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", nombre.lower()).strip("-") or "proveedor"


class ProviderStore:
    def __init__(self, path=PROVIDERS_PATH):
        self.path = path
        self.items: dict[str, Provider] = {}
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                valid = {f.name for f in fields(Provider)}
                self.items = {p["id"]: Provider(**{k: v for k, v in p.items() if k in valid}) for p in raw}
            except (json.JSONDecodeError, KeyError, TypeError):
                self.items = {}
        # Agrega los portales precargados que falten (p. ej. tras actualizar la app)
        missing = [p for p in _SEED if p.id not in self.items]
        if missing:
            for p in missing:
                self.items[p.id] = p
            self.save()

    def save(self) -> None:
        data = [asdict(p) for p in self.items.values()]
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def all(self) -> list[Provider]:
        return sorted(self.items.values(), key=lambda p: (p.id != "generico", p.nombre.lower()))

    def get(self, pid: str) -> Provider | None:
        return self.items.get(pid)

    def name(self, pid: str) -> str:
        p = self.items.get(pid)
        return p.nombre if p else (pid or "—")

    def upsert(self, provider: Provider) -> Provider:
        if not provider.id:
            base = _make_id(provider.nombre)
            pid, n = base, 2
            while pid in self.items:
                pid, n = f"{base}-{n}", n + 1
            provider.id = pid
        self.items[provider.id] = provider
        self.save()
        return provider

    def delete(self, pid: str) -> None:
        if pid != "generico":
            self.items.pop(pid, None)
            self.save()

    def find_by_domain(self, domain_or_url: str) -> Provider | None:
        host = domain_or_url
        if "://" in host:
            host = urlparse(host).hostname or ""
        host = host.lower().removeprefix("www.")
        if not host:
            return None
        for p in self.items.values():
            for d in p.dominios:
                d = d.lower().removeprefix("www.")
                if d and (host == d or host.endswith("." + d)):
                    return p
        return None

    def find_by_prefix(self, prefijo: str) -> Provider | None:
        if not prefijo:
            return None
        for p in self.items.values():
            if prefijo.upper() in (x.upper() for x in p.prefijos_qr):
                return p
        return None

    def for_qr(self, data) -> Provider | None:
        """Gasolinera correspondiente a un QR ya interpretado (por dominio o por prefijo)."""
        if data.url:
            return self.find_by_domain(data.domain) or self.learn_from_url(data.url)
        return self.find_by_prefix(data.prefijo)

    def learn_from_url(self, url: str) -> Provider:
        """Crea un proveedor a partir del dominio de un QR desconocido."""
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().removeprefix("www.")
        existing = self.find_by_domain(host)
        if existing:
            return existing
        label = host.split(".")[0] if host.count(".") <= 1 else ".".join(host.split(".")[:-2]) or host
        nombre = label.replace("facturacion", "").replace("factura", "").strip(".-") or host
        color = _PALETTE[len(self.items) % len(_PALETTE)]
        p = Provider(id="", nombre=nombre.title(), url=f"{parsed.scheme or 'https'}://{parsed.hostname}",
                     dominios=[host], notas="Creado automáticamente a partir de un código QR.", color=color)
        return self.upsert(p)
