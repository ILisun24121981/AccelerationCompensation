# Part 1 of 2
import logging
from typing import Dict, Any, Tuple
import numpy as np

logger = logging.getLogger(__name__)


class CentripetalCalibrator:
    """
    Высокоточный калибратор центробежного ускорения и угла несоосности оси X.
    Включает:
      1. Кросс-корреляционное выравнивание задержки между CUrmp и акселерометром.
      2. Суб-дискретную интерполяцию границы оборота 2*pi (устраняет остаток гравитации g).
      3. Робастный МНК (Huber IRLS) на данных без масштабной матрицы M_cal для получения
         рабочих коэффициентов K и K_tang, и применение M_cal только при расчёте геометрии R_mm.
    """

    def __init__(self):
        self.logger = logger.info
        self.calibration_type: str = "auto"
        self.huber_delta: float = 1.345
        self.max_iterations: int = 20
        self.max_gap_ms: float = 500.0
        self.g_si: float = 9.80665

    def configure(self, settings: Dict[str, Any]) -> None:
        self.calibration_type = str(settings.get("calibration_type", "auto"))
        self.huber_delta = max(0.1, float(settings.get("huber_delta", 1.345)))
        self.max_iterations = max(5, int(settings.get("max_iterations", 20)))
        self.max_gap_ms = max(10.0, float(settings.get("max_gap_ms", 500.0)))
        self.g_si = max(9.0, float(settings.get("g_si", 9.80665)))

    @staticmethod
    def _align_speed_lag(accel_shifted: np.ndarray, rps: np.ndarray, max_shift: int = 10) -> np.ndarray:
        """Находит и компенсирует задержку (в отсчетах) между датчиком скорости и акселерометром."""
        a_yz = np.hypot(accel_shifted[:, 1], accel_shifted[:, 2])
        w2 = rps ** 2
        if len(w2) < 50 or np.std(w2) < 1e-6 or np.std(a_yz) < 1e-6:
            return rps

        a_norm = (a_yz - np.mean(a_yz)) / np.std(a_yz)
        w_norm = (w2 - np.mean(w2)) / np.std(w2)

        best_shift = 0
        best_corr = -1e9
        for shift in range(-max_shift, max_shift + 1):
            if shift < 0:
                corr = float(np.mean(a_norm[:shift] * w_norm[-shift:]))
            elif shift > 0:
                corr = float(np.mean(a_norm[shift:] * w_norm[:-shift]))
            else:
                corr = float(np.mean(a_norm * w_norm))
            if corr > best_corr:
                best_corr = corr
                best_shift = shift

        if best_shift == 0:
            return rps
        if best_shift > 0:
            return np.concatenate([np.full(best_shift, float(rps.item(0))), rps[:-best_shift]])
        return np.concatenate([rps[-best_shift:], np.full(-best_shift, float(rps.item(-1)))])

    def _solve_huber_irls(self, X: np.ndarray, Y: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        n_samples, n_features = X.shape
        _, n_targets = Y.shape
        W = np.zeros((n_features, n_targets), dtype=float)
        SE = np.zeros((n_features, n_targets), dtype=float)

        for col in range(n_targets):
            y = Y[:, col]
            w_vec = np.ones(n_samples, dtype=float)
            beta, _, _, _ = np.linalg.lstsq(X, y, rcond=None)

            for _ in range(self.max_iterations):
                residuals = y - X @ beta
                mad = float(np.median(np.abs(residuals - np.median(residuals))))
                sigma = 1.4826 * mad if mad > 1e-12 else (float(np.std(residuals)) + 1e-12)
                scaled_res = np.abs(residuals) / (self.huber_delta * sigma)

                w_vec = np.where(scaled_res <= 1.0, 1.0, 1.0 / np.maximum(scaled_res, 1e-6))
                sqrt_w = np.sqrt(w_vec)
                Xw = X * sqrt_w[:, None]
                yw = y * sqrt_w
                beta_new, _, _, _ = np.linalg.lstsq(Xw, yw, rcond=None)

                if np.allclose(beta, beta_new, rtol=1e-6, atol=1e-8):
                    beta = beta_new
                    break
                beta = beta_new

            W[:, col] = beta
            dof = max(n_samples - n_features, 1)
            final_res = y - X @ beta
            s2 = float(np.sum(w_vec * (final_res ** 2))) / dof
            Xw = X * np.sqrt(w_vec)[:, None]
            cov_beta = s2 * np.linalg.pinv(Xw.T @ Xw)
            SE[:, col] = np.sqrt(np.maximum(np.diag(cov_beta), 0.0))

        return W, SE
# Part 2 of 2
    @staticmethod
    def _integrate_exact_2pi_revolutions(
        t_sec: np.ndarray,
        accel: np.ndarray,
        rps: np.ndarray,
        max_gap_sec: float,
        min_speed_rps: float = 0.3
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """
        Разбивает прогон на полные обороты ровно по 2*pi с дробным расщеплением
        граничного шага и переносом остатка в следующий оборот.
        """
        two_pi = 2.0 * np.pi
        t_start = float(t_sec.item(0))
        dt = np.diff(t_sec, prepend=t_start)
        dt = np.where((dt <= 0) | (dt > max_gap_sec), 0.0, dt)

        omega = rps * two_pi
        d_omega = np.diff(omega, prepend=float(omega.item(0)))
        d_omega_dt = np.where(dt > 1e-6, d_omega / np.maximum(dt, 1e-6), 0.0)

        rev_w2_list, rev_dw_list, rev_acc_list = [], [], []
        acc_phi_sum = np.zeros(3, dtype=float)
        w2_phi_sum, dw_phi_sum, phi_accum = 0.0, 0.0, 0.0
        prev_sign = 0

        for i in range(len(t_sec)):
            spd = float(rps[i])
            step_dt = float(dt[i])
            curr_sign = 1 if spd > 0 else (-1 if spd < 0 else 0)

            if step_dt == 0.0 or abs(spd) < min_speed_rps or (prev_sign != 0 and curr_sign != prev_sign):
                acc_phi_sum[:] = 0.0
                w2_phi_sum = dw_phi_sum = phi_accum = 0.0
                prev_sign = curr_sign
                continue

            prev_sign = curr_sign
            w = float(omega[i])
            w2 = w * w
            dw = float(d_omega_dt[i])
            d_phi = abs(w) * step_dt
            acc_vec = accel[i]

            rem_phi = d_phi
            while phi_accum + rem_phi >= two_pi:
                need_phi = two_pi - phi_accum
                acc_phi_sum += acc_vec * need_phi
                w2_phi_sum += w2 * need_phi
                dw_phi_sum += dw * need_phi

                rev_acc_list.append(acc_phi_sum / two_pi)
                rev_w2_list.append(w2_phi_sum / two_pi)
                rev_dw_list.append(dw_phi_sum / two_pi)

                rem_phi -= need_phi
                acc_phi_sum[:] = 0.0
                w2_phi_sum = dw_phi_sum = phi_accum = 0.0

            if rem_phi > 0.0:
                acc_phi_sum += acc_vec * rem_phi
                w2_phi_sum += w2 * rem_phi
                dw_phi_sum += dw * rem_phi
                phi_accum += rem_phi

        if len(rev_w2_list) < 5:
            return np.empty(0), np.empty(0), np.empty((0, 3)), dt

        return (
            np.array(rev_w2_list, dtype=float),
            np.array(rev_dw_list, dtype=float),
            np.array(rev_acc_list, dtype=float),
            dt,
        )

    def calibrate(
        self,
        time_ms: np.ndarray,
        ax: np.ndarray,
        ay: np.ndarray,
        az: np.ndarray,
        rps: np.ndarray,
        gyro_bias_rps: float = 0.0,
        acc_offsets: np.ndarray | None = None,
        acc_matrix: np.ndarray | None = None,
        g_norm_mg: float = 1000.628,
    ) -> Dict[str, Any] | None:
        t_arr = np.asarray(time_ms, dtype=float)
        data = np.column_stack([
            np.asarray(ax, dtype=float),
            np.asarray(ay, dtype=float),
            np.asarray(az, dtype=float),
            np.asarray(rps, dtype=float),
            t_arr,
        ])
        valid_mask = (~np.isnan(data).any(axis=1)) & (~np.all(data[:, :4] == 0, axis=1))
        data = data[valid_mask]

        if len(data) < 20:
            self.logger("⚠️ Недостаточно валидных точек для расчета (требуется >= 20).")
            return None

        b_0 = np.zeros(3, dtype=float) if acc_offsets is None else np.asarray(acc_offsets, dtype=float)
        M_cal = np.eye(3, dtype=float) if acc_matrix is None else np.asarray(acc_matrix, dtype=float)

        # Вычитаем ТОЛЬКО смещение нуля b_0 (без умножения на матрицу M_cal)
        accel_shifted = data[:, :3] - b_0
        rps_unbiased = data[:, 3] - float(gyro_bias_rps)
        rps_aligned = self._align_speed_lag(accel_shifted, rps_unbiased)

        t_sec = data[:, 4] / 1000.0
        t_start = float(t_sec.item(0))

        rev_w2, rev_dw, rev_acc, dt = self._integrate_exact_2pi_revolutions(
            t_sec, accel_shifted, rps_aligned, self.max_gap_ms / 1000.0
        )

        if len(rev_w2) < 5:
            self.logger("⚠️ Не удалось выделить достаточное число полных оборотов (требуется >= 5).")
            return None

        X_design = np.column_stack([rev_w2, rev_dw, np.ones_like(rev_w2)])
        W, SE = self._solve_huber_irls(X_design, rev_acc)

        K_vec = W[0, :]
        K_se = SE[0, :]
        K_tang_vec = W[1, :]
        static_offset = W[2, :]

        scale_to_mm = (self.g_si / max(float(g_norm_mg), 1.0)) * 1000.0
        R_mm_vec = (M_cal @ K_vec) * scale_to_mm
        R_mm_se = (np.abs(M_cal) @ K_se) * scale_to_mm

        rx_mm, ry_mm, rz_mm = float(R_mm_vec.item(0)), float(R_mm_vec.item(1)), float(R_mm_vec.item(2))
        rx_se, ry_se, rz_se = float(R_mm_se.item(0)), float(R_mm_se.item(1)), float(R_mm_se.item(2))
        kx, ky, kz = float(K_vec.item(0)), float(K_vec.item(1)), float(K_vec.item(2))

        r_yz_mm = float(np.hypot(ry_mm, rz_mm))
        r_yz_se = float(np.hypot(ry_se, rz_se))
        angle_deg = float(np.degrees(np.arctan2(rx_mm, r_yz_mm))) if r_yz_mm > 1e-6 else 0.0
        angle_se_deg = float(np.degrees(rx_se / r_yz_mm)) if r_yz_mm > 1e-6 else 0.0

        residuals_rev = rev_acc - X_design @ W
        rmse = float(np.sqrt(np.mean(residuals_rev ** 2)))

        omega = rps_aligned * 2.0 * np.pi
        omega_sq = omega ** 2
        d_omega = np.diff(omega, prepend=float(omega.item(0)))
        d_omega_dt = np.where(dt > 1e-6, d_omega / np.maximum(dt, 1e-6), 0.0)

        self.logger(
            f"✅ Точный расчет по {len(rev_w2)} оборотам (2π): "
            f"R_yz={r_yz_mm:.3f}±{2*r_yz_se:.3f} мм, Угол X={angle_deg:.3f}°±{2*angle_se_deg:.3f}°, RMSE={rmse:.4f} мГ"
        )

        return {
            "rx_mm": rx_mm, "ry_mm": ry_mm, "rz_mm": rz_mm,
            "rx_se": rx_se, "ry_se": ry_se, "rz_se": rz_se,
            "radius_yz_mm": r_yz_mm, "radius_yz_se": r_yz_se,
            "kx": kx, "ky": ky, "kz": kz,
            "radius_yz_k": float(np.hypot(ky, kz)),
            "angle_deg": angle_deg, "angle_se_deg": angle_se_deg,
            "gyro_bias_rps": float(gyro_bias_rps), "K_vec": K_vec,
            "R_mm_vec": R_mm_vec, "K_tang_vec": K_tang_vec,
            "static_offset": static_offset, "rmse": rmse,
            "g_norm_mg": float(g_norm_mg), "valid_mask": valid_mask,
            "t_rel": t_sec - t_start, "accel_cal": accel_shifted,
            "omega_sq": omega_sq, "d_omega_dt": d_omega_dt,
        }
