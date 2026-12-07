"""Entry point: ``python -m picgen``."""

from __future__ import annotations

import sys

from PyQt6.QtGui import QColor, QIcon, QPalette
from PyQt6.QtWidgets import QApplication

from .config import assets_dir, load_config
from .theme import STYLES
from .ui.main_window import MainWindow


def main() -> None:
    config = load_config()

    app = QApplication(sys.argv)
    app.setApplicationName("PicGen")
    app.setApplicationDisplayName("PicGen")

    icon_path = assets_dir() / "icon.png"
    if not icon_path.exists():
        icon_path = assets_dir() / "logo.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(STYLES["bg"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(STYLES["text"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(STYLES["panel"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(STYLES["text"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(STYLES["panel2"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(STYLES["text"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#34343f"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)

    window = MainWindow(config)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
