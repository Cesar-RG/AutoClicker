"""Hilo que ejecuta los clics automaticos a intervalos regulares."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QThread, Signal

logger = logging.getLogger("autoclicker")


def crear_clic() -> Callable[[], None]:
    """Devuelve una funcion que hace un clic izquierdo donde este el mouse.

    pynput se importa aqui y no al cargar el modulo porque en Linux falla si no
    hay servidor X; asi el error llega a la ventana en vez de impedir que abra.
    """
    try:
        from pynput.mouse import Button, Controller
    except ImportError as error:
        raise RuntimeError("El sistema no permite controlar el mouse.") from error

    mouse = Controller()
    return lambda: mouse.click(Button.left)


class ClickThread(QThread):
    """Hace clics en bucle hasta que se llama a stop()."""

    # Total de clics hechos desde que arranco el hilo
    clicks_updated = Signal(int)
    # Mensaje del error que termino el hilo
    failed = Signal(str)

    def __init__(self, interval: float = 1.0, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.interval = interval  # Segundos entre clics (1 / CPS)
        self.clicks = 0
        self._parar = threading.Event()

    def set_interval(self, interval: float) -> None:
        """Cambia el intervalo. Se aplica a partir del siguiente clic."""
        self.interval = interval

    def stop(self) -> None:
        """Pide al hilo que termine, interrumpiendo la espera entre clics."""
        self._parar.set()

    def run(self) -> None:
        """Bucle principal del hilo.

        Cada clic se programa respecto al anterior y no respecto a "ahora", para
        que lo que tarde el propio clic no reduzca la frecuencia.
        """
        try:
            clic = crear_clic()
            siguiente = time.perf_counter()
            while not self._parar.is_set():
                clic()
                self.clicks += 1
                self.clicks_updated.emit(self.clicks)
                # Si va con retraso sigue desde ahora, sin rafagas para recuperar
                ahora = time.perf_counter()
                siguiente = max(siguiente + self.interval, ahora)
                self._parar.wait(siguiente - ahora)
        except Exception as error:
            logger.exception("Error en el hilo de clics")
            self.failed.emit(str(error) or type(error).__name__)
