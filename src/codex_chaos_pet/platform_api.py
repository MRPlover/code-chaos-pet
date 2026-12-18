import os
import sys
import random
from PyQt6.QtCore import QPoint, QRect

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import win32gui
    import win32con
    import win32process


class PlatformAdapter:
    """Кроссплатформенный слой для работы с окнами и UI-элементами."""

    def __init__(self):
        self.my_pid = os.getpid()

    def get_foreground_target(self) -> int:
        """Возвращает HWND активного переднего окна (игнорируя самого питомца и панель задач)."""
        if not IS_WINDOWS:
            return 0

        fg_hwnd = win32gui.GetForegroundWindow()
        if fg_hwnd:
            _, fg_pid = win32process.GetWindowThreadProcessId(fg_hwnd)
            fg_class = win32gui.GetClassName(fg_hwnd)
            if fg_pid == self.my_pid or fg_class in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                fg_hwnd = 0

        if not fg_hwnd:
            found = []

            def find_top_cb(hwnd, extra):
                if win32gui.IsWindowVisible(hwnd) and not win32gui.IsIconic(hwnd):
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    title = win32gui.GetWindowText(hwnd)
                    if pid != self.my_pid and title and title not in ("Program Manager", "Settings"):
                        extra.append(hwnd)
                        return False
                return True

            try:
                win32gui.EnumWindows(find_top_cb, found)
            except Exception:
                pass
            if found:
                fg_hwnd = found[0]

        if fg_hwnd and win32gui.IsWindowVisible(fg_hwnd):
            return fg_hwnd
        return 0

    def is_window_valid(self, hwnd: int) -> bool:
        return bool(IS_WINDOWS and hwnd and win32gui.IsWindow(hwnd))

    def is_window_minimized(self, hwnd: int) -> bool:
        return bool(IS_WINDOWS and hwnd and win32gui.IsIconic(hwnd))

    def is_window_active(self, hwnd: int) -> bool:
        if not IS_WINDOWS or not hwnd:
            return False
        fg = win32gui.GetForegroundWindow()
        if not fg:
            return False
        _, fg_pid = win32process.GetWindowThreadProcessId(fg)
        return (fg == hwnd) or (fg_pid == self.my_pid)

    def get_window_rect(self, hwnd: int) -> tuple[int, int, int, int] | None:
        if self.is_window_valid(hwnd):
            return win32gui.GetWindowRect(hwnd)
        return None

    def get_window_title(self, hwnd: int) -> str:
        if self.is_window_valid(hwnd):
            return win32gui.GetWindowText(hwnd)
        return ""

    def is_desktop_window(self, hwnd: int) -> bool:
        if not self.is_window_valid(hwnd):
            return False
        return win32gui.GetClassName(hwnd) in ("Progman", "WorkerW")

    def prepare_window_for_steal(self, hwnd: int) -> bool:
        """Снимает разворот на весь экран перед перетаскиванием. Возвращает True, если окно было развернуто."""
        if not self.is_window_valid(hwnd):
            return False
        placement = win32gui.GetWindowPlacement(hwnd)
        if placement[1] == win32con.SW_SHOWMAXIMIZED:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            return True
        return False

    def restore_maximized(self, hwnd: int):
        if self.is_window_valid(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)

    def move_window_clamped(self, hwnd: int, raw_x: int, raw_y: int, screen_rect: QRect) -> bool:
        if not self.is_window_valid(hwnd):
            return False
        win_rect = win32gui.GetWindowRect(hwnd)
        win_w = win_rect[2] - win_rect[0]
        win_h = win_rect[3] - win_rect[1]

        min_x = screen_rect.left()
        max_x = max(min_x, screen_rect.right() - win_w)
        min_y = screen_rect.top()
        max_y = max(min_y, screen_rect.bottom() - win_h)

        clamped_x = max(min_x, min(max_x, raw_x))
        clamped_y = max(min_y, min(max_y, raw_y))

        try:
            win32gui.SetWindowPos(
                hwnd,
                0,
                clamped_x,
                clamped_y,
                0,
                0,
                win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE,
            )
            return True
        except Exception:
            return False

    def move_window_direct(self, hwnd: int, x: int, y: int):
        if not self.is_window_valid(hwnd):
            return
        try:
            win32gui.SetWindowPos(
                hwnd,
                0,
                x,
                y,
                0,
                0,
                win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE,
            )
        except Exception:
            pass

    def find_ui_element(self, target_hwnd: int, screen_rect: QRect, dpr: float) -> tuple[QRect | None, object]:
        """Ищет UI-элемент (кнопку, ссылку, картинку) в переднем окне или делает fallback-вырез на macOS/Linux."""
        if not IS_WINDOWS:
            # Кроссплатформенный запасной вариант для macOS / Linux
            rx = random.randint(120, max(180, screen_rect.width() - 120))
            ry = random.randint(100, max(180, screen_rect.height() - 120))
            return QRect(rx - 32, ry - 32, 64, 64), None

        if not target_hwnd:
            return None, None

        try:
            import uiautomation as auto

            win_rect = win32gui.GetWindowRect(target_hwnd)
            left = max(int(screen_rect.left() * dpr) + 30, win_rect[0] + 30)
            top = max(int(screen_rect.top() * dpr) + 60, win_rect[1] + 60)
            right = min(int(screen_rect.right() * dpr) - 30, win_rect[2] - 30)
            bottom = min(int(screen_rect.bottom() * dpr) - 30, win_rect[3] - 30)

            if right - left < 120 or bottom - top < 120:
                return None, None

            for _ in range(18):
                rx = random.randint(left, right)
                ry = random.randint(top, bottom)
                ctrl = auto.ControlFromPoint(rx, ry)
                if not ctrl:
                    continue

                for _ in range(6):
                    if not ctrl:
                        break
                    if ctrl.ControlTypeName in (
                        "ButtonControl",
                        "HyperlinkControl",
                        "ImageControl",
                        "TabItemControl",
                        "EditControl",
                        "MenuItemControl",
                        "ListItemControl",
                        "TextControl",
                    ):
                        box = ctrl.BoundingRectangle
                        w_phys = box.right - box.left
                        h_phys = box.bottom - box.top
                        if 25 <= w_phys <= 380 and 18 <= h_phys <= 180:
                            lx = int(box.left / dpr)
                            ly = int(box.top / dpr)
                            lw = int(w_phys / dpr)
                            lh = int(h_phys / dpr)
                            return QRect(lx, ly, lw, lh), ctrl
                    ctrl = ctrl.GetParentControl()
        except Exception:
            pass
        return None, None
