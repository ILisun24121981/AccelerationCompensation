# Part 1 of 2
import logging
from typing import Iterator, Tuple, Optional, Dict, Any
import numpy as np
from acc_radial.models.algorithms.centripetal_calibrator import CentripetalCalibrator

logger = logging.getLogger(__name__)


class CalibrationModel:
    """Математическое ядро модуля AccRadial без дублирования больших массивов в ОЗУ."""

    def __init__(self):
        self.raw_data: Dict[str, Any] = {}
        self.acc_offsets: np.ndarray = np.zeros(3, dtype=float)
        self.acc_matrix: np.ndarray = np.eye(3, dtype=float)
        self.g_norm_mg: float = 1000.628
        self.gyro_bias_rps: float = 0.0
        self.last_results: Optional[Dict[str, Any]] = None
        self.logger = logger.info

        self.algo_settings: Dict[str, Any] = {
            "calibration_type": "auto",
            "huber_delta": 1.345,
            "max_iterations": 20,
            "max_gap_ms": 500.0,
            "g_si": 9.80665,
        }

        self.calibrator = CentripetalCalibrator()

    def load_data(self, data_dict: Dict[str, Any]) -> None:
        self.raw_data = data_dict
        self.last_results = None
        self.gyro_bias_rps = 0.0

    def reset_calibration_stage(self) -> None:
        """Сбрасывает результаты расчета при возврате по кнопке Назад."""
        self.last_results = None

    def set_base_acc_calibration(
        self, offsets: np.ndarray, matrix: np.ndarray, g_norm_mg: float
    ) -> None:
        self.acc_offsets = np.asarray(offsets, dtype=float)
        self.acc_matrix = np.asarray(matrix, dtype=float)
        self.g_norm_mg = float(g_norm_mg)

    def set_gyro_bias_from_region(self, t_min_sec: float, t_max_sec: float) -> Tuple[float, int]:
        """Вычисляет медиану скорости гироскопа в выделенном пользователем окне времени."""
        if not self.raw_data or "time_ms" not in self.raw_data or "rpm" not in self.raw_data:
            self.gyro_bias_rps = 0.0
            return 0.0, 0

        t_arr = np.asarray(self.raw_data["time_ms"], dtype=float) / 1000.0
        if len(t_arr) == 0:
            self.gyro_bias_rps = 0.0
            return 0.0, 0

        t_rel = t_arr - float(t_arr.item(0))
        rps = np.asarray(self.raw_data["rpm"], dtype=float) / 60.0
        mask = (t_rel >= t_min_sec) & (t_rel <= t_max_sec) & (~np.isnan(rps))
        count = int(np.count_nonzero(mask))

        if count > 0:
            self.gyro_bias_rps = float(np.median(rps[mask]))
        else:
            self.gyro_bias_rps = 0.0

        return self.gyro_bias_rps, count
# Part 2 of 2
    def run_calibration(self) -> Optional[Dict[str, Any]]:
        """Запускает робастный МНК-конвейер с учетом фазы и углового ускорения."""
        if not self.raw_data:
            return None

        self.calibrator.logger = self.logger
        self.calibrator.configure(self.algo_settings)

        rps = np.asarray(self.raw_data["rpm"], dtype=float) / 60.0
        res = self.calibrator.calibrate(
            time_ms=self.raw_data["time_ms"],
            ax=self.raw_data["ax"],
            ay=self.raw_data["ay"],
            az=self.raw_data["az"],
            rps=rps,
            gyro_bias_rps=self.gyro_bias_rps,
            acc_offsets=self.acc_offsets,
            acc_matrix=self.acc_matrix,
            g_norm_mg=self.g_norm_mg,
        )
        if res is None:
            return None

        self.last_results = res
        return res

    def iter_export_rows(self) -> Iterator[Tuple[float, float, float, float, float]]:
        """Потоковый генератор очищенных показаний (Time_ms, Ax_clean, Ay_clean, Az_clean, RPM)."""
        if not self.raw_data or not self.last_results:
            return

        valid_mask = self.last_results["valid_mask"]
        t_valid = np.asarray(self.raw_data["time_ms"], dtype=float)[valid_mask]
        rpm_valid = np.asarray(self.raw_data["rpm"], dtype=float)[valid_mask]

        accel_cal = self.last_results["accel_cal"]
        omega_sq = self.last_results["omega_sq"]
        d_omega_dt = self.last_results["d_omega_dt"]
        r_par = self.last_results["R_parrot_vec"]
        tang = self.last_results["tangential_vec"]

        rx, ry, rz = float(r_par.item(0)), float(r_par.item(1)), float(r_par.item(2))
        tx, ty, tz = float(tang.item(0)), float(tang.item(1)), float(tang.item(2))

        for i in range(len(t_valid)):
            w2 = float(omega_sq[i])
            dw = float(d_omega_dt[i])
            cx = float(accel_cal[i, 0]) - (rx * w2 + tx * dw)
            cy = float(accel_cal[i, 1]) - (ry * w2 + ty * dw)
            cz = float(accel_cal[i, 2]) - (rz * w2 + tz * dw)
            yield float(t_valid[i]), cx, cy, cz, float(rpm_valid[i])

    def clear_ram(self) -> None:
        self.raw_data = {}
        self.last_results = None
        self.logger = logger.info
