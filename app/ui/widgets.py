"""Componentes visuales reutilizables."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from . import theme
from .icons import icon, pixmap


def button(text: str, icon_name: str | None = None, variant: str = "", tooltip: str = "") -> QPushButton:
    b = QPushButton(text)
    if variant:
        b.setProperty("variant", variant)
    if icon_name:
        color = "#ffffff" if variant in ("primary", "success") else (
            theme.DANGER if variant == "danger" else theme.PRIMARY if variant == "ghost" else "#334155")
        b.setIcon(icon(icon_name, color, 16))
        b.setIconSize(QSize(16, 16))
    if tooltip:
        b.setToolTip(tooltip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def field_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setProperty("field", True)
    return lbl


class Card(QFrame):
    def __init__(self, parent=None, shadow: bool = True, padding: int = 18):
        super().__init__(parent)
        self.setObjectName("Card")
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(padding, padding, padding, padding)
        self.layout_.setSpacing(12)
        if shadow:
            eff = QGraphicsDropShadowEffect(self)
            eff.setBlurRadius(24)
            eff.setOffset(0, 4)
            eff.setColor(QColor(15, 23, 42, 18))
            self.setGraphicsEffect(eff)


class StatCard(Card):
    def __init__(self, label: str, icon_name: str, color: str, parent=None):
        super().__init__(parent, padding=16)
        row = QHBoxLayout()
        row.setSpacing(14)
        badge = QLabel()
        badge.setFixedSize(44, 44)
        badge.setAlignment(Qt.AlignCenter)
        c = QColor(color)
        badge.setStyleSheet(f"background: rgba({c.red()},{c.green()},{c.blue()},0.12); border-radius: 12px;")
        badge.setPixmap(pixmap(icon_name, color, 22))
        row.addWidget(badge)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.lbl = QLabel(label.upper())
        self.lbl.setObjectName("StatLabel")
        self.value = QLabel("0")
        self.value.setObjectName("StatValue")
        self.hint = QLabel("")
        self.hint.setObjectName("StatHint")
        col.addWidget(self.lbl)
        col.addWidget(self.value)
        col.addWidget(self.hint)
        row.addLayout(col, 1)
        self.layout_.addLayout(row)

    def set(self, value: str, hint: str = "") -> None:
        self.value.setText(value)
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("PageTitle")
        self.subtitle = QLabel(subtitle)
        self.subtitle.setObjectName("PageSubtitle")
        # Rutas largas no deben empujar los botones del encabezado
        self.subtitle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.subtitle.setMinimumWidth(120)
        col.addWidget(t)
        col.addWidget(self.subtitle)
        lay.addLayout(col, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        lay.addLayout(self.actions)


class Banner(QFrame):
    def __init__(self, text: str, icon_name: str = "info", warn: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("WarnBanner" if warn else "Banner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        ic = QLabel()
        ic.setPixmap(pixmap(icon_name, "#b45309" if warn else "#1d4ed8", 18))
        ic.setAlignment(Qt.AlignTop)
        lay.addWidget(ic)
        self.text = QLabel(text)
        self.text.setObjectName("WarnBannerText" if warn else "BannerText")
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.RichText)
        lay.addWidget(self.text, 1)
        self.actions = QHBoxLayout()
        lay.addLayout(self.actions)


class StatusDelegate(QStyledItemDelegate):
    """Dibuja el estado como una 'píldora' de color."""

    def paint(self, painter: QPainter, option, index):
        text = index.data(Qt.DisplayRole) or ""
        fg, bg = theme.STATUS_COLORS.get(text, ("#334155", "#e2e8f0"))
        # Fondo de la celda (alternado / selección) igual que el resto de la fila
        opt = type(option)(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        style = opt.widget.style() if opt.widget else QStyle()
        style.drawPrimitive(QStyle.PE_PanelItemViewItem, opt, painter, opt.widget)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        f = QFont(option.font)
        f.setPointSizeF(8.5)
        f.setBold(True)
        painter.setFont(f)
        fm = painter.fontMetrics()
        w = fm.horizontalAdvance(text) + 22
        h = 22
        r = option.rect
        rect = QRectF(r.x() + 8, r.y() + (r.height() - h) / 2, w, h)
        path = QPainterPath()
        path.addRoundedRect(rect, 11, 11)
        painter.fillPath(path, QColor(bg))
        painter.setBrush(QColor(fg))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QRectF(rect.x() + 8, rect.center().y() - 3, 6, 6))
        painter.setPen(QColor(fg))
        painter.drawText(rect.adjusted(14, 0, 0, 0), Qt.AlignVCenter | Qt.AlignHCenter, text)
        painter.restore()

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QSize(s.width() + 30, max(s.height(), 36))


class ImageDrop(QLabel):
    """Zona para soltar / mostrar la foto del ticket."""
    imageDropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(260, 320)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._pix: QPixmap | None = None
        self._empty()

    def _empty(self):
        self._pix = None
        self.setStyleSheet("QLabel { background: white; border: 2px dashed #cbd5e1; border-radius: 12px;"
                           " color: #64748b; }")
        self.setText("Arrastra aquí la foto del ticket\n\no usa los botones de abajo\n(Ctrl+V para pegar)")

    def set_image(self, path_or_pixmap) -> None:
        pm = path_or_pixmap if isinstance(path_or_pixmap, QPixmap) else QPixmap(str(path_or_pixmap))
        if pm.isNull():
            self._empty()
            return
        self._pix = pm
        self.setStyleSheet("QLabel { background: #0f172a; border-radius: 12px; }")
        self._rescale()

    def clear_image(self):
        self._empty()

    def _rescale(self):
        if self._pix:
            self.setPixmap(self._pix.scaled(self.size() - QSize(12, 12), Qt.KeepAspectRatio,
                                            Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._rescale()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            if url.isLocalFile():
                self.imageDropped.emit(url.toLocalFile())
                break


class Divider(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet(f"background: {theme.BORDER};")
