import gc
from pathlib import Path
from typing import Optional
import numpy as np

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


def open_settings_window(
    parent_window: Optional[QWidget] = None,
    project_root: Optional[str] = None,
) -> None:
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
        controller = CalibrationController(
            parent_window=parent_window,
            project_root=project_root,
        )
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


def calibrate(
    x: np.ndarray,
    y: np.ndarray,
    z: np.ndarray,
    f: np.ndarray,
    parent_window: Optional[QWidget] = None,
    project_root: Optional[str] = None,
) -> bool:
    """
    Публичная точка входа для хост-приложения.
    Принимает 4 массива: x, y, z (акселерометр) и f (скорость вращения rpm).
    """
    app = QApplication.instance()
    created_app = False
    if app is None:
        app = QApplication([])
        created_app = True

    x_arr = np.asarray(x, dtype=float).ravel()
    y_arr = np.asarray(y, dtype=float).ravel()
    z_arr = np.asarray(z, dtype=float).ravel()
    f_arr = np.asarray(f, dtype=float).ravel()

    settings_mgr = SettingsManager(parent=parent_window)
    translator = _install_module_translator(app, settings_mgr.current_lang)
    controller: Optional[CalibrationController] = None

    try:
        controller = CalibrationController(
            parent_window=parent_window,
            project_root=project_root,
        )
        if not controller.handle_startup_session(force_settings=False):
            return False

        # Формируем временную шкалу (мс) по частоте дискретизации из настроек (по умолчанию 100 Гц -> 10 мс)
        sample_rate = float(controller.model.algo_settings.get("sampling_rate", 100.0))
        dt_ms = 1000.0 / max(sample_rate, 1.0)
        t_ms = np.arange(len(x_arr), dtype=float) * dt_ms

        raw_data_dict = {
            "time_ms": t_ms,
            "ax": x_arr,
            "ay": y_arr,
            "az": z_arr,
            "rpm": f_arr,
        }

        controller.start_application(raw_data_dict)
        if controller.view is not None:
            controller.view.exec()
        return True
    finally:
        if controller is not None:
            controller.shutdown_session()
            controller = None
        del x_arr, y_arr, z_arr, f_arr
        if translator is not None:
            app.removeTranslator(translator)
            translator = None
        gc.collect()
        if created_app:
            app.quit()
