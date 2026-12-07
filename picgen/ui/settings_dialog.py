"""Settings dialog: engine location, local model files, folders.

Everything here is written to ``~/.config/picgen/config.json`` (outside the
repo), so the app can be shared without shipping models.  Model pickers list
what the running engine can see, but they are editable: an absolute path is
accepted too, which makes it possible to use a model stored anywhere.
"""

from __future__ import annotations

import copy
import json
import shlex
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..config import save_config
from ..theme import (
    BTN_SECONDARY,
    CHECK_QSS,
    GROUP_QSS,
    INPUT_QSS,
    STYLES,
    stat_qss,
)

MODEL_ROWS = (
    ("diffusion_model", "Diffusion model", "diffusion_models"),
    ("llm", "Text encoder (LLM)", "text_encoders"),
    ("vae", "VAE", "vae"),
)

MODEL_FILTER = (
    "Model files (*.gguf *.safetensors *.ckpt *.pt *.pth *.bin);;All files (*)"
)


class SettingsDialog(QDialog):
    """Settings dialog (engine/models/paths)."""

    def __init__(self, parent, config: dict, engine):
        super().__init__(parent)
        self.config = copy.deepcopy(config)
        self.engine = engine
        self.engine_key = self.config.get("engine", "sdcpp")
        self.spec = self.config.setdefault("engines", {}).setdefault(
            self.engine_key, {}
        )
        self.saved_config: dict | None = None
        self.restart_requested = False
        self._model_files: list[dict] = []

        self.setWindowTitle("PicGen settings")
        self.setMinimumSize(760, 600)
        self.setStyleSheet(f"QDialog {{ background-color: {STYLES['bg']}; color: {STYLES['text']}; }}")
        self._build_ui()
        self._populate()
        self._refresh_status()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(8)

        title = QLabel("Settings")
        title.setStyleSheet(
            f"color: {STYLES['text']}; font-size: 18px; font-weight: 700;"
        )
        outer.addWidget(title)

        hint = QLabel(
            "Stored in ~/.config/picgen/config.json. Engine, models, and paths stay outside the app."
        )
        hint.setStyleSheet(f"color: {STYLES['muted']}; font-size: 11px; margin: 0px; padding: 0px;")
        hint.setWordWrap(True)
        outer.addWidget(hint)

        outer.addWidget(self._build_engine_group())
        outer.addWidget(self._build_models_group())
        outer.addWidget(self._build_folders_group())

        restart_row = QHBoxLayout()
        self.restart_box = QCheckBox(
            "Restart engine after saving (for model, recipe, or path changes)"
        )
        self.restart_box.setStyleSheet(CHECK_QSS)
        self.restart_box.setChecked(True)
        restart_row.addWidget(self.restart_box)
        restart_row.addStretch(1)
        outer.addLayout(restart_row)

        outer.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        save_btn = buttons.button(QDialogButtonBox.StandardButton.Save)
        save_btn.setText("Save settings")
        save_btn.setStyleSheet(BTN_SECONDARY)
        save_btn.setMinimumHeight(28)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel_btn.setStyleSheet(BTN_SECONDARY)
        cancel_btn.setMinimumHeight(28)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    def _label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setMinimumWidth(132)
        label.setStyleSheet(
            f"color: {STYLES['text']}; font-size: 12px; font-weight: 500; background: transparent;"
        )
        return label

    def _style_line(self, line: QLineEdit, placeholder: str = "") -> None:
        line.setStyleSheet(INPUT_QSS)
        line.setMinimumHeight(28)
        line.setSizePolicy(line.sizePolicy().horizontalPolicy(), line.sizePolicy().verticalPolicy())
        if placeholder:
            line.setPlaceholderText(placeholder)

    def _style_combo(self, combo: QComboBox, placeholder: str = "Select or type a path") -> None:
        combo.setStyleSheet(INPUT_QSS)
        combo.setMinimumHeight(28)
        combo.setMinimumWidth(260)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(18)
        le = combo.lineEdit()
        if le is not None:
            le.setStyleSheet(
                f"color: {STYLES['text']}; background-color: transparent;"
                "border: none; padding: 0px; margin: 0px; min-height: 18px; font-size: 12px;"
            )
            le.setPlaceholderText(placeholder)
        view = combo.view()
        view.setStyleSheet(
            f"QListView, QAbstractItemView {{ background-color: {STYLES['panel2']}; color: {STYLES['text']};"
            f" outline: none; border: 1px solid {STYLES['border']}; padding: 4px; }}"
            f"QListView::item, QAbstractItemView::item {{ color: {STYLES['text']}; padding: 4px 8px; min-height: 24px; }}"
            f"QListView::item:selected, QAbstractItemView::item:selected {{ background-color: #4a3d73; color: {STYLES['text']}; }}"
        )

    def _build_engine_group(self) -> QGroupBox:
        group = QGroupBox("Engine")
        group.setStyleSheet(GROUP_QSS)
        form = QFormLayout(group)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(6)
        self.dir_edit = QLineEdit(str(self.spec.get("dir", "")))
        self._style_line(self.dir_edit, "Folder containing bin/sd-server and models/")
        dir_row.addWidget(self.dir_edit, 1)
        browse = QPushButton("Browse…")
        browse.setStyleSheet(BTN_SECONDARY)
        browse.setFixedHeight(28)
        browse.clicked.connect(self._browse_engine_dir)
        dir_row.addWidget(browse)
        form.addRow(self._label("Engine folder"), self._wrap(dir_row))

        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.url_edit = QLineEdit(
            str(self.spec.get("server_url", "http://127.0.0.1:1234"))
        )
        self._style_line(self.url_edit, "http://127.0.0.1:1234")
        url_row.addWidget(self.url_edit, 1)
        self.autostart = QCheckBox("Start automatically")
        self.autostart.setStyleSheet(CHECK_QSS)
        self.autostart.setChecked(bool(self.spec.get("autostart", True)))
        url_row.addWidget(self.autostart)
        form.addRow(self._label("Server URL"), self._wrap(url_row))

        self.recipe_combo = QComboBox()
        self.recipe_combo.setEditable(True)
        self._style_combo(self.recipe_combo, "Select a recipe")
        self.recipe_combo.setToolTip(
            "Recipe id used by the engine (z-image-turbo for this model set)."
        )
        form.addRow(self._label("Recipe"), self.recipe_combo)

        self.args_edit = QLineEdit(
            " ".join(str(arg) for arg in (self.spec.get("startup_args") or []))
        )
        self._style_line(self.args_edit, "--cfg-scale 1.0")
        form.addRow(self._label("Startup arguments"), self.args_edit)

        status_row = QHBoxLayout()
        status_row.setSpacing(6)
        self.status_label = QLabel("checking…")
        self.status_label.setStyleSheet(stat_qss(STYLES["muted"]))
        self.status_label.setMinimumHeight(28)
        status_row.addWidget(self.status_label, 1)
        self.btn_test = QPushButton("Start / test")
        self.btn_test.setStyleSheet(BTN_SECONDARY)
        self.btn_test.setFixedHeight(28)
        self.btn_test.setToolTip("Start the engine with the saved settings and check it")
        self.btn_test.clicked.connect(self._test_engine)
        status_row.addWidget(self.btn_test)
        form.addRow(self._label("Status"), self._wrap(status_row))

        return group

    def _build_models_group(self) -> QGroupBox:
        group = QGroupBox("Local models")
        group.setStyleSheet(GROUP_QSS)
        layout = QVBoxLayout(group)
        layout.setSpacing(6)

        note = QLabel(
            "Choose a local model file, or browse to use one anywhere on disk. "
            "You can also load a JSON config to fill this list."
        )
        note.setStyleSheet(f"color: {STYLES['muted']}; font-size: 11px; margin: 0px; padding: 0px;")
        note.setWordWrap(True)
        layout.addWidget(note)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.model_combos: dict[str, QComboBox] = {}
        for key, label, _category in MODEL_ROWS:
            row = QHBoxLayout()
            row.setSpacing(6)
            combo = QComboBox()
            combo.setEditable(True)
            combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            self._style_combo(combo, "Select or type a local model path")
            combo.setMinimumWidth(320)
            combo.setToolTip("Select a local file or type/paste a path. Empty means not used.")
            combo.setCurrentText(str((self.spec.get("models") or {}).get(key, "")))
            combo.currentTextChanged.connect(
                lambda text, c=combo: c.setToolTip(text.strip() or "Select or type a local model path")
            )
            row.addWidget(combo, 1)
            browse = QPushButton("Browse…")
            browse.setStyleSheet(BTN_SECONDARY)
            browse.setFixedHeight(28)
            browse.clicked.connect(
                lambda _checked=False, target=combo: self._browse_model(target)
            )
            row.addWidget(browse)
            form.addRow(self._label(label), self._wrap(row))
            self.model_combos[key] = combo

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.btn_rescan = QPushButton("Rescan model folder")
        self.btn_rescan.setStyleSheet(BTN_SECONDARY)
        self.btn_rescan.setFixedHeight(30)
        self.btn_rescan.setToolTip(
            "Ask the running engine to rescan models/ (POST /sdcpp/v1/models/refresh)"
        )
        self.btn_rescan.clicked.connect(self._rescan_models)
        actions.addWidget(self.btn_rescan)

        self.btn_load_json = QPushButton("Load config JSON…")
        self.btn_load_json.setStyleSheet(BTN_SECONDARY)
        self.btn_load_json.setFixedHeight(30)
        self.btn_load_json.setToolTip(
            "Load a PicGen JSON config. Its local_models and engine settings "
            "are imported so available local models show up here."
        )
        self.btn_load_json.clicked.connect(self._load_config_json)
        actions.addWidget(self.btn_load_json)
        actions.addStretch(1)
        form.addRow("", self._wrap(actions))

        layout.addLayout(form)
        return group

    def _build_folders_group(self) -> QGroupBox:
        group = QGroupBox("Folders")
        group.setStyleSheet(GROUP_QSS)
        form = QFormLayout(group)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        paths = self.config.get("paths") or {}
        self.outputs_edit = QLineEdit(str(paths.get("outputs", "~/Pictures/PicGen")))
        self._style_line(self.outputs_edit, "~/Pictures/PicGen")
        form.addRow(
            self._label("Image outputs"), self._dir_row(self.outputs_edit, self._browse_outputs)
        )

        self.skills_edit = QLineEdit(
            str(paths.get("user_skills", "~/.config/picgen/skills"))
        )
        self._style_line(self.skills_edit, "~/.config/picgen/skills")
        form.addRow(
            self._label("Extra skills folder"),
            self._dir_row(self.skills_edit, self._browse_skills),
        )
        return group

    @staticmethod
    def _wrap(layout) -> QWidget:
        holder = QWidget()
        holder.setLayout(layout)
        layout.setContentsMargins(0, 0, 0, 0)
        return holder

    @staticmethod
    def _wrap_layout(layout) -> QWidget:
        holder = QWidget()
        holder.setLayout(layout)
        layout.setContentsMargins(0, 0, 0, 0)
        return holder

    def _dir_row(self, line_edit: QLineEdit, callback) -> QWidget:
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(line_edit, 1)
        browse = QPushButton("Browse…")
        browse.setStyleSheet(BTN_SECONDARY)
        browse.setFixedHeight(28)
        browse.clicked.connect(callback)
        row.addWidget(browse)
        return self._wrap(row)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _populate(self) -> None:
        self.recipe_combo.clear()
        recipe = str(self.spec.get("recipe", ""))
        if recipe:
            self.recipe_combo.addItem(recipe)
        try:
            for entry in self.engine.list_recipes():
                recipe_id = str(entry.get("id") or "")
                if not recipe_id:
                    continue
                if self.recipe_combo.findText(recipe_id) < 0:
                    self.recipe_combo.addItem(recipe_id)
                    index = self.recipe_combo.count() - 1
                    self.recipe_combo.setItemData(
                        index,
                        str(entry.get("name") or recipe_id),
                        Qt.ItemDataRole.ToolTipRole,
                    )
        except Exception:
            # Offline is normal before the first run; the saved value remains.
            pass
        self.recipe_combo.setCurrentText(recipe)

        try:
            self._model_files = self.engine.list_model_files()
        except Exception:
            self._model_files = []
        self._fill_model_combos()

    def _local_model_entries(self) -> list[dict]:
        """Models declared in config so dropdowns work without a running engine."""
        local = self.config.get("local_models") or {}
        entries: list[dict] = []
        if isinstance(local, dict):
            for category, values in local.items():
                items = [values] if isinstance(values, str) else values
                if not isinstance(items, list):
                    continue
                for value in items:
                    if not isinstance(value, str) or not value.strip():
                        continue
                    value = value.strip()
                    entries.append(
                        {
                            "id": value,
                            "name": Path(value).expanduser().name or value,
                            "category": str(category),
                        }
                    )
        elif isinstance(local, list):
            for value in local:
                if isinstance(value, str) and value.strip():
                    value = value.strip()
                    entries.append(
                        {
                            "id": value,
                            "name": Path(value).expanduser().name or value,
                            "category": "",
                        }
                    )
        return entries

    def _fill_model_combos(self) -> None:
        local_entries = self._local_model_entries()
        for key, _label, category in MODEL_ROWS:
            combo = self.model_combos[key]
            current = combo.currentText().strip()
            combo.blockSignals(True)
            combo.clear()

            entries: list[dict] = []
            # 1) Files discovered by the running engine.
            for entry in self._model_files:
                if str(entry.get("category") or "") == category:
                    entries.append(entry)
            # 2) Models declared in the JSON config (works offline).
            for entry in local_entries:
                if str(entry.get("category") or "") == category:
                    entries.append(entry)
            # 3) Already-configured value as a visible option.
            spec_value = str((self.spec.get("models") or {}).get(key, "")).strip()
            if spec_value:
                entries.append({"id": spec_value, "name": Path(spec_value).name, "category": category})

            seen: set[str] = set()
            for entry in entries:
                model_id = str(entry.get("id") or entry.get("relative_path") or "").strip()
                if not model_id or model_id in seen:
                    continue
                seen.add(model_id)
                name = str(entry.get("name") or Path(model_id).name or model_id)
                cat = str(entry.get("category") or category)
                combo.addItem(model_id)
                index = combo.count() - 1
                combo.setItemData(index, f"{name} · {cat}", Qt.ItemDataRole.ToolTipRole)

            if not seen:
                combo.addItem("")  # keep dropdown visible even when empty

            if current:
                combo.setCurrentText(current)
            elif spec_value:
                combo.setCurrentText(spec_value)
            self._style_combo(combo, "Select or type a local model path")
            combo.setToolTip(combo.currentText().strip() or "Select or type a local model path")
            combo.blockSignals(False)

    def _refresh_status(self) -> None:
        status = self.engine.status()
        if status.ready:
            self.status_label.setText(f"engine ready · {status.detail}")
            self.status_label.setStyleSheet(stat_qss(STYLES["ok"]))
        else:
            self.status_label.setText("engine offline")
            self.status_label.setStyleSheet(stat_qss(STYLES["warn"]))

    # ------------------------------------------------------------------
    # Browse / actions
    # ------------------------------------------------------------------
    def _browse_engine_dir(self) -> None:
        start = Path(self.dir_edit.text() or "~").expanduser()
        path = QFileDialog.getExistingDirectory(
            self, "Choose the stable-diffusion.cpp folder", str(start)
        )
        if path:
            self.dir_edit.setText(path)

    def _browse_model(self, combo: QComboBox) -> None:
        start = Path(self.dir_edit.text() or "~").expanduser()
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a model file", str(start), MODEL_FILTER
        )
        if path:
            combo.setCurrentText(path)

    def _browse_outputs(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self,
            "Choose the image output folder",
            str(Path(self.outputs_edit.text() or "~").expanduser()),
        )
        if path:
            self.outputs_edit.setText(path)

    def _browse_skills(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self,
            "Choose an extra skills folder",
            str(Path(self.skills_edit.text() or "~").expanduser()),
        )
        if path:
            self.skills_edit.setText(path)

    def _test_engine(self) -> None:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self.status_label.setText("starting / checking engine…")
        self.status_label.setStyleSheet(stat_qss(STYLES["warn"]))
        QApplication.processEvents()
        try:
            self.engine.ensure_ready(log=lambda _message: None)
            self._refresh_status()
        except Exception as exc:
            self.status_label.setText("engine error")
            self.status_label.setStyleSheet(stat_qss(STYLES["err"]))
            QMessageBox.warning(self, "Engine", str(exc))
        finally:
            QApplication.restoreOverrideCursor()

    def _rescan_models(self) -> None:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            errors = self.engine.refresh_models()
            self._refresh_status()
            self._model_files = self.engine.list_model_files()
            self._fill_model_combos()
            if errors:
                QMessageBox.warning(
                    self, "Rescan finished with errors", "\n".join(errors)
                )
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Cannot rescan",
                f"{exc}\n\nStart the engine first, then try again.",
            )
        finally:
            QApplication.restoreOverrideCursor()

    def _load_config_json(self) -> None:
        start = str(Path(self.dir_edit.text() or "~").expanduser())
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Load PicGen config JSON",
            start,
            "JSON files (*.json);;All files (*)",
        )
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text())
        except Exception as exc:
            QMessageBox.warning(self, "Invalid JSON", f"Could not read config:\n{exc}")
            return
        if not isinstance(data, dict):
            QMessageBox.warning(self, "Invalid JSON", "Config file must contain a JSON object.")
            return

        imported: list[str] = []

        # local_models section: {"diffusion_models":[...], "text_encoders":[...], "vae":[...]}
        local = data.get("local_models")
        if isinstance(local, dict):
            target = self.config.setdefault("local_models", {})
            if not isinstance(target, dict):
                target = {}
                self.config["local_models"] = target
            for category, values in local.items():
                items = [values] if isinstance(values, str) else values
                if not isinstance(items, list):
                    continue
                bucket = target.setdefault(category, [])
                if not isinstance(bucket, list):
                    bucket = [bucket]
                    target[category] = bucket
                for value in items:
                    if isinstance(value, str) and value.strip() and value.strip() not in bucket:
                        bucket.append(value.strip())
            imported.append("local_models")

        # Allow importing a full PicGen config.
        engines = data.get("engines")
        if isinstance(engines, dict):
            # prefer selected engine, then same key, then first.
            engine_spec = None
            if self.engine_key in engines and isinstance(engines[self.engine_key], dict):
                engine_spec = engines[self.engine_key]
            else:
                for _k, v in engines.items():
                    if isinstance(v, dict):
                        engine_spec = v
                        break
            if isinstance(engine_spec, dict):
                for field in ("dir", "server_url", "recipe"):
                    if isinstance(engine_spec.get(field), str) and engine_spec[field].strip():
                        self.spec[field] = engine_spec[field].strip()
                        if field == "dir":
                            self.dir_edit.setText(self.spec[field])
                        elif field == "server_url":
                            self.url_edit.setText(self.spec[field])
                        elif field == "recipe":
                            self.recipe_combo.setCurrentText(self.spec[field])
                if isinstance(engine_spec.get("autostart"), bool):
                    self.autostart.setChecked(engine_spec["autostart"])
                    self.spec["autostart"] = engine_spec["autostart"]
                if isinstance(engine_spec.get("startup_args"), list):
                    self.spec["startup_args"] = [str(a) for a in engine_spec["startup_args"]]
                    self.args_edit.setText(" ".join(self.spec["startup_args"]))
                models = engine_spec.get("models")
                if isinstance(models, dict):
                    spec_models = self.spec.setdefault("models", {})
                    if not isinstance(spec_models, dict):
                        spec_models = {}
                        self.spec["models"] = spec_models
                    for key in ("diffusion_model", "llm", "vae"):
                        value = models.get(key)
                        if isinstance(value, str) and value.strip():
                            spec_models[key] = value.strip()
                imported.append("engine settings")

        # Accept a flat models map too: {"models": {...}} or {"diffusion_model": "..."}
        models = data.get("models")
        if isinstance(models, dict):
            for key in ("diffusion_model", "llm", "vae"):
                value = models.get(key)
                if isinstance(value, str) and value.strip():
                    self.spec.setdefault("models", {})[key] = value.strip()
            imported.append("models")

        for key in ("diffusion_model", "llm", "vae"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                self.spec.setdefault("models", {})[key] = value.strip()
                if "models" not in imported:
                    imported.append("models")

        # Refresh visible values.
        models_spec = self.spec.get("models") or {}
        for key, combo in self.model_combos.items():
            if key in models_spec and str(models_spec[key]).strip():
                combo.setCurrentText(str(models_spec[key]).strip())
        self._fill_model_combos()
        for key, combo in self.model_combos.items():
            if key in models_spec and str(models_spec[key]).strip():
                combo.setCurrentText(str(models_spec[key]).strip())

        if imported:
            QMessageBox.information(
                self,
                "Config loaded",
                "Imported: " + ", ".join(imported) + "\n\n"
                "Review the fields, then click Save settings.",
            )
        else:
            QMessageBox.information(
                self,
                "Config loaded",
                "The JSON file was read, but no PicGen settings were found.\n"
                "Expected keys: local_models, engines, or models.",
            )

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    def _save(self) -> None:
        engine_dir = self.dir_edit.text().strip()
        server_url = self.url_edit.text().strip().rstrip("/")
        recipe = self.recipe_combo.currentText().strip()

        if not engine_dir:
            QMessageBox.warning(self, "Engine folder required", "Choose the engine folder.")
            return
        if not server_url:
            QMessageBox.warning(self, "Server URL required", "Enter the engine URL.")
            return
        if not server_url.startswith(("http://", "https://")):
            QMessageBox.warning(
                self, "Server URL", "The URL should start with http:// or https://"
            )
            return
        if not recipe:
            QMessageBox.warning(self, "Recipe required", "Choose or type a recipe id.")
            return

        try:
            startup_args = shlex.split(self.args_edit.text())
        except ValueError as exc:
            QMessageBox.warning(self, "Startup arguments", str(exc))
            return

        if self.autostart.isChecked() and not (
            Path(engine_dir).expanduser() / "bin" / "sd-server"
        ).exists():
            answer = QMessageBox.question(
                self,
                "Engine binary not found",
                f"bin/sd-server was not found in:\n{engine_dir}\n\nSave anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        models = {
            key: combo.currentText().strip()
            for key, combo in self.model_combos.items()
            if combo.currentText().strip()
        }

        self.spec.update(
            {
                "type": str(self.spec.get("type", "sdcpp")),
                "label": str(self.spec.get("label", "stable-diffusion.cpp")),
                "dir": engine_dir,
                "server_url": server_url,
                "autostart": self.autostart.isChecked(),
                "startup_timeout": int(self.spec.get("startup_timeout", 180)),
                "recipe": recipe,
                "models": models,
                "startup_args": startup_args,
            }
        )

        paths = self.config.setdefault("paths", {})
        paths["outputs"] = (
            self.outputs_edit.text().strip() or "~/Pictures/PicGen"
        )
        paths["user_skills"] = (
            self.skills_edit.text().strip() or "~/.config/picgen/skills"
        )

        save_config(self.config)
        self.saved_config = self.config
        self.restart_requested = self.restart_box.isChecked()
        if callable(getattr(self, "on_saved", None)):
            self.on_saved(self.config, self.restart_requested)
        else:
            self._close()
