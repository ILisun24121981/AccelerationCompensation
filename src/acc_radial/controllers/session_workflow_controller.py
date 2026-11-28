# Part 1 of 2
from pathlib import Path
from typing import Optional
from PyQt6.QtWidgets import QWidget, QDialog, QFileDialog

from acc_radial.views.logic.select_file_dialog import SelectFileDialog
from acc_radial.views.logic.create_file_dialog import CreateFileDialog
from acc_radial.views.logic.start_dialog import StartDialog
from acc_radial.views.logic.save_success_dialog import SaveSuccessDialog


class SessionWorkflowController:
    """Контроллер диалогов выбора и верификации файла сессии для секции acc.installation_inaccuracy_compensation."""

    def __init__(self, settings_manager, file_manager, session_manager):
        self.settings_manager = settings_manager
        self.file_manager = file_manager
        self.session_manager = session_manager

    def show_settings_dialog(self) -> None:
        from acc_radial.views.logic.settings_dialog import SettingsDialog
        current_data = {
            "Language": self.settings_manager.current_lang,
            "Calibration result folder": str(self.settings_manager.save_result_dir),
        }
        dlg = SettingsDialog(current_data)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            updated = dlg.get_configured_settings()
            self.settings_manager.save_setting("Language", updated["Language"])
            self.settings_manager.save_setting("Calibration result folder", updated["Calibration result folder"])
            self.settings_manager.load_settings()

    def run_interactive_file_selection(self, parent: Optional[QWidget] = None) -> bool:
        lang = self.settings_manager.current_lang
        while True:
            dlg = SelectFileDialog(lang=lang, parent=parent)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return False

            if dlg.result_mode == "select":
                file_path_str, _ = QFileDialog.getOpenFileName(
                    parent,
                    "Выбор файла сессии калибровки" if lang == "Russian" else "Select Calibration Session File",
                    str(self.settings_manager.save_result_dir),
                    "JSON Files (*.json)",
                )
                if not file_path_str:
                    continue

                selected_path = Path(file_path_str)
                self.settings_manager.save_setting(
                    "Last Calibration File Path", str(selected_path), parent=parent
                )
                self.settings_manager.calibration_file_path = selected_path
                if self.process_file_and_override_check(is_new_file=False, parent=parent):
                    return True

            elif dlg.result_mode == "create":
                create_dlg = CreateFileDialog(lang=lang, parent=parent)
                if create_dlg.exec() == QDialog.DialogCode.Accepted:
                    created_path = self.session_manager.create_empty_session_file(
                        device_number=create_dlg.device_number,
                        required_calibrations_number=5,
                        parent=parent,
                    )
                    if created_path is not None:
                        return self.process_file_and_override_check(is_new_file=False, parent=parent)
            else:
                return False
# Part 2 of 2
    def process_file_and_override_check(
        self, is_new_file: bool = False, parent: Optional[QWidget] = None
    ) -> bool:
        current_path = self.settings_manager.calibration_file_path
        if not current_path or not current_path.is_file():
            return self.run_interactive_file_selection(parent=parent)

        data = self.file_manager.read_json(current_path, parent=parent)
        if not data or "fileInfo" not in data:
            self.settings_manager.save_setting("Last Calibration File Path", "", parent=parent)
            self.settings_manager.calibration_file_path = Path("")
            return self.run_interactive_file_selection(parent=parent)

        device_number = str(data.get("fileInfo", {}).get("device_number", "unknown")).strip() or "unknown"
        acc_section = data.get("acc")

        if not isinstance(acc_section, dict) or not acc_section:
            mode = "missing_acc"
        else:
            comp_block = acc_section.get("installation_inaccuracy_compensation")
            is_completed = isinstance(comp_block, dict) and comp_block.get("state") == "Completed"
            mode = "overwrite" if is_completed else "ready"

        start_dlg = StartDialog(
            device_number=device_number,
            result_path=current_path,
            lang=self.settings_manager.current_lang,
            mode=mode,
            parent=parent,
        )
        res = start_dlg.exec()

        if start_dlg.is_closed_by_x:
            return False

        if res != QDialog.DialogCode.Accepted:
            self.settings_manager.save_setting("Last Calibration File Path", "", parent=parent)
            self.settings_manager.calibration_file_path = Path("")
            return self.run_interactive_file_selection(parent=parent)

        if mode == "missing_acc":
            return False

        return True

    def show_save_success(self, filename: str, parent: Optional[QWidget] = None) -> None:
        dlg = SaveSuccessDialog(
            filename=filename,
            folder_path=str(self.settings_manager.save_result_dir),
            lang=self.settings_manager.current_lang,
            parent=parent,
        )
        dlg.exec()

    def shutdown(self) -> None:
        self.settings_manager = None
        self.file_manager = None
        self.session_manager = None
