# Жизненный цикл файла сессии калибровки (`SessionFileFlow`)

Данный документ описывает все этапы выбора, проверки базовой калибровки акселерометра, перезаписи, экспорта и финализации JSON-файла сессии калибровки прибора в модуле `acc_radial`.

---

## 1. Блок-схема переходов и операций с файлом

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 1500}}}%%
flowchart TD
    Start([Запуск модуля acc_radial]) --> CheckFile{Файл сессии прописан <br/>в AppSettings?}

    subgraph Stage1 [1. Инициализация и выбор файла сессии]
        direction TB
        CheckFile -- Нет --> SelectFileDialog["Стандартная форма выбора<br/>существующего .json сессии"]
        CheckFile -- Да --> Read1[Чтение .json]

        SelectFileDialog -- "Open" --> Read1
        SelectFileDialog -- "Крестик / Esc / Cancel" --> End([Выход + Очистка ОЗУ])
    end

    subgraph Stage2 [2. Проверка базовой калибровки acc и статуса перезаписи]
        direction TB
        Read1 --> CheckBaseAcc{"Секция acc.calibration<br/>существует и state == 'Completed'?"}

        CheckBaseAcc -- Нет --> ErrBaseAcc["Сообщение об ошибке:<br/>Базовая калибровка acc отсутствует<br/>или не завершена (Uncompleted)"]
        ErrBaseAcc --> SelectFileDialog

        CheckBaseAcc -- Да --> CheckRadial{"Секция acc.installation_inaccuracy_compensation<br/>существует и state == 'Completed'?"}

        CheckRadial -- Нет --> ConfirmStart{StartDialog<br/>Подтверждение старта сессии}
        CheckRadial -- Да --> Warn{StartDialog<br/>Предупреждение о перезаписи}

        ConfirmStart -- "Сменить файл" --> SelectFileDialog
        ConfirmStart -- "Крестик / Esc" --> End
        ConfirmStart -- "ОК" --> MainWindow

        Warn -- "Сменить файл" --> SelectFileDialog
        Warn -- "Крестик / Esc" --> End
        Warn -- "Перезаписать" --> IsSessionCompleted{"Общая сессия завершена <br/> (fileInfo.state == 'Completed')?"}

        IsSessionCompleted -- Да --> NewCopySession["<div style='white-space: nowrap; text-align: left;'><!--
                                                    -->Удаление пути к файлу сессии в AppSettings<br/><!--
                                                    --><b>СОЗДАНИЕ КОПИИ ТЕКУЩЕГО ФАЙЛА СЕССИИ</b><br/><!--
                                                    -->Имя файла копии: device_number_calibration_TimeStamp.json<br/><!--
                                                    -->Удаляется секция 'acc.installation_inaccuracy_compensation'<br/><!--
                                                    -->Базовая секция 'acc.calibration' сохраняется<br/><!--
                                                    -->В fileInfo меняем:<br/><!--
                                                    -->creation_TimeStamp: текущий TimeStamp<br/><!--
                                                    -->change_TimeStamp: текущий TimeStamp<br/><!--
                                                    -->state: 'Uncompleted'<br/><!--
                                                    -->Установка пути к файлу копии в AppSettings<br/><!--
                                                --></div>"]

        IsSessionCompleted -- Нет --> CleanSection["<div style='white-space: nowrap; text-align: left;'><!--
                                                    --><b>МОДИФИКАЦИЯ ТЕКУЩЕГО ФАЙЛА СЕССИИ</b><br/><!--
                                                    -->Имя файла: без изменений<br/><!--
                                                    -->Удаляется только 'acc.installation_inaccuracy_compensation'<br/><!--
                                                    -->Базовая секция 'acc.calibration' сохраняется<br/><!--
                                                    -->В fileInfo меняем:<br/><!--
                                                    -->change_TimeStamp: текущий TimeStamp<br/><!--
                                                    -->state: 'Uncompleted'<br/><!--
                                                --></div>"]
    end

    NewCopySession --> MainWindow
    CleanSection --> MainWindow

    subgraph Stage3 [3. Интерактивный анализ и калибровка центробежного ускорения]
        direction TB
        MainWindow["CalibrationView<br/>Этап 1: Выбор интервала покоя гироскопа<br/>(визуализация Raw YZ и Raw X)"] -- "Старт калибровки" --> CalibDone["Расчет K, K_tang, R_mm и угла перекоса<br/>Появление графика YZ ПОСЛЕ компенсации,<br/>кнопок 'Сохранить результат' и 'Назад'"]
        CalibDone -- "Назад" --> MainWindow

        CalibDone -. "Export (.csv / .txt)" .-> StreamExport["Потоковый экспорт на диск<br/>очищенных показаний (X, Y, Z)<br/>с вычтенным K*w^2 + K_tang*dw/dt<br/>и примененной матрицей M_cal"]
    end

    subgraph Stage4 [4. Финализация калибровки и очистка]
        direction TB
        CalibDone -- "Сохранить результат" --> SaveFinal["<div style='white-space: nowrap; text-align: left;'><!--
                                                                --><b>ФИНАЛИЗАЦИЯ / ОБНОВЛЕНИЕ СЕССИИ</b><br/><!--
                                                                -->save_final_radial_results()<br/><!--
                                                                -->Удаление суффикса _Empty (если был)<br/><!--
                                                                -->Обновление fileInfo.change_TimeStamp<br/><!--
                                                                -->Проверка завершения всех required_Calibrations_Number<br/><!--
                                                                -->Запись acc.installation_inaccuracy_compensation<br/><!--
                                                                -->Путь в AppSettings = ''<br/><!--
                                                            --></div>"]

        SaveFinal --> SaveOkDialog["SaveSuccessDialog<br/>(с кнопкой Open Containing Folder)"]
        MainWindow -- "Крестик / Esc" --> End
        CalibDone -- "Крестик / Esc" --> End
    end

    Stage1 ~~~ Stage2 ~~~ Stage3 ~~~ Stage4

    SaveOkDialog --> End
```
---

## 2. Ключевые правила работы с файловой системой и формат JSON

### 1. Структура секций `fileInfo` и `acc`
Модуль `acc_radial` не создаёт пустые файлы с нуля — он работает поверх уже существующего файла сессии, в котором обязана присутствовать завершённая базовая калибровка акселерометра (`acc.calibration.state == "Completed"`). Результаты записываются в вложенную секцию `acc.installation_inaccuracy_compensation`:

```json
{
    "fileInfo": {
        "device_number": "11mf",
        "creation_TimeStamp": "2026_11_22_00_55",
        "change_TimeStamp": "2026_11_22_01_14",
        "required_Calibrations_Number": "5",
        "state": "Uncompleted"
    },
    "acc": {
        "calibration": {
            "state": "Completed",
            "timestamp": "2026-11-22T00:58:12.104512",
            "rmse": 0.412,
            "Result": {
                "offsets": [12.5, -8.3, 4.1],
                "matrix": [
                    [1.0012, -0.0031, 0.0014],
                    [0.0029, 0.9988, -0.0021],
                    [-0.0015, 0.0022, 1.0005]
                ],
                "norm_value": 1000.0
            }
        },
        "installation_inaccuracy_compensation": {
            "state": "Completed",
            "timestamp": "2026-11-22T01:14:05.882190",
            "rmse": 1.845,
            "Result": {
                "K": [-0.01425, 0.00318, -0.00105],
                "K_tang": [0.00012, -0.00045, 0.00009],
                "R_mm": [-36.12, 8.06, -2.66],
                "misalignment_angle_x_deg": 12.58,
                "R_mm_2sigma": [0.42, 0.39, 0.51],
                "angle_x_deg_2sigma": 0.64,
                "gyro_bias_rps_used": 0.001245,
                "norm_value_used": 1000.0
            },
            "applied_algorithm_settings": {
                "calibration_type": "auto",
                "huber_delta": 1.345,
                "max_iterations": 20,
                "max_gap_ms": 500.0,
                "g_si": 9.80665
            }
        }
    }
}
```

### 2. Правила проверки базовой секции `acc` и смены файла
* При запуске (или при нажатии кнопки **«Сменить файл калибровки»** в шапке окна) `CalibrationSessionManager` проверяет наличие блока `acc.calibration` со статусом `"state": "Completed"`.
* Если секция `acc` отсутствует или не завершена, модуль выводит предупреждение и возвращает пользователя к выбору корректного файла сессии.
* В отличие от модуля `mag_calibration`, `acc_radial` при закрытии окна без сохранения **не удаляет** файл сессии с диска, так как файл уже содержит данные базовой калибровки акселерометра.

### 3. Перезапись завершённой секции `installation_inaccuracy_compensation`
Если в выбранном файле уже присутствует `"acc": {"installation_inaccuracy_compensation": {"state": "Completed"}}`, модуль запрашивает подтверждение через диалог старта (`StartDialog`):
* **Если общая сессия прибора завершена (`fileInfo.state == "Completed"`):** создаётся новая копия файла сессии с новым таймстемпом `<device_number>_calibration_<YYYY_MM_DD_HH_MM>.json`, в которой сохраняются `acc.calibration` и секции других датчиков, но удаляется `acc.installation_inaccuracy_compensation`, а `fileInfo.state` переводится в `"Uncompleted"`. Старый завершённый файл остаётся нетронутым.
* **Если общая сессия не завершена (`fileInfo.state == "Uncompleted"`):** внутри текущего файла удаляется только вложенная секция `acc.installation_inaccuracy_compensation`, обновляется `fileInfo.change_TimeStamp`, а базовая калибровка `acc.calibration` и другие секции остаются нетронутыми.

### 4. Финализация сохранения и потоковый экспорт (`.csv` и `.txt`)
* При нажатии **«Сохранить результат»** вызывается `CalibrationSessionManager.save_final_radial_results()`:
  * Если имя файла содержало суффикс `_Empty`, он автоматически удаляется.
  * Записывается блок `acc.installation_inaccuracy_compensation` и обновляется `fileInfo.change_TimeStamp`.
  * Если количество завершённых калибровок в файле достигло `fileInfo.required_Calibrations_Number`, общий статус `fileInfo.state` переводится в `"Completed"`.
  * Ссылка `Last Calibration File Path` в `AppSettings.json` сбрасывается в `""`, а пользователю показывается `SaveSuccessDialog` с кнопкой открытия папки.
* Кнопка **Export** становится доступной после расчёта и выгружает через генератор `CalibrationModel.iter_export_rows()` (без копирования массивов в ОЗУ) валидные точки в формате `X,Y,Z` (`.csv`) или `X\tY\tZ` (`.txt`), к которым применены компенсация центробежного и тангенциального ускорений и базовая калибровочная матрица `acc`.
