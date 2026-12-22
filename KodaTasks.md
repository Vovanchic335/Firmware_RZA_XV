# KodaTasks.md

Задачи, которые требуют пересмотра / где был провал / где реализование не устраивает.

## 1. Dev-режим: кнопки не становились золотыми (v0.6.1)
**Проблема:** `findChildren(QPushButton)` не находил кнопки, потому что они вложены в
дочерние виджеты (CenterArea, Sidebar и т.д.) — findChildren по умолчанию ищет рекурсивно,
но стили применялись не ко всем, либо объектName не совпадал.
**Что сделано:** обновлён `_apply_dev_mode_style()` в `gui/app/ui/main_window.py`:
- цикл по `self.findChildren(QPushButton)` с проверкой `objectName() == "Primary"/"Ghost"/"DangerButton"`
- отдельный стиль для `StartButton` (радialgradient)
- `_apply_normal_style()` теперь сбрасывает inline-стиль (`btn.setStyleSheet("")`) перед
  `_apply_theme()`, иначе gold-стили переживали после выключения dev-режима.

## 2. Dev-режим: настройки падали (v0.6.1)
**Проблема:** `self._dev_mode_row.setVisible(...)` на QLayout не работает — layout не имеет
метод setVisible (или скрывается не полностью). Dialog падал из-за лишнего docstring у _Worker.
**Что сделано:** dev-режим вынесен в контейнер `self._dev_mode_container = QWidget()`,
в `_on_disable_dev_mode()` вызывается `self._dev_mode_container.setVisible(False)`.
Лишний docstring у _Worker удалён.

## 3. Dev-режим: номер не появлялся / симуляция зависала (v0.6.2)
**Проблема:** в `serial_prompt` было `self._dev_mode_step -= 1` + `return`, а таймер
`QTimer.singleShot(1500, ...)` вызывал `_dev_mode_submit_serial` → `_dev_mode_next_step()`,
что обрабатывало step повторно (бесконечный цикл на serial_prompt).
**Что сделано:** убран декремент; вместо `QTimer.singleShot` используется обычный `QTimer`
(`_dev_mode_serial_timer`, singleShot) с `timeout.connect(lambda: self._dev_mode_submit_serial("77777"))`.
`_dev_mode_submit_serial` останавливает таймер и вызывает `_dev_mode_next_step()` с правильным шагом.

## 4. Dev-режим: не отменялось (v0.6.2)
**Проблема:** `_on_cancel_flash()` не останавливал dev-таймеры.
**Что сделано:** ветка dev-режима в `_on_cancel_flash()`: условие упрощено до
`elif self._dev_mode:` (без проверки наличия таймеров), останавливаются
`_dev_mode_timer` и `_dev_mode_serial_timer`, сброс `_dev_mode_step = 0`,
`_set_flashing_ui(False)`, восстановление START (power alert/waiting = False),
скрытие баннера/панели ввода/дисплея номера, лог «Отмена прошивки (мок)».
Дополнительно добавлены guard'ы: в `_dev_mode_next_step()` и
`_dev_mode_submit_serial()` — `if not self._dev_mode: return`.

## 5. Авто-режим был сырым (v0.6)
**Проблема:** рестарт без задержки, без счётчика, `is_running` мог ещё быть True.
**Что сделано:** задержка 2 сек (`QTimer.singleShot(2000, self._on_start)`), счётчик
`_auto_retry_count` в логе, сброс при ручном СТАРТ и успехе.

## 6. STM32 check занимал 3-5 сек вместо <1 сек (v0.6)
**Проблема:** 5 ретраев с паузой 3 сек = до 15 сек лишних + таймаут 25 с.
**Что сделано:** 1 попытка, таймаут 5 сек (v0.4 поведение).

## 7. Номер устройства не виден (v0.6)
**Проблема:** serial_display был слишком узким (240px), стили через глобальный stylesheet
не каскадировались в оверлейном виджете (не в layout).
**Что сделано:** ширина 280px, `setMinimumHeight(60)`, layout с size policy MinimumExpanding,
стили применяются явно через `setFont(QFont(...))` в `_apply_serial_display_style()`.
Тема (#SerialCaption/#SerialValue) удалена из theme.py.

## 8. Путь к STM32 CLI был жёстко задан
**Проблема:** `STM32_CLI = Path(r"C:\Program Files\...")` в flasher.py; проверка падала,
если CLI в другом месте.
**Что сделано:** `resolve_stm32_cli(settings)` читает `settings.stm32_cli_path`;
новое поле в Settings + поле "STM32 CLI:" с кнопкой "Обзор…" в диалоге настроек;
аргумент `--stm32cli` добавлен в flasher_backend/main.py и передаётся в `Stlink(device, cli_path)`.
`check_stm32(settings, ...)` теперь принимает settings.

## 9. Звук в dev-режиме при power баннере не проигрывался
**Проблема:** в dev-режиме на шаге `action == "power"` баннер «отключите ST-Link
и перезапустите питание» показывался, но звук не игрался (в обычном режиме — да).
**Что сделано:** в `_dev_mode_next_step()` добавлен вызов `play_power_alert()`
при `action == "power"` (как в `_on_operator_action` для kind="power").
