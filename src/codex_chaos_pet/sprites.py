from pathlib import Path
from PIL import Image

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap, QImage, QPainter, QColor

from .config import PetConfig

ANIMATION_ROWS = {
    "idle": (0, 6),
    "run_right": (1, 8),
    "run_left": (2, 8),
    "wave": (3, 4),
    "jump": (4, 5),
    "failed": (5, 8),
}


def resolve_spritesheet(config: PetConfig) -> Path | None:
    """Находит путь к spritesheet по явному пути или в директории питомцев."""
    if config.spritesheet_path:
        explicit = Path(config.spritesheet_path).expanduser()
        if explicit.is_file():
            return explicit
        if explicit.is_dir():
            for ext in ("spritesheet.webp", "spritesheet.png"):
                found = list(explicit.rglob(ext))
                if found:
                    return found[0]

    pets_dir = Path(config.pets_dir).expanduser()
    if pets_dir.exists():
        for ext in ("spritesheet.webp", "spritesheet.png"):
            found = list(pets_dir.rglob(ext))
            if found:
                return found[0]
    return None


def load_frames(config: PetConfig, sheet_path: Path | None) -> dict[str, list[QPixmap]]:
    """Нарезает атлас анимаций или генерирует тестовый спрайт-заглушку."""
    frames: dict[str, list[QPixmap]] = {k: [] for k in ANIMATION_ROWS}
    target_w = int(config.cell_width * config.scale)
    target_h = int(config.cell_height * config.scale)

    if sheet_path and sheet_path.exists():
        img = Image.open(sheet_path).convert("RGBA")
        for state, (row, count) in ANIMATION_ROWS.items():
            for col in range(count):
                left = col * config.cell_width
                top = row * config.cell_height
                crop = img.crop((left, top, left + config.cell_width, top + config.cell_height))
                data = crop.tobytes("raw", "RGBA")
                qimg = QImage(data, config.cell_width, config.cell_height, QImage.Format.Format_RGBA8888)
                pix = QPixmap.fromImage(qimg).scaled(
                    target_w,
                    target_h,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                frames[state].append(pix)
        return frames

    # Запасной тестовый спрайт
    for state in ANIMATION_ROWS:
        pix = QPixmap(target_w, target_h)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor("#10a37f"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(20, 40, target_w - 40, target_h - 50, 20, 20)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(42, 65, 14, 14)
        p.drawEllipse(target_w - 56, 65, 14, 14)
        p.end()
        frames[state].append(pix)
    return frames
