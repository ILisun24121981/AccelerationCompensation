from PyQt6.QtWidgets import QDialog
from acc_radial.views.generated.ui_select_file_dialog import Ui_SelectFileDialog


class SelectFileDialog(QDialog, Ui_SelectFileDialog):
    """Модальное окно выбора режима работы с файлом калибровки."""

    def __init__(self, lang: str = "Russian", parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.result_mode = None

        self.loc = {
            "Russian": {
                "title": "Выбор файла сессии калибровки",
                "msg": "<b>Внимание!</b> Для фиксации результатов магнетометра требуется выбрать файл текущей сессии прибора или создать новый.",
                "btn_select": "Выбрать существующий файл",
                "btn_create": "Создать новый файл",
            },
            "English": {
                "title": "Calibration Session Selection",
                "msg": "<b>Attention!</b> To log magnetometer results, please select an existing device session file or create a new one.",
                "btn_select": "Select Existing File",
                "btn_create": "Create New File",
            },
        }
        lp = self.loc.get(lang, self.loc["English"])

        self.setWindowTitle(lp["title"])
        self.lbl_msg.setText(lp["msg"])
        self.btn_select.setText(lp["btn_select"])
        self.btn_create.setText(lp["btn_create"])

        self.btn_select.clicked.connect(lambda: self._done("select"))
        self.btn_create.clicked.connect(lambda: self._done("create"))

    def _done(self, mode: str) -> None:
        self.result_mode = mode
        self.accept()
