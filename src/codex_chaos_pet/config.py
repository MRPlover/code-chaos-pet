from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class PetConfig:
    """Конфигурация питомца, путей к спрайтам, физики и поведения."""

    # Путь к конкретному файлу спрайтов или папке для поиска (None = автопоиск в ~/.codex/pets)
    spritesheet_path: str | Path | None = None
    pets_dir: str | Path = field(default_factory=lambda: Path.home() / ".codex" / "pets")

    # Параметры спрайт-листа Codex
    cell_width: int = 192
    cell_height: int = 208
    scale: float = 0.65

    # Физика
    gravity: float = 0.85
    bounce: float = 0.65
    friction: float = 0.92
    flee_radius: float = 160.0
    max_speed: float = 35.0

    # Поведение и кража элементов/окон
    ai_interval_ms: int = 3500
    steal_chance: float = 0.65           # Шанс пойти на кражу в цикле ИИ (0.0 - 1.0)
    ui_element_ratio: float = 0.90       # Доля краж элементов против целых окон (0.90 = 90% элементы, 10% окна)
    hold_element_ms: int = 3500          # Сколько мс питомец носит украденный элемент до броска на пол
    hold_window_ms: int = 3500           # Сколько мс питомец тащит целое окно
    restore_window_delay_ms: int = 4000  # Задержка перед возвратом сдвинутого окна
    pout_duration_sec: float = 5.0       # Сколько секунд питомец дуется после спокойного перетаскивания
    clone_chance: float = 0.03           # Шанс самостоятельного теневого клонирования (0.03 = 3%)
    max_pets: int = 8                    # Максимум питомцев на экране (оригинал + клоны)


    # Реплики
    phrases_grab: list[str] = field(
        default_factory=lambda: ["Эй! Отпусти!", "Не трогай!", "Убери руки!"]
    )
    phrases_mock: list[str] = field(
        default_factory=lambda: ["Хе-хе, не нажмёшь!", "А всё, моё!", "Не туда жмёшь!", "Хи-хи-хи!"]
    )
    phrase_pout: str = "Хмф! Я обиделся..."
    phrase_throw: str = "А-а-а-а!"
    phrase_steal_item: str = "Моё!"
    phrase_steal_window: str = "Тащу-у!"
    phrase_drop: str = "Надоело, бросаю!"
    phrase_restored_by_user: str = "Эй, это моё было!"
