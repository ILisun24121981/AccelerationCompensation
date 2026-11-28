# Part 1 of 2
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
import numpy as np
from PyQt6.QtWidgets import QWidget

logger = logging.getLogger(__name__)


class CalibrationSessionManager:
    """Менеджер жизненного цикла JSON-файла сессии для секции acc -> Radial."""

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
    def prepare_override_session(
        self, current_path: Path, data: Dict[str, Any], parent: Optional[QWidget] = None
    ) -> bool:
        file_info = data.get("fileInfo", {})
        now_ts = datetime.now().strftime("%Y_%m_%d_%H_%M")
        device_number = str(file_info.get("device_number", "unknown")).strip() or "unknown"
        req_count = str(file_info.get("required_Calibrations_Number", "5"))

        if file_info.get("state") == "Completed":
            self.settings_manager.save_setting("Last Calibration File Path", "", parent=parent)
            new_data = json.loads(json.dumps(data))
            if isinstance(new_data.get("acc"), dict):
                new_data["acc"].pop("Radial", None)
                if not new_data["acc"]:
                    new_data.pop("acc", None)

            new_info = new_data.setdefault("fileInfo", {})
            new_info["device_number"] = device_number
            new_info["creation_TimeStamp"] = now_ts
            new_info["change_TimeStamp"] = now_ts
            new_info["required_Calibrations_Number"] = req_count
            new_info["state"] = "Uncompleted"

            has_other_sections = any(k != "fileInfo" for k in new_data.keys())
            suffix_tag = "" if has_other_sections else "_Empty"
            new_path = (
                self.settings_manager.save_result_dir / f"{device_number}_calibration_{now_ts}{suffix_tag}.json"
            )

            if not self.file_manager.safe_write_json(new_path, new_data, parent=parent):
                return False

            self.settings_manager.save_setting("Last Calibration File Path", str(new_path), parent=parent)
            self.settings_manager.calibration_file_path = new_path
            return True

        updated_data = dict(data)
        if isinstance(updated_data.get("acc"), dict):
            acc_copy = dict(updated_data["acc"])
            acc_copy.pop("Radial", None)
            if acc_copy:
                updated_data["acc"] = acc_copy
            else:
                updated_data.pop("acc", None)

        has_other_sections = any(k != "fileInfo" for k in updated_data.keys())
        if has_other_sections:
            updated_data["fileInfo"] = dict(file_info)
            updated_data["fileInfo"]["change_TimeStamp"] = now_ts
            updated_data["fileInfo"]["state"] = "Uncompleted"
            return self.file_manager.safe_write_json(current_path, updated_data, parent=parent)

        self.settings_manager.save_setting("Last Calibration File Path", "", parent=parent)
        self.file_manager.remove_file(current_path, parent=parent)
        return (
            self.create_empty_session_file(
                device_number=device_number,
                required_calibrations_number=int(req_count),
                parent=parent,
            )
            is not None
        )

    def update_session_file(
        self, data: Dict[str, Any], parent: Optional[QWidget] = None
    ) -> Optional[Path]:
        current_path = self.settings_manager.calibration_file_path
        if not current_path:
            return None

        now_ts = datetime.now().strftime("%Y_%m_%d_%H_%M")
        file_info = data.setdefault("fileInfo", {})
        file_info["change_TimeStamp"] = now_ts

        has_payload = any(k != "fileInfo" for k in data.keys())
        target_path = current_path

        if has_payload and current_path.stem.endswith("_Empty"):
            clean_stem = current_path.stem[: -len("_Empty")]
            target_path = current_path.with_name(f"{clean_stem}{current_path.suffix}")

        if not self.file_manager.safe_write_json(target_path, data, parent=parent):
            return None

        if target_path != current_path and current_path.is_file():
            self.file_manager.remove_file(current_path, parent=parent)

        self.settings_manager.save_setting("Last Calibration File Path", str(target_path), parent=parent)
        self.settings_manager.calibration_file_path = target_path
        return target_path

    def save_final_radial_results(
        self, radial_results: Dict[str, Any], parent: Optional[QWidget] = None
    ) -> Optional[Path]:
        """Записывает результаты в секцию acc -> Radial с ключом коэффициентов 'K'."""
        current_path = self.settings_manager.calibration_file_path
        if not current_path or not current_path.is_file():
            return None

        data = self.file_manager.read_json(current_path, parent=parent)
        if not data:
            return None

        acc_section = data.setdefault("acc", {})
        if not isinstance(acc_section, dict):
            acc_section = {}
            data["acc"] = acc_section

        acc_section["Radial"] = {
            "state": "Completed",
            "timestamp": datetime.now().strftime("%Y_%m_%d_%H_%M"),
            "rmse": radial_results["rmse"],
            "Result": {
                "K": radial_results["K"],
                "R_mm": radial_results["R_mm"],
                "misalignment_angle_x_deg": radial_results["misalignment_angle_x_deg"],
                "uncertainty_2sigma": {
                    "R_mm_2sigma": radial_results["R_mm_2sigma"],
                    "angle_x_deg_2sigma": radial_results["angle_x_deg_2sigma"],
                },
                "tangential_coeff": radial_results["tangential_coeff"],
                "used_gyro_bias_rps": radial_results["used_gyro_bias_rps"],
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

        return self.update_session_file(data, parent=parent)
