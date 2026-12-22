from __future__ import annotations

"""Воспроизведение звуковых уведомлений.

Использует QSoundEffect для асинхронного воспроизведения без блокировки UI.
"""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QUrl, QTimer
from PySide6.QtMultimedia import QSoundEffect

from app.paths import app_root


class SoundPlayer:
    """Простой плеер для звуковых эффектов."""

    def __init__(self) -> None:
        self._enabled = True
        self._sound: Optional[QSoundEffect] = None
        self._init_sound()

    def _init_sound(self) -> None:
        """Инициализировать звук из gui/assets/power_alert.mp3."""
        # В source mode: gui/assets/..., в frozen: рядом с exe/assets/...
        from app.paths import app_root
        sound_path = app_root() / "gui" / "assets" / "power_alert.mp3"
        if not sound_path.exists():
            # fallback для frozen бандла (рядом с exe)
            sound_path = app_root() / "assets" / "power_alert.mp3"
        if sound_path.exists():
            self._sound = QSoundEffect()
            self._sound.setSource(QUrl.fromLocalFile(str(sound_path)))
            self._sound.setVolume(0.7)
            self._sound.setLoopCount(1)
        else:
            self._sound = None

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def play_power_alert(self) -> None:
        """Воспроизвести звук алерта перезапуска питания."""
        if not self._enabled or self._sound is None:
            return
        # QSoundEffect.play() неблокирующий, просто запускаем
        self._sound.play()


# Глобальный экземпляр для простого использования
_player: Optional[SoundPlayer] = None


def get_sound_player() -> SoundPlayer:
    global _player
    if _player is None:
        _player = SoundPlayer()
    return _player


def play_power_alert() -> None:
    """Воспроизвести звук алерта (удобная функция)."""
    get_sound_player().play_power_alert()


def set_sounds_enabled(enabled: bool) -> None:
    """Включить/выключить звуки глобально."""
    get_sound_player().set_enabled(enabled)
