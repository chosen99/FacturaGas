"""Paleta y hoja de estilos (QSS) de la aplicación."""

NAVY = "#0f172a"
NAVY_2 = "#1e293b"
BG = "#f1f5f9"
CARD = "#ffffff"
BORDER = "#e2e8f0"
TEXT = "#0f172a"
MUTED = "#64748b"
PRIMARY = "#2563eb"
PRIMARY_DARK = "#1d4ed8"
SUCCESS = "#16a34a"
WARNING = "#d97706"
DANGER = "#dc2626"

STATUS_COLORS = {
    "Pendiente": ("#1d4ed8", "#dbeafe"),
    "Incompleto": ("#b45309", "#fef3c7"),
    "En proceso": ("#7c3aed", "#ede9fe"),
    "Facturado": ("#15803d", "#dcfce7"),
    "Error": ("#b91c1c", "#fee2e2"),
    "Omitido": ("#475569", "#e2e8f0"),
    "No facturable": ("#9a3412", "#ffedd5"),
}

QSS = f"""
* {{
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 10pt;
    color: {TEXT};
}}
QMainWindow, #Content {{ background: {BG}; }}
QToolTip {{ background: {NAVY}; color: white; border: none; padding: 6px 8px; border-radius: 6px; }}

/* ---------------- Barra lateral ---------------- */
#Sidebar {{ background: {NAVY}; }}
#Brand {{ color: white; font-size: 15pt; font-weight: 700; }}
#BrandSub {{ color: #64748b; font-size: 8.5pt; }}
#NavButton {{
    background: transparent; color: #cbd5e1; border: none; border-radius: 8px;
    text-align: left; padding: 10px 14px; font-size: 10.5pt;
}}
#NavButton:hover {{ background: {NAVY_2}; color: white; }}
#NavButton:checked {{ background: #1e3a8a; color: white; font-weight: 600; }}
#SidebarFooter {{ color: #475569; font-size: 8.5pt; }}
#ProfileCard {{ background: {NAVY_2}; border-radius: 10px; }}
#ProfileName {{ color: white; font-weight: 600; }}
#ProfileRfc {{ color: #94a3b8; font-size: 9pt; }}

/* ---------------- Encabezado ---------------- */
#PageTitle {{ font-size: 18pt; font-weight: 700; }}
#PageSubtitle {{ color: {MUTED}; font-size: 10pt; }}

/* ---------------- Tarjetas ---------------- */
#Card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
#StatValue {{ font-size: 19pt; font-weight: 700; }}
#StatLabel {{ color: {MUTED}; font-size: 9pt; font-weight: 600; letter-spacing: .4px; }}
#StatHint {{ color: {MUTED}; font-size: 8.5pt; }}
#SectionTitle {{ font-size: 11.5pt; font-weight: 700; }}
#Muted {{ color: {MUTED}; }}
#Banner {{ background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 10px; }}
#BannerText {{ color: #1e3a8a; }}
#WarnBanner {{ background: #fffbeb; border: 1px solid #fde68a; border-radius: 10px; }}
#WarnBannerText {{ color: #92400e; }}

/* ---------------- Botones ---------------- */
QPushButton {{
    background: white; border: 1px solid #cbd5e1; border-radius: 8px;
    padding: 7px 14px; font-weight: 600; color: #1e293b;
}}
QPushButton:hover {{ background: #f8fafc; border-color: #94a3b8; }}
QPushButton:pressed {{ background: #e2e8f0; }}
QPushButton:disabled {{ color: #94a3b8; background: #f8fafc; border-color: {BORDER}; }}
QPushButton[variant="primary"] {{ background: {PRIMARY}; color: white; border: 1px solid {PRIMARY}; }}
QPushButton[variant="primary"]:hover {{ background: {PRIMARY_DARK}; }}
QPushButton[variant="primary"]:disabled {{ background: #93c5fd; border-color: #93c5fd; color: white; }}
QPushButton[variant="success"] {{ background: {SUCCESS}; color: white; border: 1px solid {SUCCESS}; }}
QPushButton[variant="success"]:hover {{ background: #15803d; }}
QPushButton[variant="success"]:disabled {{ background: #86efac; border-color: #86efac; color: white; }}
QPushButton[variant="danger"] {{ color: {DANGER}; border-color: #fecaca; }}
QPushButton[variant="danger"]:hover {{ background: #fef2f2; border-color: {DANGER}; }}
QPushButton[variant="danger"]:disabled {{ color: #fca5a5; border-color: #fee2e2; background: #fffafa; }}
QPushButton[variant="ghost"] {{ background: transparent; border: none; color: {PRIMARY}; }}
QPushButton[variant="ghost"]:hover {{ background: #eff6ff; }}

/* ---------------- Entradas ---------------- */
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox, QPlainTextEdit, QTextEdit {{
    background: white; border: 1px solid #cbd5e1; border-radius: 8px; padding: 6px 9px;
    selection-background-color: {PRIMARY};
}}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
    border: 1px solid {PRIMARY};
}}
QLineEdit[invalid="true"] {{ border: 1px solid {DANGER}; background: #fef2f2; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: white; border: 1px solid {BORDER}; selection-background-color: #dbeafe;
    selection-color: {TEXT}; outline: 0; padding: 4px;
}}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}
QDoubleSpinBox {{ padding-left: 10px; }}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border: 1px solid #94a3b8; border-radius: 4px; background: white;
}}
QCheckBox::indicator:hover {{ border-color: {PRIMARY}; }}
QCheckBox::indicator:checked {{
    background: {PRIMARY}; border-color: {PRIMARY};
    image: url(__CHECK_ICON__);
}}
QLabel[field="true"] {{ color: #334155; font-weight: 600; font-size: 9pt; }}

/* ---------------- Tablas ---------------- */
QTableView, QTableWidget, QListWidget, QTreeWidget {{
    background: white; border: none; gridline-color: transparent;
    selection-background-color: #dbeafe; selection-color: {TEXT};
    alternate-background-color: #f8fafc; outline: 0;
}}
QTableView::item, QTableWidget::item {{ padding: 4px 8px; border-bottom: 1px solid #f1f5f9; }}
QHeaderView::section {{
    background: #f8fafc; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER};
    padding: 9px 8px; font-weight: 700; font-size: 8.5pt; text-transform: uppercase;
}}
QListWidget::item {{ padding: 10px; border-radius: 8px; margin: 2px; }}
QListWidget::item:selected {{ background: #dbeafe; color: {TEXT}; }}
QListWidget::item:hover {{ background: #f1f5f9; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #cbd5e1; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #94a3b8; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #cbd5e1; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{
    background: transparent; padding: 8px 16px; color: {MUTED}; font-weight: 600;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {PRIMARY}; border-bottom: 2px solid {PRIMARY}; }}

QProgressBar {{ background: #e2e8f0; border: none; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {PRIMARY}; border-radius: 4px; }}

QDialog {{ background: {BG}; }}
QMenu {{ background: white; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: #eff6ff; color: {TEXT}; }}
QSplitter::handle {{ background: transparent; }}
"""


def build_qss() -> str:
    """QSS final: genera el ícono de la casilla marcada como archivo para poder referenciarlo."""
    from ..config import DATA_DIR
    check = DATA_DIR / "check.svg"
    if not check.exists():
        check.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="white" '
                         'stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">'
                         '<path d="M5 12.5l4.5 4.5L19 7.5"/></svg>', encoding="utf-8")
    return QSS.replace("__CHECK_ICON__", check.as_posix())
