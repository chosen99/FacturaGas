"""Reconocimiento de mensajes de los portales (rechazos y errores comunes).

Se revisa sólo el texto que APARECE después de cargar la página (mensajes de error, ventanas
emergentes, alertas), no el texto fijo del sitio, para no confundir avisos generales o preguntas
frecuentes con un rechazo real.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Texto nuevo + elementos tipo alerta visibles del documento
DETECT_JS = r"""
() => {
  const W = window;
  const lines = t => (t || '').split(/\n+/).map(s => s.replace(/\s+/g, ' ').trim())
                              .filter(s => s.length > 3 && s.length < 400);
  const body = document.body ? document.body.innerText : '';
  // La "línea base" (texto fijo del sitio) se toma cuando la página terminó de cargar
  // (o tras 15 s, para sitios que nunca terminan de cargar algún recurso).
  if (!W.__fgBase) {
    W.__fgFirst = W.__fgFirst || Date.now();
    if (document.readyState !== 'complete' && Date.now() - W.__fgFirst < 15000) return [];
    W.__fgBase = new Set(lines(body));
    return [];
  }
  const out = new Set(lines(body).filter(l => !W.__fgBase.has(l)));
  const SEL = '[role=alert],[role=alertdialog],.alert,.error,.errors,.swal-modal,.swal-text,.swal2-popup,' +
              '.toast,.modal.open,.modal.show,.invalid-feedback,.text-danger,.ui-dialog,.notification,' +
              '.validation-summary-errors,.field-validation-error,.error-message,.mensaje-error';
  for (const el of document.querySelectorAll(SEL)) {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    lines(el.innerText).forEach(l => out.add(l));
  }
  return [...out].slice(0, 80);
}
"""

NO_FACTURABLE = "No facturable"
ERROR = "Error"


@dataclass(frozen=True)
class Rule:
    estado: str          # estado del ticket que se asigna
    motivo: str          # texto para el usuario
    pattern: re.Pattern
    definitive: bool     # True: no tiene caso reintentar → se omite el ticket


RULES = [
    Rule(NO_FACTURABLE, "El ticket ya está en la factura global de la estación",
         re.compile(r"(se\s+encuentra|est[aá]|fue\s+(incluido|considerado|agregado|integrado)|pertenece|"
                    r"forma\s+parte|incluido)\b.{0,40}factura\s+global|factura\s+global\s+(ya\s+)?"
                    r"(emitida|generada)\b.{0,30}(ticket|consumo)", re.I), True),
    Rule(NO_FACTURABLE, "El ticket ya fue facturado anteriormente",
         re.compile(r"(ticket|consumo|venta|folio|transacci[oó]n)\b.{0,40}\bya\s+(fue|ha\s+sido|se\s+encuentra|"
                    r"est[aá]|hab[ií]a\s+sido)\s+factur", re.I), True),
    Rule(NO_FACTURABLE, "Fuera del plazo para facturar",
         re.compile(r"fuera\s+del?\s+(tiempo|plazo|periodo|per[ií]odo|rango|mes)|plazo.{0,30}(vencido|expir|"
                    r"venci[oó])|ya\s+no\s+(es\s+posible|se\s+puede|puede)\s+factur|excede.{0,30}(d[ií]as|plazo|"
                    r"tiempo)|tiempo\s+l[ií]mite\s+para\s+factur|ticket\s+(vencido|expirado|caducado)", re.I), True),
    Rule(ERROR, "El portal no encontró el ticket: revisa folio, estación, hora y monto",
         re.compile(r"ticket\s+no\s+(encontrado|existe|v[aá]lido)|no\s+se\s+(encontr[oó]|encuentra|localiz\w*)"
                    r".{0,30}(ticket|consumo|venta|folio|registro)|(ticket|folio)\b.{0,30}(no\s+existe|"
                    r"inv[aá]lido|incorrecto)|datos\s+del\s+ticket\s+(son\s+)?incorrectos", re.I), False),
]


def classify(text: str) -> Rule | None:
    for rule in RULES:
        if rule.pattern.search(text):
            return rule
    return None
