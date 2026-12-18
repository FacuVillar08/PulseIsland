"""Interactive preview of the latest user message."""
import re
from datetime import datetime
import math
import html
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QParallelAnimationGroup, QEasingCurve, QRect, QUrl, QSize
from PySide6.QtGui import QCursor, QIcon, QPixmap, QPainter, QColor, QPen, QDesktopServices
from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout,
                               QGridLayout, QTextBrowser, QPushButton, QGraphicsOpacityEffect)


def clean_prompt(prompt):
    text = html.unescape(prompt).replace("\u200b", "").replace("\ufeff", "")
    if "# My request:" in text:
        text = text.split("# My request:", 1)[1]
    text = re.sub(r"<image\b[^>]*>.*?</image>", "", text, flags=re.I | re.S)
    return text.strip() or "Imagen adjunta"


def preview_parts(prompt):
    paths = []
    for match in re.finditer(r"[A-Za-z]:[\\/][^\r\n<>\x22]*?\.(?:png|jpe?g|webp|gif)", prompt, re.I):
        path = Path(match.group())
        try:
            if path.is_file() and path.stat().st_size <= 20*1024*1024 and path not in paths:
                paths.append(path)
        except OSError:
            pass
        if len(paths) == 4:
            break
    return clean_prompt(prompt), paths


def message_icon():
    pix = QPixmap(18, 18)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#a5a5ae"), 1.3))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(2, 3, 14, 10, 3, 3)
    p.drawLine(5, 13, 5, 16)
    p.drawLine(5, 16, 9, 13)
    p.end()
    return pix


def copy_icon():
    pix = QPixmap(18, 18)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#dddddf"), 1.4))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(3, 2, 9, 11, 2, 2)
    p.setBrush(QColor("#303034"))
    p.drawRoundedRect(6, 5, 9, 11, 2, 2)
    p.end()
    return QIcon(pix)


def go_icon():
    pix = QPixmap(18, 18)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#dddddf"), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawLine(4, 14, 14, 4)
    p.drawLine(7, 4, 14, 4)
    p.drawLine(14, 4, 14, 11)
    p.end()
    return QIcon(pix)


def stop_icon():
    pix = QPixmap(18, 18)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#dddddf"))
    p.drawRoundedRect(5, 5, 8, 8, 2, 2)
    p.end()
    return QIcon(pix)


class PromptPopup(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(354)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QWidget()
        frame.setObjectName("card")
        outer.addWidget(frame)
        frame.setStyleSheet("""
            QWidget#card {background:#1b1b1e; border:1px solid #39393e; border-radius:16px;}
            QLabel {color:#f1f1f3; background:transparent; border:none;}
            QTextBrowser {background:transparent; color:#d6d6da; border:none;
                          font: 12px 'Segoe UI'; selection-background-color:#435583;}
            QPushButton {background:#303034; color:#eeeeef; border:none;
                         border-radius:8px; padding:5px 9px; font: 11px 'Segoe UI';}
            QPushButton:hover {background:#414147;}
        """)
        self.layout_card = QVBoxLayout(frame)
        self.layout_card.setContentsMargins(14, 12, 14, 13)
        self.layout_card.setSpacing(9)
        self.header = QWidget()
        self.header.setFixedHeight(28)
        top = QHBoxLayout(self.header)
        top.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel("Último mensaje")
        self.title.setStyleSheet("font: 600 13px 'Segoe UI'; color:#ffffff;")
        top.addWidget(self.title)
        top.addStretch()
        self.copy = QPushButton(copy_icon(), "Copiar")
        self.copy.setCursor(Qt.PointingHandCursor)
        self.copy.clicked.connect(self.copy_text)
        top.addWidget(self.copy)
        self.copy.hide()
        self.stop = QPushButton(stop_icon(), "")
        self.stop.setAccessibleName("Detener")
        self.stop.setCursor(Qt.PointingHandCursor)
        self.stop.clicked.connect(self.stop_chat)
        self.stop.setFixedSize(28, 28)
        self.stop.setIconSize(QSize(14, 14))
        self.stop.setStyleSheet("QPushButton{background:#303034;border:none;border-radius:8px;padding:0;} QPushButton:hover{background:#414147;}")
        self.stop_effect = QGraphicsOpacityEffect(self.stop)
        self.stop_effect.setOpacity(0)
        self.stop.setGraphicsEffect(self.stop_effect)
        self.stop_animation = QParallelAnimationGroup(self)
        self.stop_alpha = QPropertyAnimation(self.stop_effect, b"opacity", self.stop_animation)
        for animation in (self.stop_alpha,):
            animation.setDuration(180)
            animation.setEasingCurve(QEasingCurve.OutCubic)
            self.stop_animation.addAnimation(animation)
        self.stop_requested = False
        self.stop_animation.finished.connect(self.finish_stop_animation)
        top.addWidget(self.stop)
        self.stop.hide()
        self.go = QPushButton(go_icon(), "")
        self.go.setIconSize(QSize(14, 14))
        self.go.setFixedSize(28, 28)
        self.go.setAccessibleName("Ir al chat")
        self.go.setStyleSheet("QPushButton{background:#303034;border:none;border-radius:8px;padding:0;} QPushButton:hover{background:#414147;}")
        self.go.setCursor(Qt.PointingHandCursor)
        self.go.clicked.connect(self.go_to_chat)
        top.addWidget(self.go)
        self.stop_action = None
        self.chat_url = None
        self.layout_card.addWidget(self.header)
        self.body = QTextBrowser()
        self.body.setOpenExternalLinks(False)
        self.body.setOpenLinks(False)
        self.layout_card.addWidget(self.body)
        self.images = QWidget()
        self.images.setFixedHeight(38)
        self.image_row = QHBoxLayout(self.images)
        self.image_row.setContentsMargins(0, 0, 0, 0)
        self.image_row.setSpacing(6)
        self.image_row.addStretch()
        self.layout_card.addWidget(self.images)
        self.text = ""
        self.hide_timer = QTimer(self)
        self.hide_timer.setInterval(150)
        self.hide_timer.timeout.connect(self.check_hide)
        self.anchor = QRect()
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(140)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)

    def show_prompt(self, prompt, point, anchor=None, chat_url=None, stop_action=None, working=False):
        self.hide_timer.stop()
        self.chat_url = chat_url
        self.stop_action = stop_action
        self.set_stop_visible(working)
        self.stop.setEnabled(bool(stop_action))
        self.stop.setToolTip("Detener este turno" if stop_action else "Control directo no disponible para este cliente")
        self.go.setEnabled(bool(chat_url))
        self.go.setToolTip("Abrir conversación" if chat_url else "El cliente no proporcionó un enlace al chat")
        self.anchor = anchor or QRect(point.x(), point.y(), 1, 1)
        self.text, paths = preview_parts(prompt)
        self.body.setPlainText(self.text)
        self.body.setFixedHeight(150 if len(self.text) > 300 else
                                 min(150, max(34, int(self.body.document().size().height())+8)))
        self.copy.setText("Copiar")
        while self.image_row.count() > 1:
            item = self.image_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for path in paths:
            pix = QPixmap(str(path))
            if pix.isNull():
                continue
            label = QLabel()
            label.setPixmap(pix.scaled(38, 38, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
            label.setFixedSize(38, 38)
            label.setToolTip(path.name)
            self.image_row.insertWidget(self.image_row.count()-1, label)
        self.images.setVisible(self.image_row.count() > 1)
        # Reused previews must shrink immediately when moving to a short prompt.
        image_height = 47 if self.image_row.count() > 1 else 0
        self.setFixedHeight(12 + 26 + 9 + self.body.height() + image_height + 13)
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        x = min(max(point.x()+10, area.left()), area.right()-self.width())
        y = min(max(self.anchor.bottom()+6, area.top()), area.bottom()-self.height())
        self.move(x, y)
        if not self.isVisible():
            self.setWindowOpacity(0)
            self.show()
            self.fade.stop()
            self.fade.setStartValue(0.)
            self.fade.setEndValue(1.)
            self.fade.start()
        self.hide_timer.start()

    def set_stop_visible(self, visible):
        if visible == self.stop_requested:
            return
        self.stop_requested = visible
        self.stop_animation.stop()
        opacity = self.stop_effect.opacity()
        if visible:
            self.stop.show()
        self.stop_alpha.setStartValue(opacity)
        self.stop_alpha.setEndValue(1. if visible else 0.)
        self.stop_animation.start()

    def finish_stop_animation(self):
        if not self.stop_requested:
            self.stop.hide()

    def copy_text(self):
        QApplication.clipboard().setText(self.text)
        self.copy.setText("Copiado")

    def go_to_chat(self):
        if self.chat_url:
            if callable(self.chat_url):
                self.chat_url()
            else:
                QDesktopServices.openUrl(self.chat_url)

    def stop_chat(self):
        if self.stop_action:
            self.stop.setEnabled(False)
            self.stop_action()

    def schedule_hide(self):
        if self.isVisible():
            self.hide_timer.start()

    def holds_cursor(self):
        cursor = QCursor.pos()
        return self.isVisible() and (self.geometry().contains(cursor) or self.anchor.contains(cursor))

    def check_hide(self):
        if not self.holds_cursor():
            self.hide_timer.stop()
            self.hide()

    def enterEvent(self, event):
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.schedule_hide()
        super().leaveEvent(event)


class QuotaRing(QWidget):
    def __init__(self, remaining, color):
        super().__init__()
        self.remaining, self.color = remaining, color
        self.setFixedSize(22, 22)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#414146"), 2))
        p.drawEllipse(3, 3, 16, 16)
        p.setPen(QPen(QColor(self.color), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(3, 3, 16, 16, 90*16, -round(self.remaining*360*16/100))
        p.end()


class CalendarIcon(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(22, 22)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#a8a8b0"), 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(5, 6, 12, 11, 2, 2)
        p.drawLine(5, 9, 17, 9)
        p.drawLine(8, 4, 8, 7)
        p.drawLine(14, 4, 14, 7)
        p.end()


class ClockIcon(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(9, 10)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#a8a8b0"), 0.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(1, 1, 7, 7)
        p.drawLine(4, 3, 4, 5)
        p.drawLine(4, 5, 6, 6)
        p.end()


def reset_label(window):
    stamp = window.get("resets_at") or window.get("reset_at")
    try:
        if isinstance(stamp, str) and not stamp.replace(".", "", 1).isdigit():
            moment = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone()
        else:
            stamp = float(stamp)
            moment = datetime.fromtimestamp(stamp / 1000 if stamp > 10**11 else stamp).astimezone()
        seconds = (moment - datetime.now().astimezone()).total_seconds()
        if seconds <= 0:
            return "Pendiente de actualizar"
        if seconds <= 60:
            return "En 1 minuto"
        for unit, size, plural in (("semana", 604800, "semanas"), ("día", 86400, "días"),
                                   ("hora", 3600, "horas"), ("minuto", 60, "minutos")):
            if seconds >= size:
                count = math.ceil(seconds / size)
                return f"En {count} {unit if count == 1 else plural}"
        return "En 1 minuto"
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


class UsagePopup(PromptPopup):
    def __init__(self):
        super().__init__()
        self.setFixedWidth(292)
        self.header.hide()
        self.copy.hide()
        self.go.hide()
        self.stop.hide()
        self.body.hide()
        self.images.hide()
        self.rings = QWidget()
        self.ring_layout = QVBoxLayout(self.rings)
        self.ring_layout.setContentsMargins(0, 0, 0, 0)
        self.ring_layout.setSpacing(6)
        self.layout_card.insertWidget(1, self.rings)
        self.table = QWidget()
        grid = QGridLayout(self.table)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(5)
        self.values = []
        self.names = []
        for i, label in enumerate(("Hoy", "7 días")):
            name = QLabel(label)
            name.setStyleSheet("color:#a8a8b0; font:12px 'Segoe UI';")
            value = QLabel()
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            value.setStyleSheet("color:#ffffff; font:600 12px 'Segoe UI';")
            caption = QWidget()
            caption_layout = QHBoxLayout(caption)
            caption_layout.setContentsMargins(0, 0, 0, 0)
            caption_layout.setSpacing(6)
            caption_layout.addWidget(CalendarIcon())
            caption_layout.addWidget(name)
            grid.addWidget(caption, i, 0)
            grid.addWidget(value, i, 1)
            self.names.append(name)
            self.values.append(value)
        grid.setColumnStretch(1, 1)
        self.layout_card.insertWidget(2, self.table)
        self.details = QLabel()
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.RichText)
        self.layout_card.insertWidget(3, self.details)
        self.manage = QPushButton("Administrar uso  ↗")
        self.manage.setCursor(Qt.PointingHandCursor)
        self.manage.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.url)))
        self.layout_card.addWidget(self.manage)
        self.url = ""

    def show_usage(self, brand, data, api, point, anchor):
        self.anchor = anchor
        self.title.setText({"codex": "Codex", "claude": "Claude", "cursor": "Cursor"}.get(brand, brand))
        self.url = ("https://chatgpt.com/settings/usage" if brand == "codex"
                    else "https://claude.ai/settings/usage" if brand == "claude" else "https://cursor.com/dashboard")
        rate = data.get("rate") or {}
        color = "#91a5ff" if brand == "codex" else "#e79a77" if brand == "claude" else "#aeb5bd"
        lines = []
        while self.ring_layout.count():
            item = self.ring_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for key, fallback in (("primary", "5 horas"), ("secondary", "Semanal")):
            window = rate.get(key) or {}
            used = window.get("used_percent")
            if isinstance(used, (int, float)):
                left = max(0, min(100, round(100-used)))
                row = QWidget()
                layout = QHBoxLayout(row)
                layout.setContentsMargins(0, 0, 0, 0)
                layout.addWidget(QuotaRing(left, color))
                layout.addWidget(QLabel(fallback))
                reset = reset_label(window)
                if reset:
                    layout.setSpacing(4)
                    prefix = QLabel("-")
                    prefix.setStyleSheet("color:#a8a8b0;font:10px 'Segoe UI';")
                    layout.addWidget(prefix)
                    when = QLabel("Reinicio " + reset.lower() if reset.startswith("En ") else reset)
                    when.setStyleSheet("color:#a8a8b0;font:10px 'Segoe UI';")
                    layout.addWidget(ClockIcon())
                    layout.addWidget(when)
                layout.addStretch()
                percent = QLabel(f"{left}%")
                percent.setAlignment(Qt.AlignRight)
                layout.addWidget(percent)
                self.ring_layout.addWidget(row)
        self.table.setVisible("week" in data)
        if "week" in data:
            for i, (label, count, cost) in enumerate((
                    ("Hoy", data["today"], data.get("usd_today")),
                    ("7 días", data["week"], data.get("usd_week")))):
                self.names[i].setText(f"{label} · {count/1_000_000:.2f} M")
                self.values[i].setText(f"≈ US$ {cost:,.2f}" if cost is not None else "USD —")
                self.values[i].setToolTip("Estimación con tarifas API estándar por modelo y tipo de token. No representa un cargo de suscripción.")
        if api:
            lines.append(f"API · hoy USD {api['today']:.2f}<br>7 días USD {api['week']:.2f}")
        if not lines and not self.ring_layout.count() and "week" not in data:
            lines.append("Sin datos de consumo disponibles")
        self.details.setAlignment(Qt.AlignCenter if lines == ["Sin datos de consumo disponibles"]
                                  else Qt.AlignLeft | Qt.AlignVCenter)
        self.details.setText("<br><br>".join(lines))
        self.details.setVisible(bool(lines))
        self.details.setStyleSheet("color:#eeeeef; font:12px 'Segoe UI';")
        self.adjustSize()
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(min(max(point.x()-self.width()//2, area.left()), area.right()-self.width()),
                  min(max(anchor.bottom()+6, area.top()), area.bottom()-self.height()))
        if not self.isVisible():
            self.setWindowOpacity(1)
            self.show()
        self.hide_timer.start()

    def holds_cursor(self):
        if not self.isVisible():
            return False
        cursor = QCursor.pos()
        if self.anchor.contains(cursor) or self.geometry().contains(cursor):
            return True
        # Keep the small vertical gap traversable without covering the island.
        return (self.anchor.bottom() <= cursor.y() <= self.geometry().top()
                and self.anchor.left()-3 <= cursor.x() <= self.anchor.right()+3)
