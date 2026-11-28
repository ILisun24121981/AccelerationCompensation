# Part 1 of 3
import os
import sys
import subprocess
from pathlib import Path
from typing import Optional
import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QDialog, QHBoxLayout
import pyqtgraph as pg

from acc_radial.views.generated.ui_calibration_view import Ui_CalibrationView
from acc_radial.views.logic.calibration_panel import CalibrationPanel
from acc_radial.views.templates import render_calibration_results_log


class DraggableEdgeLabel(pg.InfLineLabel):
    """Маркер-флажок, который двигается по вертикали вдоль линии и тащит границу по горизонтали."""

    def mouseDragEvent(self, ev) -> None:
        if self.line.movable and ev.button() == Qt.MouseButton.LeftButton:
            vb = self.getViewBox()
            if vb is not None:
                view_pos = vb.mapSceneToView(ev.scenePos())
                self.line.setValue(view_pos.x())
            if ev.isFinish():
                self.line.sigPositionChangeFinished.emit(self.line)
        super().mouseDragEvent(ev)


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
            self.main_splitter.setSizes([total_h - six_lines_h, six_lines_h])

        self._result_path: Optional[Path] = None
        self._device_number_cache = "-"
        self._current_lang = "Russian"
        self._is_cleaned_up = False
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
                "mm_title": "Геометрия смещения (YZ) [мм]",
                "par_title": "Коэффициенты K [ед. / (рад/с)²]",
                "chk_title": "Проверка компенсации по оси X (до и после очистки)",
            },
            "English": {
                "title": "Interactive Centrifugal & Misalignment Calibration Module (AccRadial)",
                "device_lbl": "Device Number:",
                "file_lbl": "Calibration File:",
                "btn_change_file": "Change Calibration File",
                "res_title": "\n📌 [HUBER IRLS CALIBRATION RESULTS]:",
                "spd_title": "1. Drag the blue region onto the STATIC gyro interval",
                "mm_title": "Displacement Geometry (YZ) [mm]",
                "par_title": "Coefficients K [unit / (rad/s)²]",
                "chk_title": "X-Axis Compensation Check (Raw vs Clean)",
            },
        }
        self.lp = self.loc["Russian"]

        pg.setConfigOption('background', '#1e1e1e')
        pg.setConfigOption('foreground', '#d4d4d4')
        pg.setConfigOptions(antialias=True)

        self._mount_widgets()
# Part 2 of 3
    def _mount_widgets(self) -> None:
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

        self.plot_speed = pg.PlotWidget()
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
        self.plots_vbox.addWidget(self.plot_speed, 1)

        mid_row = QHBoxLayout()
        self.plot_mm = pg.PlotWidget()
        self.plot_mm.setLabel('bottom', 'Y', units='мм')
        self.plot_mm.setLabel('left', 'Z', units='мм')
        self.plot_mm.setAspectLocked(True)
        self.plot_mm.showGrid(x=True, y=True, alpha=0.3)

        self.plot_parrot = pg.PlotWidget()
        self.plot_parrot.setLabel('bottom', 'Ky')
        self.plot_parrot.setLabel('left', 'Kz')
        self.plot_parrot.setAspectLocked(True)
        self.plot_parrot.showGrid(x=True, y=True, alpha=0.3)

        mid_row.addWidget(self.plot_mm)
        mid_row.addWidget(self.plot_parrot)
        self.plots_vbox.addLayout(mid_row, 1)

        self.plot_x_check = pg.PlotWidget()
        self.plot_x_check.setLabel('bottom', 'Время / Time', units='с')
        self.plot_x_check.setLabel('left', 'Ax', units='mG')
        self.plot_x_check.showGrid(x=True, y=True, alpha=0.3)
        self.plot_x_check.addLegend()
        self.plots_vbox.addWidget(self.plot_x_check, 1)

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
# Part 3 of 3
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
        self.plot_mm.setTitle(self.lp["mm_title"])
        self.plot_parrot.setTitle(self.lp["par_title"])
        self.plot_x_check.setTitle(self.lp["chk_title"])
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

    def display_error(self, text: str) -> None:
        self.log_output.append(f'<span style="color:#ff4d4d; font-weight:bold;">⚠️ {text}</span>')

    def display_results(self, results: dict) -> None:
        for line in render_calibration_results_log(results, self.lp["res_title"]):
            self.log_output.append(line)

    def display_speed_profile(self, t_rel: np.ndarray, rps: np.ndarray) -> None:
        self.plot_speed.clear()
        self.plot_speed.addItem(self.region_static)
        if len(t_rel) > 0:
            self.plot_speed.plot(t_rel, rps, pen=pg.mkPen('#569cd6', width=1.5))
            t_max = float(t_rel.item(-1))
            self.region_static.setRegion((0.0, min(6.0, t_max * 0.45)))

    def clear_calibration_plots(self) -> None:
        self.plot_mm.clear()
        self.plot_parrot.clear()
        self.plot_x_check.clear()
        self.plot_mm.setTitle(self.lp["mm_title"])
        self.plot_parrot.setTitle(self.lp["par_title"])
        self.region_static.setMovable(True)
        if self._left_edge_label:
            self._left_edge_label.setMovable(True)
        if self._right_edge_label:
            self._right_edge_label.setMovable(True)
        self.panel.chk_use_bias.setEnabled(True)
        self.btn_change_file.setVisible(True)

    @staticmethod
    def _draw_vector_projection_plot(
        plot_widget: pg.PlotWidget,
        val_y: float,
        val_z: float,
        radius: float,
        vec_color: str,
        unit_suffix: str,
        decimals: int,
    ) -> None:
        plot_widget.clear()
        color_y = "#33ff33"
        color_z = "#3388ff"

        plot_widget.addLine(y=0.0, pen=pg.mkPen(color=color_y, width=1.2))
        plot_widget.addLine(x=0.0, pen=pg.mkPen(color=color_z, width=1.2))

        r_safe = max(abs(radius), max(abs(val_y), abs(val_z)), 1e-6)
        th = np.linspace(0.0, 2.0 * np.pi, 240)
        plot_widget.plot(
            r_safe * np.cos(th),
            r_safe * np.sin(th),
            pen=pg.mkPen("#888888", width=1.2, style=Qt.PenStyle.DashLine),
        )

        plot_widget.plot((val_y, val_y), (val_z, 0.0), pen=pg.mkPen(color=color_y, width=1.8, style=Qt.PenStyle.DashLine))
        pt_y = plot_widget.plot(
            (val_y,),
            (0.0,),
            symbol="o",
            symbolSize=10,
            symbolBrush=color_y,
            symbolPen=pg.mkPen("#ffffff", width=1),
            pen=None,
        )

        plot_widget.plot((val_y, 0.0), (val_z, val_z), pen=pg.mkPen(color=color_z, width=1.8, style=Qt.PenStyle.DashLine))
        pt_z = plot_widget.plot(
            (0.0,),
            (val_z,),
            symbol="o",
            symbolSize=10,
            symbolBrush=color_z,
            symbolPen=pg.mkPen("#ffffff", width=1),
            pen=None,
        )

        plot_widget.plot((0.0, val_y), (0.0, val_z), pen=pg.mkPen(vec_color, width=2.5))
        plot_widget.plot((0.0,), (0.0,), symbol="+", symbolSize=14, symbolBrush="#ffffff", pen=None)
        plot_widget.plot(
            (val_y,),
            (val_z,),
            symbol="o",
            symbolSize=12,
            symbolBrush=vec_color,
            symbolPen=pg.mkPen("#ffffff", width=1),
            pen=None,
        )

        if plot_widget.plotItem.legend is not None:
            plot_widget.plotItem.legend.scene().removeItem(plot_widget.plotItem.legend)
            plot_widget.plotItem.legend = None

        legend = plot_widget.addLegend(offset=(10, 10), brush=(30, 30, 30, 190), pen=pg.mkPen("#555555", width=1))
        legend.addItem(pt_y, f"Y = {val_y:.{decimals}f}{unit_suffix}")
        legend.addItem(pt_z, f"Z = {val_z:.{decimals}f}{unit_suffix}")

        plot_widget.setXRange(-r_safe * 1.35, r_safe * 1.35, padding=0.05)
        plot_widget.setYRange(-r_safe * 1.35, r_safe * 1.35, padding=0.05)

    def display_calibration_plots(self, res: dict) -> None:
        self.region_static.setMovable(False)
        if self._left_edge_label:
            self._left_edge_label.setMovable(False)
        if self._right_edge_label:
            self._right_edge_label.setMovable(False)
        self.panel.chk_use_bias.setEnabled(False)
        self.btn_change_file.setVisible(False)

        ry_mm, rz_mm, r_mm = res["ry_mm"], res["rz_mm"], res["radius_yz_mm"]
        unit_mm = " мм" if self._current_lang == "Russian" else " mm"
        self._draw_vector_projection_plot(
            plot_widget=self.plot_mm,
            val_y=ry_mm,
            val_z=rz_mm,
            radius=r_mm,
            vec_color="#4ec9b0",
            unit_suffix=unit_mm,
            decimals=2,
        )
        self.plot_mm.setTitle(f"{self.lp['mm_title']} | R={r_mm:.2f}{unit_mm}, ∠X={res['angle_deg']:.2f}°")

        ky, kz, r_k = res["ky"], res["kz"], res["radius_yz_k"]
        self._draw_vector_projection_plot(
            plot_widget=self.plot_parrot,
            val_y=ky,
            val_z=kz,
            radius=r_k,
            vec_color="#ce9178",
            unit_suffix="",
            decimals=4,
        )

        self.plot_x_check.clear()
        t_rel = res["t_rel"]
        ax_raw = res["accel_cal"][:, 0]
        kx = float(res["kx"])
        tang_x = float(res["K_tang_vec"].item(0))
        ax_clean = ax_raw - (kx * res["omega_sq"] + tang_x * res["d_omega_dt"])
        self.plot_x_check.plot(t_rel, ax_raw, pen=pg.mkPen('#f44747', width=1.2), name='Raw X')
        self.plot_x_check.plot(t_rel, ax_clean, pen=pg.mkPen('#4ec9b0', width=1.5), name='Clean X')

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

        for plt_widget in (self.plot_speed, self.plot_mm, self.plot_parrot, self.plot_x_check):
            if plt_widget is not None:
                try:
                    plt_widget.clear()
                    plt_widget.deleteLater()
                except Exception:
                    pass

        self.plot_speed = None
        self.plot_mm = None
        self.plot_parrot = None
        self.plot_x_check = None
        self.deleteLater()

    def closeEvent(self, event) -> None:
        self.cleanup_resources()
        super().closeEvent(event)
