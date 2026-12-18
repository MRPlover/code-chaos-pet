# codex-chaos-pet

[![PyPI version](https://img.shields.io/pypi/v/codex-chaos-pet.svg)](https://pypi.org/project/codex-chaos-pet/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Cross-platform interactive desktop pet with 2D physics, cursor evasion, and real-time UI element & window stealing for Python**, powered by `PyQt6` + `Win32 API` + `UI Automation`.

Designed as a lightweight, customizable overlay companion that runs on top of your desktop, reads official **OpenAI Codex Pet** spritesheets (`spritesheet.webp` / `.png`), reacts emotionally when grabbed or thrown, and interacts directly with active application windows and web page controls.

---

## Features

- **Native Codex Pet Spritesheet Support:**
  - Automatically discovers and slices standard `192×208` (8-column) spritesheets from `~/.codex/pets/` or any custom directory.
  - Built-in vector fallback mascot if no spritesheet is present.
- **2D Desktop Physics & Emotional Reactions:**
  - **Throwable with Momentum:** Grab the pet with the left mouse button and fling it across the screen with realistic gravity, wall/floor bounce, and velocity damping.
  - **Cursor Evasion:** Automatically detects approaching mouse cursors within `flee_radius` and jumps/runs away.
  - **Mood System:** Complains in speech bubbles when grabbed (`"Эй! Отпусти!"`), mocks you if you click a stolen button, and pouts (`pout_duration_sec`) when gently relocated.
- **Active Window & UI Element Stealing (Windows):**
  - **UI Control Extraction (`UI Automation`):** Locates real buttons, links, tabs, images, and desktop icons inside the foreground window, masks their original spot with background-matched click-blocking overlays (`ScreenHole`), and drops the stolen pieces onto the taskbar floor (`DroppedElement`) until you click them back.
  - **Foreground Window Dragging (`Win32`):** Temporarily un-maximizes and drags active windows within screen boundaries, smoothly restoring them when caught or thrown against a screen edge.
  - **Scroll & Focus Aware:** Overlays follow page scrolling and automatically hide when switching to another window.
- **System Tray Integration:** Quick actions to trigger a steal, restore all stolen items/windows, center the pet, or exit cleanly.

---

## Installation

```bash
pip install codex-chaos-pet
```

Or install locally from source:

```bash
git clone https://github.com/MRPlover/code-chaos-pet
cd code-chaos-pet
pip install -e .
```

*(Platform-specific dependencies `pywin32` and `uiautomation` are installed automatically on Windows; macOS and Linux run in cross-platform fallback mode).*

---

## Quick Start

### 1. Command Line (CLI)

Launch with auto-detected sprites from `~/.codex/pets/`:

```bash
codex-pet
```

Launch with a custom spritesheet path, scale, and steal probabilities:

```bash
codex-pet --sprites "D:/pets/custom_pet.webp" --scale 0.8 --steal-chance 0.75 --ui-ratio 0.9
```

### 2. Python API

```python
from codex_chaos_pet import PetConfig, run_pet

config = PetConfig(
    spritesheet_path="C:/Users/me/.codex/pets/my_pet/spritesheet.webp",
    scale=0.75,
    steal_chance=0.65,
    ui_element_ratio=0.90,
    phrases_grab=["Hey! Let go!", "Stop touching me!"],
    phrase_pout="Hmph! I'm mad now...",
)

run_pet(config)
```

---

## Controls

| Action | Behavior |
| :--- | :--- |
| **Hover cursor near pet** | Pet panics, jumps, and runs away from the cursor |
| **Left-click & drag** | Grabs the pet (immediately returns any dragged windows) |
| **Fling (fast release)** | Throws the pet across the screen; hitting side walls forces window restoration |
| **Gentle drop (slow release)** | Pet pouts in place and ignores the cursor for `pout_duration_sec` seconds |
| **Right-click on pet** | Forces the pet to immediately hunt for a UI element or active window |
| **Left-click on dropped item** | Restores the stolen UI element back to its original place on the page |
| **Tray Icon Menu** | Trigger steal, restore everything, teleport pet to center, or quit |

---

## API Reference

### `PetConfig(...)`
Configuration dataclass passed to `CodexChaosPet(config)` or `run_pet(config)`:

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `spritesheet_path` | `str \| Path \| None` | `None` | Explicit path to a `.webp`/`.png` spritesheet file or folder |
| `pets_dir` | `str \| Path` | `~/.codex/pets` | Fallback directory searched recursively for spritesheets |
| `cell_width` / `cell_height` | `int` | `192` / `208` | Frame dimensions in pixels inside the spritesheet grid |
| `scale` | `float` | `0.65` | Visual scale multiplier for the pet on screen |
| `gravity` | `float` | `0.85` | Downward acceleration per physics tick (`16 ms`) |
| `bounce` | `float` | `0.65` | Velocity retention factor on screen edge collisions (`0.0` – `1.0`) |
| `flee_radius` | `float` | `160.0` | Distance in pixels at which the pet runs away from the mouse cursor |
| `steal_chance` | `float` | `0.65` | Probability of initiating a steal during each AI decision cycle |
| `ui_element_ratio` | `float` | `0.90` | Ratio of UI element steals vs. full window drags (`0.0` – `1.0`) |
| `hold_element_ms` | `int` | `3500` | Duration in milliseconds the pet carries a stolen UI element before dropping it |
| `pout_duration_sec` | `float` | `5.0` | Duration in seconds the pet stays sulking after a gentle drop |

### `run_pet(config: PetConfig | None = None) -> None`
Initializes the `QApplication` event loop, spawns the `CodexChaosPet` overlay window and tray icon, and starts the simulation.

---

## License

MIT License
