"""PicGen main window.

The window only talks to ``Engine``.  The reference image, prompt skills,
retry loop and history strip live here so the app can be used as a fast
"generate -> look -> re-prompt / edit -> generate again" loop.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QBuffer, QIODevice, QSize, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QDesktopServices,
    QFont,
    QIcon,
    QImage,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..config import (
    CONFIG_PATH,
    assets_dir,
    outputs_dir,
    save_ui_prefs,
    skills_dirs,
)
from ..engines import create_engine
from ..engines.base import GenerateRequest
from ..help_content import help_file, help_text
from ..imaging import upscale_dims
from ..prompt_skills import compose, load_skills
from ..theme import (
    BTN_PRIMARY,
    BTN_SECONDARY,
    CHECK_QSS,
    GROUP_QSS,
    INPUT_QSS,
    SLIDER_QSS,
    STYLES,
    stat_qss,
)
from .settings_dialog import SettingsDialog
from .widgets import ActivityPanel, ImageDropLabel

SIZES = [
    ("512 x 512 (fast)", 512, 512),
    ("768 x 768", 768, 768),
    ("1024 x 1024 (native)", 1024, 1024),
    ("1024 x 768 (landscape)", 1024, 768),
    ("768 x 1024 (portrait)", 768, 1024),
]

MAX_HISTORY = 8
MAX_SIDE = 1024
SIZE_MULTIPLE = 16
MAX_UPSCALE_SIDE = 4096
MAX_DETAIL_SIDE = 1024
DETAIL_STRENGTH = 0.30


def fit_size(width: int, height: int) -> tuple[int, int]:
    """Fit inside MAX_SIDE while keeping the aspect and 16-pixel alignment."""
    scale = min(1.0, MAX_SIDE / max(width, height))
    width = max(1, round(width * scale))
    height = max(1, round(height * scale))

    def snap(value: int) -> int:
        return max(256, int(round(value / SIZE_MULTIPLE)) * SIZE_MULTIPLE)

    return snap(width), snap(height)


def qimage_to_png(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    data = bytes(buffer.data())
    buffer.close()
    return data


class GenerateWorker(QThread):
    progress = pyqtSignal(str, int, int)
    log_line = pyqtSignal(str)
    finished_ok = pyqtSignal(bytes)
    failed = pyqtSignal(str)

    def __init__(self, engine, request: GenerateRequest):
        super().__init__()
        self.engine = engine
        self.request = request
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True
        try:
            self.engine.cancel()
        except Exception:
            pass

    def run(self) -> None:
        try:
            data = self.engine.generate(
                self.request,
                on_progress=lambda stage, done, total: self.progress.emit(
                    stage, done, total
                ),
                should_cancel=lambda: self._cancelled,
                log=lambda message: self.log_line.emit(message),
            )
            if self._cancelled:
                self.failed.emit("Cancelled.")
            else:
                self.finished_ok.emit(data)
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self, config: dict):
        super().__init__()
        self.config = config
        engine_key = config.get("engine", "sdcpp")
        self.engine_spec = config["engines"][engine_key]
        self.engine = create_engine(self.engine_spec)
        self.skills = load_skills(skills_dirs(config))

        self.worker: GenerateWorker | None = None
        self.current_png: bytes | None = None
        self.current_image: QImage | None = None
        self.history: list[tuple[bytes, QImage]] = []

        self.ref_image: QImage | None = None
        self.ref_label = ""
        self.original_ref_image: QImage | None = None
        self.original_ref_label = ""

        self._last_status_detail = ""
        self._detail_target: tuple[int, int] | None = None
        self._detail_source: tuple[int, int] | None = None
        self._build_ui()
        self._build_menus()
        self._load_prefs()
        self._update_final_prompt()
        QTimer.singleShot(80, self.refresh_status)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.setWindowTitle("PicGen")
        self.setMinimumSize(1080, 920)
        self.resize(1280, 980)

        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(10)

        outer.addLayout(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(self._build_left_panel(), 0)
        body.addLayout(self._build_right_panel(), 1)
        outer.addLayout(body, 1)

        shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        shortcut.activated.connect(self.generate)

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()
        header.setSpacing(10)

        logo_path = assets_dir() / "icon.png"
        if not logo_path.exists():
            logo_path = assets_dir() / "logo.png"
        if logo_path.exists():
            logo = QLabel()
            pixmap = QPixmap(str(logo_path)).scaled(
                44,
                44,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            logo.setPixmap(pixmap)
            header.addWidget(logo)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel("PicGen")
        title.setStyleSheet(
            f"color: {STYLES['text']}; font-size: 22px; font-weight: 800;"
        )
        subtitle = QLabel("local · offline · reference images · quickly retry")
        subtitle.setStyleSheet(f"color: {STYLES['muted']}; font-size: 12px;")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch()

        self.btn_settings = QPushButton()
        settings_icon = assets_dir() / "settings.png"
        if settings_icon.exists():
            self.btn_settings.setIcon(QIcon(str(settings_icon)))
            self.btn_settings.setIconSize(QSize(22, 22))
        else:
            self.btn_settings.setText("⚙")
        self.btn_settings.setFixedSize(38, 38)
        self.btn_settings.setStyleSheet(BTN_SECONDARY)
        self.btn_settings.setToolTip(
            "Settings · engine folder, local models, folders (Cmd+,)"
        )
        self.btn_settings.clicked.connect(self.open_settings)
        header.addWidget(self.btn_settings)

        self.status_label = QLabel("checking…")
        self.status_label.setStyleSheet(stat_qss(STYLES["muted"]))
        header.addWidget(self.status_label)
        return header

    def _build_left_panel(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(430)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # -- reference -------------------------------------------------
        ref_group = QGroupBox("Reference image")
        ref_group.setStyleSheet(GROUP_QSS)
        ref_layout = QVBoxLayout(ref_group)
        ref_layout.setSpacing(8)

        self.drop = ImageDropLabel()
        self.drop.setText(
            "Drop an image here, or click to choose\n\n"
            "Optional. With a reference, PicGen edits it.\n"
            "Without one, it generates from text."
        )
        self.drop.setFixedHeight(136)
        self.drop.setStyleSheet(
            f"QLabel {{ background-color: {STYLES['panel']}; "
            f"border: 1px dashed {STYLES['border']}; border-radius: 10px; "
            f"color: {STYLES['muted']}; font-size: 12px; }}"
        )
        self.drop.imageSelected.connect(self.set_reference_from_file)
        self.drop.clicked.connect(self.choose_reference)
        ref_layout.addWidget(self.drop)

        ref_buttons = QHBoxLayout()
        ref_buttons.setSpacing(6)
        self.btn_choose = QPushButton("Choose…")
        self.btn_choose.setStyleSheet(BTN_SECONDARY)
        self.btn_choose.clicked.connect(self.choose_reference)
        ref_buttons.addWidget(self.btn_choose)

        self.btn_clear_ref = QPushButton("Clear")
        self.btn_clear_ref.setStyleSheet(BTN_SECONDARY)
        self.btn_clear_ref.clicked.connect(self.clear_reference)
        ref_buttons.addWidget(self.btn_clear_ref)

        self.btn_restore_ref = QPushButton("Original")
        self.btn_restore_ref.setStyleSheet(BTN_SECONDARY)
        self.btn_restore_ref.setToolTip("Restore the reference image you first chose")
        self.btn_restore_ref.setEnabled(False)
        self.btn_restore_ref.clicked.connect(self.restore_original_reference)
        ref_buttons.addWidget(self.btn_restore_ref)
        ref_layout.addLayout(ref_buttons)

        self.ref_info = QLabel("No reference — text-to-image")
        self.ref_info.setStyleSheet(
            f"color: {STYLES['muted']}; font-size: 11px;"
        )
        self.ref_info.setWordWrap(True)
        ref_layout.addWidget(self.ref_info)

        layout.addWidget(ref_group)

        # -- settings --------------------------------------------------
        settings = QGroupBox("Settings")
        settings.setStyleSheet(GROUP_QSS)
        settings_layout = QVBoxLayout(settings)
        settings_layout.setSpacing(8)

        row_one = QHBoxLayout()
        row_one.setSpacing(14)

        self.steps = QSlider(Qt.Orientation.Horizontal)
        self.steps.setRange(1, 30)
        self.steps.setValue(9)
        self.steps.setStyleSheet(SLIDER_QSS)
        self.steps_label = QLabel("Steps: 9")
        self.steps_label.setStyleSheet(
            f"color: {STYLES['text']}; font-size: 12px;"
        )
        self.steps.valueChanged.connect(
            lambda value: self.steps_label.setText(f"Steps: {value}")
        )
        row_one.addWidget(self._labeled_widget(self.steps_label, self.steps), 1)

        self.cfg = QSlider(Qt.Orientation.Horizontal)
        self.cfg.setRange(5, 100)
        self.cfg.setValue(10)
        self.cfg.setStyleSheet(SLIDER_QSS)
        self.cfg_label = QLabel("CFG: 1.0")
        self.cfg_label.setStyleSheet(
            f"color: {STYLES['text']}; font-size: 12px;"
        )
        self.cfg.valueChanged.connect(
            lambda value: self.cfg_label.setText(f"CFG: {value / 10:.1f}")
        )
        row_one.addWidget(self._labeled_widget(self.cfg_label, self.cfg), 1)
        settings_layout.addLayout(row_one)

        row_two = QHBoxLayout()
        row_two.setSpacing(14)

        self.size = QComboBox()
        for label, _, _ in SIZES:
            self.size.addItem(label)
        self.size.setCurrentIndex(0)
        self.size.setStyleSheet(INPUT_QSS)
        row_two.addWidget(self._labeled("Size", self.size), 3)

        self.seed = QSpinBox()
        self.seed.setRange(-1, 2_147_483_647)
        self.seed.setValue(-1)
        self.seed.setSpecialValueText("random")
        self.seed.setStyleSheet(INPUT_QSS)
        self.seed.setToolTip("-1 = fresh random seed on every run")
        row_two.addWidget(self._labeled("Seed", self.seed), 2)
        settings_layout.addLayout(row_two)

        self.strength = QSlider(Qt.Orientation.Horizontal)
        self.strength.setRange(10, 95)
        self.strength.setValue(60)
        self.strength.setStyleSheet(SLIDER_QSS)
        self.strength.setEnabled(False)
        self.strength.setToolTip(
            "How much the reference is changed.\n"
            "Low = subtle edit, high = big restyle."
        )
        self.strength_label = QLabel("Reference strength: 0.60")
        self.strength_label.setStyleSheet(
            f"color: {STYLES['text']}; font-size: 12px;"
        )
        self.strength.valueChanged.connect(
            lambda value: self.strength_label.setText(
                f"Reference strength: {value / 100:.2f}"
            )
        )
        settings_layout.addWidget(
            self._labeled_widget(self.strength_label, self.strength)
        )
        layout.addWidget(settings)

        # -- activity (collapsible, below Settings) --------------------
        self.activity = ActivityPanel()
        self.log = self.activity.log
        self.activity.set_text_font(QFont("Menlo", 10))
        layout.addWidget(self.activity)

        # -- actions ---------------------------------------------------
        actions = QHBoxLayout()
        actions.setSpacing(8)

        self.btn_generate = QPushButton("Generate")
        self.btn_generate.setStyleSheet(BTN_PRIMARY)
        self.btn_generate.clicked.connect(self.generate)
        actions.addWidget(self.btn_generate, 3)

        self.btn_retry = QPushButton("Retry · new seed")
        self.btn_retry.setStyleSheet(BTN_SECONDARY)
        self.btn_retry.setToolTip("Generate again with the same prompt and a new seed")
        self.btn_retry.clicked.connect(self.retry)
        actions.addWidget(self.btn_retry, 2)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setStyleSheet(BTN_SECONDARY)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel)
        actions.addWidget(self.btn_cancel, 1)
        layout.addLayout(actions)

        actions_two = QHBoxLayout()
        actions_two.setSpacing(8)

        self.btn_save = QPushButton("Save as…")
        self.btn_save.setStyleSheet(BTN_SECONDARY)
        self.btn_save.setEnabled(False)
        self.btn_save.clicked.connect(self.save_image)
        actions_two.addWidget(self.btn_save, 1)

        self.btn_open = QPushButton("Open outputs")
        self.btn_open.setStyleSheet(BTN_SECONDARY)
        self.btn_open.clicked.connect(self.open_outputs)
        actions_two.addWidget(self.btn_open, 1)

        self.btn_upscale = QPushButton("Upscale")
        self.btn_upscale.setStyleSheet(BTN_SECONDARY)
        self.btn_upscale.setEnabled(False)
        self.btn_upscale.setToolTip(
            "Make a bigger file for a project.\n"
            "Fast = instant Lanczos. Detail = extra engine pass (slow)."
        )
        upscale_menu = QMenu(self)
        action_x2 = upscale_menu.addAction("×2 fast (Lanczos)")
        action_x2.triggered.connect(lambda: self.upscale(2))
        action_x4 = upscale_menu.addAction("×4 fast (Lanczos)")
        action_x4.triggered.connect(lambda: self.upscale(4))
        upscale_menu.addSeparator()
        action_detail = upscale_menu.addAction("×2 + detail (slow engine pass)")
        action_detail.setToolTip(
            "Lanczos to 1024 px, a low-strength img2img pass for detail, "
            "then Lanczos to the final size. Only for images below 1024 px."
        )
        action_detail.triggered.connect(lambda: self.upscale(2, detail=True))
        self.btn_upscale.setMenu(upscale_menu)
        actions_two.addWidget(self.btn_upscale, 1)
        layout.addLayout(actions_two)

        layout.addStretch(1)
        return panel

    def _build_right_panel(self) -> QVBoxLayout:
        right = QVBoxLayout()
        right.setSpacing(10)

        preview_group = QGroupBox("Result")
        preview_group.setStyleSheet(GROUP_QSS)
        preview_layout = QVBoxLayout(preview_group)
        preview_layout.setSpacing(8)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)

        self.btn_use_ref = QPushButton("Edit this as reference")
        self.btn_use_ref.setStyleSheet(BTN_SECONDARY)
        self.btn_use_ref.setEnabled(False)
        self.btn_use_ref.setToolTip(
            "Use the shown result as the next reference image.\n"
            "Change the prompt and generate to keep editing."
        )
        self.btn_use_ref.clicked.connect(self.use_preview_as_reference)
        toolbar.addWidget(self.btn_use_ref)

        toolbar.addStretch(1)
        self.mode_label = QLabel("text-to-image")
        self.mode_label.setStyleSheet(
            f"color: {STYLES['muted']}; font-size: 11px; font-weight: 700;"
        )
        toolbar.addWidget(self.mode_label)
        preview_layout.addLayout(toolbar)

        self.preview = QLabel("Your image will appear here")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(540, 340)
        self.preview.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.preview.setStyleSheet(
            f"QLabel {{ background-color: {STYLES['panel']}; "
            f"border: 1px dashed {STYLES['border']}; border-radius: 10px; "
            f"color: {STYLES['muted']}; font-size: 13px; }}"
        )
        preview_layout.addWidget(self.preview, 1)

        history_label = QLabel("Attempts (click to review)")
        history_label.setStyleSheet(
            f"color: {STYLES['muted']}; font-size: 11px; font-weight: 600;"
        )
        preview_layout.addWidget(history_label)

        history_holder = QWidget()
        history_holder.setFixedHeight(68)
        self.history_layout = QHBoxLayout(history_holder)
        self.history_layout.setContentsMargins(0, 0, 0, 0)
        self.history_layout.setSpacing(6)
        self.history_layout.addStretch(1)
        preview_layout.addWidget(history_holder)

        right.addWidget(preview_group, 3)
        right.addWidget(self._build_prompt_group(), 2)

        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFormat("idle")
        self.progress.setStyleSheet(
            f"QProgressBar {{ background-color: {STYLES['panel']}; "
            f"border: 1px solid {STYLES['border']}; border-radius: 7px; "
            f"height: 18px; text-align: center; color: {STYLES['text']}; "
            f"font-size: 11px; }} "
            f"QProgressBar::chunk {{ background-color: {STYLES['accent_press']}; "
            f"border-radius: 6px; }}"
        )
        right.addWidget(self.progress)
        return right

    def _build_prompt_group(self) -> QGroupBox:
        prompt_group = QGroupBox("Prompt")
        prompt_group.setStyleSheet(GROUP_QSS)
        prompt_layout = QVBoxLayout(prompt_group)
        prompt_layout.setSpacing(8)

        self.prompt = QTextEdit()
        self.prompt.setPlaceholderText(
            "What should PicGen make or change?\n"
            "Write as much detail as you like — Ctrl/Cmd+Enter generates."
        )
        self.prompt.setPlainText(
            "a cozy cabin in a snowy forest at dusk, warm window light"
        )
        self.prompt.setMinimumHeight(190)
        self.prompt.setTabChangesFocus(True)
        self.prompt.setStyleSheet(INPUT_QSS)
        prompt_layout.addWidget(self._labeled("Prompt", self.prompt), 1)

        neg_row = QHBoxLayout()
        neg_row.setSpacing(6)
        self.negative = QLineEdit()
        self.negative.setPlaceholderText("low quality, worst quality, blurry")
        self.negative.setText("low quality, worst quality, blurry")
        self.negative.setStyleSheet(INPUT_QSS)
        neg_row.addWidget(self.negative, 1)

        self.negative_history = QComboBox()
        self.negative_history.setStyleSheet(INPUT_QSS)
        self.negative_history.setFixedWidth(44)
        self.negative_history.setToolTip("Recent negative prompts")
        self.negative_history.addItem("▾")
        self.negative_history.currentTextChanged.connect(self._pick_negative_history)
        neg_row.addWidget(self.negative_history)
        prompt_layout.addWidget(self._labeled("Negative prompt", self._wrap_row(neg_row)))

        skill_row = QHBoxLayout()
        skill_row.setSpacing(8)
        self.skill_combo = QComboBox()
        self.skill_combo.addItem("None", None)
        for skill in self.skills:
            self.skill_combo.addItem(skill.name, skill.id)
            if skill.description:
                index = self.skill_combo.count() - 1
                self.skill_combo.setItemData(
                    index, skill.description, Qt.ItemDataRole.ToolTipRole
                )
        self.skill_combo.setStyleSheet(INPUT_QSS)
        self.skill_combo.currentIndexChanged.connect(self._update_final_prompt)
        skill_row.addWidget(self._labeled("Prompt skill", self.skill_combo), 1)

        self.apply_skill = QCheckBox("Apply skill")
        self.apply_skill.setStyleSheet(CHECK_QSS)
        self.apply_skill.setToolTip(
            "Off = send your prompt exactly as typed.\n"
            "Turn this off if the skill changes the image in a way you don't want."
        )
        self.apply_skill.toggled.connect(self._update_final_prompt)
        skill_row.addWidget(self.apply_skill)
        prompt_layout.addLayout(skill_row)

        self.final_label = QLabel()
        self.final_label.setWordWrap(True)
        self.final_label.setMaximumHeight(56)
        self.final_label.setStyleSheet(
            f"color: {STYLES['muted']}; font-size: 11px;"
        )
        prompt_layout.addWidget(self.final_label)

        self.prompt.textChanged.connect(self._update_final_prompt)
        self.negative.textChanged.connect(self._update_final_prompt)
        return prompt_group

    # ------------------------------------------------------------------
    # Menus
    # ------------------------------------------------------------------
    def _build_menus(self) -> None:
        menubar = self.menuBar()

        # File
        file_menu = menubar.addMenu("&File")
        choose = file_menu.addAction("Choose reference…")
        choose.triggered.connect(self.choose_reference)
        clear = file_menu.addAction("Clear reference")
        clear.triggered.connect(self.clear_reference)
        file_menu.addSeparator()
        save = file_menu.addAction("Save as…")
        save.setShortcut(QKeySequence.StandardKey.SaveAs)
        save.triggered.connect(self.save_image)
        open_outputs = file_menu.addAction("Open outputs folder")
        open_outputs.triggered.connect(self.open_outputs)
        file_menu.addSeparator()
        quit_action = file_menu.addAction("Quit PicGen")
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.setMenuRole(QAction.MenuRole.QuitRole)
        quit_action.triggered.connect(self.close)

        # Edit
        edit_menu = menubar.addMenu("&Edit")
        for label, command, shortcut in (
            ("Undo", "undo", QKeySequence.StandardKey.Undo),
            ("Redo", "redo", QKeySequence.StandardKey.Redo),
            (None, None, None),
            ("Cut", "cut", QKeySequence.StandardKey.Cut),
            ("Copy", "copy", QKeySequence.StandardKey.Copy),
            ("Paste", "paste", QKeySequence.StandardKey.Paste),
            ("Select all", "selectAll", QKeySequence.StandardKey.SelectAll),
        ):
            if label is None:
                edit_menu.addSeparator()
                continue
            action = edit_menu.addAction(label)
            action.setShortcut(shortcut)
            action.triggered.connect(
                lambda _checked=False, name=command: self._edit_command(name)
            )

        # View
        view_menu = menubar.addMenu("&View")
        self.action_log = view_menu.addAction("Show activity log")
        self.action_log.setCheckable(True)
        self.action_log.setChecked(False)
        self.action_log.toggled.connect(self.activity.set_expanded)
        self.activity.expandedChanged.connect(self.action_log.setChecked)
        view_menu.addSeparator()
        reset_size = view_menu.addAction("Reset window size")
        reset_size.triggered.connect(lambda: self.resize(1280, 980))
        full_screen = view_menu.addAction("Toggle full screen")
        full_screen.setShortcut(QKeySequence("Ctrl+Meta+F"))
        full_screen.triggered.connect(self._toggle_full_screen)

        # Window
        window_menu = menubar.addMenu("&Window")
        minimize = window_menu.addAction("Minimise")
        minimize.setShortcut(QKeySequence("Ctrl+M"))
        minimize.triggered.connect(self.showMinimized)
        zoom = window_menu.addAction("Zoom")
        zoom.triggered.connect(self._toggle_zoom)
        window_menu.addSeparator()
        front = window_menu.addAction("Bring PicGen to front")
        front.triggered.connect(self._bring_to_front)

        # Help
        help_menu = menubar.addMenu("&Help")
        help_action = help_menu.addAction("PicGen help")
        help_action.setShortcut(QKeySequence.StandardKey.HelpContents)
        help_action.triggered.connect(self.show_help)
        help_file_action = help_menu.addAction("Open help file")
        help_file_action.triggered.connect(self.open_help_file)
        help_menu.addSeparator()
        config_action = help_menu.addAction("Open config folder")
        config_action.triggered.connect(self.open_config_folder)
        log_action = help_menu.addAction("Open engine log")
        log_action.triggered.connect(self.open_engine_log)
        help_menu.addSeparator()
        about_action = help_menu.addAction("About PicGen")
        about_action.setMenuRole(QAction.MenuRole.AboutRole)
        about_action.triggered.connect(self.show_about)
        settings_action = help_menu.addAction("Settings…")
        settings_action.setShortcut(QKeySequence("Ctrl+,"))
        settings_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        settings_action.triggered.connect(self.open_settings)

    def _edit_command(self, command: str) -> None:
        widget = QApplication.focusWidget()
        while widget is not None and not hasattr(widget, command):
            widget = widget.parentWidget()
        if widget is not None:
            getattr(widget, command)()

    def _toggle_full_screen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _toggle_zoom(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------------
    # Settings / help
    # ------------------------------------------------------------------
    def open_settings(self) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.information(
                self,
                "Generation running",
                "Wait for the current image to finish (or cancel it) "
                "before changing the engine or models.",
            )
            return
        dialog = SettingsDialog(self, self.config, self.engine)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if dialog.saved_config is None:
            return
        self._apply_settings(dialog.saved_config, dialog.restart_requested)

    def _apply_settings(self, config: dict, restart: bool) -> None:
        self.config = config
        engine_key = self.config.get("engine", "sdcpp")
        self.engine_spec = self.config["engines"][engine_key]
        self.engine = create_engine(self.engine_spec)
        self._reload_skills()
        self._log("Settings saved to ~/.config/picgen/config.json")
        if restart:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            self._set_status("restarting engine…", STYLES["warn"])
            QApplication.processEvents()
            try:
                self.engine.restart(log=self._log)
                self._log("Engine restarted with the new settings.")
            except Exception as exc:
                QMessageBox.warning(self, "Engine restart failed", str(exc))
            finally:
                QApplication.restoreOverrideCursor()
        self.refresh_status()

    def _reload_skills(self) -> None:
        current = self.skill_combo.currentData()
        self.skills = load_skills(skills_dirs(self.config))
        self.skill_combo.blockSignals(True)
        self.skill_combo.clear()
        self.skill_combo.addItem("None", None)
        for skill in self.skills:
            self.skill_combo.addItem(skill.name, skill.id)
            if skill.description:
                index = self.skill_combo.count() - 1
                self.skill_combo.setItemData(
                    index, skill.description, Qt.ItemDataRole.ToolTipRole
                )
        index = self.skill_combo.findData(current)
        if index >= 0:
            self.skill_combo.setCurrentIndex(index)
        self.skill_combo.blockSignals(False)
        self._update_final_prompt()

    def show_help(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("PicGen help")
        dialog.setMinimumSize(860, 680)
        dialog.setStyleSheet(f"QDialog {{ background-color: {STYLES['bg']}; }}")
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setStyleSheet(
            f"QTextBrowser {{ background-color: {STYLES['panel']}; "
            f"color: {STYLES['text']}; border: 1px solid {STYLES['border']}; "
            f"border-radius: 10px; padding: 10px; }}"
        )
        browser.setMarkdown(help_text())
        layout.addWidget(browser, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setStyleSheet(
            BTN_SECONDARY
        )
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def open_help_file(self) -> None:
        path = help_file()
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            QMessageBox.information(
                self, "Help file", f"Not found yet:\n{path}"
            )

    def open_config_folder(self) -> None:
        path = CONFIG_PATH.parent
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def open_engine_log(self) -> None:
        path = Path.home() / ".cache" / "picgen" / "engine.log"
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            QMessageBox.information(
                self, "Engine log", f"No engine log yet:\n{path}"
            )

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            "About PicGen",
            f"<b>PicGen {__version__}</b><br><br>"
            "Local, offline image generation with a reference-image "
            "retry loop, prompt skills and an upscaler.<br><br>"
            "Engine, models and settings live outside this app.<br>"
            "Config: <code>~/.config/picgen/config.json</code>",
        )

    # ------------------------------------------------------------------
    # Small layout helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _labeled(text: str, widget: QWidget) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        label = QLabel(text)
        label.setStyleSheet(
            f"color: {STYLES['muted']}; font-size: 11px; font-weight: 600;"
        )
        layout.addWidget(label)
        layout.addWidget(widget)
        return box

    @staticmethod
    def _labeled_widget(label: QLabel, widget: QWidget) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(label)
        layout.addWidget(widget)
        return box

    @staticmethod
    def _wrap_row(layout: QHBoxLayout) -> QWidget:
        box = QWidget()
        box.setLayout(layout)
        layout.setContentsMargins(0, 0, 0, 0)
        return box

    # ------------------------------------------------------------------
    # Preferences
    # ------------------------------------------------------------------
    def _load_prefs(self) -> None:
        ui = self.config.get("ui", {})
        size = ui.get("size") or [512, 512]
        for index, (_, width, height) in enumerate(SIZES):
            if [width, height] == list(size):
                self.size.setCurrentIndex(index)
                break
        self.steps.setValue(int(ui.get("steps", 9)))
        self.cfg.setValue(int(round(float(ui.get("cfg", 1.0)) * 10)))

        skill_id = ui.get("skill", "realistic")
        index = self.skill_combo.findData(skill_id)
        if index >= 0:
            self.skill_combo.setCurrentIndex(index)
        self.apply_skill.setChecked(bool(ui.get("apply_skill", True)))

        saved_negative = ui.get("negative")
        if isinstance(saved_negative, str) and saved_negative.strip():
            self.negative.setText(saved_negative)
        elif saved_negative == "":
            self.negative.setText("")

        history = ui.get("negative_history") or []
        if isinstance(history, list):
            self._set_negative_history([str(x) for x in history if str(x).strip()])

        self.strength.setValue(int(round(float(ui.get("strength", 0.6)) * 100)))
        self.strength_label.setText(
            f"Reference strength: {self.strength.value() / 100:.2f}"
        )

    def _save_prefs(self) -> None:
        _, width, height = SIZES[self.size.currentIndex()]
        self._remember_negative(self.negative.text())
        save_ui_prefs(
            {
                "size": [width, height],
                "steps": self.steps.value(),
                "cfg": self.cfg.value() / 10.0,
                "skill": self.skill_combo.currentData() or "none",
                "apply_skill": self.apply_skill.isChecked(),
                "strength": self.strength.value() / 100.0,
                "negative": self.negative.text(),
                "negative_history": self._negative_history_values(),
            }
        )

    # ------------------------------------------------------------------
    # Prompt / reference state
    # ------------------------------------------------------------------
    def _selected_skill(self):
        skill_id = self.skill_combo.currentData()
        return next(
            (skill for skill in self.skills if skill.id == skill_id), None
        )

    def _update_final_prompt(self) -> None:
        final_prompt, _ = compose(
            self.prompt.toPlainText(),
            self.negative.text(),
            self._selected_skill(),
            self.apply_skill.isChecked(),
        )
        prefix = "Final prompt" if self.apply_skill.isChecked() else "Exact prompt (skill off)"
        self.final_label.setText(f"{prefix}: {final_prompt or '(empty)'}")

    def _negative_history_values(self) -> list[str]:
        values: list[str] = []
        for i in range(self.negative_history.count()):
            text = self.negative_history.itemText(i).strip()
            if text and text != "▾" and text not in values:
                values.append(text)
        return values[:12]

    def _set_negative_history(self, values: list[str]) -> None:
        self.negative_history.blockSignals(True)
        self.negative_history.clear()
        self.negative_history.addItem("▾")
        seen: set[str] = set()
        for value in values:
            text = str(value).strip()
            if not text or text in seen:
                continue
            seen.add(text)
            self.negative_history.addItem(text)
            idx = self.negative_history.count() - 1
            self.negative_history.setItemData(idx, text, Qt.ItemDataRole.ToolTipRole)
        self.negative_history.setCurrentIndex(0)
        self.negative_history.blockSignals(False)

    def _remember_negative(self, text: str) -> None:
        value = text.strip()
        if not value:
            return
        values = self._negative_history_values()
        if value in values:
            values.remove(value)
        values.insert(0, value)
        self._set_negative_history(values)

    def _pick_negative_history(self, text: str) -> None:
        value = (text or "").strip()
        if not value or value == "▾":
            return
        self.negative.setText(value)
        self._remember_negative(value)
        self.negative_history.blockSignals(True)
        self.negative_history.setCurrentIndex(0)
        self.negative_history.blockSignals(False)

    def choose_reference(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a reference image",
            str(Path.home()),
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)",
        )
        if path:
            self.set_reference_from_file(path)

    def set_reference_from_file(self, path: str) -> None:
        image = QImage(path)
        if image.isNull():
            QMessageBox.warning(
                self, "Cannot open image", f"Could not read:\n{path}"
            )
            return
        name = Path(path).name
        self.ref_image = image
        self.ref_label = name
        self.original_ref_image = image.copy()
        self.original_ref_label = name
        self._refresh_reference()

    def use_preview_as_reference(self) -> None:
        if self.current_image is None:
            return
        self.ref_image = self.current_image.copy()
        self.ref_label = "previous result"
        self._refresh_reference()
        self._log("Result is now the reference — change the prompt and generate again.")

    def restore_original_reference(self) -> None:
        if self.original_ref_image is None:
            return
        self.ref_image = self.original_ref_image.copy()
        self.ref_label = self.original_ref_label
        self._refresh_reference()
        self._log("Restored the original reference.")

    def clear_reference(self) -> None:
        self.ref_image = None
        self.ref_label = ""
        self.original_ref_image = None
        self.original_ref_label = ""
        self._refresh_reference()

    def _refresh_reference(self) -> None:
        if self.ref_image is None:
            self.drop.setPixmap(QPixmap())
            self.drop.setText(
                "Drop an image here, or click to choose\n\n"
                "Optional. With a reference, PicGen edits it.\n"
                "Without one, it generates from text."
            )
            self.ref_info.setText("No reference — text-to-image")
            self.strength.setEnabled(False)
            self.size.setEnabled(True)
            self.btn_restore_ref.setEnabled(False)
            self.mode_label.setText("text-to-image")
            return

        width, height = fit_size(self.ref_image.width(), self.ref_image.height())
        pixmap = QPixmap.fromImage(self.ref_image)
        self.drop.setText("")
        self.drop.setPixmap(
            pixmap.scaled(
                300,
                124,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.ref_info.setText(
            f"{self.ref_label} · {self.ref_image.width()}×{self.ref_image.height()}"
            f" → {width}×{height}"
        )
        self.strength.setEnabled(True)
        self.size.setEnabled(False)
        self.btn_restore_ref.setEnabled(self.original_ref_image is not None)
        self.mode_label.setText("image-to-image")

    def _reference_payload(self) -> tuple[bytes, int, int]:
        target_w, target_h = fit_size(
            self.ref_image.width(), self.ref_image.height()
        )
        scaled = self.ref_image.scaled(
            target_w,
            target_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        width = max(256, scaled.width() - scaled.width() % SIZE_MULTIPLE)
        height = max(256, scaled.height() - scaled.height() % SIZE_MULTIPLE)
        scaled = scaled.scaled(
            width,
            height,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        return qimage_to_png(scaled), width, height

    # ------------------------------------------------------------------
    # Run state
    # ------------------------------------------------------------------
    def refresh_status(self) -> None:
        status = self.engine.status()
        if status.ready:
            self._set_status("ready", STYLES["ok"])
        else:
            self._set_status("engine offline — will auto-start", STYLES["warn"])
        if status.detail and status.detail != self._last_status_detail:
            self._last_status_detail = status.detail
            self._log(status.detail)

    def _set_status(self, text: str, color: str) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet(stat_qss(color))

    def _log(self, text: str) -> None:
        self.log.append(text)
        self.log.ensureCursorVisible()

    def generate(self) -> None:
        if self.worker and self.worker.isRunning():
            return

        prompt = self.prompt.toPlainText().strip()
        if not prompt:
            QMessageBox.warning(self, "Prompt required", "Please enter a prompt.")
            return

        self._remember_negative(self.negative.text())

        final_prompt, final_negative = compose(
            prompt,
            self.negative.text(),
            self._selected_skill(),
            self.apply_skill.isChecked(),
        )

        if self.ref_image is not None:
            init_image, width, height = self._reference_payload()
            mode = "img2img"
            strength = self.strength.value() / 100.0
        else:
            init_image = None
            _, width, height = SIZES[self.size.currentIndex()]
            mode = "txt2img"
            strength = 0.0

        request = GenerateRequest(
            prompt=final_prompt,
            negative=final_negative,
            width=width,
            height=height,
            steps=self.steps.value(),
            cfg=self.cfg.value() / 10.0,
            seed=self.seed.value(),
            init_image=init_image,
            strength=strength,
        )
        self._last_final_prompt = final_prompt
        self._last_final_negative = final_negative
        self._last_mode = mode

        self.log.clear()
        self._log(f"Mode: {mode} · {width}×{height}")
        self._log(f"Prompt: {final_prompt}")
        if mode == "img2img":
            self._log(
                f"Reference: {self.ref_label} · strength {strength:.2f}"
            )
        self._log(
            f"Steps {request.steps} · CFG {request.cfg:.1f} · seed "
            f"{'random' if request.seed < 0 else request.seed}"
        )

        self.preview.setPixmap(QPixmap())
        self.preview.setText("Generating…")
        self._set_running(True)
        self.progress.setRange(0, 0)
        self.progress.setFormat("starting…")
        self._set_status("generating…", STYLES["warn"])

        self.worker = GenerateWorker(self.engine, request)
        self.worker.progress.connect(self._on_progress)
        self.worker.log_line.connect(self._log)
        self.worker.finished_ok.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def retry(self) -> None:
        self.seed.setValue(-1)
        self.generate()

    def cancel(self) -> None:
        if self.worker and self.worker.isRunning():
            self._log("Cancelling…")
            self.worker.cancel()

    def _on_progress(self, stage: str, completed: int, total: int) -> None:
        if total:
            self.progress.setRange(0, total)
            self.progress.setValue(completed)
            self.progress.setFormat(f"{completed}/{total} · {stage}")
        else:
            self.progress.setRange(0, 0)
            self.progress.setFormat(stage)

    def _on_done(self, raw: bytes) -> None:
        image = QImage.fromData(raw, "PNG")
        if image.isNull():
            self._on_failed("Could not decode the generated image.")
            return

        self._reset_run_state("complete")
        self.current_png = raw
        self.current_image = image
        self._display_image(image)
        self.btn_save.setEnabled(True)
        self.btn_use_ref.setEnabled(True)
        self.btn_upscale.setEnabled(True)

        out_dir = outputs_dir(self.config)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = out_dir / f"picgen_{stamp}.png"
        path.write_bytes(raw)

        metadata = {
            "created": datetime.now().isoformat(timespec="seconds"),
            "file": path.name,
            "prompt": self._last_final_prompt,
            "negative": self._last_final_negative,
            "skill": self.skill_combo.currentData(),
            "mode": getattr(self, "_last_mode", "txt2img"),
            "width": image.width(),
            "height": image.height(),
            "steps": self.steps.value(),
            "cfg": self.cfg.value() / 10.0,
            "seed_requested": self.seed.value(),
            "reference": self.ref_label or None,
            "strength": self.strength.value() / 100.0,
            "recipe": self.engine_spec.get("recipe"),
        }
        path.with_suffix(".json").write_text(json.dumps(metadata, indent=2))

        self._add_history(raw, image)
        self._log(f"✓ Saved {path}")
        self.refresh_status()

    # ------------------------------------------------------------------
    # Upscaling
    # ------------------------------------------------------------------
    def upscale(self, factor: int, detail: bool = False) -> None:
        if self.current_image is None:
            QMessageBox.information(
                self, "Nothing to upscale", "Generate or open an image first."
            )
            return
        if self.worker and self.worker.isRunning():
            return

        image = self.current_image
        width, height = image.width(), image.height()
        source_png = self.current_png or qimage_to_png(image)

        if detail:
            if max(width, height) >= MAX_DETAIL_SIDE:
                QMessageBox.information(
                    self,
                    "Already at detail size",
                    "The detail pass only adds to images below "
                    f"{MAX_DETAIL_SIDE} px.\n\n"
                    "Use a fast Lanczos upscale for this image.",
                )
                return

            scale = min(MAX_DETAIL_SIDE / max(width, height), float(factor))
            base_w = max(256, int(round(width * scale)) // 16 * 16)
            base_h = max(256, int(round(height * scale)) // 16 * 16)
            target_w, target_h = upscale_dims(
                width, height, factor, MAX_UPSCALE_SIDE
            )
            try:
                base_png = self._resize_png(source_png, base_w, base_h)
            except Exception as exc:
                QMessageBox.warning(self, "Upscale failed", str(exc))
                return

            prompt = self.prompt.toPlainText().strip() or (
                "fine detail, sharp focus, high quality"
            )
            final_prompt, final_negative = compose(
                prompt,
                self.negative.text(),
                self._selected_skill(),
                self.apply_skill.isChecked(),
            )
            self._last_final_prompt = final_prompt
            self._last_final_negative = final_negative
            self._last_mode = "upscale-detail"
            self._detail_target = (target_w, target_h)
            self._detail_source = (width, height)

            request = GenerateRequest(
                prompt=final_prompt,
                negative=final_negative,
                width=base_w,
                height=base_h,
                steps=max(4, min(self.steps.value(), 12)),
                cfg=self.cfg.value() / 10.0,
                seed=-1,
                init_image=base_png,
                strength=DETAIL_STRENGTH,
            )

            self._log(
                f"Upscale detail pass · {base_w}×{base_h} "
                f"→ {target_w}×{target_h} · strength {DETAIL_STRENGTH:.2f}"
            )
            self.preview.setText("Adding detail…")
            self._set_running(True)
            self.worker = GenerateWorker(self.engine, request)
            self.worker.progress.connect(self._on_progress)
            self.worker.log_line.connect(self._log)
            self.worker.finished_ok.connect(self._on_detail_done)
            self.worker.failed.connect(self._on_failed)
            self.worker.start()
            return

        target_w, target_h = upscale_dims(width, height, factor, MAX_UPSCALE_SIDE)
        if (target_w, target_h) == (width, height):
            QMessageBox.information(
                self,
                "Already at maximum",
                f"This image is already {width}×{height}. "
                f"The upscaler stops at {MAX_UPSCALE_SIDE} px.",
            )
            return
        try:
            raw = self._resize_png(source_png, target_w, target_h)
        except Exception as exc:
            QMessageBox.warning(self, "Upscale failed", str(exc))
            return
        self._save_upscaled(
            raw,
            method=f"lanczos-x{factor}",
            source_size=(width, height),
            width=target_w,
            height=target_h,
        )

    def _resize_png(self, raw: bytes, width: int, height: int) -> bytes:
        try:
            from ..imaging import resize_png

            return resize_png(raw, width, height)
        except Exception:
            # Qt fallback: smooth scaling, still no engine and no extra models.
            image = QImage.fromData(raw, "PNG")
            if image.isNull():
                raise RuntimeError("Could not read the image.")
            scaled = image.scaled(
                width,
                height,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            return qimage_to_png(scaled)

    def _on_detail_done(self, raw: bytes) -> None:
        target = self._detail_target
        source = self._detail_source
        self._detail_target = None
        self._detail_source = None
        image = QImage.fromData(raw, "PNG")
        if image.isNull():
            self._on_failed("Could not decode the detail-pass image.")
            return
        if target is not None:
            try:
                raw = self._resize_png(raw, target[0], target[1])
            except Exception:
                target = None
        width = target[0] if target else image.width()
        height = target[1] if target else image.height()
        self._reset_run_state("complete")
        self._save_upscaled(
            raw,
            method="img2img-detail",
            source_size=source or (image.width(), image.height()),
            width=width,
            height=height,
            already_reset=True,
        )

    def _save_upscaled(
        self,
        raw: bytes,
        method: str,
        source_size: tuple[int, int],
        width: int,
        height: int,
        already_reset: bool = False,
    ) -> None:
        image = QImage.fromData(raw, "PNG")
        if image.isNull():
            QMessageBox.warning(self, "Upscale failed", "Could not decode the result.")
            return

        if not already_reset:
            self._reset_run_state("complete")
        self.current_png = raw
        self.current_image = image
        self._display_image(image)
        self.btn_save.setEnabled(True)
        self.btn_use_ref.setEnabled(True)
        self.btn_upscale.setEnabled(True)

        out_dir = outputs_dir(self.config)
        stamp = f"{datetime.now():%Y%m%d_%H%M%S_%f}"
        path = out_dir / f"picgen_upscaled_{stamp}.png"
        path.write_bytes(raw)
        metadata = {
            "created": datetime.now().isoformat(timespec="seconds"),
            "file": path.name,
            "kind": "upscale",
            "method": method,
            "source_width": source_size[0],
            "source_height": source_size[1],
            "width": image.width(),
            "height": image.height(),
            "prompt": getattr(self, "_last_final_prompt", ""),
            "negative": getattr(self, "_last_final_negative", ""),
            "skill": self.skill_combo.currentData(),
            "steps": self.steps.value(),
            "cfg": self.cfg.value() / 10.0,
            "recipe": self.engine_spec.get("recipe"),
        }
        path.with_suffix(".json").write_text(json.dumps(metadata, indent=2))
        self._add_history(raw, image)
        self._log(f"✓ Upscaled {source_size[0]}×{source_size[1]} → {width}×{height} ({method})")
        self._log(f"✓ Saved {path}")
        self.refresh_status()

    def _on_failed(self, message: str) -> None:
        self._detail_target = None
        self._detail_source = None
        self._reset_run_state("failed")
        self.preview.setText("Generation failed")
        self._set_status("error", STYLES["err"])
        self._log(f"✗ {message}")
        self.refresh_status()

    def _reset_run_state(self, progress_text: str) -> None:
        self._set_running(False)
        if progress_text == "complete":
            self.progress.setRange(0, 100)
            self.progress.setValue(100)
            self.progress.setFormat("complete")
            self._set_status("ready", STYLES["ok"])
        else:
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            self.progress.setFormat("failed")

    def _set_running(self, running: bool) -> None:
        self.btn_generate.setEnabled(not running)
        self.btn_retry.setEnabled(not running)
        self.btn_cancel.setEnabled(running)
        self.btn_save.setEnabled(not running and self.current_image is not None)
        self.btn_use_ref.setEnabled(not running and self.current_image is not None)
        self.btn_upscale.setEnabled(
            not running and self.current_image is not None
        )
        self.btn_settings.setEnabled(not running)
        self.activity.set_busy(running)

    # ------------------------------------------------------------------
    # Preview / history
    # ------------------------------------------------------------------
    def _display_image(self, image: QImage) -> None:
        pixmap = QPixmap.fromImage(image)
        area = self.preview.size()
        scaled = pixmap.scaled(
            QSize(max(1, area.width() - 12), max(1, area.height() - 12)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.preview.setPixmap(scaled)
        self.preview.setText("")

    def _add_history(self, raw: bytes, image: QImage) -> None:
        self.history.insert(0, (raw, image))
        del self.history[MAX_HISTORY:]
        self._rebuild_history()

    def _rebuild_history(self) -> None:
        while self.history_layout.count():
            item = self.history_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for index, (raw, image) in enumerate(self.history):
            button = QPushButton()
            button.setFixedSize(58, 58)
            button.setIcon(
                QIcon(
                    QPixmap.fromImage(image).scaled(
                        52,
                        52,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            )
            button.setIconSize(QSize(52, 52))
            button.setStyleSheet(
                f"QPushButton {{ background-color: {STYLES['panel2']}; "
                f"border: 1px solid {STYLES['border']}; border-radius: 8px; }}"
            )
            button.setToolTip(f"Attempt {len(self.history) - index}")
            button.clicked.connect(
                lambda _checked=False, data=raw: self.show_history(data)
            )
            self.history_layout.addWidget(button)

        self.history_layout.addStretch(1)

    def show_history(self, raw: bytes) -> None:
        image = QImage.fromData(raw, "PNG")
        if image.isNull():
            return
        self.current_png = raw
        self.current_image = image
        self._display_image(image)
        self.btn_save.setEnabled(True)
        self.btn_use_ref.setEnabled(True)
        self.btn_upscale.setEnabled(True)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if self.current_image is not None:
            self._display_image(self.current_image)

    # ------------------------------------------------------------------
    # Saving
    # ------------------------------------------------------------------
    def save_image(self) -> None:
        if not self.current_png:
            return
        out_dir = outputs_dir(self.config)
        default = str(out_dir / f"picgen_{datetime.now():%Y%m%d_%H%M%S}.png")
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save image", default, "PNG image (*.png);;All files (*)"
        )
        if file_path:
            Path(file_path).write_bytes(self.current_png)
            self._log(f"✓ Saved {file_path}")

    def open_outputs(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(outputs_dir(self.config))))

    def closeEvent(self, event):  # noqa: N802
        if self.worker and self.worker.isRunning():
            answer = QMessageBox.question(
                self,
                "Quit?",
                "A generation is running. Quit anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.No:
                event.ignore()
                return
            self.worker.cancel()
        self._save_prefs()
        event.accept()
