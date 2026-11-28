import os
import json
import logging
from pathlib import Path
from typing import Dict, Any
from acc_radial.views.logic.errors import ManagersErrors


class SettingsManager:
    """Менеджер управления глобальными настройками среды модуля AccRadial."""

    def __init__(self, parent=None):
        if os.name == "nt":
            base_app_data = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
        else:
            env_xdg = os.environ.get("XDG_CONFIG_HOME")
            base_app_data = Path(env_xdg) if env_xdg else Path.home() / ".config"

        self.root_module_dir = base_app_data / "RssCalibrationSettings"
        try:
            self.root_module_dir.mkdir(parents=True, exist_ok=True)
            logging.info(f"📁 Папка настроек RssCalibrationSettings готова: {self.root_module_dir}")
        except Exception as e:
            dialog = ManagersErrors(f"Инициализация папки настроек ({self.root_module_dir})", str(e), parent)
            dialog.exec()
            raise RuntimeError(f"Критический сбой инициализации среды: {str(e)}")

        self.app_settings_path = self.root_module_dir / "AppSettings.json"
        self.calibration_settings_path = self.root_module_dir / "AccRadialSettings.json"
        self.default_save_dir = base_app_data / "RssCalibrationFiles"

        self.current_lang = "Russian"
        self.save_result_dir = self.default_save_dir
        self.calibration_file_path = Path("")

        self.ensure_default_files(parent)
        self.load_settings(parent)

    def validate_environment(self) -> bool:
        return (
            self.app_settings_path.is_file()
            and self.app_settings_path.stat().st_size > 0
            and self.calibration_settings_path.is_file()
            and self.calibration_settings_path.stat().st_size > 0
        )

    def load_settings(self, parent=None) -> None:
        if not self.app_settings_path.is_file():
            return
        try:
            with open(self.app_settings_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            lang = data.get("Language", "Russian")
            self.current_lang = "English" if lang == "Eng" else lang

            res_dir = data.get("Calibration result folder", str(self.default_save_dir))
            self.save_result_dir = Path(res_dir).resolve() if res_dir else self.default_save_dir

            raw_path = data.get("Last Calibration File Path", "")
            if raw_path:
                abs_raw_path = Path(raw_path).resolve()
                if not abs_raw_path.is_file():
                    self.calibration_file_path = Path("")
                    self.save_setting("Last Calibration File Path", "", parent)
                else:
                    self.calibration_file_path = abs_raw_path
            else:
                self.calibration_file_path = Path("")

            if self.save_result_dir.is_absolute():
                self.save_result_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            self.calibration_file_path = Path("")
            dialog = ManagersErrors("Парсинг файла глобальных настроек (AppSettings.json)", str(e), parent)
            dialog.exec()
            raise RuntimeError(f"Критическая ошибка конфигурации: {str(e)}")

    def save_setting(self, key: str, value: Any, parent=None) -> None:
        try:
            data = {}
            if self.app_settings_path.is_file():
                with open(self.app_settings_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

            data[key] = str(value) if isinstance(value, Path) else value

            tmp_path = self.app_settings_path.with_suffix(".json.tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            tmp_path.replace(self.app_settings_path)
        except Exception as e:
            dialog = ManagersErrors(f"Сохранение параметра '{key}' в AppSettings.json", str(e), parent)
            dialog.exec()
            raise RuntimeError(f"Критическая ошибка сохранения параметра: {str(e)}")

    def load_calibration_settings(self) -> Dict[str, Any]:
        if self.calibration_settings_path.is_file():
            try:
                with open(self.calibration_settings_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_calibration_settings(self, current_settings: Dict[str, Any], parent=None) -> None:
        try:
            tmp_path = self.calibration_settings_path.with_suffix(".json.tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(current_settings, f, indent=4, ensure_ascii=False)
            tmp_path.replace(self.calibration_settings_path)
        except Exception as e:
            dialog = ManagersErrors("Сохранение конфигурации в AccRadialSettings.json", str(e), parent)
            dialog.exec()
            raise RuntimeError(f"Критическая ошибка сохранения конфигурации: {str(e)}")

    def ensure_default_files(self, parent=None) -> None:
        try:
            self.root_module_dir.mkdir(parents=True, exist_ok=True)
            self.default_save_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            dialog = ManagersErrors("Создание дефолтных директорий конфигурации", str(e), parent)
            dialog.exec()
            raise RuntimeError(f"Ошибка создания дефолтных каталогов: {str(e)}")

        if not self.app_settings_path.is_file() or self.app_settings_path.stat().st_size == 0:
            default_settings = {
                "Language": "Russian",
                "Calibration result folder": str(self.default_save_dir),
                "Last Calibration File Path": "",
            }
            try:
                with open(self.app_settings_path, "w", encoding="utf-8") as f:
                    json.dump(default_settings, f, indent=4, ensure_ascii=False)
            except Exception:
                pass

        if not self.calibration_settings_path.is_file() or self.calibration_settings_path.stat().st_size == 0:
            default_algo_settings = {
                "calibration_type": "auto",
                "huber_delta": 1.345,
                "max_iterations": 20,
                "max_gap_ms": 500.0,
                "g_si": 9.80665,
            }
            try:
                with open(self.calibration_settings_path, "w", encoding="utf-8") as f:
                    json.dump(default_algo_settings, f, indent=4, ensure_ascii=False)
            except Exception:
                pass
