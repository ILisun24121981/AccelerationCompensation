import os
import sys
import subprocess
from pathlib import Path
from PyQt6.QtWidgets import QDialog
from acc_radial.views.generated.ui_calibration_override_dialog import Ui_CalibrationOverrideDialog


class CalibrationOverrideDialog(QDialog, Ui_CalibrationOverrideDialog):
    """Модальное окно верификации сессии магнетометра перед запуском или перезаписью."""

    def __init__(
        self,
        device_number: str,
        result_path: Path,
        lang: str = "Russian",
        is_completed: bool = False,
        is_duplicate_on_create: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.setupUi(self)
        self.is_closed_by_x = True
        self._abs_path = Path(result_path).resolve()
        self._is_completed = is_completed

        self.loc = {
            "Russian": {
                "title": "Предупреждение",
                "device_lbl": "Номер прибора:",
                "existing_notice": "Для введенного номера уже существует файл, будет выбран он.",
                "msg_blocked": "<br><b>Выбран файл сессии для проведения расчетов.</b><br><br>"
                               "Матрицы калибровки магнетометра будут автоматически рассчитаны и добавлены в этот файл сессии.",
                "msg_overwrite": "<br><b>В данной сессии калибровки уже выполнена калибровка магнетометра.</b><br><br>"
                                 "Повторный запуск процесса приведет к необходимости повторно произвести все калибровки, относящиеся к магнетометру.",
                "btn_cancel": "Сменить файл калибровки",
                "btn_ok": "ОК",
                "btn_overwrite": "Перезаписать",
            },
            "English": {
                "title": "Warning",
                "device_lbl": "Device Number:",
                "existing_notice": "A file for the entered device number already exists; it will be selected.",
                "msg_blocked": "<br><b>Device session file selected for execution.</b><br><br>"
                               "Magnetometer calibration matrices will be computed and appended to this session file.",
                "msg_overwrite": "<br><b>Magnetometer calibration has already been completed in this calibration session.</b><br><br>"
                                 "Restarting the process will require recalculating all calibrations related to the magnetometer.",
                "btn_cancel": "Change Calibration File",
                "btn_ok": "OK",
                "btn_overwrite": "Overwrite",
            },
        }
        lp = self.loc.get(lang, self.loc["English"])

        self.setWindowTitle(lp["title"])
        self.lbl_device.setText(f"<h2>{lp['device_lbl']} <span style='color: #1A237E;'>{device_number}</span></h2>")
        self.lbl_link.setText(f"<center><a href='#'>{self._abs_path.name}</a></center>")

        self.lbl_existing_notice.setVisible(is_duplicate_on_create)
        self.lbl_existing_notice.setText(f"<center>{lp['existing_notice']}</center>")

        self.lbl_msg.setText(lp["msg_overwrite"] if is_completed else lp["msg_blocked"])
        self.btn_ok.setText(lp["btn_overwrite"] if is_completed else lp["btn_ok"])
        self.btn_cancel.setText(lp["btn_cancel"])

        self.lbl_link.linkActivated.connect(self._open_folder)
        self.btn_ok.clicked.connect(self._handle_ok_click)
        self.btn_cancel.clicked.connect(self._handle_change_click)

    def _open_folder(self) -> None:
        folder_path = self._abs_path.parent
        if folder_path.exists():
            if sys.platform == "win32":
                os.startfile(folder_path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder_path])
            else:
                subprocess.Popen(["xdg-open", folder_path])

    def _handle_ok_click(self) -> None:
        self.is_closed_by_x = False
        self.accept()

    def _handle_change_click(self) -> None:
        self.is_closed_by_x = False
        self.reject()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._is_completed:
            self.btn_cancel.setFocus()
            self.btn_cancel.setDefault(True)
        else:
            self.btn_ok.setFocus()
            self.btn_ok.setDefault(True)

    def closeEvent(self, event) -> None:
        super().closeEvent(event)
