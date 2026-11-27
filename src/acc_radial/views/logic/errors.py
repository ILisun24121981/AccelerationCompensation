from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog
from acc_radial.views.generated.ui_errors import Ui_ManagersErrors


class ManagersErrors(QDialog, Ui_ManagersErrors):
    """Модальное диалоговое окно PyQt6 для отображения критических ошибок файловой системы."""

    def __init__(self, action_description: str, error_message: str, parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        self.desc_label.setText(f"<b>Действие:</b> {action_description}")
        self.error_text.setPlainText(f"Системное исключение:\n{error_message}")
        self.close_btn.clicked.connect(self.accept)
