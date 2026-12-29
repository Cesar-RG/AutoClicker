"""Prueba de extremo a extremo con clics y teclas reales.

Mueve el mouse y hace clic de verdad, asi que solo corre si se pide. Usar una
pantalla virtual para no tocar el escritorio:

    AUTOCLICKER_TEST_REAL=1 xvfb-run -a uv run pytest tests/test_real.py
"""

from __future__ import annotations

import os
import time

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QWidget

from autoclicker.window import AutoclickerWindow

pytestmark = pytest.mark.skipif(
    os.environ.get("AUTOCLICKER_TEST_REAL") != "1",
    reason="hace clics reales; activar con AUTOCLICKER_TEST_REAL=1",
)


class Objetivo(QWidget):
    """Ventana ajena al autoclicker que cuenta los clics que recibe."""

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint)
        self.clics = 0
        self.setGeometry(500, 100, 200, 200)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.clics += 1

    # Qt avisa del segundo clic rapido como doble clic
    mouseDoubleClickEvent = mousePressEvent  # noqa: N815


def test_hotkeys_globales_clics_y_failsafe(qtbot, tmp_path) -> None:  # noqa: ANN001
    from pynput.keyboard import Controller as Teclado
    from pynput.keyboard import Key
    from pynput.mouse import Controller as Mouse

    teclado, mouse = Teclado(), Mouse()
    objetivo = Objetivo()
    ventana = AutoclickerWindow(
        QSettings(str(tmp_path / "real.ini"), QSettings.Format.IniFormat)
    )
    qtbot.addWidget(objetivo)
    qtbot.addWidget(ventana)
    ventana.move(0, 50)
    ventana.show()
    objetivo.show()
    qtbot.waitExposed(objetivo)
    assert ventana._hotkeys is not None, "no hay hotkeys globales"

    # F6 empieza al momento y los clics llegan a la otra ventana
    ventana.cps_spin.setValue(20)
    mouse.position = (600, 200)
    qtbot.wait(200)
    inicio = time.perf_counter()
    teclado.tap(Key.f6)
    qtbot.waitUntil(lambda: ventana.clicking, timeout=2000)
    qtbot.wait(2000)

    # F2 detiene aunque haya otra tecla pulsada
    teclado.press("w")
    teclado.tap(Key.f2)
    qtbot.waitUntil(lambda: not ventana.clicking, timeout=2000)
    duracion = time.perf_counter() - inicio
    teclado.release("w")
    qtbot.wait(200)
    assert objetivo.clics / duracion == pytest.approx(20, rel=0.2)
    assert ventana.clicks_label.text() == str(objetivo.clics)

    # El failsafe detiene al llegar a una esquina
    teclado.tap(Key.f6)
    qtbot.waitUntil(lambda: ventana.clicking, timeout=2000)
    mouse.position = (0, 0)
    qtbot.waitUntil(lambda: not ventana.clicking, timeout=2000)
    assert "esquina" in ventana.detail_label.text()
    ventana.close()
