# Part 1 of 2
import gc
import os
import re
import sys
import tracemalloc
from pathlib import Path
from typing import Dict, Any
import pandas as pd

try:
    import psutil
except ImportError:
    psutil = None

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


def _get_rss_mb() -> float:
    """Возвращает текущее потребление физической памяти (RSS) процесса в МБ."""
    if psutil is not None:
        return psutil.Process(os.getpid()).memory_info().rss / (1024.0 * 1024.0)
    return 0.0


def _collect_leaked_module_objects() -> list[str]:
    """Ищет в сборщике мусора живые объекты из пакета acc_radial после закрытия окна."""
    gc.collect()
    gc.collect()
    leaked = []
    for obj in gc.get_objects():
        try:
            cls = type(obj)
            mod = getattr(cls, "__module__", "")
            if isinstance(mod, str) and mod.startswith("acc_radial"):
                leaked.append(f"{mod}.{cls.__name__}")
        except Exception:
            continue
    return leaked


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
# Part 2 of 2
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

        btn_run = QPushButton("1. Выбрать CSV и запустить калибровку (acc.Radial)")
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

        gc.collect()
        rss_before = _get_rss_mb()
        tracemalloc.start()

        try:
            raw_data_dict = parse_stand_csv(Path(csv_str))
            calibrate(raw_data_dict=raw_data_dict, parent_window=self)
            del raw_data_dict
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка чтения CSV", str(exc))
        finally:
            QApplication.processEvents()
            current_py_bytes, peak_py_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            leaked_objs = _collect_leaked_module_objects()
            rss_after = _get_rss_mb()

            print("\n" + "=" * 64)
            print("🔍 [MEMORY AUDIT — AccRadial Session Closed]")
            print(f"   Python Heap Current : {current_py_bytes / 1024:.2f} KB")
            print(f"   Python Heap Peak    : {peak_py_bytes / (1024 * 1024):.2f} MB")
            if psutil is not None:
                print(f"   Process RSS Before  : {rss_before:.2f} MB")
                print(f"   Process RSS After   : {rss_after:.2f} MB (Delta: {rss_after - rss_before:+.2f} MB)")
            print(f"   Alive acc_radial obj: {len(leaked_objs)}")
            if leaked_objs:
                for name in sorted(set(leaked_objs)):
                    print(f"      ⚠️ Leaked: {name} (x{leaked_objs.count(name)})")
            else:
                print("   ✅ Утечек объектов пакета acc_radial не обнаружено (0 живых ссылок).")
            print("=" * 64 + "\n")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    host = HostSimulatorWindow()
    host.show()
    sys.exit(app.exec())
