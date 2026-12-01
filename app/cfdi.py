"""Lectura de comprobantes CFDI (3.3 / 4.0) sin depender del namespace exacto."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass


@dataclass
class CfdiInfo:
    uuid: str = ""
    fecha: str = ""
    serie: str = ""
    folio: str = ""
    rfc_emisor: str = ""
    nombre_emisor: str = ""
    rfc_receptor: str = ""
    nombre_receptor: str = ""
    subtotal: float = 0.0
    iva: float = 0.0
    total: float = 0.0
    version: str = ""
    tipo: str = ""


class CfdiError(ValueError):
    pass


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find(root: ET.Element, name: str) -> ET.Element | None:
    for el in root.iter():
        if _local(el.tag) == name:
            return el
    return None


def _f(value: str | None) -> float:
    try:
        return float(value or 0)
    except ValueError:
        return 0.0


def looks_like_cfdi(data: bytes) -> bool:
    head = data[:200000]
    return b"Comprobante" in head and (b"sat.gob.mx/cfd" in head or b"TimbreFiscalDigital" in head)


def parse_cfdi(data: bytes) -> CfdiInfo:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise CfdiError(f"XML inválido: {exc}") from exc
    if _local(root.tag) != "Comprobante":
        comp = _find(root, "Comprobante")
        if comp is None:
            raise CfdiError("El XML no es un CFDI (no contiene cfdi:Comprobante)")
        root = comp

    info = CfdiInfo(
        fecha=root.get("Fecha", ""),
        serie=root.get("Serie", ""),
        folio=root.get("Folio", ""),
        subtotal=_f(root.get("SubTotal")),
        total=_f(root.get("Total")),
        version=root.get("Version", root.get("version", "")),
        tipo=root.get("TipoDeComprobante", ""),
    )
    emisor = _find(root, "Emisor")
    if emisor is not None:
        info.rfc_emisor = emisor.get("Rfc", "")
        info.nombre_emisor = emisor.get("Nombre", "")
    receptor = _find(root, "Receptor")
    if receptor is not None:
        info.rfc_receptor = receptor.get("Rfc", "")
        info.nombre_receptor = receptor.get("Nombre", "")
    tfd = _find(root, "TimbreFiscalDigital")
    if tfd is not None:
        info.uuid = tfd.get("UUID", "").upper()

    # IVA trasladado (Impuesto 002) del nodo de impuestos global
    for child in root:
        if _local(child.tag) == "Impuestos":
            for el in child.iter():
                if _local(el.tag) == "Traslado" and el.get("Impuesto") == "002":
                    info.iva += _f(el.get("Importe"))
            if not info.iva:
                info.iva = _f(child.get("TotalImpuestosTrasladados"))
            break
    return info
