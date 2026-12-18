import sys
import math
import random
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QPoint, QRect
from PyQt6.QtGui import QPixmap, QPainter, QColor, QCursor, QIcon, QAction
from PyQt6.QtWidgets import QApplication, QWidget, QSystemTrayIcon, QMenu

from .config import PetConfig
from .sprites import resolve_spritesheet, load_frames
from .platform_api import PlatformAdapter
from .widgets import ScreenHole, DroppedElement, SmokePuff



class CodexChaosPet(QWidget):
    def __init__(self, config: PetConfig | None = None, is_clone: bool = False):
        super().__init__()
        self.cfg = config or PetConfig()
        self.is_clone = is_clone
        self.clones: list["CodexChaosPet"] = []
        self.platform = PlatformAdapter()
        self._puffs: list[SmokePuff] = []

        sheet_path = resolve_spritesheet(self.cfg)
        self.frames = load_frames(self.cfg, sheet_path)

        self.pet_w = int(self.cfg.cell_width * self.cfg.scale)
        self.pet_h = int(self.cfg.cell_height * self.cfg.scale)
        self.win_w = self.pet_w + 110
        self.win_h = self.pet_h + 38

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(self.win_w, self.win_h)

        screen = QApplication.primaryScreen().availableGeometry()
        self.screen_rect = screen

        self.x_pos = float(screen.center().x())
        self.y_pos = float(screen.bottom() - self.win_h)
        self.vx = 0.0
        self.vy = 0.0

        self.state = "idle"
        self.frame_idx = 0
        self.dragging = False
        self.drag_offset = QPoint()
        self.last_mouse_pos = QPoint()

        # Кража окон и UI-элементов
        self.stolen_hwnd: int | None = None
        self.stolen_win_offset: QPoint = QPoint()
        self.steal_target_hwnd: int | None = None
        self.steal_target: QPoint | None = None
        self.steal_chase_time: float = 0.0
        self.original_positions: dict[int, tuple[int, int]] = {}
        self.maximized_windows: set[int] = set()

        self.stolen_pixmap: QPixmap | None = None
        self.steal_ui_rect: QRect | None = None
        self.target_ui_ctrl = None
        self.holes: list[ScreenHole] = []
        self.active_hole: ScreenHole | None = None
        self.dropped_items: list[DroppedElement] = []

        # Эмоции
        self.speech_text: str = ""
        self.pout_timer: float = 0.0
        self._sync_tick: int = 0

        self.move(int(self.x_pos), int(self.y_pos))

        self.phys_timer = QTimer(self)
        self.phys_timer.setTimerType(Qt.TimerType.CoarseTimer)
        self.phys_timer.timeout.connect(self.update_physics)
        self.phys_timer.start(16)

        self.anim_timer = QTimer(self)
        self.anim_timer.setTimerType(Qt.TimerType.CoarseTimer)
        self.anim_timer.timeout.connect(self.next_frame)
        self.anim_timer.start(125)


        self.ai_timer = QTimer(self)
        self.ai_timer.timeout.connect(self.decide_action)
        self.ai_timer.start(self.cfg.ai_interval_ms)

        if not self.is_clone:
            self.init_tray()


    def init_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        self.tray_icon = QSystemTrayIcon(self)
        tray_pix = QPixmap(32, 32)
        tray_pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(tray_pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        idle_frames = self.frames.get("idle", [])
        if idle_frames and resolve_spritesheet(self.cfg):
            scaled = idle_frames[0].scaled(
                32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            p.drawPixmap((32 - scaled.width()) // 2, (32 - scaled.height()) // 2, scaled)
        else:
            p.setBrush(QColor("#10a37f"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(2, 2, 28, 28, 8, 8)
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(8, 10, 5, 5)
            p.drawEllipse(19, 10, 5, 5)
        p.end()

        self.tray_icon.setIcon(QIcon(tray_pix))
        self.tray_icon.setToolTip("Codex Chaos Pet")

        self.tray_menu = QMenu()

        steal_act = QAction("Украсть что-нибудь", self)
        steal_act.triggered.connect(self.force_steal)
        self.tray_menu.addAction(steal_act)

        restore_act = QAction("Вернуть всё на места", self)
        restore_act.triggered.connect(self.restore_all)
        self.tray_menu.addAction(restore_act)

        center_act = QAction("Позвать в центр экрана", self)
        center_act.triggered.connect(self.bring_to_center)
        self.tray_menu.addAction(center_act)

        self.tray_menu.addSeparator()

        clone_act = QAction("Теневое клонирование (x2)", self)
        clone_act.triggered.connect(self.shadow_clone)
        self.tray_menu.addAction(clone_act)

        dispel_act = QAction("Развеять клонов", self)
        dispel_act.triggered.connect(self.dispel_clones)
        self.tray_menu.addAction(dispel_act)


        quit_act = QAction("Выход", self)
        quit_act.triggered.connect(QApplication.quit)
        self.tray_menu.addAction(quit_act)

        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.show()

    def next_frame(self):
        seq = self.frames.get(self.state, self.frames["idle"])
        self.frame_idx = (self.frame_idx + 1) % len(seq)
        self.update()

    def say(self, text: str, duration_ms: int = 2000):
        self.speech_text = text
        self.update()
        QTimer.singleShot(duration_ms, Qt.TimerType.CoarseTimer, lambda: self.clear_speech(text))


    def clear_speech(self, expected: str):
        if self.speech_text == expected:
            self.speech_text = ""
            self.update()

    def mock_user(self):
        if not self.dragging:
            self.say(random.choice(self.cfg.phrases_mock), 2000)
            if self.y_pos >= self.screen_rect.bottom() - self.win_h - 5:
                self.vy = -7.0

    def find_victim(self) -> tuple[int | None, QPoint] | None:
        self.steal_ui_rect = None
        self.target_ui_ctrl = None
        fg_hwnd = self.platform.get_foreground_target()
        dpr = self.devicePixelRatio() or 1.0

        # Пытаемся найти элемент интерфейса
        if random.random() < self.cfg.ui_element_ratio:
            ui_rect, ctrl = self.platform.find_ui_element(fg_hwnd, self.screen_rect, dpr)
            if ui_rect:
                self.steal_ui_rect = ui_rect
                self.target_ui_ctrl = ctrl
                return None, ui_rect.center()
            if random.random() > 0.15:
                return None

        if not fg_hwnd or self.platform.is_desktop_window(fg_hwnd):
            return None

        title = self.platform.get_window_title(fg_hwnd)
        if title:
            rect = self.platform.get_window_rect(fg_hwnd)
            if rect:
                w = rect[2] - rect[0]
                h = rect[3] - rect[1]
                if w > 180 and h > 120:
                    tx = max(self.screen_rect.left() + 80, min(self.screen_rect.right() - 80, rect[0] + w // 2))
                    ty = max(self.screen_rect.top() + self.win_h // 2 + 10, rect[1] + 25)
                    return fg_hwnd, QPoint(tx, ty)
        return None

    def decide_action(self):
        if (
            self.dragging
            or self.pout_timer > 0
            or self.steal_target is not None
            or self.stolen_hwnd is not None
            or self.stolen_pixmap is not None
        ):
            return

        # Редкий шанс самостоятельного теневого клонирования (только если на экране < 4 питомцев)
        if not self.is_clone and random.random() < self.cfg.clone_chance:
            alive_clones = [c for c in self.clones if c.isVisible()]
            if 1 + len(alive_clones) < 4:
                self.shadow_clone()
                return

        if random.random() < self.cfg.steal_chance:
            victim = self.find_victim()
            if victim:
                self.steal_target_hwnd, self.steal_target = victim
                self.steal_chase_time = 0.0
                self.say("Хм-м...", 1000)
                return

        self.vx = random.choice([-7.0, -5.0, 5.0, 7.0])
        if random.random() < 0.4:
            self.vy = -12.0


    def trigger_steal(self):
        if self.stolen_pixmap is not None:
            self.drop_stolen()

        hwnd = self.steal_target_hwnd

        if hwnd is None:
            r = self.steal_ui_rect
            if not r:
                return

            self.hide()
            QApplication.processEvents()
            screen = QApplication.primaryScreen()

            pad = 4
            full_grab = screen.grabWindow(
                0,
                max(0, r.x() - pad),
                max(0, r.y() - pad),
                r.width() + pad * 2,
                r.height() + pad * 2,
            )
            img = full_grab.toImage()
            dpr = img.devicePixelRatio() or 1.0
            bg_color = QColor(img.pixel(0, 0))

            crop_rect = QRect(int(pad * dpr), int(pad * dpr), int(r.width() * dpr), int(r.height() * dpr))
            cropped = full_grab.copy(crop_rect)
            cropped.setDevicePixelRatio(dpr)
            self.stolen_pixmap = cropped
            self.show()

            fg_hwnd = self.platform.get_foreground_target()
            offset = QPoint(0, 0)
            w_rect = self.platform.get_window_rect(fg_hwnd)
            if w_rect:
                offset = QPoint(r.x() - int(w_rect[0] / dpr), r.y() - int(w_rect[1] / dpr))

            hole = ScreenHole(
                r,
                bg_color,
                platform=self.platform,
                owner_hwnd=fg_hwnd,
                offset=offset,
                ui_ctrl=self.target_ui_ctrl,
                dpr=dpr,
                on_blocked_click=self.mock_user,
            )
            self.target_ui_ctrl = None
            self.holes.append(hole)
            self.active_hole = hole

            self.steal_ui_rect = None
            self.steal_target = None
            self.say(self.cfg.phrase_steal_item, 2000)
            self.vx = random.choice([-11.0, 11.0])
            self.vy = -10.0

            QTimer.singleShot(self.cfg.hold_element_ms, self.drop_stolen)
            return

        if self.platform.is_window_valid(hwnd):
            if self.platform.prepare_window_for_steal(hwnd):
                self.maximized_windows.add(hwnd)
                QApplication.processEvents()

            rect = self.platform.get_window_rect(hwnd)
            if rect:
                if hwnd not in self.original_positions:
                    self.original_positions[hwnd] = (rect[0], rect[1])

                self.stolen_hwnd = hwnd
                self.stolen_win_offset = QPoint(rect[0] - int(self.x_pos), rect[1] - int(self.y_pos))
                self.say(self.cfg.phrase_steal_window, 2500)
                self.vx = -10.0 if self.x_pos > self.screen_rect.center().x() else 10.0
                self.vy = -6.0
                QTimer.singleShot(self.cfg.hold_window_ms, self.drop_stolen)

        self.steal_target = None
        self.steal_target_hwnd = None

    def drop_stolen(self):
        self.stolen_hwnd = None

        if self.stolen_pixmap is not None:
            drop_x = max(20, min(self.screen_rect.right() - 100, int(self.x_pos + self.win_w // 2)))
            drop_y = int(self.y_pos + self.win_h // 2)
            linked_hole = self.active_hole
            self.active_hole = None

            dropped = DroppedElement(
                pixmap=self.stolen_pixmap,
                start_pos=QPoint(drop_x, drop_y),
                floor_y=self.screen_rect.bottom(),
                hole=linked_hole,
                on_restore_callback=self.on_element_restored,
            )
            self.dropped_items.append(dropped)
            self.stolen_pixmap = None
            self.say(self.cfg.phrase_drop, 1800)
            self.update()

        if self.original_positions:
            QTimer.singleShot(self.cfg.restore_window_delay_ms, self.restore_windows)

    def on_element_restored(self, item: DroppedElement):
        if item in self.dropped_items:
            self.dropped_items.remove(item)
        if item.hole in self.holes:
            self.holes.remove(item.hole)
        self.say(self.cfg.phrase_restored_by_user, 2000)

    def restore_windows(self):
        if not self.original_positions:
            return
        steps = 15
        snapshot = dict(self.original_positions)
        max_snapshot = set(self.maximized_windows)
        self.original_positions.clear()
        self.maximized_windows.clear()

        start_coords = {}
        for h in snapshot:
            r = self.platform.get_window_rect(h)
            if r:
                start_coords[h] = (r[0], r[1])

        def animate_step(step: int):
            if step > steps:
                for h in max_snapshot:
                    self.platform.restore_maximized(h)
                return
            ease = 1 - (1 - step / steps) ** 3
            for h, (tx, ty) in snapshot.items():
                if h in start_coords:
                    sx, sy = start_coords[h]
                    self.platform.move_window_direct(h, int(sx + (tx - sx) * ease), int(sy + (ty - sy) * ease))
            QTimer.singleShot(16, lambda: animate_step(step + 1))

        animate_step(1)

    def force_steal(self):
        if not self.dragging and self.stolen_hwnd is None and self.stolen_pixmap is None:
            self.pout_timer = 0.0
            victim = self.find_victim()
            if victim:
                self.steal_target_hwnd, self.steal_target = victim
                self.steal_chase_time = 0.0
                self.say("Иду на дело!", 1200)

    def restore_all(self):
        for hole in self.holes:
            hole.close()
        self.holes.clear()
        for item in self.dropped_items:
            item.close()
        self.dropped_items.clear()
        if self.active_hole:
            self.active_hole.close()
            self.active_hole = None
        self.stolen_pixmap = None
        self.restore_windows()
        self.say("Ладно, всё вернул...", 2000)

    def bring_to_center(self):
        self.pout_timer = 0.0
        self.steal_target = None
        self.x_pos = float(self.screen_rect.center().x() - self.win_w // 2)
        self.y_pos = float(self.screen_rect.center().y() - self.win_h // 2)
        self.vx = 0.0
        self.vy = -5.0
        self.say("Я тут!", 1500)

    def update_physics(self):
        floor_y = self.screen_rect.bottom() - self.win_h
        right_x = self.screen_rect.right() - self.win_w
        left_x = self.screen_rect.left()
        top_y = self.screen_rect.top()

        if self.dragging:
            curr_mouse = QCursor.pos()
            new_pos = curr_mouse - self.drag_offset
            self.vx = (curr_mouse.x() - self.last_mouse_pos.x()) * 0.85
            self.vy = (curr_mouse.y() - self.last_mouse_pos.y()) * 0.85
            self.last_mouse_pos = curr_mouse

            self.x_pos = float(new_pos.x())
            self.y_pos = float(new_pos.y())
            self.state = "failed"
            self.move(int(self.x_pos), int(self.y_pos))
            return

        if self.pout_timer > 0:
            self.pout_timer -= 0.016
            if self.y_pos < floor_y:
                self.vy += self.cfg.gravity
                self.y_pos = min(float(floor_y), self.y_pos + self.vy)
            else:
                self.vy = 0.0
            self.vx = 0.0
            self.state = "wave" if int(self.pout_timer * 2) % 2 == 0 else "idle"
            self.move(int(self.x_pos), int(self.y_pos))
            return

        if self.steal_target is not None:
            self.steal_chase_time += 0.016
            target_switched = self.steal_target_hwnd and not self.platform.is_window_active(self.steal_target_hwnd)

            if self.steal_chase_time > 3.0 or target_switched:
                self.steal_target = None
                self.steal_target_hwnd = None
                self.steal_ui_rect = None
                self.steal_chase_time = 0.0
            else:
                dx = self.steal_target.x() - (self.x_pos + self.win_w / 2)
                dy = self.steal_target.y() - (self.y_pos + self.win_h / 2)
                dist = math.hypot(dx, dy)
                if dist < 55 or (self.y_pos <= top_y + 5 and abs(dx) < 55):
                    self.steal_chase_time = 0.0
                    self.trigger_steal()
                else:
                    self.vx = (dx / dist) * 12.0
                    self.vy = (dy / dist) * 12.0
        else:
            if self.stolen_hwnd is None:
                mouse_pos = QCursor.pos()
                center_x = self.x_pos + self.win_w / 2
                center_y = self.y_pos + self.win_h / 2
                dx = center_x - mouse_pos.x()
                dy = center_y - mouse_pos.y()
                dist = math.hypot(dx, dy)

                r_flee = self.cfg.flee_radius
                if 1 < dist < r_flee:
                    push = (r_flee - dist) / r_flee * 2.8
                    self.vx += (dx / dist) * push
                    if self.y_pos >= floor_y - 5:
                        self.vy = -9.0

            if self.y_pos < floor_y or self.vy < 0:
                grav = 0.25 if self.stolen_hwnd else self.cfg.gravity
                self.vy += grav

        self.x_pos += self.vx
        self.y_pos += self.vy

        if self.x_pos < left_x:
            self.x_pos = float(left_x)
            if abs(self.vx) > 18.0:
                if self.is_clone:
                    self.poof_disappear()
                    return
                self.restore_windows()
                self.say("Ай! Всё, возвращаю!", 2000)
            self.vx = -self.vx * self.cfg.bounce
        elif self.x_pos > right_x:
            self.x_pos = float(right_x)
            if abs(self.vx) > 18.0:
                if self.is_clone:
                    self.poof_disappear()
                    return
                self.restore_windows()
                self.say("Ай! Всё, возвращаю!", 2000)
            self.vx = -self.vx * self.cfg.bounce


        if self.y_pos < top_y:
            self.y_pos = float(top_y)
            self.vy = -self.vy * self.cfg.bounce
        elif self.y_pos >= floor_y:
            self.y_pos = float(floor_y)
            if abs(self.vy) > 3.5:
                self.vy = -self.vy * self.cfg.bounce
            else:
                self.vy = 0.0
                if self.stolen_hwnd is None:
                    self.vx *= self.cfg.friction

        limit = self.cfg.max_speed
        self.vx = max(-limit, min(limit, self.vx))
        self.vy = max(-limit, min(limit, self.vy))

        if self.stolen_hwnd is not None:
            raw_x = int(self.x_pos) + self.stolen_win_offset.x()
            raw_y = int(self.y_pos) + self.stolen_win_offset.y()
            if not self.platform.move_window_clamped(self.stolen_hwnd, raw_x, raw_y, self.screen_rect):
                self.stolen_hwnd = None

        self._sync_tick = (self._sync_tick + 1) % 5
        check_scroll = self._sync_tick == 0
        # Синхронизируем все плашки с окнами и скроллом на каждом кадре без моргания
        for hole in self.holes:
            hole.sync_with_owner(check_scroll=True)


        if self.y_pos < floor_y - 10 and self.stolen_hwnd is None:
            self.state = "jump"
        elif self.vx > 0.8:
            self.state = "run_right"
        elif self.vx < -0.8:
            self.state = "run_left"
        else:
            self.state = "idle"

        self.move(int(self.x_pos), int(self.y_pos))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        seq = self.frames.get(self.state, self.frames["idle"])
        pix = seq[self.frame_idx % len(seq)]

        pet_x = (self.win_w - pix.width()) // 2
        pet_y = self.win_h - pix.height()
        painter.drawPixmap(pet_x, pet_y, pix)

        if self.stolen_pixmap:
            offset_x = pet_x + pix.width() - 45 if self.vx >= 0 else pet_x - 10
            offset_y = pet_y + pix.height() // 2
            painter.drawPixmap(offset_x, offset_y, self.stolen_pixmap)

        if self.speech_text:
            bubble_rect = QRect(5, 2, self.win_w - 10, 26)
            painter.setBrush(QColor(255, 255, 255, 240))
            painter.setPen(QColor(40, 40, 45))
            painter.drawRoundedRect(bubble_rect, 8, 8)
            painter.drawText(bubble_rect, Qt.AlignmentFlag.AlignCenter, self.speech_text)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
            self.pout_timer = 0.0
            self.steal_target = None
            self.steal_target_hwnd = None
            self.stolen_hwnd = None
            if self.stolen_pixmap is not None:
                self.drop_stolen()
            self.restore_windows()
            self.say(random.choice(self.cfg.phrases_grab), 3000)
            self.drag_offset = event.position().toPoint()
            self.last_mouse_pos = QCursor.pos()
        elif event.button() == Qt.MouseButton.RightButton:
            self.force_steal()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.is_clone:
            self.shadow_clone()


    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            speed = math.hypot(self.vx, self.vy)
            if speed < 10.0:
                self.pout_timer = self.cfg.pout_duration_sec
                self.vx = 0.0
                self.say(self.cfg.phrase_pout, 3500)
            else:
                self.say(self.cfg.phrase_throw, 1500)

    def shadow_clone(self):
        """Теневое клонирование x2: каждый активный питомец создает копию с импульсом в сторону."""
        if self.is_clone:
            return

        # Очищаем список от уже лопнувших клонов перед клонированием
        self.clones = [c for c in self.clones if c.isVisible()]
        active_pets = [self] + self.clones

        if len(active_pets) >= self.cfg.max_pets:
            self.say(f"Чакра на нуле! Максимум {self.cfg.max_pets}!", 2000)
            return



        self.say("Теневое клонирование!", 1800)

        for pet in active_pets:
            clone = CodexChaosPet(self.cfg, is_clone=True)
            clone.x_pos = pet.x_pos
            clone.y_pos = pet.y_pos
            # Разлетаются в противоположные стороны с подскоком
            direction = random.choice([-1, 1])
            pet.vx = -direction * 11.0
            pet.vy = -11.0
            clone.vx = direction * 11.0
            clone.vy = -11.0

            clone.move(int(clone.x_pos), int(clone.y_pos))
            clone.show()
            clone.say("Пуф!", 1200)
            self._puffs.append(SmokePuff(QPoint(int(clone.x_pos + clone.win_w // 2), int(clone.y_pos + clone.win_h // 2))))
            self.clones.append(clone)

    def dispel_clones(self):
        """Развеивает всех теневых клонов и возвращает украденное ими."""
        for clone in self.clones:
            clone.restore_all()
            clone.close()
        self.clones.clear()
        self.say("Техника развеяна!", 1500)

    def poof_disappear(self):
        """Рассеивает клона в облачке дыма и возвращает украденное им."""
        center = QPoint(int(self.x_pos + self.win_w // 2), int(self.y_pos + self.win_h // 2))
        # Сохраняем ссылку на облачко в родительском окне или глобально, чтобы не удалилось при close()
        puff = SmokePuff(center)
        if not hasattr(QApplication.instance(), "_active_puffs"):
            QApplication.instance()._active_puffs = []
        QApplication.instance()._active_puffs.append(puff)

        self.phys_timer.stop()
        self.anim_timer.stop()
        self.ai_timer.stop()
        self.restore_all()
        self.close()


def run_pet(config: PetConfig | None = None):
    """Запускает главного питомца в цикле событий Qt."""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    pet = CodexChaosPet(config)
    pet.show()
    sys.exit(app.exec())
