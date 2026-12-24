"""Embedded dialogs and panels extracted from main_window.py."""

from .power_confirmation import PowerConfirmationDialog
from .resync_panel import ResyncPanel
from .theme_options import ColorSwatch, ThemeOptionsDialog
from .tile_dialogs import FileExplorerDialog, TileManagerDialog

__all__ = (
    "ColorSwatch",
    "FileExplorerDialog",
    "PowerConfirmationDialog",
    "ResyncPanel",
    "ThemeOptionsDialog",
    "TileManagerDialog",
)
