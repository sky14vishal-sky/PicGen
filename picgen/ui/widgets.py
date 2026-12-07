"""Small reusable widgets."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
)

from ..theme import STYLES


class ImageDropLabel(QLabel):
    """A label that accepts image drops and opens a picker when clicked."""

    imageSelected = pyqtSignal(str)
    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(132)
        self.setWordWrap(True)

    def dragEnterEvent(self, event):  # noqa: N802 (Qt naming)
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path:
                event.acceptProposedAction()
                self.imageSelected.emit(path)
                return

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class ActivityPanel(QFrame):
    """Collapsible activity log with a small pulsing status dot.

    Collapsed it is one compact row, so the prompt and result get the room.
    Expanding shows the engine log and keeps it scrollable.
    """

    expandedChanged = pyqtSignal(bool)

    COLLAPSED_HEIGHT = 36
    EXPANDED_HEIGHT = 190

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ActivityPanel")
        self._busy = False
        self._pulse_on = True
        self._expanded = False

        self.setStyleSheet(
            f"QFrame#ActivityPanel {{ background-color: {STYLES['panel']}; "
            f"border: 1px solid {STYLES['border']}; border-radius: 10px; }}"
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 0, 10, 8)
        outer.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)

        self.toggle = QToolButton()
        self.toggle.setCheckable(True)
        self.toggle.setChecked(False)
        self.toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.toggle.setText("Activity")
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.setStyleSheet(
            f"QToolButton {{ color: {STYLES['text']}; background: transparent; "
            f"border: none; font-size: 12px; font-weight: 700; padding: 4px 0; }}"
        )
        self.toggle.clicked.connect(self._on_toggle)
        header.addWidget(self.toggle)

        self.dot = QLabel("●")
        self.dot.setFixedWidth(14)
        self.dot.setStyleSheet(
            f"color: {STYLES['accent']}; font-size: 11px; border: none;"
        )
        self.dot.setToolTip("PicGen is working" if self._busy else "PicGen is idle")
        header.addWidget(self.dot)

        self.hint = QLabel("click to open")
        self.hint.setStyleSheet(
            f"color: {STYLES['muted']}; font-size: 10px; border: none;"
        )
        header.addWidget(self.hint)
        header.addStretch(1)
        outer.addLayout(header)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setFixedHeight(self.EXPANDED_HEIGHT - 54)
        self.log.setStyleSheet(
            f"QTextEdit {{ background-color: {STYLES['panel2']}; "
            f"color: {STYLES['muted']}; border: 1px solid {STYLES['border']}; "
            f"border-radius: 7px; padding: 6px; font-size: 10px; }}"
        )
        self.log.hide()
        outer.addWidget(self.log)

        self._timer = QTimer(self)
        self._timer.setInterval(650)
        self._timer.timeout.connect(self._pulse)
        self._timer.start()

        self.setFixedHeight(self.COLLAPSED_HEIGHT)

    # ------------------------------------------------------------------
    # Expand / collapse
    # ------------------------------------------------------------------
    @property
    def expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool) -> None:
        expanded = bool(expanded)
        if expanded == self._expanded:
            return
        self._expanded = expanded
        self.toggle.setChecked(expanded)
        self.toggle.setArrowType(
            Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
        )
        self.log.setVisible(expanded)
        self.hint.setText("click to close" if expanded else "click to open")
        self.setFixedHeight(
            self.EXPANDED_HEIGHT if expanded else self.COLLAPSED_HEIGHT
        )
        self.expandedChanged.emit(expanded)

    def _on_toggle(self) -> None:
        self.set_expanded(self.toggle.isChecked())

    # ------------------------------------------------------------------
    # Status dot
    # ------------------------------------------------------------------
    def set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        self._timer.setInterval(300 if busy else 650)
        color = STYLES["ok"] if busy else STYLES["accent"]
        self.dot.setStyleSheet(
            f"color: {color}; font-size: 11px; border: none;"
        )
        self.dot.setToolTip("PicGen is working" if busy else "PicGen is idle")

    def _pulse(self) -> None:
        self._pulse_on = not self._pulse_on
        base = STYLES["ok"] if self._busy else STYLES["accent"]
        dim = "#3f6b45" if self._busy else "#4b3f6b"
        self.dot.setStyleSheet(
            f"color: {base if self._pulse_on else dim}; "
            f"font-size: 11px; border: none;"
        )

    def set_text_font(self, font) -> None:
        self.log.setFont(font)
