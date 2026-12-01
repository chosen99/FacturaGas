"""Ventana principal con barra lateral de navegación."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, APP_VERSION
from ..services import AppContext
from .icons import icon, pixmap
from .pages.files_page import FilesPage
from .pages.invoice_page import InvoicePage
from .pages.providers_page import ProvidersPage
from .pages.settings_page import SettingsPage
from .pages.tickets_page import TicketsPage


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.ctx = AppContext()
        self.setWindowTitle(f"{APP_NAME} · Facturación de combustible")
        self.setWindowIcon(icon("fuel", "#2563eb", 32))
        self.resize(1360, 840)
        self.setMinimumSize(1100, 680)

        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._sidebar())

        self.stack = QStackedWidget()
        self.stack.setObjectName("Content")
        self.tickets = TicketsPage(self.ctx)
        self.invoice = InvoicePage(self.ctx)
        self.files = FilesPage(self.ctx)
        self.providers = ProvidersPage(self.ctx)
        self.settings = SettingsPage(self.ctx)
        for p in (self.tickets, self.invoice, self.files, self.providers, self.settings):
            self.stack.addWidget(p)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.tickets.invoiceRequested.connect(self._go_invoice)
        self.ctx.settings_changed.connect(self._update_profile)
        self.tickets.refresh()
        self.files.refresh()
        self._update_profile()
        if not self.ctx.settings.is_complete():
            self._nav(4)
        else:
            self._nav(0)

    def _sidebar(self) -> QWidget:
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(240)
        v = QVBoxLayout(side)
        v.setContentsMargins(16, 22, 16, 18)
        v.setSpacing(4)

        brand = QHBoxLayout()
        logo = QLabel()
        logo.setFixedSize(40, 40)
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet("background: #2563eb; border-radius: 10px;")
        logo.setPixmap(pixmap("fuel", "#ffffff", 22))
        brand.addWidget(logo)
        bcol = QVBoxLayout()
        bcol.setSpacing(0)
        name = QLabel(APP_NAME)
        name.setObjectName("Brand")
        sub = QLabel("Facturación de combustible")
        sub.setObjectName("BrandSub")
        bcol.addWidget(name)
        bcol.addWidget(sub)
        brand.addLayout(bcol, 1)
        v.addLayout(brand)
        v.addSpacing(26)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        items = [("Tickets", "ticket"), ("Facturar", "play"), ("Facturas", "folder"),
                 ("Gasolineras", "store"), ("Configuración", "settings")]
        for i, (text, ic) in enumerate(items):
            b = QPushButton(f"  {text}")
            b.setObjectName("NavButton")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(icon(ic, "#94a3b8", 18, active_color="#ffffff"))
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda _=False, i=i: self._nav(i))
            self.nav_group.addButton(b, i)
            v.addWidget(b)
        v.addStretch(1)

        prof = QFrame()
        prof.setObjectName("ProfileCard")
        pl = QVBoxLayout(prof)
        pl.setContentsMargins(14, 12, 14, 12)
        pl.setSpacing(2)
        self.p_name = QLabel()
        self.p_name.setObjectName("ProfileName")
        self.p_name.setWordWrap(True)
        self.p_rfc = QLabel()
        self.p_rfc.setObjectName("ProfileRfc")
        pl.addWidget(self.p_name)
        pl.addWidget(self.p_rfc)
        v.addWidget(prof)
        foot = QLabel(f"v{APP_VERSION}")
        foot.setObjectName("SidebarFooter")
        foot.setAlignment(Qt.AlignCenter)
        v.addSpacing(8)
        v.addWidget(foot)
        return side

    def _update_profile(self):
        s = self.ctx.settings
        self.p_name.setText(s.razon_social or "Sin datos fiscales")
        self.p_rfc.setText(s.rfc or "Captúralos en Configuración")

    def _nav(self, index: int):
        self.nav_group.button(index).setChecked(True)
        self.stack.setCurrentIndex(index)

    def _go_invoice(self, ids):
        self.invoice.queue_tickets(ids)
        self._nav(1)

    def closeEvent(self, e):
        if self.invoice.is_running():
            if QMessageBox.question(self, "Facturación en curso",
                                    "Hay una facturación en curso. ¿Detenerla y salir?") != QMessageBox.Yes:
                e.ignore()
                return
            self.invoice.shutdown()
        e.accept()
