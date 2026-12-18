import os
import sys
import random
from PyQt6.QtCore import QRect

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

if IS_WINDOWS:
    import win32gui
    import win32con
    import win32process

if IS_MACOS:
    try:
        from AppKit import NSWorkspace
        from ApplicationServices import (
            AXIsProcessTrustedWithOptions,
            kAXTrustedCheckOptionPrompt,
            AXUIElementCreateApplication,
            AXUIElementCopyAttributeValue,
            AXUIElementSetAttributeValue,
            AXValueCreate,
            AXValueGetValue,
            kAXValueCGPointType,
            kAXValueCGSizeType,
            kAXFocusedWindowAttribute,
            kAXPositionAttribute,
            kAXSizeAttribute,
            kAXTitleAttribute,
            kAXMinimizedAttribute,
        )
        from CoreFoundation import CGPointMake
        HAS_MAC_AX = True
    except ImportError:
        HAS_MAC_AX = False

if IS_LINUX:
    try:
        from Xlib import display as xdisplay, X
        HAS_XLIB = True
    except ImportError:
        HAS_XLIB = False


class PlatformAdapter:
    """Кроссплатформенный адаптер для Windows, macOS (Accessibility) и Linux (X11)."""

    def __init__(self):
        self.my_pid = os.getpid()
        self._mac_windows: dict[int, object] = {}
        self._mac_next_id = 1
        self._x_disp = None
        self._x_root = None

        if IS_MACOS and HAS_MAC_AX:
            # Системный запрос разрешения на управление окнами (появится диалог macOS)
            AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})

        if IS_LINUX and HAS_XLIB and os.environ.get("XDG_SESSION_TYPE", "").lower() != "wayland":
            try:
                self._x_disp = xdisplay.Display()
                self._x_root = self._x_disp.screen().root
            except Exception:
                self._x_disp = None

    def get_foreground_target(self) -> int:
        if IS_WINDOWS:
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

            return fg_hwnd if (fg_hwnd and win32gui.IsWindowVisible(fg_hwnd)) else 0

        if IS_MACOS and HAS_MAC_AX:
            try:
                app = NSWorkspace.sharedWorkspace().frontmostApplication()
                if not app or app.processIdentifier() == self.my_pid:
                    return 0
                ax_app = AXUIElementCreateApplication(app.processIdentifier())
                err, ax_win = AXUIElementCopyAttributeValue(ax_app, kAXFocusedWindowAttribute, None)
                if err == 0 and ax_win:
                    win_id = self._mac_next_id
                    self._mac_next_id += 1
                    self._mac_windows[win_id] = ax_win
                    return win_id
            except Exception:
                pass
            return 0

        if IS_LINUX and self._x_disp:
            try:
                prop = self._x_root.get_full_property(
                    self._x_disp.intern_atom("_NET_ACTIVE_WINDOW"), X.AnyPropertyType
                )
                if prop and prop.value:
                    win_id = int(prop.value[0])
                    if win_id > 0:
                        return win_id
            except Exception:
                pass
            return 0

        return 0

    def is_window_valid(self, hwnd: int) -> bool:
        if not hwnd:
            return False
        if IS_WINDOWS:
            return bool(win32gui.IsWindow(hwnd))
        if IS_MACOS and HAS_MAC_AX:
            return hwnd in self._mac_windows
        if IS_LINUX and self._x_disp:
            try:
                win = self._x_disp.create_resource_object("window", hwnd)
                win.get_attributes()
                return True
            except Exception:
                return False
        return False

    def is_window_minimized(self, hwnd: int) -> bool:
        if not hwnd:
            return False
        if IS_WINDOWS:
            return bool(win32gui.IsIconic(hwnd))
        if IS_MACOS and HAS_MAC_AX and hwnd in self._mac_windows:
            err, val = AXUIElementCopyAttributeValue(self._mac_windows[hwnd], kAXMinimizedAttribute, None)
            return bool(err == 0 and val)
        return False

    def is_window_active(self, hwnd: int) -> bool:
        if not hwnd:
            return False
        if IS_WINDOWS:
            fg = win32gui.GetForegroundWindow()
            if not fg:
                return False
            _, fg_pid = win32process.GetWindowThreadProcessId(fg)
            return (fg == hwnd) or (fg_pid == self.my_pid)
        if IS_MACOS and HAS_MAC_AX:
            return hwnd in self._mac_windows
        if IS_LINUX and self._x_disp:
            return self.get_foreground_target() == hwnd
        return False

    def get_window_rect(self, hwnd: int) -> tuple[int, int, int, int] | None:
        if not self.is_window_valid(hwnd):
            return None

        if IS_WINDOWS:
            return win32gui.GetWindowRect(hwnd)

        if IS_MACOS and HAS_MAC_AX and hwnd in self._mac_windows:
            try:
                ax_win = self._mac_windows[hwnd]
                e1, pos_val = AXUIElementCopyAttributeValue(ax_win, kAXPositionAttribute, None)
                e2, size_val = AXUIElementCopyAttributeValue(ax_win, kAXSizeAttribute, None)
                if e1 == 0 and e2 == 0:
                    ok1, pt = AXValueGetValue(pos_val, kAXValueCGPointType, None)
                    ok2, sz = AXValueGetValue(size_val, kAXValueCGSizeType, None)
                    if ok1 and ok2:
                        x, y = int(pt.x), int(pt.y)
                        return (x, y, x + int(sz.width), y + int(sz.height))
            except Exception:
                pass
            return None

        if IS_LINUX and self._x_disp:
            try:
                win = self._x_disp.create_resource_object("window", hwnd)
                geom = win.get_geometry()
                coords = win.translate_coords(self._x_root, 0, 0)
                x, y = -coords.x, -coords.y
                return (x, y, x + geom.width, y + geom.height)
            except Exception:
                pass
            return None

        return None

    def get_window_title(self, hwnd: int) -> str:
        if not self.is_window_valid(hwnd):
            return ""
        if IS_WINDOWS:
            return win32gui.GetWindowText(hwnd)
        if IS_MACOS and HAS_MAC_AX and hwnd in self._mac_windows:
            err, title = AXUIElementCopyAttributeValue(self._mac_windows[hwnd], kAXTitleAttribute, None)
            return str(title) if (err == 0 and title) else "Window"
        if IS_LINUX and self._x_disp:
            try:
                win = self._x_disp.create_resource_object("window", hwnd)
                name = win.get_wm_name()
                return str(name) if name else "Window"
            except Exception:
                return ""
        return ""

    def is_desktop_window(self, hwnd: int) -> bool:
        if IS_WINDOWS and self.is_window_valid(hwnd):
            return win32gui.GetClassName(hwnd) in ("Progman", "WorkerW")
        return False

    def prepare_window_for_steal(self, hwnd: int) -> bool:
        """Снимает разворот на весь экран перед перетаскиванием (Windows)."""
        if IS_WINDOWS and self.is_window_valid(hwnd):
            placement = win32gui.GetWindowPlacement(hwnd)
            if placement[1] == win32con.SW_SHOWMAXIMIZED:
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                return True
        return False

    def restore_maximized(self, hwnd: int):
        if IS_WINDOWS and self.is_window_valid(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)

    def move_window_clamped(self, hwnd: int, raw_x: int, raw_y: int, screen_rect: QRect) -> bool:
        """Двигает окно строго в пределах экрана на Windows, macOS и Linux (X11)."""
        rect = self.get_window_rect(hwnd)
        if not rect:
            return False

        win_w = rect[2] - rect[0]
        win_h = rect[3] - rect[1]

        min_x = screen_rect.left()
        max_x = max(min_x, screen_rect.right() - win_w)
        min_y = screen_rect.top()
        max_y = max(min_y, screen_rect.bottom() - win_h)

        clamped_x = max(min_x, min(max_x, raw_x))
        clamped_y = max(min_y, min(max_y, raw_y))

        self.move_window_direct(hwnd, clamped_x, clamped_y)
        return True

    def move_window_direct(self, hwnd: int, x: int, y: int):
        if not self.is_window_valid(hwnd):
            return

        if IS_WINDOWS:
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
            return

        if IS_MACOS and HAS_MAC_AX and hwnd in self._mac_windows:
            try:
                ax_pt = AXValueCreate(kAXValueCGPointType, CGPointMake(float(x), float(y)))
                AXUIElementSetAttributeValue(self._mac_windows[hwnd], kAXPositionAttribute, ax_pt)
            except Exception:
                pass
            return

        if IS_LINUX and self._x_disp:
            try:
                win = self._x_disp.create_resource_object("window", hwnd)
                win.configure(x=x, y=y)
                self._x_disp.flush()
            except Exception:
                pass

    def find_ui_element(self, target_hwnd: int, screen_rect: QRect, dpr: float) -> tuple[QRect | None, object]:
        """Ищет UI-элемент в переднем окне на Windows, macOS или делает fallback-вырез на Linux."""
        if IS_WINDOWS:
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

        if IS_MACOS and HAS_MAC_AX:
            try:
                from ApplicationServices import (
                    AXUIElementCreateSystemWide,
                    AXUIElementCopyElementAtPosition,
                )

                sys_wide = AXUIElementCreateSystemWide()
                win_rect = self.get_window_rect(target_hwnd)
                if win_rect:
                    left = max(screen_rect.left() + 30, win_rect[0] + 30)
                    top = max(screen_rect.top() + 50, win_rect[1] + 50)
                    right = min(screen_rect.right() - 30, win_rect[2] - 30)
                    bottom = min(screen_rect.bottom() - 30, win_rect[3] - 30)
                    if right - left > 100 and bottom - top > 100:
                        for _ in range(12):
                            rx = float(random.randint(left, right))
                            ry = float(random.randint(top, bottom))
                            err, el = AXUIElementCopyElementAtPosition(sys_wide, rx, ry, None)
                            if err == 0 and el:
                                e1, pos_val = AXUIElementCopyAttributeValue(el, kAXPositionAttribute, None)
                                e2, size_val = AXUIElementCopyAttributeValue(el, kAXSizeAttribute, None)
                                if e1 == 0 and e2 == 0:
                                    ok1, pt = AXValueGetValue(pos_val, kAXValueCGPointType, None)
                                    ok2, sz = AXValueGetValue(size_val, kAXValueCGSizeType, None)
                                    if ok1 and ok2 and 24 <= sz.width <= 320 and 16 <= sz.height <= 140:
                                        return QRect(int(pt.x), int(pt.y), int(sz.width), int(sz.height)), None
            except Exception:
                pass

        # Запасной вариант для Linux (X11/Wayland) или если элемент на macOS не найден
        win_rect = self.get_window_rect(target_hwnd)
        if win_rect and (win_rect[2] - win_rect[0]) > 140 and (win_rect[3] - win_rect[1]) > 140:
            rx = random.randint(win_rect[0] + 40, win_rect[2] - 80)
            ry = random.randint(win_rect[1] + 50, win_rect[3] - 80)
            return QRect(rx, ry, 64, 64), None

        return None, None
