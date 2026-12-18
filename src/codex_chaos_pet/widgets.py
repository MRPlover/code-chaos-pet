from PyQt6.QtCore import Qt, QTimer, QPoint, QRect
from PyQt6.QtGui import QPixmap, QPainter, QColor
from PyQt6.QtWidgets import QWidget

from .platform_api import PlatformAdapter


class ScreenHole(QWidget):
    """Накрывает украденный элемент цветом фона, блокирует клики и следует за окном/скроллом."""

    def __init__(
        self,
        rect: QRect,
        bg_color: QColor,
        platform: PlatformAdapter,
        owner_hwnd: int = 0,
        offset: QPoint = QPoint(),
        ui_ctrl=None,
        dpr: float = 1.0,
        on_blocked_click=None,
    ):
        super().__init__()
        self.bg_color = bg_color
        self.platform = platform
        self.owner_hwnd = owner_hwnd
        self.offset = offset
        self.ui_ctrl = ui_ctrl
        self.dpr = dpr or 1.0
        self.on_blocked_click = on_blocked_click

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setGeometry(rect)
        self.setCursor(Qt.CursorShape.ForbiddenCursor)
        self.show()

    def sync_with_owner(self, check_scroll: bool = True):
        """Сдвигает плашку вслед за окном и скроллом, прячет при переключении на другое окно."""
        if not self.owner_hwnd:
            return

        if not self.platform.is_window_valid(self.owner_hwnd):
            if self.isVisible():
                self.hide()
            return

        if self.platform.is_window_minimized(self.owner_hwnd) or not self.platform.is_window_active(self.owner_hwnd):
            if self.isVisible():
                self.hide()
            return

        win_rect = self.platform.get_window_rect(self.owner_hwnd)
        if not win_rect:
            return

        new_x = int((win_rect[0] / self.dpr) + self.offset.x())
        new_y = int((win_rect[1] / self.dpr) + self.offset.y())
        is_offscreen = False

        if check_scroll and self.ui_ctrl is not None:
            try:
                if getattr(self.ui_ctrl, "IsOffscreen", False):
                    is_offscreen = True
                else:
                    box = self.ui_ctrl.BoundingRectangle
                    w = box.right - box.left
                    h = box.bottom - box.top
                    if w <= 0 or h <= 0:
                        is_offscreen = True
                    else:
                        new_x = int(box.left / self.dpr)
                        new_y = int(box.top / self.dpr)
                        self.offset = QPoint(
                            new_x - int(win_rect[0] / self.dpr),
                            new_y - int(win_rect[1] / self.dpr),
                        )
            except Exception:
                pass

        win_top_log = int(win_rect[1] / self.dpr) + 35
        win_bot_log = int(win_rect[3] / self.dpr) - 10
        if is_offscreen or new_y < win_top_log or new_y > win_bot_log:
            if self.isVisible():
                self.hide()
            return

        if not self.isVisible():
            self.show()

        if self.x() != new_x or self.y() != new_y:
            self.move(new_x, new_y)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.bg_color)

    def mousePressEvent(self, event):
        event.accept()
        if self.on_blocked_click:
            self.on_blocked_click()


class DroppedElement(QWidget):
    """Брошенный элемент на полу экрана. Клик по нему возвращает элемент на место."""

    def __init__(
        self,
        pixmap: QPixmap,
        start_pos: QPoint,
        floor_y: int,
        hole: ScreenHole | None,
        on_restore_callback,
    ):
        super().__init__()
        self.pixmap = pixmap
        self.hole = hole
        self.on_restore_callback = on_restore_callback

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(pixmap.size())
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self.x_pos = float(start_pos.x())
        self.y_pos = float(start_pos.y())
        self.vy = -4.0
        self.target_floor = floor_y - pixmap.height()

        self.move(int(self.x_pos), int(self.y_pos))
        self.show()

        self.fall_timer = QTimer(self)
        self.fall_timer.timeout.connect(self.fall_step)
        self.fall_timer.start(16)

    def fall_step(self):
        if self.y_pos < self.target_floor or self.vy < 0:
            self.vy += 0.8
            self.y_pos += self.vy
            if self.y_pos >= self.target_floor:
                self.y_pos = float(self.target_floor)
                self.vy = 0.0
                self.fall_timer.stop()
            self.move(int(self.x_pos), int(self.y_pos))
        else:
            self.fall_timer.stop()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self.pixmap)
        painter.setPen(QColor(255, 200, 50, 180))
        painter.drawRect(0, 0, self.width() - 1, self.height() - 1)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.fall_timer.stop()
            if self.hole:
                self.hole.close()
            if self.on_restore_callback:
                self.on_restore_callback(self)
            self.close()
