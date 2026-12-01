import gc
import json
import os
import re
import sys
import tracemalloc
from pathlib import Path
from typing import Dict, Tuple
import numpy as np
import pandas as pd

try:
    import psutil
except ImportError:
    psutil = None

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

SANDBOX_DIR = Path(__file__).resolve().parent
ROOT_DIR = SANDBOX_DIR.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from acc_radial import calibrate, open_settings_window

CONFIG_FILE = SANDBOX_DIR / "config.json"


def _get_rss_mb() -> float:
    """Возвращает текущее потребление физической памяти (RSS) процесса в МБ."""
    if psutil is not None:
        return psutil.Process(os.getpid()).memory_info().rss / (1024.0 * 1024.0)
    return 0.0


def _collect_leaked_resources(total_input_points: int = 0) -> list[str]:
    """Ищет в сборщике мусора живые объекты пакета acc_radial и остаточные массивы NumPy."""
    app = QApplication.instance()
    if app:
        for _ in range(3):
            app.processEvents()
    gc.collect()
    gc.collect()

    leaked = []
    for obj in gc.get_objects():
        try:
            if isinstance(obj, type):
                continue
            cls = type(obj)
            mod = getattr(cls, "__module__", "")
            if isinstance(mod, str) and mod.startswith("acc_radial"):
                leaked.append(f"Экземпляр класса: {mod}.{cls.__name__}")
                continue
            if total_input_points > 0 and isinstance(obj, np.ndarray) and obj.base is None:
                if obj.size in (total_input_points, total_input_points * 3):
                    leaked.append(f"Массив numpy.ndarray (Размер: {obj.size})")
        except Exception:
            continue
    return leaked


def normalize_col_name(col_name: str) -> str:
    """Убирает пробелы и нижние подчеркивания, приводит к нижнему регистру."""
    return re.sub(r"[\s_]+", "", str(col_name).strip().lower())


def parse_stand_csv(csv_path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Читает CSV-файл и возвращает 4 массива: x, y, z, f (SNQ_x, SNQ_y, SNQ_z, CU_rpm / CURMP)."""
    df = pd.read_csv(csv_path, sep=None, engine="python")
    col_map: Dict[str, str] = {}

    for orig_col in df.columns:
        norm = normalize_col_name(orig_col)
        if norm == "snqx":
            col_map["x"] = orig_col
        elif norm == "snqy":
            col_map["y"] = orig_col
        elif norm == "snqz":
            col_map["z"] = orig_col
        elif norm in ("curpm", "curmp"):
            col_map["f"] = orig_col

    required = {"x", "y", "z", "f"}
    missing = required - set(col_map.keys())
    if missing:
        raise ValueError(
            f"В файле не найдены обязательные столбцы: {missing}.\n"
            f"Доступные заголовки: {list(df.columns)}"
        )

    sub_df = df[[col_map["x"], col_map["y"], col_map["z"], col_map["f"]]].apply(
        pd.to_numeric, errors="coerce"
    ).dropna()

    x = sub_df[col_map["x"]].to_numpy(dtype=float)
    y = sub_df[col_map["y"]].to_numpy(dtype=float)
    z = sub_df[col_map["z"]].to_numpy(dtype=float)
    f = sub_df[col_map["f"]].to_numpy(dtype=float)

    return x, y, z, f
class HostSimulatorWindow(QMainWindow):
    """Имитатор главного хост-приложения для проверки встраиваемого модуля acc_radial."""

    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self) -> None:
        self.setWindowTitle("Имитатор Хост-Приложения (Песочница acc_radial)")
        self.resize(560, 300)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)

        self.lbl_info = QLabel(
            "<b>Модуль радиальной калибровки подключен (acc_radial).</b><br>"
            "Выберите CSV-файл стенда (столбцы: SNQ_x/y/z, CUrmp/CUrpm) и запустите калибровку."
        )
        self.lbl_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setStyleSheet("font-size: 13px; color: #2c3e50; line-height: 1.4;")
        layout.addWidget(self.lbl_info)

        path_layout = QVBoxLayout()
        path_title = QLabel("<b>Текущий файл телеметрии:</b>")
        path_title.setStyleSheet("font-size: 11px; color: #57606f;")
        path_layout.addWidget(path_title)

        self.le_current_path = QLineEdit()
        self.le_current_path.setReadOnly(True)
        self.le_current_path.setPlaceholderText("Файл не выбран. Путь появится здесь...")
        self.le_current_path.setStyleSheet(
            """
            QLineEdit {
                background-color: #f1f2f6;
                color: #2f3542;
                font-family: 'Consolas', 'Courier New';
                font-size: 12px;
                border: 1px solid #ced6e0;
                border-radius: 4px;
                padding: 6px;
            }
            """
        )
        path_layout.addWidget(self.le_current_path)
        layout.addLayout(path_layout)

        btn_settings = QPushButton("⚙️ Открыть глобальные настройки среды")
        btn_settings.setStyleSheet("height: 30px;")
        btn_settings.clicked.connect(self._run_settings)
        layout.addWidget(btn_settings)

        btn_run = QPushButton("Открыть файл телеметрии (CSV) и запустить...")
        btn_run.setMinimumHeight(45)
        btn_run.setStyleSheet(
            """
            QPushButton {
                background-color: #0e639c;
                color: white;
                font-weight: bold;
                font-size: 14px;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #1177bb; }
            """
        )
        btn_run.clicked.connect(self._launch_calibration)
        layout.addWidget(btn_run)

    def load_initial_dir(self) -> str:
        if CONFIG_FILE.is_file():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    config = json.load(f)
                    saved_path = config.get("last_data_directory", "")
                    if os.path.isdir(saved_path):
                        return saved_path
            except Exception as e:
                print(f"[Хост] Не удалось прочитать config.json: {e}")
        return ""

    def save_current_dir(self, file_path: str) -> None:
        try:
            data_dir = os.path.dirname(file_path)
            config_data = {"last_data_directory": data_dir}
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(config_data, f, indent=4, ensure_ascii=False)
            print(f"[Хост] Путь '{data_dir}' сохранен в {CONFIG_FILE}")
        except Exception as e:
            print(f"[Хост] Не удалось записать config.json: {e}")

    def _run_settings(self) -> None:
        print("\n🔧 [Хост]: Запрос на открытие окна настроек acc_radial...")
        gc.collect()
        rss_before = _get_rss_mb()
        tracemalloc.start()

        open_settings_window(parent_window=self, project_root=str(SANDBOX_DIR))

        self._print_memory_audit(rss_before=rss_before, total_input_points=0)

    def _launch_calibration(self) -> None:
        initial_dir = self.load_initial_dir()
        csv_str, _ = QFileDialog.getOpenFileName(
            self, "Выберите CSV-файл с прогоном стенда", initial_dir, "CSV Files (*.csv);;All Files (*)"
        )
        if not csv_str:
            return

        self.save_current_dir(csv_str)
        abs_csv_path = os.path.abspath(csv_str)
        self.le_current_path.setText(abs_csv_path)
        self.le_current_path.setSelection(0, len(abs_csv_path))
        self.le_current_path.setFocus()

        gc.collect()
        rss_before = _get_rss_mb()
        tracemalloc.start()
        total_input_points = 0

        try:
            x, y, z, f = parse_stand_csv(Path(csv_str))
            total_input_points = len(x)
            calibrate(
                x,
                y,
                z,
                f,
                parent_window=self,
                project_root=str(SANDBOX_DIR),
            )
            del x, y, z, f
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка чтения CSV", str(exc))
        finally:
            self._print_memory_audit(rss_before=rss_before, total_input_points=total_input_points)

    @staticmethod
    def _print_memory_audit(rss_before: float, total_input_points: int) -> None:
        QApplication.processEvents()
        current_py_bytes, peak_py_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        leaked_items = _collect_leaked_resources(total_input_points=total_input_points)
        rss_after = _get_rss_mb()

        print("\n" + "=" * 64)
        print("🔍 [MEMORY AUDIT — AccRadial Session Closed]")
        print(f"   Python Heap Current : {current_py_bytes / 1024:.2f} KB")
        print(f"   Python Heap Peak    : {peak_py_bytes / (1024 * 1024):.2f} MB")
        if psutil is not None:
            print(f"   Process RSS Before  : {rss_before:.2f} MB")
            print(f"   Process RSS After   : {rss_after:.2f} MB (Delta: {rss_after - rss_before:+.2f} MB)")
        print(f"   Остаточных следов   : {len(leaked_items)}")
        if leaked_items:
            for name in sorted(set(leaked_items)):
                print(f"      ⚠️ Leaked: {name} (x{leaked_items.count(name)})")
        else:
            print("   ✅ Утечек объектов и массивов acc_radial не обнаружено (0 живых ссылок).")
        print("=" * 64 + "\n")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    host = HostSimulatorWindow()
    host.show()
    sys.exit(app.exec())
