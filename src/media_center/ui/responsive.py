from pathlib import Path
import re
import tomllib
from collections.abc import Mapping


def load_layout_config() -> dict:
    path = Path(__file__).with_name("layout.toml")
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def compute_scale(width: float, height: float, layout_config: Mapping | None = None) -> float:
    """Fit the 1080p design in logical pixels, with a readable 720p floor.

    The 0.75–2.0 range matches WhaleController's supported scale range.
    Use both axes so wider displays do not inflate vertical geometry.
    """
    base = (layout_config or {}).get("scale_base", {})
    base_width, base_height = base.get("width", 1920), base.get("height", 1080)
    if min(width, height, base_width, base_height) <= 0:
        raise ValueError("Viewport and scale base must be positive")
    return round(max(0.75, min(2.0, width / base_width, height / base_height)), 2)


def responsive_metrics(scale: float, layout_config: Mapping | None = None) -> dict:
    """Return integer logical-pixel metrics for the system shell and cards.

    Card typography and icon dimensions mirror qml/ThemeMetrics.qml. Keep
    ribbon stride unrounded in QML to avoid accumulating positional errors.
    """
    config = layout_config or {}
    scale = max(0.75, min(2.0, scale))

    def px(value: float, minimum: int = 1) -> int:
        return max(minimum, int(value * scale + 0.5))

    margins = config.get("margins", {})
    return {
        "scale_factor": scale,
        "margins": {key: px(margins.get(key, default), 0) for key, default in
                    zip(("left", "top", "right", "bottom"), (64, 44, 64, 34))},
        "outer_spacing": px(config.get("outer_spacing", 26), 0),
        "section_spacing": px(config.get("section_spacing", 22), 0),
        "card_spacing": px(config.get("card_spacing", 18), 0),
        "header_height": px(max(174, config.get("header_height", 114))),
        "header_button_width": px(60),
        "header_button_height": px(54),
        "clock_height": px(54),
        "header_spacing": px(12),
        "heading_spacing": px(5),
        "dropdown_spacing": px(6),
        "ribbon_height": px(330),
        "card_title_px": px(24, 16),
        "card_desc_px": px(15, 12),
        "icon_size": px(32),
        "icon_source_size": px(40),
    }


def scale_stylesheet(stylesheet: str, scale: float, *, menu_text: bool = False) -> str:
    """Scale pixel values from the interface's 1080p design baseline."""
    text_scale = scale * (1 + 0.1 * max(0, scale - 1)) if menu_text else scale
    return re.sub(
        r"(font-size:\s*)?(-?\d+(?:\.\d+)?)px",
        lambda match: (
            f"{match.group(1) or ''}"
            f"{round(float(match.group(2)) * (text_scale if match.group(1) else scale))}px"
        ),
        stylesheet,
    )
