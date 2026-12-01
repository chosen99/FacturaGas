"""Guardado y organización de XML/PDF en carpetas mensuales (MM-AAAA)."""
from __future__ import annotations

import hashlib
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .cfdi import CfdiError, CfdiInfo, looks_like_cfdi, parse_cfdi
from .db import month_key


@dataclass
class SavedFile:
    kind: str                  # "xml" | "pdf"
    path: Path
    cfdi: CfdiInfo | None = None
    duplicate: bool = False


def slug(text: str, max_len: int = 40) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    text = re.sub(r"[^\w\s-]", "", text).strip()
    text = re.sub(r"[\s_]+", "-", text)
    return text[:max_len].strip("-") or "SN"


def sniff_kind(data: bytes, filename: str = "") -> str | None:
    name = filename.lower()
    if data[:4] == b"%PDF":
        return "pdf"
    if data[:2] == b"PK":
        return "zip"
    if looks_like_cfdi(data):
        return "xml"
    if name.endswith(".pdf"):
        return "pdf"
    if name.endswith(".xml"):
        return "xml"
    return None


def expand(data: bytes, filename: str = "") -> list[tuple[str, bytes, str]]:
    """Convierte un archivo descargado en [(kind, bytes, nombre)], abriendo ZIPs."""
    kind = sniff_kind(data, filename)
    if kind == "zip":
        out = []
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    inner = zf.read(info)
                    k = sniff_kind(inner, info.filename)
                    if k in ("xml", "pdf"):
                        out.append((k, inner, info.filename))
        except zipfile.BadZipFile:
            return []
        return out
    if kind in ("xml", "pdf"):
        return [(kind, data, filename)]
    return []


def _unique(path: Path, data: bytes) -> tuple[Path, bool]:
    """Evita sobrescribir; si ya existe un archivo idéntico lo reutiliza."""
    digest = hashlib.sha1(data).hexdigest()
    candidate, n = path, 1
    while candidate.exists():
        if hashlib.sha1(candidate.read_bytes()).hexdigest() == digest:
            return candidate, True
        n += 1
        candidate = path.with_name(f"{path.stem}_{n}{path.suffix}")
    return candidate, False


class Organizer:
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)

    def month_dir(self, fecha_iso: str) -> Path:
        d = self.output_dir / month_key(fecha_iso)
        d.mkdir(parents=True, exist_ok=True)
        return d

    @staticmethod
    def ticket_basename(fecha: str, proveedor: str, folio: str) -> str:
        return f"{fecha[:10]}_{slug(proveedor, 24)}_{slug(folio, 24)}"

    @staticmethod
    def cfdi_basename(info: CfdiInfo) -> str:
        nombre = info.nombre_emisor or info.rfc_emisor
        ident = f"{info.serie}{info.folio}" or info.uuid[:8]
        return f"{info.fecha[:10]}_{slug(nombre, 24)}_{slug(ident, 20)}"

    def save(self, kind: str, data: bytes, fecha: str, basename: str) -> SavedFile:
        """Guarda un XML/PDF en la carpeta del mes indicado por `fecha`."""
        cfdi = None
        if kind == "xml":
            cfdi = parse_cfdi(data)  # lanza CfdiError si no es un CFDI válido
        target, dup = _unique(self.month_dir(fecha) / f"{basename}.{kind}", data)
        if not dup:
            target.write_bytes(data)
        return SavedFile(kind, target, cfdi, dup)

    def import_file(self, path: Path) -> list[tuple[str, bytes, str]]:
        return expand(path.read_bytes(), path.name)


__all__ = ["Organizer", "SavedFile", "expand", "sniff_kind", "slug", "CfdiError"]
