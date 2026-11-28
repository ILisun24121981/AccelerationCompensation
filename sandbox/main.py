import re
import sys
from pathlib import Path
from typing import Dict, Any
import pandas as pd

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QPushButton, QLabel, QFileDialog, QMessageBox
)

# Добавляем src в sys.path для запуска из песочницы без pip install -e .
ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from acc_radial import calibrate, open_settings_window


def normalize_col_name(col_name: str) -> str:
    """Убирает пробелы и нижние подчеркивания, приводит к нижнему регистру."""
    return re.sub(r"[\s_]+", "", str(col_name).strip().lower())


def parse_stand_csv(csv_path: Path) -> Dict[str, Any]:
    """
    Читает CSV-файл и находит столбцы:
      - строго 'time' (игнорируя 'timestamp')
      - 'snqx', 'snqy', 'snqz' (в любом регистре, с пробелами, '_' или слитно)
      - 'curpm' или 'curmp' (в любом регистре, с пробелами, '_' или слитно)
    """
    df = pd.read_csv(csv_path, sep=None, engine="python")
    col_map: Dict[str, str] = {}

    for orig_col in df.columns:
        norm = normalize_col_name(orig_col)
        if norm == "time":
            col_map["time_ms"] = orig_col
        elif norm == "snqx":
            col_map["ax"] = orig_col
        elif norm == "snqy":
            col_map["ay"] = orig_col
        elif norm == "snqz":
            col_map["az"] = orig_col
        elif norm in ("curpm", "curmp"):
            col_map["rpm"] = orig_col

    required = {"time_ms", "ax", "ay", "az", "rpm"}
    missing = required - set(col_map.keys())
    if missing:
        raise ValueError(
            f"В файле не найдены обязательные столбцы: {missing}.\n"
            f"Доступные заголовки: {list(df.columns)}"
        )

    sub_df = df[[col_map["time_ms"], col_map["ax"], col_map["ay"], col_map["az"], col_map["rpm"]]].apply(
        pd.to_numeric, errors="coerce"
    ).dropna()

    return {
        "time_ms": sub_df[col_map["time_ms"]].to_numpy(dtype=float),
        "ax": sub_df[col_map["ax"]].to_numpy(dtype=float),
        "ay": sub_df[col_map["ay"]].to_numpy(dtype=float),
        "az": sub_df[col_map["az"]].to_numpy(dtype=float),
        "rpm": sub_df[col_map["rpm"]].to_numpy(dtype=float),
        "source_file": str(csv_path),
    }


class HostSimulatorWindow(QMainWindow):
    """Имитатор главного хост-приложения для проверки встраиваемого модуля acc_radial."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Host Application Simulator — AccRadial")
        self.resize(460, 220)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        self.lbl_info = QLabel("Выберите CSV-файл стенда (столбцы: Time, SNQ_x/y/z, CUrmp/CUrpm) и запустите калибровку.")
        self.lbl_info.setWordWrap(True)
        layout.addWidget(self.lbl_info)

        btn_run = QPushButton("1. Выбрать CSV и запустить калибровку (acc.installation_inaccuracy_compensation)")
        btn_run.setMinimumHeight(40)
        btn_run.setStyleSheet("background-color: #0e639c; color: white; font-weight: bold;")
        btn_run.clicked.connect(self._launch_calibration)
        layout.addWidget(btn_run)

        btn_settings = QPushButton("2. Открыть глобальные настройки среды")
        btn_settings.setMinimumHeight(34)
        btn_settings.clicked.connect(lambda: open_settings_window(parent_window=self))
        layout.addWidget(btn_settings)

    def _launch_calibration(self) -> None:
        csv_str, _ = QFileDialog.getOpenFileName(
            self, "Выберите CSV-файл с прогоном стенда", "", "CSV Files (*.csv);;All Files (*)"
        )
        if not csv_str:
            return

        try:
            raw_data_dict = parse_stand_csv(Path(csv_str))
            calibrate(raw_data_dict=raw_data_dict, parent_window=self)
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка чтения CSV", str(exc))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    host = HostSimulatorWindow()
    host.show()
    sys.exit(app.exec())
