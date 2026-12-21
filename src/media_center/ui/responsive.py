import re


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
