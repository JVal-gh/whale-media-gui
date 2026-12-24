"""Toolkit-agnostic on-screen keyboard layout, state, and 2D navigation backend."""

from __future__ import annotations

from dataclasses import dataclass

LETTER_ROWS = ("1234567890-", "qwertyuiop/", "asdfghjklñ:", "zxcvbnm,.?!")
SYMBOL_ROWS_PAGE_1 = ("@#$%&^~€£¥¢", "\\|_áéíóúñü", "ÁÉÍÓÚÑÜ+-*/", "()[]{}<>=")
SYMBOL_ROWS_PAGE_2 = ("1234567890-", "!¡?¿.,:;…/", "«»'`\"()[]{}", "<>+-=*/_%")


@dataclass(frozen=True)
class KeySpec:
    key: str
    display: str
    row: int
    col: int
    row_span: int
    col_span: int
    center_x: float
    kind: str  # "char" | "action" | "primary" | "space"


@dataclass(frozen=True)
class KeyEvent:
    kind: str  # "text" | "backspace" | "accept" | "cancel" | "state"
    text: str = ""
    rebuild: bool = False


def keyboard_rows(upper: bool = False, symbols: bool = False, symbol_page: int = 1) -> list[str]:
    """Return the 4 character rows for the active keyboard layer."""
    if symbols:
        return list(SYMBOL_ROWS_PAGE_1 if symbol_page == 1 else SYMBOL_ROWS_PAGE_2)
    rows = list(LETTER_ROWS)
    return [row.upper() for row in rows] if upper else rows


def keyboard_controls(symbols: bool = False, symbol_page: int = 1) -> list[tuple[str, int]]:
    """Return the bottom control row as (label, column_span) tuples."""
    if symbols:
        page_label = "Más" if symbol_page == 1 else "Anterior"
        return [("Letras", 4), (page_label, 4), ("Espacio", 14)]
    return [("Mayús", 4), ("Símbolos", 4), ("Espacio", 14)]


class KeyboardBackend:
    """Shared 25-column console keyboard layout and D-pad focus model."""

    def __init__(self) -> None:
        self.upper: bool = False
        self.symbols: bool = False
        self.symbol_page: int = 0
        self.row: int = 0
        self.column: int = 0
        self.specs: list[KeySpec] = []
        self.focus_rows: list[list[KeySpec]] = []
        self.rebuild()

    def reset(self) -> None:
        """Restore initial keyboard state and rebuild the grid."""
        self.upper = False
        self.symbols = False
        self.symbol_page = 0
        self.row = 0
        self.column = 0
        self.rebuild()

    def rebuild(self) -> None:
        """Recompute all key specs and 2D focus navigation rows."""
        specs: list[KeySpec] = []
        focus_rows: list[list[KeySpec]] = []

        lines = keyboard_rows(
            upper=self.upper,
            symbols=self.symbols,
            symbol_page=self.symbol_page or 1,
        )
        for r, labels in enumerate(lines):
            row_specs: list[KeySpec] = []
            for c, label in enumerate(labels):
                spec = KeySpec(
                    key=label,
                    display=label,
                    row=r,
                    col=c * 2,
                    row_span=1,
                    col_span=2,
                    center_x=c * 2 + 1,
                    kind="char",
                )
                specs.append(spec)
                row_specs.append(spec)
            focus_rows.append(row_specs)

        # Right action column spans the final 3 units (columns 22..24).
        back = KeySpec("Borrar", "⌫", 0, 22, 1, 3, 23.5, "action")
        cancel = KeySpec("Cancelar", "Cancelar", 1, 22, 2, 3, 23.5, "action")
        accept = KeySpec("Aceptar", "Aceptar", 3, 22, 2, 3, 23.5, "primary")
        specs.extend((back, cancel, accept))
        focus_rows[0].append(back)
        focus_rows[1].append(cancel)
        focus_rows[2].append(cancel)
        focus_rows[3].append(accept)

        bottom_row: list[KeySpec] = []
        col = 0
        for label, span in keyboard_controls(
            symbols=self.symbols,
            symbol_page=self.symbol_page or 1,
        ):
            spec = KeySpec(
                key=label,
                display=label,
                row=4,
                col=col,
                row_span=1,
                col_span=span,
                center_x=col + span / 2,
                kind="space" if label == "Espacio" else "char",
            )
            specs.append(spec)
            bottom_row.append(spec)
            col += span
        bottom_row.append(accept)
        focus_rows.append(bottom_row)

        self.specs = specs
        self.focus_rows = focus_rows
        self.row = max(0, min(self.row, len(self.focus_rows) - 1))
        self.column = max(0, min(self.column, len(self.focus_rows[self.row]) - 1))

    def focused_spec(self) -> KeySpec | None:
        if not self.focus_rows:
            return None
        row = self.focus_rows[self.row]
        if not row:
            return None
        return row[self.column]

    def move_focus(self, dx: int, dy: int) -> KeySpec | None:
        if not self.focus_rows:
            return None
        if dy:
            current_x = self.focus_rows[self.row][self.column].center_x
            self.row = max(0, min(len(self.focus_rows) - 1, self.row + (1 if dy > 0 else -1)))
            target_row = self.focus_rows[self.row]
            self.column = min(
                range(len(target_row)),
                key=lambda i: abs(target_row[i].center_x - current_x),
            )
        elif dx:
            target_row = self.focus_rows[self.row]
            self.column = max(0, min(len(target_row) - 1, self.column + (1 if dx > 0 else -1)))
        return self.focused_spec()

    def press_key(self, key: str) -> KeyEvent:
        if key == "Aceptar":
            return KeyEvent("accept")
        if key == "Cancelar":
            return KeyEvent("cancel")
        if key == "Borrar":
            return KeyEvent("backspace")
        if key == "Mayús":
            self.upper = not self.upper
            self.symbols = False
            self.symbol_page = 0
            self.rebuild()
            return KeyEvent("state", rebuild=True)
        if key in ("Símbolos", "Letras"):
            self.symbols = not self.symbols
            self.symbol_page = 1 if self.symbols else 0
            self.rebuild()
            return KeyEvent("state", rebuild=True)
        if key in ("Más", "Anterior"):
            self.symbol_page = 2 if key == "Más" else 1
            self.rebuild()
            return KeyEvent("state", rebuild=True)

        text = " " if key == "Espacio" else key
        if self.upper and not self.symbols:
            self.upper = False
            self.rebuild()
            return KeyEvent("text", text=text, rebuild=True)
        return KeyEvent("text", text=text, rebuild=False)

    def activate_focused(self) -> KeyEvent:
        spec = self.focused_spec()
        if spec is None:
            return KeyEvent("state")
        return self.press_key(spec.key)
