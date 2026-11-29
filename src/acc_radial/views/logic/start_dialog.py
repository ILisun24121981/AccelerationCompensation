# Part 1 of 2
import os
import sys
import subprocess
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton


class StartDialog(QDialog):
    """
    Стартовое модальное окно верификации файла сессии перед запуском калибровки.
    Режимы (mode):
      - 'missing_acc': в файле нет секции acc.calibration -> кнопка 'ОК' завершает работу приложения.
      - 'uncompleted_acc': секция acc.calibration есть, но state != 'Completed' -> завершает работу.
      - 'overwrite': секция acc.installation_inaccuracy_compensation уже выполнена -> предупреждение о перезаписи.
      - 'ready': базовая калибровка acc.calibration завершена -> штатный запуск.
    """

    def __init__(
        self,
        device_number: str,
        result_path: Path,
        lang: str = "Russian",
        mode: str = "ready",
        parent=None,
    ):
        super().__init__(parent)
        self.resize(560, 265)
        self.setModal(True)
        self.is_closed_by_x = True
        self._abs_path = Path(result_path).resolve()
        self._mode = mode

        self.loc = {
            "Russian": {
                "title": "Предупреждение",
                "device_lbl": "Номер прибора:",
                "msg_missing_acc": (
                    "<br><b>В данной сессии калибровки не выполнена калибровка акселерометра</b><br><br>"
                    "Выполните калибровку акселерометра."
                ),
                "msg_uncompleted_acc": (
                    "<br><b>В данной сессии калибровки не завершена калибровка акселерометра</b><br><br>"
                    "Выполните калибровку акселерометра."
                ),
                "msg_overwrite": (
                    "<br><b>В данной сессии калибровки уже выполнена калибровка компенсации "
                    "геометрической неточности установки датчика акселерометра.</b><br><br>"
                    "Повторный запуск процесса приведет к перезаписи результатов новыми значениями "
                    "при нажатии кнопки сохранить результат."
                ),
                "msg_ready": (
                    "<br><b>Выбран файл сессии для проведения расчетов.</b><br><br>"
                    "Коэффициенты компенсации геометрической неточности установки датчика акселерометра "
                    "(acc.installation_inaccuracy_compensation) будут рассчитаны и записаны в этот файл "
                    "при нажатии кнопки сохранить результат."
                ),
                "btn_cancel": "Сменить файл калибровки",
                "btn_ok": "ОК",
                "btn_overwrite": "Перезаписать",
            },
            "English": {
                "title": "Warning",
                "device_lbl": "Device Number:",
                "msg_missing_acc": (
                    "<br><b>Accelerometer calibration has not been performed in this session</b><br><br>"
                    "Please perform the accelerometer calibration first."
                ),
                "msg_uncompleted_acc": (
                    "<br><b>Accelerometer calibration has not been completed in this session</b><br><br>"
                    "Please perform the accelerometer calibration first."
                ),
                "msg_overwrite": (
                    "<br><b>Geometric installation inaccuracy compensation calibration for the accelerometer "
                    "has already been completed in this session.</b><br><br>"
                    "Restarting the process will overwrite the existing results with new values "
                    "when you click the Save Result button."
                ),
                "msg_ready": (
                    "<br><b>Device session file selected for execution.</b><br><br>"
                    "Accelerometer installation inaccuracy compensation parameters will be calculated and written "
                    "to this file when you click Save Result."
                ),
                "btn_cancel": "Change Calibration File",
                "btn_ok": "OK",
                "btn_overwrite": "Overwrite",
            },
        }
        lp = self.loc.get(lang, self.loc["English"])
        self.setWindowTitle(lp["title"])
# Part 2 of 2
        layout = QVBoxLayout(self)
        lbl_dev = QLabel(f"<h2>{lp['device_lbl']} <span style='color: #1A237E;'>{device_number}</span></h2>")
        lbl_dev.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl_dev)

        lbl_link = QLabel(f"<center><a href='#'>{self._abs_path.name}</a></center>")
        lbl_link.setOpenExternalLinks(False)
        lbl_link.linkActivated.connect(self._open_folder)
        layout.addWidget(lbl_link)

        if mode == "missing_acc":
            msg_html = lp["msg_missing_acc"]
            ok_text = lp["btn_ok"]
        elif mode == "uncompleted_acc":
            msg_html = lp["msg_uncompleted_acc"]
            ok_text = lp["btn_ok"]
        elif mode == "overwrite":
            msg_html = lp["msg_overwrite"]
            ok_text = lp["btn_overwrite"]
        else:
            msg_html = lp["msg_ready"]
            ok_text = lp["btn_ok"]

        lbl_msg = QLabel(msg_html)
        lbl_msg.setWordWrap(True)
        layout.addWidget(lbl_msg)

        btn_row = QHBoxLayout()
        self.btn_ok = QPushButton(ok_text)
        if mode == "overwrite":
            self.btn_ok.setStyleSheet(
                "QPushButton { background-color: #D32F2F; color: white; font-weight: bold; border-radius: 6px; height: 32px; }"
                "QPushButton:hover { background-color: #B71C1C; }"
            )
        else:
            self.btn_ok.setStyleSheet(
                "QPushButton { background-color: #198754; color: white; font-weight: bold; border-radius: 6px; height: 32px; }"
                "QPushButton:hover { background-color: #157347; }"
            )
        self.btn_cancel = QPushButton(lp["btn_cancel"])
        self.btn_cancel.setStyleSheet("font-weight: bold; height: 30px;")

        self.btn_ok.clicked.connect(self._handle_ok_click)
        self.btn_cancel.clicked.connect(self._handle_change_click)

        btn_row.addWidget(self.btn_ok, 1)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_cancel, 1)
        layout.addLayout(btn_row)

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
        target = self.btn_cancel if self._mode in ("missing_acc", "uncompleted_acc", "overwrite") else self.btn_ok
        target.setFocus()
        target.setDefault(True)
