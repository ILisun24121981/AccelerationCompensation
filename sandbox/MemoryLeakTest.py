import gc
import sys
import tracemalloc
from pathlib import Path
import numpy as np
from PyQt6.QtWidgets import QApplication

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from acc_radial.controllers.calibration_controller import CalibrationController


def generate_synthetic_stand_data(n_points: int = 50_000) -> dict:
    """Генерирует массив прогона стенда для нагрузочного теста памяти."""
    t_ms = np.linspace(0.0, 50_000.0, n_points)
    rpm = np.where((t_ms > 5_000) & (t_ms < 45_000), 600.0, 0.0)
    omega = (rpm / 60.0) * 2.0 * np.pi
    phi = np.cumsum(omega * 0.001)

    ax = 0.0005 * (omega ** 2) + np.random.normal(0, 0.5, n_points)
    ay = 0.012 * (omega ** 2) + 1000.0 * np.cos(phi) + np.random.normal(0, 0.5, n_points)
    az = -0.008 * (omega ** 2) + 1000.0 * np.sin(phi) + np.random.normal(0, 0.5, n_points)

    return {"time_ms": t_ms, "ax": ax, "ay": ay, "az": az, "rpm": rpm}


def run_memory_leak_stress_test(cycles: int = 10) -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    tracemalloc.start()

    # Прогревочный цикл
    ctrl = CalibrationController()
    ctrl.shutdown_session()
    ctrl = None
    gc.collect()

    snap_start = tracemalloc.take_snapshot()
    _, peak_start = tracemalloc.get_traced_memory()

    for i in range(cycles):
        data = generate_synthetic_stand_data(50_000)
        controller = CalibrationController()
        controller.model.load_data(data)
        controller.model.set_gyro_bias_from_region(0.0, 4.0)
        controller.model.run_calibration()

        view = controller._ensure_view()
        if controller.model.last_results is not None:
            view.display_calibration_plots(controller.model.last_results)
        app.processEvents()

        controller.shutdown_session()
        controller = None
        data = None
        gc.collect()
        app.processEvents()

        curr_mem, _ = tracemalloc.get_traced_memory()
        print(f"Цикл {i + 1}/{cycles} | Текущая память Python: {curr_mem / 1024:.1f} КБ")

    snap_end = tracemalloc.take_snapshot()
    top_stats = snap_end.compare_to(snap_start, "lineno")
    print("\n--- Топ-5 дельт памяти после цикла открытия/закрытия ---")
    for stat in top_stats[:5]:
        print(stat)


if __name__ == "__main__":
    run_memory_leak_stress_test(cycles=10)
