from typing import Dict, Any, List


def render_calibration_results_log(results: Dict[str, Any], title: str) -> List[str]:
    """Формирует строки вывода результатов расчета для консоли логов."""
    rx_mm, ry_mm, rz_mm = results["rx_mm"], results["ry_mm"], results["rz_mm"]
    rx_se, ry_se, rz_se = results["rx_se"], results["ry_se"], results["rz_se"]
    k_vec = results["K_vec"]

    return [
        title,
        f"   R_mm [X_leak, Y, Z]: [{rx_mm:.4f} ± {2*rx_se:.4f}, {ry_mm:.4f} ± {2*ry_se:.4f}, {rz_mm:.4f} ± {2*rz_se:.4f}] мм",
        f"   Radius |R_yz|: {results['radius_yz_mm']:.4f} ± {2*results['radius_yz_se']:.4f} мм",
        f"   Misalignment Angle X: {results['angle_deg']:.4f}° ± {2*results['angle_se_deg']:.4f}°",
        f"   K [X, Y, Z]: [{k_vec.item(0):.6f}, {k_vec.item(1):.6f}, {k_vec.item(2):.6f}]",
        f"   Used Gyro Bias: {results['gyro_bias_rps']:.6f} rps | RMSE: {results['rmse']:.5f}",
    ]
