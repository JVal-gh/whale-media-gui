from functools import lru_cache
from pathlib import Path
from PySide6.QtGui import QIcon

ASSETS = Path(__file__).resolve().parents[1] / "assets"
BRANDS = {"brand:portainer": "Portainer", "brand:jellyfin": "Jellyfin",
          "brand:whale": "Whale Media GUI"}


@lru_cache(maxsize=8)
def brand_icon(key):
    if key not in BRANDS:
        return QIcon()
    if key == "brand:whale":
        return QIcon(str(ASSETS / "whale-emoji.png"))
    return QIcon(str(ASSETS / (BRANDS[key].lower() + "-light.png")))
