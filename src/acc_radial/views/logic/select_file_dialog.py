from PyQt6.QtWidgets import QDialog
from acc_radial.views.generated.ui_select_file_dialog import Ui_SelectFileDialog


class SelectFileDialog(QDialog, Ui_SelectFileDialog):
    """Модальное окно выбора существующего файла сессии калибровки прибора."""

    def __init__(self, lang: str = "Russian", parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.result_mode = None

        self.loc = {
            "Russian": {
                "title": "Выбор файла сессии калибровки",
                "msg": (
                    "<b>Внимание!</b> Для проведения расчётов и фиксации результатов требуется "
                    "выбрать существующий файл сессии калибровки прибора, в котором уже "
                    "выполнена базовая калибровка акселерометра (<b>acc.calibration</b>)."
                ),
                "btn_select": "Выбрать существующий файл",
            },
            "English": {
                "title": "Calibration Session Selection",
                "msg": (
                    "<b>Attention!</b> To perform calculations and log results, please select an "
                    "existing device calibration session file that already contains a completed "
                    "base accelerometer calibration (<b>acc.calibration</b>)."
                ),
                "btn_select": "Select Existing File",
            },
        }
        lp = self.loc.get(lang, self.loc["English"])

        self.setWindowTitle(lp["title"])
        self.lbl_msg.setText(lp["msg"])
        self.btn_select.setText(lp["btn_select"])

        self.btn_select.clicked.connect(lambda: self._done("select"))

    def _done(self, mode: str) -> None:
        self.result_mode = mode
        self.accept()
