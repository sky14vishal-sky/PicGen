"""Dark theme with violet accents to match the PicGen lotus icon."""

STYLES = {
    "bg": "#0b0b0d",
    "panel": "#121216",
    "panel2": "#17171c",
    "border": "#2a2a32",
    "text": "#e7e7ea",
    "muted": "#8b8b96",
    "accent": "#a78bfa",
    "accent_hover": "#c4b5fd",
    "accent_press": "#8b5cf6",
    "ok": "#3fb950",
    "warn": "#d29922",
    "err": "#f85149",
}

INPUT_QSS = f"""
QLineEdit, QComboBox, QSpinBox, QTextEdit {{
    background-color: {STYLES['panel2']};
    color: {STYLES['text']};
    border: 1px solid {STYLES['border']};
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 12px;
    min-height: 28px;
    selection-background-color: #3a3a46;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTextEdit:focus {{
    border: 1px solid #5b4b8a;
}}
QComboBox {{
    padding: 2px 26px 2px 8px;
    min-height: 28px;
    color: {STYLES['text']};
    background-color: {STYLES['panel2']};
}}
QComboBox:editable {{
    background-color: {STYLES['panel2']};
    color: {STYLES['text']};
}}
QComboBox QLineEdit {{
    color: {STYLES['text']};
    background-color: transparent;
    border: none;
    padding: 0px;
    margin: 0px;
    min-height: 20px;
    font-size: 12px;
    selection-background-color: #3a3a46;
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid {STYLES['border']};
    background-color: transparent;
}}
QComboBox::down-arrow {{
    width: 9px;
    height: 9px;
}}
QComboBox QAbstractItemView, QComboBox QListView {{
    background-color: {STYLES['panel2']};
    color: {STYLES['text']};
    selection-background-color: #4a3d73;
    selection-color: {STYLES['text']};
    border: 1px solid {STYLES['border']};
    outline: none;
    padding: 2px;
}}
QComboBox QAbstractItemView::item, QComboBox QListView::item {{
    min-height: 22px;
    padding: 3px 8px;
    color: {STYLES['text']};
    background-color: transparent;
}}
QComboBox QAbstractItemView::item:selected, QComboBox QListView::item:selected {{
    background-color: #4a3d73;
    color: {STYLES['text']};
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 16px; }}
"""

SLIDER_QSS = f"""
QSlider::groove:horizontal {{ background: #2a2a32; height: 6px; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {STYLES['accent_press']}; border-radius: 3px; }}
QSlider::handle:horizontal {{
    background: {STYLES['accent']}; width: 16px; margin: -6px 0; border-radius: 8px;
}}
QSlider::handle:horizontal:hover {{ background: {STYLES['accent_hover']}; }}
"""

BTN_PRIMARY = f"""
QPushButton {{
    background-color: {STYLES['accent']}; color: #14091f;
    border: 1px solid {STYLES['accent']};
    border-radius: 9px; padding: 12px 20px; font-size: 14px; font-weight: 700;
}}
QPushButton:hover {{ background-color: {STYLES['accent_hover']}; }}
QPushButton:pressed {{ background-color: {STYLES['accent_press']}; }}
QPushButton:disabled {{ background-color: #3a3a44; color: #86868f; border-color: #3a3a44; }}
"""

BTN_SECONDARY = f"""
QPushButton {{
    background-color: {STYLES['panel2']}; color: {STYLES['text']};
    border: 1px solid {STYLES['border']};
    border-radius: 8px; padding: 7px 14px; font-size: 12px; font-weight: 600;
}}
QPushButton:hover {{ background-color: #202027; border-color: #3a3a46; }}
QPushButton:disabled {{ color: #6a6a74; }}
"""

GROUP_QSS = f"""
QGroupBox {{
    color: {STYLES['text']};
    font-weight: 700;
    border: 1px solid {STYLES['border']};
    border-radius: 10px;
    margin-top: 16px;
    padding-top: 8px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 4px;
}}
"""

CHECK_QSS = f"""
QCheckBox {{ color: {STYLES['text']}; font-size: 12px; spacing: 6px; }}
QCheckBox::indicator {{
    width: 15px; height: 15px; border-radius: 4px;
    border: 1px solid {STYLES['border']}; background: {STYLES['panel2']};
}}
QCheckBox::indicator:checked {{
    background: {STYLES['accent']}; border-color: {STYLES['accent']};
}}
"""


def stat_qss(color: str) -> str:
    return (
        f"QLabel {{ color: {color}; font-size: 12px; font-weight: 600; "
        f"padding: 6px 10px; background-color: {STYLES['panel']}; "
        f"border: 1px solid {STYLES['border']}; border-radius: 6px; }}"
    )
