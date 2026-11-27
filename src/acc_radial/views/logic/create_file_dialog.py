from PyQt6.QtWidgets import QDialog
from acc_radial.views.generated.ui_create_file_dialog import Ui_CreateFileDialog


class CreateFileDialog(QDialog, Ui_CreateFileDialog):
    """Модальное окно ввода номера прибора при создании нового файла сессии."""

    def __init__(self, lang: str = "English", parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.device_number: str = ""

        self.loc = {
            "Russian": {
                "title": "Новая калибровка",
                "prompt": "Введите номер прибора:",
                "btn_ok": "Создать",
                "btn_cancel": "Отмена",
            },
            "English": {
                "title": "New Calibration",
                "prompt": "Enter device number:",
                "btn_ok": "Create",
                "btn_cancel": "Cancel",
            },
        }
        lp = self.loc.get(lang, self.loc["English"])

        self.setWindowTitle(lp["title"])
        self.lbl_prompt.setText(lp["prompt"])
        self.btn_ok.setText(lp["btn_ok"])
        self.btn_cancel.setText(lp["btn_cancel"])

        self.btn_ok.clicked.connect(self._handle_ok)
        self.btn_cancel.clicked.connect(self.reject)

    def _handle_ok(self) -> None:
        text = self.le_device_number.text().strip()
        if not text:
            self.le_device_number.setFocus()
            return
        self.device_number = text
        self.accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.le_device_number.setFocus()
