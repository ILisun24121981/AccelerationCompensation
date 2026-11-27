import gc
from pathlib import Path
from typing import Dict, Any, Optional

from PyQt6.QtCore import QTranslator, QLocale
from PyQt6.QtWidgets import QApplication, QWidget

from acc_radial.controllers.calibration_controller import CalibrationController
from acc_radial.models.managers.settings_manager import SettingsManager

__all__ = [
    "calibrate",
    "open_settings_window",
    "CalibrationController",
]


def _install_module_translator(app: QApplication, lang: str) -> Optional[QTranslator]:
    """Локально подключает системный словарь Qt (qtbase_ru/en.qm) для диалогов модуля."""
    res_dir = Path(__file__).resolve().parent / "resources"
    qm_name = "qtbase_ru.qm" if lang == "Russian" else "qtbase_en.qm"
    qm_path = res_dir / qm_name

    translator = QTranslator(app)
    if qm_path.is_file() and translator.load(str(qm_path)):
        app.installTranslator(translator)
        return translator

    locale = QLocale(QLocale.Language.Russian if lang == "Russian" else QLocale.Language.English)
    if translator.load(locale, "qtbase", "_", str(res_dir)):
        app.installTranslator(translator)
        return translator
    return None


def open_settings_window(parent_window: Optional[QWidget] = None) -> None:
    """Публичная точка входа: открывает окно глобальных настроек среды калибровки."""
    app = QApplication.instance()
    created_app = False
    if app is None:
        app = QApplication([])
        created_app = True

    settings_mgr = SettingsManager(parent=parent_window)
    translator = _install_module_translator(app, settings_mgr.current_lang)
    controller: Optional[CalibrationController] = None

    try:
        controller = CalibrationController(parent_window=parent_window)
        controller.show_settings_dialog()
    finally:
        if controller is not None:
            controller.shutdown_session()
            controller = None
        if translator is not None:
            app.removeTranslator(translator)
            translator = None
        gc.collect()
        if created_app:
            app.quit()


def calibrate(raw_data_dict: Dict[str, Any], parent_window: Optional[QWidget] = None) -> bool:
    """
    Публичная точка входа для хост-приложения.
    Принимает raw_data_dict: {'time_ms': ..., 'ax': ..., 'ay': ..., 'az': ..., 'rpm': ...}
    """
    app = QApplication.instance()
    created_app = False
    if app is None:
        app = QApplication([])
        created_app = True

    settings_mgr = SettingsManager(parent=parent_window)
    translator = _install_module_translator(app, settings_mgr.current_lang)
    controller: Optional[CalibrationController] = None

    try:
        controller = CalibrationController(parent_window=parent_window)
        if not controller.handle_startup_session(force_settings=False):
            return False

        controller.start_application(raw_data_dict)
        if controller.view is not None:
            controller.view.exec()
        return True
    finally:
        if controller is not None:
            controller.shutdown_session()
            controller = None
        if translator is not None:
            app.removeTranslator(translator)
            translator = None
        gc.collect()
        if created_app:
            app.quit()
