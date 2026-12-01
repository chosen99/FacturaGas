"""Lectura de códigos QR en fotos de tickets e interpretación de su contenido."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlparse

import numpy as np

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None


# ------------------------------------------------------------------ decode --
def load_image(path: str | Path) -> "np.ndarray | None":
    """Carga una imagen aun con rutas con acentos (cv2.imread falla en Windows)."""
    if cv2 is None:
        return None
    data = np.fromfile(str(path), dtype=np.uint8)
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def _variants(img: np.ndarray):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    yield img
    yield gray
    h, w = gray.shape[:2]
    # Las fotos de celular suelen ser enormes: reducir ayuda al detector
    for target in (1600, 1000, 2400):
        scale = target / max(h, w)
        if abs(scale - 1) > 0.1:
            yield cv2.resize(gray, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    yield cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10)
    _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    yield otsu
    yield cv2.GaussianBlur(gray, (3, 3), 0)


def decode_qr(img: "np.ndarray | None") -> list[str]:
    """Devuelve el texto de todos los QR encontrados en la imagen."""
    if cv2 is None or img is None:
        return []
    detectors = [cv2.QRCodeDetector()]
    if hasattr(cv2, "QRCodeDetectorAruco"):
        detectors.append(cv2.QRCodeDetectorAruco())
    found: list[str] = []
    for variant in _variants(img):
        for det in detectors:
            try:
                ok, texts, _, _ = det.detectAndDecodeMulti(variant)
                if ok:
                    found += [t for t in texts if t]
                if not found:
                    text, _, _ = det.detectAndDecode(variant)
                    if text:
                        found.append(text)
            except cv2.error:
                continue
            if found:
                return list(dict.fromkeys(found))
    return []


def decode_qr_file(path: str | Path) -> list[str]:
    return decode_qr(load_image(path))


# ------------------------------------------------------------------- parse --
@dataclass
class QrData:
    raw: str
    url: str = ""
    domain: str = ""
    estacion: str = ""
    folio: str = ""
    webid: str = ""
    monto: float = 0.0
    fecha: str = ""
    hora: str = ""
    nombre: str = ""          # nombre de la estación / emisor
    rfc_emisor: str = ""
    prefijo: str = ""         # identificador del formato (p. ej. "EGAS" = Efectifactura)
    extra: dict = field(default_factory=dict)


_KEYMAP = [
    ("webid", re.compile(r"web_?id|wid|codigo|clave|token|cf$", re.I)),
    ("estacion", re.compile(r"esta(cion)?|station|est$|^es$|gas(olinera)?|sucursal|permiso|noest|numest", re.I)),
    ("folio", re.compile(r"folio|ticket|tk|transac|trx|nota|^f$|^id$", re.I)),
    ("monto", re.compile(r"monto|importe|total|amount|^m$|^tt$|^t$", re.I)),
    ("fecha", re.compile(r"fecha|date|^fe?$|^d$", re.I)),
]


def _norm_date(value: str) -> str:
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y%m%d", "%d%m%Y", "%Y/%m/%d",
                "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d/%m/%y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value[: len(datetime.now().strftime(fmt))], fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def _to_float(value: str) -> float:
    try:
        return float(re.sub(r"[^\d.]", "", value.replace(",", "")) or 0)
    except ValueError:
        return 0.0


def _assign(data: QrData, key: str, value: str) -> bool:
    value = (value or "").strip()
    if not value:
        return False
    for attr, rx in _KEYMAP:
        if rx.search(key):
            if attr == "monto":
                if not data.monto:
                    data.monto = _to_float(value)
            elif attr == "fecha":
                if not data.fecha:
                    data.fecha = _norm_date(value)
            elif not getattr(data, attr):
                setattr(data, attr, value)
            return True
    return False


_RFC_RX = re.compile(r"^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$")
_TIME_RX = re.compile(r"^\d{1,2}:\d{2}(:\d{2})?$")
_MONEY_RX = re.compile(r"^\$?\s?\d{1,3}(,?\d{3})*\.\d{2}$")


def _parse_positional(data: QrData, parts: list[str]) -> QrData:
    parts = [p for p in parts if p != ""]
    if not parts:
        return data
    if re.fullmatch(r"[A-Z]{2,8}", parts[0]):
        data.prefijo = parts.pop(0)

    if data.prefijo == "EGAS" and len(parts) >= 7:
        # Efectifactura: EGAS|estación|nombre|fecha|hora|monto|RFC emisor|estación+ticket(14)+dígito|
        est, nombre, fecha, hora, monto, rfc, code = parts[:7]
        data.estacion, data.nombre, data.rfc_emisor = est, nombre, rfc
        data.fecha = _norm_date(fecha)
        data.hora = hora
        data.monto = _to_float(monto)
        digits = re.sub(r"\D", "", code)
        if est and digits.startswith(est):
            digits = digits[len(est):]
        data.folio = digits[:14] if len(digits) >= 14 else digits
        data.extra["codigo_qr"] = code
        return data

    # Genérico: se clasifica cada valor por su forma
    for p in parts:
        if not data.fecha and _norm_date(p):
            data.fecha = _norm_date(p)
        elif not data.hora and _TIME_RX.match(p):
            data.hora = p if p.count(":") == 2 else p + ":00"
        elif not data.monto and _MONEY_RX.match(p):
            data.monto = _to_float(p)
        elif not data.rfc_emisor and _RFC_RX.match(p.upper()):
            data.rfc_emisor = p.upper()
        elif p.isdigit() and len(p) <= 6 and not data.estacion:
            data.estacion = p
        elif p.isdigit() and len(p) > 6 and not data.folio:
            data.folio = p
        elif re.search(r"[A-Za-z]{3}", p) and not data.nombre:
            data.nombre = p
    return data


def parse_qr(text: str) -> QrData:
    """Interpreta el contenido de un QR de ticket (URL con parámetros o texto con separadores)."""
    text = text.strip()
    data = QrData(raw=text)
    url_match = re.search(r"https?://\S+", text, re.I)
    if url_match or re.match(r"^(www\.)[\w.-]+", text, re.I):
        url = url_match.group(0) if url_match else "https://" + text
        data.url = url
        parsed = urlparse(url)
        data.domain = (parsed.hostname or "").lower().removeprefix("www.")
        params = parse_qsl(parsed.query, keep_blank_values=False)
        if parsed.fragment and "=" in parsed.fragment:
            params += parse_qsl(parsed.fragment.split("?", 1)[-1])
        for k, v in params:
            if not _assign(data, k, v):
                data.extra[k] = v
        return data

    # Formatos posicionales "A|B|C|..." sin nombres de campo (p. ej. Efectifactura: EGAS|...)
    if "|" in text and not re.search(r"[A-Za-z_]{2,}\s*[:=]", text):
        return _parse_positional(data, [p.strip() for p in text.split("|")])

    # Texto plano: "clave:valor|clave:valor" o "clave=valor;..."
    parts = re.split(r"[|;\n&,]+", text)
    for part in parts:
        m = re.match(r"\s*([A-Za-z_ ]{1,20})\s*[:=]\s*(.+)", part)
        if m:
            if not _assign(data, m.group(1).strip(), m.group(2)):
                data.extra[m.group(1).strip()] = m.group(2).strip()
    return data
