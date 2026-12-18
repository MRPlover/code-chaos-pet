import argparse
from . import __version__
from .config import PetConfig
from .pet import run_pet


def main():
    parser = argparse.ArgumentParser(
        prog="codex-pet",
        description="Запуск интерактивного десктопного питомца Codex Chaos Pet",
    )
    parser.add_argument(
        "-v", "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--sprites",
        type=str,
        default=None,
        help="Путь к файлу spritesheet.webp/.png или папке с ними",
    )
    parser.add_argument(
        "--pets-dir",
        type=str,
        default=None,
        help="Папка для автопоиска питомцев (по умолчанию ~/.codex/pets)",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=0.65,
        help="Масштаб питомца на экране (по умолчанию 0.65)",
    )
    parser.add_argument(
        "--steal-chance",
        type=float,
        default=0.65,
        help="Вероятность пойти на кражу в цикле ИИ от 0.0 до 1.0 (по умолчанию 0.65)",
    )
    parser.add_argument(
        "--ui-ratio",
        type=float,
        default=0.90,
        help="Доля кражи элементов страницы против целых окон от 0.0 до 1.0 (по умолчанию 0.90)",
    )
    parser.add_argument(
        "--flee-radius",
        type=float,
        default=160.0,
        help="Радиус в пикселях, в котором питомец убегает от курсора (по умолчанию 160.0)",
    )
    parser.add_argument(
        "--gravity",
        type=float,
        default=0.85,
        help="Сила гравитации (по умолчанию 0.85)",
    )
    parser.add_argument(
        "--pout-time",
        type=float,
        default=5.0,
        help="Время обиды в секундах после спокойного перетаскивания (по умолчанию 5.0)",
    )

    args = parser.parse_args()

    cfg = PetConfig(
        spritesheet_path=args.sprites,
        scale=args.scale,
        steal_chance=max(0.0, min(1.0, args.steal_chance)),
        ui_element_ratio=max(0.0, min(1.0, args.ui_ratio)),
        flee_radius=max(0.0, args.flee_radius),
        gravity=args.gravity,
        pout_duration_sec=max(0.0, args.pout_time),
    )

    if args.pets_dir:
        cfg.pets_dir = args.pets_dir

    run_pet(cfg)


if __name__ == "__main__":
    main()
