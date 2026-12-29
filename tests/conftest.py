"""Fixtures comunes: ningun test unitario toca el mouse, el teclado ni la
configuracion real del usuario."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QPoint, QSettings

from autoclicker import thread, window
from autoclicker.window import AutoclickerWindow


@pytest.fixture
def clic(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Sustituye el clic real por un mock."""
    falso = MagicMock()
    monkeypatch.setattr(thread, "crear_clic", lambda: falso)
    return falso


@pytest.fixture
def settings(tmp_path: Path) -> QSettings:
    """Configuracion en un archivo temporal."""
    return QSettings(str(tmp_path / "test.ini"), QSettings.Format.IniFormat)


@pytest.fixture
def crear_ventana(
    qtbot,  # noqa: ANN001
    monkeypatch: pytest.MonkeyPatch,
    clic: MagicMock,
    settings: QSettings,
) -> Callable[[], AutoclickerWindow]:
    """Crea ventanas aisladas del sistema, con hotkeys de ventana."""
    monkeypatch.setattr(window, "USE_GLOBAL_HOTKEYS", False)
    monkeypatch.setattr(window, "posicion_mouse", lambda: QPoint(300, 300))

    def crear() -> AutoclickerWindow:
        ventana = AutoclickerWindow(settings)
        qtbot.addWidget(ventana)
        return ventana

    return crear


@pytest.fixture
def ventana(crear_ventana: Callable[[], AutoclickerWindow]) -> AutoclickerWindow:
    return crear_ventana()
