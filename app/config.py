"""Rutas de la aplicación, configuración persistente y catálogos del SAT."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "datos"
IMAGES_DIR = DATA_DIR / "imagenes"
BROWSER_PROFILE_DIR = DATA_DIR / "perfil_navegador"
TMP_DIR = DATA_DIR / "tmp"
DB_PATH = DATA_DIR / "facturagas.db"
SETTINGS_PATH = DATA_DIR / "configuracion.json"
PROVIDERS_PATH = DATA_DIR / "proveedores.json"
DEFAULT_OUTPUT_DIR = BASE_DIR / "Facturas"

for _d in (DATA_DIR, IMAGES_DIR, BROWSER_PROFILE_DIR, TMP_DIR):
    _d.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- #
# Catálogos SAT (CFDI 4.0)
# --------------------------------------------------------------------------- #
REGIMENES_FISCALES = {
    "601": "General de Ley Personas Morales",
    "603": "Personas Morales con Fines no Lucrativos",
    "605": "Sueldos y Salarios e Ingresos Asimilados a Salarios",
    "606": "Arrendamiento",
    "608": "Demás ingresos",
    "612": "Personas Físicas con Actividades Empresariales y Profesionales",
    "614": "Ingresos por intereses",
    "616": "Sin obligaciones fiscales",
    "620": "Sociedades Cooperativas de Producción",
    "621": "Incorporación Fiscal",
    "622": "Actividades Agrícolas, Ganaderas, Silvícolas y Pesqueras",
    "623": "Opcional para Grupos de Sociedades",
    "624": "Coordinados",
    "625": "Actividades Empresariales con ingresos a través de Plataformas Tecnológicas",
    "626": "Régimen Simplificado de Confianza",
}

USOS_CFDI = {
    "G01": "Adquisición de mercancías",
    "G02": "Devoluciones, descuentos o bonificaciones",
    "G03": "Gastos en general",
    "I01": "Construcciones",
    "I02": "Mobiliario y equipo de oficina por inversiones",
    "I03": "Equipo de transporte",
    "I04": "Equipo de cómputo y accesorios",
    "S01": "Sin efectos fiscales",
    "CP01": "Pagos",
}

FORMAS_PAGO = {
    "01": "Efectivo",
    "02": "Cheque nominativo",
    "03": "Transferencia electrónica de fondos",
    "04": "Tarjeta de crédito",
    "05": "Monedero electrónico",
    "08": "Vales de despensa",
    "28": "Tarjeta de débito",
    "29": "Tarjeta de servicios",
    "99": "Por definir",
}

PRODUCTOS = ["Magna (Regular)", "Premium", "Diésel", "Otro"]


@dataclass
class Settings:
    rfc: str = ""
    razon_social: str = ""
    regimen_fiscal: str = "612"
    codigo_postal: str = ""
    uso_cfdi: str = "G03"
    forma_pago: str = "04"
    email: str = ""
    output_dir: str = str(DEFAULT_OUTPUT_DIR)
    browser: str = "msedge"          # msedge | chrome | chromium
    auto_advance: bool = True        # pasar al siguiente ticket al recibir XML + PDF
    require_pdf: bool = True         # exigir PDF además del XML para dar por facturado
    autofill: bool = True            # rellenar formularios automáticamente
    skip_unbillable: bool = True     # omitir solo los tickets que el portal rechaza (factura global, etc.)

    @classmethod
    def load(cls) -> "Settings":
        if SETTINGS_PATH.exists():
            try:
                raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
                valid = {f.name for f in fields(cls)}
                return cls(**{k: v for k, v in raw.items() if k in valid})
            except (json.JSONDecodeError, TypeError):
                pass
        return cls()

    def save(self) -> None:
        SETTINGS_PATH.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    @property
    def output_path(self) -> Path:
        p = Path(self.output_dir or DEFAULT_OUTPUT_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p

    def is_complete(self) -> bool:
        return bool(self.rfc and self.razon_social and self.codigo_postal and self.email)

    def fill_values(self) -> dict[str, str]:
        """Datos fiscales del receptor para el llenado automático de portales."""
        return {
            "rfc": self.rfc.upper().strip(),
            "razon_social": self.razon_social.upper().strip(),
            "cp": self.codigo_postal.strip(),
            "email": self.email.strip(),
            "regimen": self.regimen_fiscal,
            "uso_cfdi": self.uso_cfdi,
            "forma_pago": self.forma_pago,
        }
