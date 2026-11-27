# Part 1 of 2
from PyQt6.QtWidgets import QWidget, QButtonGroup
from PyQt6.QtCore import Qt, pyqtSignal
from acc_radial.views.generated.ui_calibration_panel import Ui_CalibrationPanel


class CalibrationPanel(QWidget, Ui_CalibrationPanel):
    """Левая панель управления калибровкой (наследует от Ui_CalibrationPanel)."""

    start_clicked = pyqtSignal()
    save_clicked = pyqtSignal()
    reset_clicked = pyqtSignal()
    default_clicked = pyqtSignal()
    save_result_clicked = pyqtSignal()
    back_clicked = pyqtSignal()
    export_clicked = pyqtSignal(str)
    gyro_bias_toggled = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setupUi(self)

        self.param_inputs = {
            "huber_delta": self.le_huber_delta,
            "max_iterations": self.le_max_iterations,
            "max_gap_ms": self.le_max_gap_ms,
        }
        self.original_values: dict = {}

        self.loc = {
            "Russian": {
                "btn_start": "Старт калибровки",
                "lbl_gyro_title": "Ноль гироскопа (покой)",
                "chk_use_bias": "Вычитать ноль из рамки",
                "bias_wait": "Выделите покой на графике скорости",
                "lbl_algo": "Настройки алгоритма",
                "mode_auto": "Автоматический",
                "mode_manual": "Ручной режим",
                "lbl_huber_delta": "Порог Хьюбера (delta)",
                "lbl_max_iterations": "Макс. итераций IRLS",
                "lbl_max_gap_ms": "Макс. разрыв времени (мс)",
                "tip_huber_delta": "Порог отсечения вибрационных выбросов (по умолчанию 1.345).",
                "tip_max_iterations": "Максимальное число итераций робастного взвешивания.",
                "tip_max_gap_ms": "Порог разрыва меток времени для сброса интеграла фазы.",
                "btn_save": "Сохранить профиль",
                "btn_reset": "Восстановить профиль",
                "btn_default": "Профиль по умолчанию",
                "btn_save_res": "Сохранить результат",
                "btn_back": "Назад",
                "btn_export": "Экспорт",
            },
            "English": {
                "btn_start": "Start Calibration",
                "lbl_gyro_title": "Gyro Zero Bias (Static)",
                "chk_use_bias": "Subtract bias from region",
                "bias_wait": "Select static region on speed plot",
                "lbl_algo": "Algorithm Settings",
                "mode_auto": "Automatic Tuning",
                "mode_manual": "Manual Configuration",
                "lbl_huber_delta": "Huber Threshold (delta)",
                "lbl_max_iterations": "Max IRLS Iterations",
                "lbl_max_gap_ms": "Max Time Gap (ms)",
                "tip_huber_delta": "Outlier suppression threshold (default 1.345).",
                "tip_max_iterations": "Maximum iterations for IRLS robust solver.",
                "tip_max_gap_ms": "Time gap threshold to reset phase integration.",
                "btn_save": "Save Profile",
                "btn_reset": "Restore Profile",
                "btn_default": "Factory Defaults",
                "btn_save_res": "Save Calibration Result",
                "btn_back": "Back",
                "btn_export": "Export",
            },
        }
# Part 2 of 2
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.radio_auto, 0)
        self.mode_group.addButton(self.radio_manual, 1)
        self.mode_group.idClicked.connect(self._toggle_params_visibility)

        self.btn_start.clicked.connect(self.start_clicked.emit)
        self.btn_save.clicked.connect(self.save_clicked.emit)
        self.btn_reset.clicked.connect(self.reset_clicked.emit)
        self.btn_default.clicked.connect(self.default_clicked.emit)
        self.btn_save_result.clicked.connect(self.save_result_clicked.emit)
        self.btn_back.clicked.connect(self.back_clicked.emit)
        self.btn_export.clicked.connect(lambda: self.export_clicked.emit(self.combo_export_format.currentText().strip()))
        self.chk_use_bias.toggled.connect(self.gyro_bias_toggled.emit)

        for inp in self.param_inputs.values():
            inp.textChanged.connect(self._check_for_modifications)

        self.btn_save_result.setVisible(False)
        self.btn_back.setVisible(False)
        self.btn_save.setVisible(False)
        self.btn_reset.setVisible(False)
        self.btn_default.setVisible(False)

    @staticmethod
    def _refresh_style(widget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def setup_language(self, lang: str = "Russian") -> None:
        lp = self.loc.get(lang, self.loc["English"])
        self.btn_start.setText(lp["btn_start"])
        self.lbl_gyro_title.setText(lp["lbl_gyro_title"])
        self.chk_use_bias.setText(lp["chk_use_bias"])
        self.lbl_algo.setText(lp["lbl_algo"])
        self.radio_auto.setText(lp["mode_auto"])
        self.radio_manual.setText(lp["mode_manual"])
        self.lbl_huber_delta.setText(lp["lbl_huber_delta"])
        self.lbl_max_iterations.setText(lp["lbl_max_iterations"])
        self.lbl_max_gap_ms.setText(lp["lbl_max_gap_ms"])
        self.help_huber_delta.setToolTip(lp["tip_huber_delta"])
        self.help_max_iterations.setToolTip(lp["tip_max_iterations"])
        self.help_max_gap_ms.setToolTip(lp["tip_max_gap_ms"])
        self.btn_save.setText(lp["btn_save"])
        self.btn_reset.setText(lp["btn_reset"])
        self.btn_default.setText(lp["btn_default"])
        self.btn_save_result.setText(lp["btn_save_res"])
        self.btn_back.setText(lp["btn_back"])
        self.btn_export.setText(lp["btn_export"])

    def set_values(self, algo_settings: dict) -> None:
        for k, inp in self.param_inputs.items():
            if k in algo_settings:
                val = str(algo_settings[k])
                inp.setText(val)
                self.original_values[k] = val
        self._check_for_modifications()

    def reset_to_values(self, settings_dict: dict) -> None:
        for k, inp in self.param_inputs.items():
            if k in settings_dict:
                inp.setText(str(settings_dict[k]))
        self._check_for_modifications()

    def reset_modification_state(self) -> None:
        for k, inp in self.param_inputs.items():
            self.original_values[k] = inp.text().strip()
        self._check_for_modifications()

    def _toggle_params_visibility(self) -> None:
        is_manual = self.radio_manual.isChecked()
        self.params_widget.setVisible(is_manual)
        if is_manual:
            self._check_for_modifications()
        else:
            self.btn_save.setVisible(False)
            self.btn_reset.setVisible(False)
            self.btn_default.setVisible(False)

    def _check_for_modifications(self) -> None:
        has_changes = False
        for k, inp in self.param_inputs.items():
            curr, orig = inp.text().strip(), self.original_values.get(k, "")
            if curr == "":
                inp.setProperty("state", "empty")
                has_changes = True
            elif curr != orig:
                inp.setProperty("state", "modified")
                has_changes = True
            else:
                inp.setProperty("state", "normal")
            self._refresh_style(inp)
        is_manual = self.radio_manual.isChecked()
        self.btn_save.setVisible(has_changes and is_manual)
        self.btn_reset.setVisible(has_changes and is_manual)
        self.btn_default.setVisible(has_changes and is_manual)

    def validate_fields(self) -> bool:
        return all(inp.text().strip() != "" for inp in self.param_inputs.values())

    def get_custom_parameters(self) -> dict:
        res = {}
        for k, inp in self.param_inputs.items():
            txt = inp.text().strip()
            try:
                res[k] = float(txt) if "." in txt or "e" in txt.lower() else int(txt)
            except ValueError:
                res[k] = txt
        return res

    def set_mode(self, mode: str) -> None:
        self.radio_auto.setChecked(mode == "auto")
        self.radio_manual.setChecked(mode != "auto")
        self._toggle_params_visibility()

    def get_mode(self) -> str:
        return "auto" if self.radio_auto.isChecked() else "manual"
