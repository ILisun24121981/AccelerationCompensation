# Part 1 of 2
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
import numpy as np
from PyQt6.QtWidgets import QWidget

logger = logging.getLogger(__name__)


class CalibrationSessionManager:
    """Менеджер жизненного цикла JSON-файла сессии для секции acc -> installation_inaccuracy_compensation."""

    def __init__(self, settings_manager, file_manager):
        self.settings_manager = settings_manager
        self.file_manager = file_manager

    def create_empty_session_file(
        self, device_number: str, required_calibrations_number: int = 5, parent: Optional[QWidget] = None
    ) -> Optional[Path]:
        now_ts = datetime.now().strftime("%Y_%m_%d_%H_%M")
        safe_dev = device_number.strip() or "unknown"
        file_name = f"{safe_dev}_calibration_{now_ts}_Empty.json"
        file_path = self.settings_manager.save_result_dir / file_name

        payload = {
            "fileInfo": {
                "device_number": safe_dev,
                "creation_TimeStamp": now_ts,
                "change_TimeStamp": now_ts,
                "required_Calibrations_Number": str(required_calibrations_number),
                "state": "Uncompleted",
            }
        }

        if not self.file_manager.safe_write_json(file_path, payload, parent=parent):
            return None

        self.settings_manager.save_setting("Last Calibration File Path", str(file_path), parent=parent)
        self.settings_manager.calibration_file_path = file_path
        return file_path

    def extract_base_acc_calibration(
        self, session_data: Dict[str, Any]
    ) -> Tuple[np.ndarray, np.ndarray, float]:
        acc_sec = session_data.get("acc")
        if not isinstance(acc_sec, dict):
            return np.zeros(3, dtype=float), np.eye(3, dtype=float), 1000.628

        cal_sec = acc_sec.get("calibration")
        if not isinstance(cal_sec, dict):
            return np.zeros(3, dtype=float), np.eye(3, dtype=float), 1000.628

        g_norm = float(cal_sec.get("norm_value_at_calibration", 1000.628))
        res_block = cal_sec.get("Result")
        if isinstance(res_block, dict) and cal_sec.get("state") == "Completed":
            offsets = np.asarray(res_block.get("offsets", [0.0, 0.0, 0.0]), dtype=float)
            matrix = np.asarray(res_block.get("matrix", np.eye(3).tolist()), dtype=float)
            if offsets.shape == (3,) and matrix.shape == (3, 3):
                return offsets, matrix, g_norm

        return np.zeros(3, dtype=float), np.eye(3, dtype=float), g_norm
# Part 2 of 2
    def update_session_file(
        self, data: Dict[str, Any], parent: Optional[QWidget] = None
    ) -> Optional[Path]:
        current_path = self.settings_manager.calibration_file_path
        if not current_path:
            raise ValueError("Путь к файлу сессии пуст (Last Calibration File Path не задан).")

        now_ts = datetime.now().strftime("%Y_%m_%d_%H_%M")
        file_info = data.setdefault("fileInfo", {})
        file_info["change_TimeStamp"] = now_ts

        has_payload = any(k != "fileInfo" for k in data.keys())
        target_path = current_path

        if has_payload and current_path.stem.endswith("_Empty"):
            clean_stem = current_path.stem[: -len("_Empty")]
            target_path = current_path.with_name(f"{clean_stem}{current_path.suffix}")

        if not self.file_manager.safe_write_json(target_path, data, parent=parent):
            raise IOError(f"Ошибка атомарной записи JSON на диск: {target_path}")

        if target_path != current_path and current_path.is_file():
            self.file_manager.remove_file(current_path, parent=parent)

        self.settings_manager.save_setting("Last Calibration File Path", str(target_path), parent=parent)
        self.settings_manager.calibration_file_path = target_path
        return target_path

    def save_final_radial_results(
        self, radial_results: Dict[str, Any], parent: Optional[QWidget] = None
    ) -> Path:
        """Записывает/перезаписывает только секцию acc -> installation_inaccuracy_compensation."""
        current_path = self.settings_manager.calibration_file_path
        if not current_path or str(current_path) == ".":
            raise FileNotFoundError("Файл сессии не выбран в настройках (пустой путь).")
        if not current_path.is_file():
            raise FileNotFoundError(f"Файл сессии не найден на диске: {current_path}")

        data = self.file_manager.read_json(current_path, parent=parent)
        if not data or not isinstance(data, dict):
            raise ValueError(f"Не удалось прочитать структуру JSON из файла: {current_path.name}")

        acc_section = data.get("acc")
        if not isinstance(acc_section, dict) or not acc_section:
            raise ValueError("В файле сессии отсутствует базовая секция 'acc'.")

        acc_section["installation_inaccuracy_compensation"] = {
            "state": "Completed",
            "timestamp": datetime.now().strftime("%Y_%m_%d_%H_%M"),
            "rmse": radial_results["rmse"],
            "Result": {
                "K": radial_results["K"],
                "K_tang": radial_results["K_tang"],
                "R_mm": radial_results["R_mm"],
                "misalignment_angle_x_deg": radial_results["misalignment_angle_x_deg"],
                "uncertainty_2sigma": {
                    "R_mm_2sigma": radial_results["R_mm_2sigma"],
                    "angle_x_deg_2sigma": radial_results["angle_x_deg_2sigma"],
                },
                "gyro_bias_rps_used": radial_results["gyro_bias_rps_used"],
                "norm_value_used": radial_results["norm_value_used"],
            },
            "applied_algorithm_settings": radial_results["applied_algorithm_settings"],
        }

        file_info = data.setdefault("fileInfo", {})
        required_count = int(file_info.get("required_Calibrations_Number", 1))
        completed_modules = 0
        for k, v in data.items():
            if k == "fileInfo" or not isinstance(v, dict):
                continue
            if v.get("state") == "Completed":
                completed_modules += 1
            else:
                for sub_val in v.values():
                    if isinstance(sub_val, dict) and sub_val.get("state") == "Completed":
                        completed_modules += 1

        if completed_modules >= required_count:
            file_info["state"] = "Completed"

        saved_path = self.update_session_file(data, parent=parent)
        if saved_path is None:
            raise IOError("Сбой при обновлении файла сессии.")
        return saved_path
