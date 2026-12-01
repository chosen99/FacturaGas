# FacturaGas — Centro de facturación de tickets de gasolina

Aplicación de escritorio (Python + PySide6) para centralizar la facturación de tickets de
diferentes gasolineras. Abre cada portal, llena tus datos fiscales y los del ticket, y guarda
automáticamente el **XML** y el **PDF** en una carpeta por mes:

```
Facturas\
├── 11-2026\
│   ├── 2026-11-03_Gas-del-Norte_778812.xml
│   ├── 2026-11-03_Gas-del-Norte_778812.pdf
│   └── Resumen_11-2026.xlsx
└── 12-2026\
    └── ...
```

La carpeta se elige según la **fecha del ticket** (un ticket del 28 de noviembre facturado el 2 de
diciembre queda en `11-2026`).

## Instalación

1. Doble clic en **`instalar.bat`** (crea el entorno `.venv` e instala dependencias).
2. Doble clic en **`Iniciar FacturaGas.bat`**.

Usa el Microsoft Edge que ya trae Windows; no hace falta descargar otro navegador.

## Flujo de trabajo

1. **Configuración** → captura RFC, razón social, código postal, régimen fiscal, uso de CFDI y
   correo. Se usan para llenar todos los portales.
2. **Tickets** → agrega tus tickets:
   - **Escanear fotos**: selecciona varias fotos a la vez; los tickets con QR de facturación rápida
     se crean solos (liga, estación, folio, monto, fecha).
   - **Nuevo ticket**: arrastra/pega la foto (Ctrl+V) o captura los datos a mano
     (estación, folio, Web ID, monto, fecha).
3. **Facturar** → *Iniciar facturación*. Para cada ticket:
   - se abre el portal (liga del QR o URL de la gasolinera) y se llenan los campos reconocidos;
   - tú revisas, resuelves el captcha si lo hay y presionas *Facturar* en el portal;
   - las descargas de XML / PDF / ZIP (o el PDF que se abre en otra pestaña) se capturan, se valida
     que el XML sea un CFDI timbrado y se guardan en la carpeta del mes;
   - con XML + PDF recibidos pasa solo al siguiente ticket.
   Botones: *Rellenar de nuevo*, *Marcar facturado* (si la factura llega por correo), *Omitir*,
   *Detener*.
4. **Facturas** → consulta por mes, abre PDF/XML, **Importar XML/PDF** (facturas que llegaron por
   correo; se ligan solas al ticket con el mismo monto) y **Exportar Excel** con subtotal, IVA y total.
5. **Gasolineras** → catálogo de portales. Las gasolineras nuevas se agregan solas al escanear su
   QR. Para tickets sin QR, captura la URL del portal que viene impresa en el ticket. Si algún campo
   no se llena solo, indica su selector CSS (clic derecho → Inspeccionar en el portal).

## Notas

- **Captchas**: el programa no los resuelve; los resuelves tú en la ventana del navegador.
- El navegador usa un perfil propio (`datos\perfil_navegador`), así que los portales recuerdan
  sesiones y cookies entre usos sin tocar tu Edge personal.
- Se avisa si el CFDI está a nombre de otro RFC o si su total no coincide con el del ticket.
- Datos de la app: `datos\` (base SQLite, fotos de tickets, catálogo `proveedores.json`).

## Estructura del código

| Archivo | Función |
|---|---|
| `main.py` | Punto de entrada |
| `app/config.py` | Rutas, configuración y catálogos SAT |
| `app/db.py` | Base de datos SQLite (tickets y facturas) |
| `app/qr.py` | Lectura de QR (OpenCV) e interpretación de su contenido |
| `app/cfdi.py` | Lectura de CFDI 3.3 / 4.0 |
| `app/organizer.py` | Guardado en carpetas `MM-AAAA`, ZIPs y duplicados |
| `app/providers.py` | Catálogo de gasolineras |
| `app/automation/` | Navegador automático (Playwright) y script de llenado |
| `app/services.py` | Importación y registro de facturas |
| `app/export.py` | Resumen en Excel |
| `app/ui/` | Interfaz (tema, iconos, pantallas) |

## Licencia

[MIT](LICENSE): puedes usar, copiar, modificar y distribuir este código libremente, conservando el
aviso de copyright. Se ofrece «tal cual», sin garantía.
