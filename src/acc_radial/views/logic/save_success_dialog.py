import os
import sys
import subprocess
from PyQt6 import QtCore
from PyQt6.QtWidgets import QDialog
from acc_radial.views.generated.ui_save_success_dialog import Ui_SaveSuccessDialog


class SaveSuccessDialog(QDialog, Ui_SaveSuccessDialog):
    """Кастомное окно успешного завершения калибровки магнетометра."""

    def __init__(self, filename: str, folder_path: str, lang: str = "Russian", parent=None):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)
        self.folder_path = os.path.abspath(folder_path)

        if lang == "Russian":
            self.setWindowTitle("Внимание")
            self.lbl_msg.setText(
                f"Результаты калибровки магнетометра успешно сохранены в общую сессию прибора:\n\n{filename}"
            )
            self.btn_open.setText("Открыть папку с результатом")
            self.btn_ok.setText("ОК")
        else:
            self.setWindowTitle("Attention")
            self.lbl_msg.setText(
                f"Magnetometer results successfully saved to device session:\n\n{filename}"
            )
            self.btn_open.setText("Open Containing Folder")
            self.btn_ok.setText("OK")

        self.btn_ok.clicked.connect(self.accept)
        self.btn_open.clicked.connect(self._handle_open_folder)

    def _handle_open_folder(self) -> None:
        try:
            if os.path.exists(self.folder_path):
                if os.name == "nt":
                    os.startfile(self.folder_path)
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", self.folder_path])
                else:
                    subprocess.Popen(["xdg-open", self.folder_path])
        except Exception as e:
            print(f"[Магнетометр] Не удалось открыть директорию: {e}")
        self.accept()