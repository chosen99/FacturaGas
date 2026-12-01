"""Script inyectado en los portales para llenar formularios automáticamente.

Estrategia:
1. Si el proveedor tiene un selector CSS configurado para un campo, se usa ese.
2. Si no, se identifica el campo por su etiqueta / placeholder / name / id
   mediante expresiones regulares (en español) y se llena.
Nunca se tocan campos de captcha, contraseñas ni campos ya llenos por el usuario.
"""

AUTOFILL_JS = r"""
(args) => {
  const values = args.values || {};
  const selectors = args.selectors || {};
  const reset = !!args.reset;
  const W = window;
  if (reset || !W.__fgKeys) W.__fgKeys = {};
  if (reset) document.querySelectorAll('[data-fg-filled]').forEach(e => e.removeAttribute('data-fg-filled'));

  const ORDER = ['rfc','webid','estacion','folio','monto','hora','fecha','email','cp','razon_social','regimen','uso_cfdi','forma_pago'];
  const MULTI = {email: true};   // campos que pueden aparecer varias veces (confirmar correo)
  const P = {
    rfc: [/\brfc\b|r\.f\.c/i],
    webid: [/web\s*-?\s*id|webid|id\s*web|c[oó]digo\s*(de\s*)?(facturaci|ticket|web|cliente)|clave\s*(de\s*)?(facturaci|ticket)|\btoken\b|^wid$/i],
    estacion: [/estaci[oó]n|gasolinera|sucursal|\bstation|n[uú]mero\s*e\b|no\.?\s*(de\s*)?e\b|\bpermiso\b|^(no_?)?est(acion)?$|^es$|^ns$/i],
    folio: [/folio|ticket|transacci[oó]n|\bnota\b|^tk$|n[uú]m(ero)?\s*(de\s*)?operaci/i],
    monto: [/monto|importe|\btotal\b|amount|cantidad\s*pagada/i],
    hora: [/^hora\b|\bhora\s*(de\s*)?(compra|consumo|ticket|venta)?$|^time$|^hora$/i],
    fecha: [/fecha|\bdate\b/i],
    email: [/correo|e-?mail|\bmail\b/i],
    cp: [/c[oó]digo\s*postal|\bc\.?\s*p\.?\b|postal|\bzip\b|^cp$|codigopostal/i],
    razon_social: [/raz[oó]n\s*social|denominaci[oó]n|^nombre$|nombre\s*(completo|fiscal|o\s*raz|\/)|razonsocial|^nombre\b/i],
    regimen: [/r[eé]gimen|regimen/i],
    uso_cfdi: [/uso\s*(de\s*)?(l\s*)?(cfdi|comprobante|factura)|usocfdi|^uso$/i],
    forma_pago: [/forma\s*(de\s*)?pago|formapago|m[eé]todo\s*de\s*pago/i],
  };
  const EXCLUDE = /captcha|recaptcha|password|contrase|buscar|search|emisor|login|usuario|user\s*name|c[oó]digo\s*de\s*verificaci|seguridad/i;

  const visible = el => {
    if (!el || el.disabled || el.readOnly) return false;
    // Selects ocultos por librerías (Materialize, Select2…): cuenta la visibilidad de su contenedor
    if (el.tagName === 'SELECT' && el.parentElement && getComputedStyle(el).display === 'none') el = el.parentElement;
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    const st = getComputedStyle(el);
    return st.visibility !== 'hidden' && st.display !== 'none';
  };

  const pieces = el => {
    const out = [];
    const add = t => { if (t) { t = String(t).replace(/\s+/g, ' ').trim(); if (t && t.length < 90) out.push(t); } };
    add(el.getAttribute('aria-label')); add(el.placeholder); add(el.name); add(el.id); add(el.title);
    add(el.getAttribute('formcontrolname')); add(el.getAttribute('ng-model'));
    if (el.labels) for (const l of el.labels) add(l.innerText);
    const lb = el.getAttribute('aria-labelledby');
    if (lb) lb.split(/\s+/).forEach(id => { const n = document.getElementById(id); if (n) add(n.innerText); });
    // Diseños con etiqueta en el elemento anterior o en la celda anterior de una tabla
    let prev = el.previousElementSibling;
    if (prev && !/INPUT|SELECT|TEXTAREA/.test(prev.tagName)) add(prev.innerText);
    const parent = el.parentElement;
    if (parent) {
      const pp = parent.previousElementSibling;
      if (pp && !pp.querySelector('input,select,textarea')) add(pp.innerText);
      const lab = parent.querySelector(':scope > label, :scope > span, :scope > .label');
      if (lab && lab !== el) add(lab.innerText);
      const gp = parent.parentElement;
      if (gp) { const gl = gp.querySelector(':scope > label'); if (gl) add(gl.innerText); }
    }
    return out;
  };

  const setNative = (el, value) => {
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
    el.focus();
    setter.call(el, value);
    for (const ev of ['input', 'change', 'keyup', 'blur']) el.dispatchEvent(new Event(ev, {bubbles: true}));
  };

  // Actualiza la apariencia de librerías visuales (Materialize / jQuery) tras cambiar el valor
  const refreshWidget = el => {
    try {
      if (el.labels) for (const l of el.labels) l.classList.add('active');
      const $ = W.jQuery;
      if ($ && el.tagName === 'SELECT') {
        if ($.fn.material_select) $(el).material_select();
        else if ($.fn.formSelect) $(el).formSelect();
        $(el).trigger('change');
      } else if ($) { $(el).trigger('change'); }
    } catch (e) { /* sin librería */ }
  };

  const fillSelect = (el, value) => {
    if (el.selectedIndex > 0 && el.value) return false;
    const alts = String(value).split('|').map(s => s.trim().toLowerCase()).filter(Boolean);
    for (const alt of alts) {
      for (const opt of el.options) {
        const v = (opt.value || '').toLowerCase(), t = (opt.text || '').toLowerCase().trim();
        if (v === alt || t === alt || t.startsWith(alt + ' ') || t.startsWith(alt + '-') || t.startsWith(alt + ' -')
            || (alt.length > 6 && t.includes(alt))) {
          el.value = opt.value;
          el.dispatchEvent(new Event('change', {bubbles: true}));
          el.dispatchEvent(new Event('input', {bubbles: true}));
          refreshWidget(el);
          return true;
        }
      }
    }
    return false;
  };

  const fill = (el, key) => {
    let value = values[key];
    if (value === undefined || value === null || value === '') return false;
    if (el.tagName === 'SELECT') return fillSelect(el, value);
    if (el.value && el.value.trim() !== '') return false;
    value = String(value).split('|')[0];
    if (key === 'fecha' && el.type === 'date') value = values.fecha_iso || value;
    if (key === 'monto' && el.type === 'number') value = String(parseFloat(value));
    setNative(el, value);
    refreshWidget(el);
    return true;
  };

  const filled = [];
  const mark = (el, key) => { el.setAttribute('data-fg-filled', key); W.__fgKeys[key] = true; filled.push(key); };

  // 1) Selectores configurados explícitamente (pueden apuntar a varios campos: "#a, #b")
  const explicit = new Set();
  for (const [key, sel] of Object.entries(selectors)) {
    if (!sel) continue;
    let els = [];
    try { els = [...document.querySelectorAll(sel)]; } catch (e) { continue; }
    for (const el of els) {
      explicit.add(el);
      if (!el.hasAttribute('data-fg-filled') && visible(el) && fill(el, key)) mark(el, key);
    }
  }

  // 2) Detección heurística
  const els = [...document.querySelectorAll('input, select, textarea')].filter(el => {
    if (el.hasAttribute('data-fg-filled') || explicit.has(el)) return false;
    const t = (el.type || '').toLowerCase();
    if (['hidden','password','checkbox','radio','file','submit','button','image','reset','range','color'].includes(t)) return false;
    return visible(el);
  });
  for (const el of els) {
    const ps = pieces(el);
    const joined = ps.join(' | ');
    if (!ps.length || EXCLUDE.test(joined)) continue;
    let target = null;
    if ((el.type || '').toLowerCase() === 'email') target = 'email';
    if (!target) {
      for (const key of ORDER) {
        if (!(key in values)) continue;
        if (W.__fgKeys[key] && !MULTI[key]) continue;
        if (P[key].some(rx => ps.some(p => rx.test(p)))) { target = key; break; }
      }
    }
    if (target && (!W.__fgKeys[target] || MULTI[target]) && fill(el, target)) mark(el, target);
  }
  return filled;
}
"""
