# src/acc_radial/controllers/calibration_controller.py — Часть 1 из 4
import os
from pathlib import Path
from typing import Dict, Any, Optional
import numpy as np

from PyQt6.QtCore import QObject, Qt
from PyQt6.QtWidgets import QWidget, QFileDialog

from acc_radial.models.calibration_model import CalibrationModel
from acc_radial.models.managers.settings_manager import SettingsManager
from acc_radial.models.managers.calibration_file_manager import CalibrationFileManager
from acc_radial.models.managers.calibration_session_manager import CalibrationSessionManager
from acc_radial.controllers.session_workflow_controller import SessionWorkflowController
from acc_radial.views.logic.calibration_view import CalibrationView


class CalibrationController(QObject):
    """Центральный контроллер модуля калибровки центробежного ускорения (AccRadial)."""

    def __init__(self, parent_window: Optional[QWidget] = None, project_root: Optional[str] = None):
        super().__init__()
        self._parent_window = parent_window
        self.base_dir = Path(project_root) if project_root else Path(os.getcwd())

        self.settings_manager = SettingsManager(parent=self._parent_window)
        self.file_manager = CalibrationFileManager()
        self.session_manager = CalibrationSessionManager(self.settings_manager, self.file_manager)
        self.workflow_controller = SessionWorkflowController(
            self.settings_manager, self.file_manager, self.session_manager
        )

        self.model = CalibrationModel()
        self.fallback_defaults = self.settings_manager.load_calibration_settings()
        self.model.algo_settings.update(self.fallback_defaults)

        self.view: Optional[CalibrationView] = None

    @staticmethod
    def _format_matrix_lines(mat: np.ndarray) -> str:
        """Форматирует матрицу 3x3 для читаемого вывода в лог."""
        rows = []
        for row in mat:
            rows.append("    [" + ", ".join(f"{val:10.6f}" for val in row) + "]")
        return "\n".join(rows)

    def _log_session_calibration_details(
        self, file_path: Path, offsets: np.ndarray, matrix: np.ndarray, g_norm: float, is_changed: bool = False
    ) -> None:
        """Выводит в лог информацию о привязанном файле сессии, матрице и смещениях базовой калибровки."""
        if not self.view:
            return
        is_ru = self.settings_manager.current_lang == "Russian"
        off_str = "[" + ", ".join(f"{val:.4f}" for val in offsets) + "]"

        if is_ru:
            header = (
                f"Файл сессии изменён ({file_path.name}). Коэффициенты базовой калибровки загружены (G_norm = {g_norm:.3f} мГ)."
                if is_changed
                else f"Файл сессии привязан ({file_path.name}). Коэффициенты базовой калибровки загружены (G_norm = {g_norm:.3f} мГ)."
            )
            msg = (
                f"{header}\n"
                f"  • Матрица калибровки (calibration_matrix):\n{self._format_matrix_lines(matrix)}\n"
                f"  • Вектор смещений (calibration_offset): {off_str}"
            )
        else:
            header = (
                f"Session file changed ({file_path.name}). Baseline calibration coefficients loaded (G_norm = {g_norm:.3f} mG)."
                if is_changed
                else f"Session file linked ({file_path.name}). Baseline calibration coefficients loaded (G_norm = {g_norm:.3f} mG)."
            )
            msg = (
                f"{header}\n"
                f"  • Calibration matrix (calibration_matrix):\n{self._format_matrix_lines(matrix)}\n"
                f"  • Offset vector (calibration_offset): {off_str}"
            )

        self.view.display_message(msg)
# src/acc_radial/controllers/calibration_controller.py — Часть 2 из 4
    def _ensure_view(self) -> CalibrationView:
        if self.view is None:
            self.view = CalibrationView(parent=self._parent_window)
            self.view.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
            self.model.logger = self.view.display_message

            self.view.start_clicked.connect(self._on_start_clicked)
            self.view.save_clicked.connect(self._on_save_clicked)
            self.view.reset_clicked.connect(self._on_reset_clicked)
            self.view.default_clicked.connect(self._on_default_clicked)
            self.view.save_result_clicked.connect(self._on_save_result_clicked)
            self.view.back_clicked.connect(self._on_back_clicked)
            self.view.change_file_clicked.connect(self._on_change_file_clicked)
            self.view.export_clicked.connect(self._on_export_clicked)
            self.view.gyro_region_changed.connect(self._on_gyro_region_changed)
        return self.view

    def show_settings_dialog(self) -> None:
        self.workflow_controller.show_settings_dialog()

    def handle_startup_session(self, force_settings: bool = False) -> bool:
        if force_settings or not self.settings_manager.validate_environment():
            self.settings_manager.ensure_default_files(parent=self._parent_window)
            self.settings_manager.load_settings(parent=self._parent_window)

        c_path = self.settings_manager.calibration_file_path
        if c_path and c_path.is_file():
            return self.workflow_controller.process_file_and_override_check(
                is_new_file=False, parent=self._parent_window
            )
        return self.workflow_controller.run_interactive_file_selection(parent=self._parent_window)

    def start_application(self, raw_data_dict: Dict[str, Any]) -> None:
        view = self._ensure_view()
        self.model.load_data(raw_data_dict)

        session_path = self.settings_manager.calibration_file_path
        file_data = self.file_manager.read_json(session_path, view)
        device_number = (
            file_data.get("fileInfo", {}).get("device_number", "unknown").strip() if file_data else "unknown"
        )

        offsets, matrix, g_norm = self.session_manager.extract_base_acc_calibration(file_data)
        self.model.set_base_acc_calibration(offsets, matrix, g_norm)

        active_lang = self.settings_manager.current_lang
        is_ru = active_lang == "Russian"

        view.setup_ui_language(active_lang)
        view.set_calibration_mode_ui(self.model.algo_settings.get("calibration_type", "auto"))
        view.generate_parameter_fields(self.model.algo_settings)
        view.update_file_context(
            device_number=device_number, result_path=session_path
        )

        t_ms = np.asarray(raw_data_dict["time_ms"], dtype=float)
        rpm = np.asarray(raw_data_dict["rpm"], dtype=float)
        ax_raw = np.asarray(raw_data_dict["ax"], dtype=float)
        ay_raw = np.asarray(raw_data_dict["ay"], dtype=float)
        az_raw = np.asarray(raw_data_dict["az"], dtype=float)

        total_points = len(t_ms)
        view.display_message(
            f"Загружено {total_points} точек" if is_ru else f"Loaded {total_points} points"
        )
        self._log_session_calibration_details(
            file_path=session_path, offsets=offsets, matrix=matrix, g_norm=g_norm, is_changed=False
        )
        view.display_message(
            "Выделите участок покоя на графике скорости и нажмите «Старт калибровки»."
            if is_ru
            else "Select static gyro interval on the speed plot and click 'Start Calibration'."
        )

        t_rel = (t_ms - float(t_ms.item(0))) / 1000.0 if len(t_ms) > 0 else np.array([])
        rps = rpm / 60.0

        view.display_raw_initial_plots(t_rel=t_rel, rps=rps, ax_raw=ax_raw, ay_raw=ay_raw, az_raw=az_raw)

        t_min, t_max = view.get_gyro_region()
        self._on_gyro_region_changed(t_min, t_max, True)
# src/acc_radial/controllers/calibration_controller.py — Часть 3 из 4
    def _on_change_file_clicked(self) -> None:
        if not self.view or not self.model:
            return
        prev_path = self.settings_manager.calibration_file_path
        self.workflow_controller.last_abort_reason = None

        changed = self.workflow_controller.run_interactive_file_selection(parent=self.view)
        if not changed:
            if self.workflow_controller.last_abort_reason in ("missing_acc", "uncompleted_acc"):
                self.view.reject()
                return
            if prev_path and prev_path.is_file():
                self.settings_manager.save_setting("Last Calibration File Path", str(prev_path), parent=self.view)
                self.settings_manager.calibration_file_path = prev_path
            return

        new_path = self.settings_manager.calibration_file_path
        file_data = self.file_manager.read_json(new_path, self.view)
        device_number = (
            file_data.get("fileInfo", {}).get("device_number", "unknown").strip() if file_data else "unknown"
        )
        offsets, matrix, g_norm = self.session_manager.extract_base_acc_calibration(file_data)
        self.model.set_base_acc_calibration(offsets, matrix, g_norm)
        self.view.update_file_context(device_number=device_number, result_path=new_path)

        self._log_session_calibration_details(
            file_path=new_path, offsets=offsets, matrix=matrix, g_norm=g_norm, is_changed=True
        )

    def _on_gyro_region_changed(self, t_min: float, t_max: float, enabled: bool) -> None:
        if not self.view or not self.model:
            return
        if not enabled:
            self.model.gyro_bias_rps = 0.0
            self.view.update_gyro_bias_info(0.0, 0, False)
            return
        bias_rps, count = self.model.set_gyro_bias_from_region(t_min, t_max)
        self.view.update_gyro_bias_info(bias_rps, count, True)

    def _on_start_clicked(self) -> None:
        if not self.view:
            return
        if not self.view.validate_fields():
            is_ru = self.settings_manager.current_lang == "Russian"
            self.view.display_error(
                "Действие отклонено! Заполните пустые поля." if is_ru else "Action rejected! Fill empty fields."
            )
            return

        current_mode = self.view.get_selected_calibration_mode()
        self.model.algo_settings["calibration_type"] = current_mode
        if current_mode == "manual":
            self.model.algo_settings.update(self.view.get_custom_parameters())

        is_ru = self.settings_manager.current_lang == "Russian"
        t_min, t_max = self.view.get_gyro_region()
        if self.view.panel.chk_use_bias.isChecked():
            self.view.display_message(
                f"Ноль гироскопа зафиксирован: bias = {self.model.gyro_bias_rps:.6f} об/с "
                f"(интервал [{t_min:.2f} : {t_max:.2f}] с)"
                if is_ru
                else f"Gyro zero fixed: bias = {self.model.gyro_bias_rps:.6f} rps "
                f"(interval [{t_min:.2f} : {t_max:.2f}] s)"
            )
        else:
            self.view.display_message(
                "Компенсация нуля гироскопа отключена (bias = 0.000000 об/с)."
                if is_ru
                else "Gyro zero bias compensation disabled (bias = 0.000000 rps)."
            )

        self.view.display_message("Запуск робастного МНК..." if is_ru else "Running robust Huber IRLS...")
        self.view.btn_start.setEnabled(False)
        res = self.model.run_calibration()
        self.view.btn_start.setEnabled(True)

        if res is None:
            self.view.display_error("[ОШИБКА]: Не удалось выполнить расчет." if is_ru else "[ERROR]: Calculation failed.")
            return

        valid_mask = res["valid_mask"]
        raw_valid = {
            "ax": np.asarray(self.model.raw_data["ax"], dtype=float)[valid_mask],
            "ay": np.asarray(self.model.raw_data["ay"], dtype=float)[valid_mask],
            "az": np.asarray(self.model.raw_data["az"], dtype=float)[valid_mask],
        }

        self.view.display_results(res)
        self.view.btn_save_result.setVisible(True)
        self.view.btn_back.setVisible(True)
        self.view.display_calibration_plots(res, raw_valid)

# src/acc_radial/controllers/calibration_controller.py — Часть 4 из 4
    def _on_back_clicked(self) -> None:
        if not self.view or not self.model:
            return
        self.model.reset_calibration_stage()
        t_ms = np.asarray(self.model.raw_data["time_ms"], dtype=float)
        t_rel = (t_ms - float(t_ms.item(0))) / 1000.0 if len(t_ms) > 0 else np.array([])
        self.view.clear_calibration_plots(
            ax_raw=np.asarray(self.model.raw_data["ax"], dtype=float),
            ay_raw=np.asarray(self.model.raw_data["ay"], dtype=float),
            az_raw=np.asarray(self.model.raw_data["az"], dtype=float),
            t_rel=t_rel,
        )
        self.view.btn_save_result.setVisible(False)
        self.view.btn_back.setVisible(False)
        is_ru = self.settings_manager.current_lang == "Russian"
        total_points = len(t_ms)
        self.view.display_message(
            f"Возврат к выбору интервала покоя и параметров. Загружено {total_points} точек."
            if is_ru
            else f"Returned to static interval and parameter selection. Loaded {total_points} points."
        )

    def _on_save_clicked(self) -> None:
        if not self.view or not self.view.validate_fields():
            return
        self.model.algo_settings.update(self.view.get_custom_parameters())
        self.settings_manager.save_calibration_settings(self.model.algo_settings, parent=self.view)
        self.view.reset_modification_state()
        is_ru = self.settings_manager.current_lang == "Russian"
        self.view.display_message("Профиль параметров сохранен." if is_ru else "Parameter profile saved.")

    def _on_reset_clicked(self) -> None:
        if not self.view:
            return
        fresh = self.settings_manager.load_calibration_settings() or self.fallback_defaults
        self.model.algo_settings.update(fresh)
        self.view.reset_to_values(fresh)
        self.view.generate_parameter_fields(fresh)

    def _on_default_clicked(self) -> None:
        if not self.view:
            return
        defaults = {
            "calibration_type": "auto",
            "huber_delta": 1.345,
            "max_iterations": 20,
            "max_gap_ms": 500.0,
            "g_si": 9.80665,
        }
        self.view.reset_to_values(defaults)

    def _on_export_clicked(self, file_ext: str) -> None:
        if not self.view or not self.model or not self.model.last_results:
            return
        is_ru = self.settings_manager.current_lang == "Russian"
        ext = file_ext.lower() if file_ext.startswith(".") else f".{file_ext.lower()}"
        base_dir = str(self.settings_manager.save_result_dir)
        save_path_str, _ = QFileDialog.getSaveFileName(
            self.view,
            "Экспорт очищенных данных" if is_ru else "Export Compensated Data",
            str(Path(base_dir) / f"acc_radial_compensated{ext}"),
            "CSV Files (*.csv)" if ext == ".csv" else "Text Files (*.txt)",
        )
        if not save_path_str:
            return
        save_path = Path(save_path_str)
        if self.file_manager.export_points_stream(save_path, self.model.iter_export_rows(), ext, parent=self.view):
            self.view.display_message(
                f"Экспортировано в {save_path.name}" if is_ru else f"Exported to {save_path.name}"
            )

    def _on_save_result_clicked(self) -> None:
        is_ru = self.settings_manager.current_lang == "Russian"
        if not self.model or not self.model.last_results:
            if self.view:
                self.view.display_error(
                    "[ОШИБКА ЗАПИСИ]: Нет рассчитанных результатов калибровки для сохранения."
                    if is_ru
                    else "[SAVE ERROR]: No calculated calibration results to save."
                )
            return

        res = self.model.last_results
        try:
            payload = {
                "rmse": float(res["rmse"]),
                "K": res["K_vec"].tolist(),
                "K_tang": res["K_tang_vec"].tolist(),
                "R_mm": res["R_mm_vec"].tolist(),
                "misalignment_angle_x_deg": float(res["angle_deg"]),
                "R_mm_2sigma": [2.0 * float(res["rx_se"]), 2.0 * float(res["ry_se"]), 2.0 * float(res["rz_se"])],
                "angle_x_deg_2sigma": 2.0 * float(res["angle_se_deg"]),
                "gyro_bias_rps_used": float(res["gyro_bias_rps"]),
                "norm_value_used": float(res["g_norm_mg"]),
                "applied_algorithm_settings": dict(self.model.algo_settings),
            }
            saved_path = self.session_manager.save_final_radial_results(payload, parent=self.view)

            if self.view:
                self.view.accept()

            # self.settings_manager.save_setting("Last Calibration File Path", "", parent=self._parent_window)
            # self.settings_manager.calibration_file_path = Path("")

            self.workflow_controller.show_save_success(
                filename=saved_path.name,
                parent=self._parent_window,
            )
        except Exception as e:
            err_msg = (
                f"[ОШИБКА ЗАПИСИ РЕЗУЛЬТАТОВ В JSON]: Не удалось сохранить секцию acc.installation_inaccuracy_compensation. Причина: {type(e).__name__}: {e}"
                if is_ru
                else f"[JSON SAVE ERROR]: Failed to save acc.installation_inaccuracy_compensation section. Reason: {type(e).__name__}: {e}"
            )
            if self.view:
                self.view.display_error(err_msg)

    def shutdown_session(self) -> None:
        if self.view:
            self.view.cleanup_resources()
            self.view = None
        if self.workflow_controller:
            self.workflow_controller.shutdown()
            self.workflow_controller = None
        if self.model:
            self.model.clear_ram()
            self.model = None
        self.settings_manager = None
        self.file_manager = None
        self.session_manager = None
