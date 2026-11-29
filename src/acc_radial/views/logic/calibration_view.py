# src/acc_radial/views/logic/calibration_view.py — Часть 1 из 5
import os
import sys
import subprocess
from pathlib import Path
from typing import Optional
import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QDialog, QSplitter, QApplication
import pyqtgraph as pg

from acc_radial.views.generated.ui_calibration_view import Ui_CalibrationView
from acc_radial.views.logic.calibration_panel import CalibrationPanel
from acc_radial.views.templates import render_calibration_results_log


class BoundedViewBox(pg.ViewBox):
    """ViewBox, который жестко останавливает отдаление колёсиком мыши без сдвига центра."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._max_zoom_span: tuple[float, float] | None = None

    def set_max_zoom_span(self, max_w: float | None, max_h: float | None) -> None:
        if max_w is None or max_h is None:
            self._max_zoom_span = None
        else:
            self._max_zoom_span = (float(max_w), float(max_h))

    def wheelEvent(self, ev, axis=None) -> None:
        if ev.delta() < 0 and self._max_zoom_span is not None:
            (x0, x1), (y0, y1) = self.viewRange()
            cur_w = abs(x1 - x0)
            cur_h = abs(y1 - y0)
            max_w, max_h = self._max_zoom_span
            if cur_w >= max_w * 0.98 and cur_h >= max_h * 0.98:
                ev.accept()
                return
        super().wheelEvent(ev, axis=axis)


class DraggableEdgeLabel(pg.InfLineLabel):
    """Маркер-флажок, который двигается по вертикали вдоль линии и тащит границу в пределах допустимого диапазона."""

    def mouseDragEvent(self, ev) -> None:
        if self.line.movable and ev.button() == Qt.MouseButton.LeftButton:
            vb = self.getViewBox()
            if vb is not None:
                view_pos = vb.mapSceneToView(ev.scenePos())
                x_val = float(view_pos.x())
                b_min, b_max = self.line.maxRange
                if b_min is not None:
                    x_val = max(x_val, float(b_min))
                if b_max is not None:
                    x_val = min(x_val, float(b_max))
                self.line.setValue(x_val)
            if ev.isFinish():
                self.line.sigPositionChangeFinished.emit(self.line)
        super().mouseDragEvent(ev)
# src/acc_radial/views/logic/calibration_view.py — Часть 2 из 5
class CalibrationView(QDialog, Ui_CalibrationView):
    """Пассивное графическое окно калибровки центробежного ускорения (наследует от Ui_CalibrationView)."""

    start_clicked = pyqtSignal()
    save_clicked = pyqtSignal()
    reset_clicked = pyqtSignal()
    default_clicked = pyqtSignal()
    save_result_clicked = pyqtSignal()
    back_clicked = pyqtSignal()
    change_file_clicked = pyqtSignal()
    export_clicked = pyqtSignal(str)
    gyro_region_changed = pyqtSignal(float, float, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.setObjectName("AccRadialMainDialog")

        if hasattr(self, "main_splitter"):
            line_h = self.log_output.fontMetrics().lineSpacing()
            margins = self.log_output.contentsMargins()
            six_lines_h = line_h * 6 + margins.top() + margins.bottom() + 12
            total_h = max(self.height(), 800)
            self.main_splitter.setStretchFactor(0, 4)
            self.main_splitter.setStretchFactor(1, 1)
            self.main_splitter.setSizes(list((total_h - six_lines_h, six_lines_h)))

        self._result_path: Optional[Path] = None
        self._device_number_cache = "-"
        self._current_lang = "Russian"
        self._is_cleaned_up = False
        self._is_calibrated_view = False
        self._left_edge_label = None
        self._right_edge_label = None

        self.loc = {
            "Russian": {
                "title": "Интерактивный модуль калибровки центробежного ускорения (AccRadial)",
                "device_lbl": "Номер прибора:",
                "file_lbl": "Файл калибровки:",
                "btn_change_file": "Сменить файл калибровки",
                "res_title": "\n📌 [РЕЗУЛЬТАТЫ РАСЧЕТА HUBER IRLS]:",
                "spd_title": "1. Перетащите синюю рамку на участок ПОКОЯ гироскопа",
                "yz_raw_title": "Плоскость YZ ДО калибровки (сырые показания Ay, Az)",
                "yz_clean_title": "Плоскость YZ ПОСЛЕ компенсации K (сырые данные без матрицы)",
                "x_raw_title": "Показания оси X ДО калибровки",
                "x_clean_title": "Показания оси X (до и после компенсации K)",
            },
            "English": {
                "title": "Interactive Centrifugal & Misalignment Calibration Module (AccRadial)",
                "device_lbl": "Device Number:",
                "file_lbl": "Calibration File:",
                "btn_change_file": "Change Calibration File",
                "res_title": "\n📌 [HUBER IRLS CALIBRATION RESULTS]:",
                "spd_title": "1. Drag the blue region onto the STATIC gyro interval",
                "yz_raw_title": "YZ Plane BEFORE Calibration (Raw Ay, Az)",
                "yz_clean_title": "YZ Plane AFTER K Compensation (Raw without matrix)",
                "x_raw_title": "X-Axis Readings BEFORE Calibration",
                "x_clean_title": "X-Axis Readings (Raw vs Compensated)",
            },
        }
        self.lp = self.loc["Russian"]

        pg.setConfigOption('background', '#1e1e1e')
        pg.setConfigOption('foreground', '#d4d4d4')
        pg.setConfigOptions(antialias=True)

        self._mount_widgets()
# src/acc_radial/views/logic/calibration_view.py — Часть 3 из 5
    def _mount_widgets(self) -> None:
        self.info_bar.setFixedHeight(44)
        self.lbl_file_link.linkActivated.connect(self._open_file_folder)
        self.btn_change_file.clicked.connect(self.change_file_clicked.emit)

        self.panel = CalibrationPanel(parent=self.panel_container)
        self.panel.start_clicked.connect(self.start_clicked.emit)
        self.panel.save_clicked.connect(self.save_clicked.emit)
        self.panel.reset_clicked.connect(self.reset_clicked.emit)
        self.panel.default_clicked.connect(self.default_clicked.emit)
        self.panel.save_result_clicked.connect(self.save_result_clicked.emit)
        self.panel.back_clicked.connect(self.back_clicked.emit)
        self.panel.export_clicked.connect(self.export_clicked.emit)
        self.panel.gyro_bias_toggled.connect(self._emit_region_update)
        self.panel_vbox.addWidget(self.panel)

        self.plots_splitter = QSplitter(Qt.Orientation.Vertical)
        self.plots_splitter.setHandleWidth(6)
        self.plots_splitter.setChildrenCollapsible(False)
        self.plots_splitter.setStyleSheet(
            "QSplitter::handle { background-color: #3c3c3c; border-radius: 2px; }"
            "QSplitter::handle:hover { background-color: #3498db; }"
        )
        self.plots_vbox.addWidget(self.plots_splitter)

        self.plot_speed = pg.PlotWidget(viewBox=BoundedViewBox())
        self.plot_speed.getViewBox().setDefaultPadding(0.0)
        self.plot_speed.setLabel('bottom', 'Время / Time', units='с')
        self.plot_speed.setLabel('left', 'Скорость / Speed', units='об/с')
        self.plot_speed.showGrid(x=True, y=True, alpha=0.3)

        self.region_static = pg.LinearRegionItem(
            values=(0.0, 6.0),
            brush=(78, 201, 176, 55),
            pen=pg.mkPen(color="#4ec9b0", width=3),
            hoverPen=pg.mkPen(color="#ff9800", width=5),
        )
        self.region_static.setZValue(10)

        left_line, right_line = self.region_static.lines
        left_line.mouseWidth = 14
        right_line.mouseWidth = 14

        self._left_edge_label = DraggableEdgeLabel(
            left_line,
            text=" ◄ ",
            position=0.85,
            color="#1e1e1e",
            fill="#4ec9b0",
            border=pg.mkPen("#ffffff", width=1),
            movable=True,
        )
        self._right_edge_label = DraggableEdgeLabel(
            right_line,
            text=" ► ",
            position=0.85,
            color="#1e1e1e",
            fill="#4ec9b0",
            border=pg.mkPen("#ffffff", width=1),
            movable=True,
        )

        self.region_static.sigRegionChanged.connect(self._emit_region_update)
        self.plot_speed.addItem(self.region_static)
        self.plots_splitter.addWidget(self.plot_speed)

        self.yz_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.yz_splitter.setHandleWidth(4)
        self.yz_splitter.setChildrenCollapsible(True)
        self.yz_splitter.setStyleSheet("QSplitter::handle { background-color: #3c3c3c; }")

        self.plot_yz_raw = pg.PlotWidget(viewBox=BoundedViewBox())
        self.plot_yz_raw.setLabel('bottom', 'Ay_raw')
        self.plot_yz_raw.setLabel('left', 'Az_raw')
        self.plot_yz_raw.setAspectLocked(True)
        self.plot_yz_raw.showGrid(x=True, y=True, alpha=0.3)

        self.plot_yz_clean = pg.PlotWidget(viewBox=BoundedViewBox())
        self.plot_yz_clean.setLabel('bottom', 'Ay_clean')
        self.plot_yz_clean.setLabel('left', 'Az_clean')
        self.plot_yz_clean.setAspectLocked(True)
        self.plot_yz_clean.showGrid(x=True, y=True, alpha=0.3)

        self.yz_splitter.addWidget(self.plot_yz_raw)
        self.yz_splitter.addWidget(self.plot_yz_clean)
        self.yz_splitter.setSizes(list((1000, 0)))
        self.plots_splitter.addWidget(self.yz_splitter)

        self.plot_x_check = pg.PlotWidget(viewBox=BoundedViewBox())
        self.plot_x_check.getViewBox().setDefaultPadding(0.0)
        self.plot_x_check.setLabel('bottom', 'Время / Time', units='с')
        self.plot_x_check.setLabel('left', 'Ax')
        self.plot_x_check.showGrid(x=True, y=True, alpha=0.3)
        self.plot_x_check.addLegend()
        self.plots_splitter.addWidget(self.plot_x_check)

        self.plots_splitter.setStretchFactor(0, 1)
        self.plots_splitter.setStretchFactor(1, 1)
        self.plots_splitter.setStretchFactor(2, 1)
        self.plots_splitter.setSizes(list((240, 240, 240)))

        left_axis_width = 62
        self.plot_speed.getAxis('left').setWidth(left_axis_width)
        self.plot_yz_raw.getAxis('left').setWidth(left_axis_width)
        self.plot_yz_clean.getAxis('left').setWidth(55)
        self.plot_x_check.getAxis('left').setWidth(left_axis_width)
        self.plot_x_check.setXLink(self.plot_speed)
# src/acc_radial/views/logic/calibration_view.py — Часть 4 из 5
    @property
    def btn_start(self):
        return self.panel.btn_start

    @property
    def btn_save_result(self):
        return self.panel.btn_save_result

    @property
    def btn_back(self):
        return self.panel.btn_back

    def _emit_region_update(self) -> None:
        t_min, t_max = self.region_static.getRegion()
        self.gyro_region_changed.emit(float(t_min), float(t_max), self.panel.chk_use_bias.isChecked())

    def get_gyro_region(self) -> tuple[float, float]:
        t_min, t_max = self.region_static.getRegion()
        return float(t_min), float(t_max)

    def update_gyro_bias_info(self, bias_rps: float, count: int, enabled: bool) -> None:
        is_ru = self._current_lang == "Russian"
        if not enabled:
            self.panel.lbl_bias_status.setText("Отключено (0.00000 об/с)" if is_ru else "Disabled (0.00000 rps)")
            return
        t_min, t_max = self.get_gyro_region()
        if count > 0:
            txt = (
                f"[{t_min:.2f}..{t_max:.2f} с] ({count} тчк)\nНоль: {bias_rps:.6f} об/с"
                if is_ru
                else f"[{t_min:.2f}..{t_max:.2f} s] ({count} pts)\nBias: {bias_rps:.6f} rps"
            )
        else:
            txt = "Нет точек в рамке!" if is_ru else "No points in region!"
        self.panel.lbl_bias_status.setText(txt)

    def update_file_context(self, device_number: str, result_path: Path) -> None:
        self._device_number_cache = device_number
        self._result_path = Path(result_path).resolve()
        self.lbl_device.setText(
            f"<b>{self.lp['device_lbl']}</b> <span style='color: #1A237E; font-weight: bold;'>{device_number}</span>"
        )
        self.lbl_file_title.setText(f"<b>{self.lp['file_lbl']}</b>")
        self.lbl_file_link.setText(
            f"<a href='#' style='color: #3498db; text-decoration: underline; font-weight: bold;'>{self._result_path.name}</a>"
        )

    def _open_file_folder(self) -> None:
        if self._result_path and self._result_path.parent.exists():
            folder = self._result_path.parent
            if sys.platform == "win32":
                os.startfile(folder)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])

    def setup_ui_language(self, lang: str = "Russian") -> None:
        self._current_lang = lang
        self.lp = self.loc.get(lang, self.loc["English"])
        self.setWindowTitle(self.lp["title"])
        self.btn_change_file.setText(self.lp["btn_change_file"])
        self.plot_speed.setTitle(self.lp["spd_title"])
        self.plot_yz_raw.setTitle(self.lp["yz_raw_title"])
        self.plot_yz_clean.setTitle(self.lp["yz_clean_title"])
        self.plot_x_check.setTitle(
            self.lp["x_clean_title"] if self._is_calibrated_view else self.lp["x_raw_title"]
        )
        self.panel.setup_language(lang)
        if self._result_path:
            self.update_file_context(self._device_number_cache, self._result_path)

    def generate_parameter_fields(self, algo_settings: dict) -> None:
        self.panel.set_values(algo_settings)

    def reset_modification_state(self) -> None:
        self.panel.reset_modification_state()

    def reset_to_values(self, settings_dict: dict) -> None:
        self.panel.reset_to_values(settings_dict)

    def validate_fields(self) -> bool:
        return self.panel.validate_fields()

    def get_custom_parameters(self) -> dict:
        return self.panel.get_custom_parameters()

    def set_calibration_mode_ui(self, mode: str) -> None:
        self.panel.set_mode(mode)

    def get_selected_calibration_mode(self) -> str:
        return self.panel.get_mode()

    def display_message(self, text: str) -> None:
        self.log_output.append(f"ℹ️ {text}")
        QApplication.processEvents()

    def display_error(self, text: str) -> None:
        self.log_output.append(f'<span style="color:#ff4d4d; font-weight:bold;">⚠️ {text}</span>')
        QApplication.processEvents()

    def display_results(self, results: dict) -> None:
        for line in render_calibration_results_log(results, self.lp["res_title"]):
            self.log_output.append(line)
        QApplication.processEvents()

    @staticmethod
    def _draw_axes_lines(plot_widget: pg.PlotWidget) -> None:
        plot_widget.addLine(y=0.0, pen=pg.mkPen(color="#33ff33", width=1.0))
        plot_widget.addLine(x=0.0, pen=pg.mkPen(color="#3388ff", width=1.0))
# src/acc_radial/views/logic/calibration_view.py — Часть 5 из 5
    @staticmethod
    def _apply_1d_zoom_limits(plot_widget: pg.PlotWidget, x_arr: np.ndarray, y_arrays: list[np.ndarray]) -> None:
        vb = plot_widget.getViewBox()
        if vb is None or len(x_arr) == 0:
            return

        x_min, x_max = float(np.min(x_arr)), float(np.max(x_arr))
        y_min = min(float(np.min(arr)) for arr in y_arrays if len(arr) > 0)
        y_max = max(float(np.max(arr)) for arr in y_arrays if len(arr) > 0)

        base_w = max(x_max - x_min, 1e-3) * 1.05
        base_h = max(y_max - y_min, 1e-3) * 1.08
        zoom_5_steps = 1.125 ** 5

        if isinstance(vb, BoundedViewBox):
            vb.set_max_zoom_span(base_w * zoom_5_steps, base_h * zoom_5_steps)
        plot_widget.autoRange()

    @staticmethod
    def _compute_and_apply_limits(plot_widget: pg.PlotWidget, y_arr: np.ndarray, z_arr: np.ndarray) -> None:
        vb = plot_widget.getViewBox()
        if vb is None or len(y_arr) == 0:
            return

        y_min, y_max = float(np.min(y_arr)), float(np.max(y_arr))
        z_min, z_max = float(np.min(z_arr)), float(np.max(z_arr))
        base_span = max(max(y_max - y_min, 1.0), max(z_max - z_min, 1.0)) * 1.08
        zoom_5_steps = 1.125 ** 5

        if isinstance(vb, BoundedViewBox):
            vb.set_max_zoom_span(base_span * zoom_5_steps, base_span * zoom_5_steps)
        plot_widget.autoRange()

    def _plot_yz_cloud(
        self, plot_widget: pg.PlotWidget, y_arr: np.ndarray, z_arr: np.ndarray, hex_color: str, rgba_brush: tuple
    ) -> None:
        plot_widget.clear()
        self._draw_axes_lines(plot_widget)
        if len(y_arr) > 0:
            plot_widget.plot(
                y_arr,
                z_arr,
                pen=pg.mkPen(hex_color, width=1.0),
                symbol='o',
                symbolSize=2.5,
                symbolBrush=rgba_brush,
                symbolPen=None,
            )
            self._compute_and_apply_limits(plot_widget, y_arr, z_arr)

    def display_raw_initial_plots(
        self, t_rel: np.ndarray, rps: np.ndarray, ax_raw: np.ndarray, ay_raw: np.ndarray, az_raw: np.ndarray
    ) -> None:
        self._is_calibrated_view = False
        self.plot_speed.clear()
        self.plot_speed.addItem(self.region_static)
        if len(t_rel) > 0:
            self.plot_speed.plot(t_rel, rps, pen=pg.mkPen('#569cd6', width=1.5))
            t_first = float(t_rel.item(0))
            t_last = float(t_rel.item(-1))
            self.region_static.blockSignals(True)
            self.region_static.setBounds((t_first, t_last))
            self.region_static.setRegion((t_first, min(t_first + 6.0, t_first + (t_last - t_first) * 0.45)))
            self.region_static.blockSignals(False)
            self._apply_1d_zoom_limits(self.plot_speed, t_rel, [rps])

        self.plot_yz_clean.clear()
        self.yz_splitter.setSizes(list((1000, 0)))
        self._plot_yz_cloud(self.plot_yz_raw, ay_raw, az_raw, '#f44747', (244, 71, 71, 140))

        self.plot_x_check.clear()
        self.plot_x_check.setTitle(self.lp["x_raw_title"])
        if len(t_rel) > 0:
            self.plot_x_check.plot(t_rel, ax_raw, pen=pg.mkPen('#f44747', width=1.2), name='Raw X')
            self._apply_1d_zoom_limits(self.plot_x_check, t_rel, [ax_raw])

    def clear_calibration_plots(self, ax_raw: np.ndarray, ay_raw: np.ndarray, az_raw: np.ndarray, t_rel: np.ndarray) -> None:
        self._is_calibrated_view = False
        self.plot_yz_clean.clear()
        self.yz_splitter.setSizes(list((1000, 0)))
        self.region_static.setMovable(True)
        if self._left_edge_label:
            self._left_edge_label.setMovable(True)
        if self._right_edge_label:
            self._right_edge_label.setMovable(True)
        self.panel.chk_use_bias.setEnabled(True)
        self.btn_change_file.setVisible(True)

        self._plot_yz_cloud(self.plot_yz_raw, ay_raw, az_raw, '#f44747', (244, 71, 71, 140))

        self.plot_x_check.clear()
        self.plot_x_check.setTitle(self.lp["x_raw_title"])
        if len(t_rel) > 0:
            self.plot_x_check.plot(t_rel, ax_raw, pen=pg.mkPen('#f44747', width=1.2), name='Raw X')
            self._apply_1d_zoom_limits(self.plot_x_check, t_rel, [ax_raw])

    def display_calibration_plots(self, res: dict, raw_valid: dict) -> None:
        self._is_calibrated_view = True
        t_rel = res["t_rel"]
        omega_sq = res["omega_sq"]
        d_omega_dt = res["d_omega_dt"]
        k_vec = res["K_vec"]
        k_tang = res["K_tang_vec"]

        kx, ky, kz = float(k_vec.item(0)), float(k_vec.item(1)), float(k_vec.item(2))
        tx, ty, tz = float(k_tang.item(0)), float(k_tang.item(1)), float(k_tang.item(2))

        ax_raw, ay_raw, az_raw = raw_valid["ax"], raw_valid["ay"], raw_valid["az"]
        ax_clean = ax_raw - (kx * omega_sq + tx * d_omega_dt)
        ay_clean = ay_raw - (ky * omega_sq + ty * d_omega_dt)
        az_clean = az_raw - (kz * omega_sq + tz * d_omega_dt)

        self.region_static.setMovable(False)
        if self._left_edge_label:
            self._left_edge_label.setMovable(False)
        if self._right_edge_label:
            self._right_edge_label.setMovable(False)
        self.panel.chk_use_bias.setEnabled(False)
        self.btn_change_file.setVisible(False)

        total_w = max(self.yz_splitter.width(), 1000)
        self.yz_splitter.setSizes(list((total_w // 2, total_w // 2)))

        self._plot_yz_cloud(self.plot_yz_raw, ay_raw, az_raw, '#f44747', (244, 71, 71, 140))
        self._plot_yz_cloud(self.plot_yz_clean, ay_clean, az_clean, '#4ec9b0', (78, 201, 176, 150))

        self.plot_x_check.clear()
        self.plot_x_check.setTitle(self.lp["x_clean_title"])
        self.plot_x_check.plot(t_rel, ax_raw, pen=pg.mkPen('#f44747', width=1.2), name='Raw X')
        self.plot_x_check.plot(t_rel, ax_clean, pen=pg.mkPen('#4ec9b0', width=1.5), name='Clean X')
        self._apply_1d_zoom_limits(self.plot_x_check, t_rel, [ax_raw, ax_clean])

    def cleanup_resources(self) -> None:
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True

        for sig_name in (
            "start_clicked", "save_clicked", "reset_clicked", "default_clicked",
            "save_result_clicked", "back_clicked", "change_file_clicked", "export_clicked", "gyro_region_changed"
        ):
            try:
                getattr(self, sig_name).disconnect()
            except Exception:
                pass

        self._left_edge_label = None
        self._right_edge_label = None

        for plt_widget in (self.plot_speed, self.plot_yz_raw, self.plot_yz_clean, self.plot_x_check):
            if plt_widget is not None:
                try:
                    plt_widget.clear()
                    plt_widget.deleteLater()
                except Exception:
                    pass

        self.plot_speed = None
        self.plot_yz_raw = None
        self.plot_yz_clean = None
        self.plot_x_check = None
        self.plots_splitter = None
        self.yz_splitter = None
        self.deleteLater()

    def closeEvent(self, event) -> None:
        self.cleanup_resources()
        super().closeEvent(event)
