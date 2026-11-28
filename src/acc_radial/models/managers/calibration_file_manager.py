import json
import os
import logging
from pathlib import Path
from typing import Dict, Any, Iterable, Tuple, Optional
from PyQt6.QtWidgets import QWidget

from acc_radial.views.logic.errors import ManagersErrors

logger = logging.getLogger(__name__)


class CalibrationFileManager:
    """Менеджер файловых операций с сохранением форматирования JSON (indent=4, ensure_ascii=False)."""

    def ensure_directory(self, dir_path: Path, parent: Optional[QWidget] = None) -> bool:
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
            return True
        except Exception as e:
            ManagersErrors.handle_io_error("Создание директории", dir_path, e, parent=parent)
            return False

    def read_json(self, file_path: Path, parent: Optional[QWidget] = None) -> Dict[str, Any]:
        if not file_path or not file_path.is_file():
            ManagersErrors.handle_file_not_found(file_path, parent=parent)
            return {}

        try:
            with open(file_path, mode="r", encoding="utf-8") as f:
                data = json.load(f)
            logger.info(f"✅ Файл сессии успешно прочитан: {file_path.name}")
            return data
        except json.JSONDecodeError as e:
            ManagersErrors.handle_corrupted_json(file_path, e, parent=parent)
            return {}
        except Exception as e:
            ManagersErrors.handle_io_error("Чтение JSON", file_path, e, parent=parent)
            return {}

    def safe_write_json(self, file_path: Path, data: Dict[str, Any], parent: Optional[QWidget] = None) -> bool:
        """Атомарная запись JSON в точном стиле проекта (4 пробела, UTF-8 без экранирования)."""
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = file_path.with_suffix(f"{file_path.suffix}.tmp")
            with open(tmp_path, mode="w", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            tmp_path.replace(file_path)
            logger.info(f"💾 Сессия сохранена в файл: {file_path.name}")
            return True
        except Exception as e:
            ManagersErrors.handle_io_error("Запись JSON", file_path, e, parent=parent)
            return False

    def remove_file(self, file_path: Path, parent: Optional[QWidget] = None) -> bool:
        try:
            if file_path and file_path.is_file():
                os.remove(file_path)
            return True
        except Exception as e:
            ManagersErrors.handle_io_error("Удаление файла", file_path, e, parent=parent)
            return False

    def export_points_stream(
        self,
        file_path: Path,
        rows_iter: Iterable[Tuple[float, float, float, float, float]],
        file_ext: str = ".csv",
        parent: Optional[QWidget] = None,
    ) -> bool:
        """Потоковый экспорт очищенных данных (Time_ms, Ax, Ay, Az, RPM) без выделения памяти."""
        sep = "\t" if file_ext.lower() == ".txt" else ","
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, mode="w", encoding="utf-8", newline="") as f:
                f.write(f"Time_ms{sep}Ax_clean{sep}Ay_clean{sep}Az_clean{sep}RPM\n")
                f.writelines(f"{t}{sep}{x}{sep}{y}{sep}{z}{sep}{rpm}\n" for t, x, y, z, rpm in rows_iter)
            return True
        except Exception as e:
            ManagersErrors.handle_io_error("Экспорт данных", file_path, e, parent=parent)
            return False
