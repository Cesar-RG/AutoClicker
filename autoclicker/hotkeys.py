"""Hotkeys globales para Windows y Linux (X11), con pynput.

Funcionan aunque la ventana no tenga el foco y aunque haya otras teclas
pulsadas, algo necesario para poder detener los clics en medio de un juego.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

logger = logging.getLogger("autoclicker")

ESPERA_ARRANQUE_SEGUNDOS = 3.0


class GlobalHotkeys:
    """Escucha el teclado y llama a la accion asociada a cada tecla.

    Las acciones se ejecutan en el hilo de pynput: NO deben tocar la UI
    directamente, solo emitir signals de Qt.
    """

    def __init__(self, acciones: dict[str, Callable[[], object]]) -> None:
        self._acciones = acciones
        self._listener: Any = None

    def start(self) -> bool:
        """Empieza a escuchar. Devuelve False si el sistema no lo permite."""
        try:
            from pynput.keyboard import Listener

            listener = Listener(on_press=self._on_press)
            listener.start()
        except Exception:
            logger.exception("No se pudieron registrar las hotkeys globales")
            return False

        # listener.wait() se queda bloqueado para siempre si el hilo de pynput
        # muere antes de estar listo, asi que se espera desde otro hilo.
        espera = threading.Thread(target=listener.wait, daemon=True)
        espera.start()
        espera.join(ESPERA_ARRANQUE_SEGUNDOS)
        if espera.is_alive() or not listener.is_alive():
            logger.error("El sistema no permite escuchar hotkeys globales")
            return False

        self._listener = listener
        logger.info("Hotkeys globales activadas")
        return True

    def stop(self) -> None:
        """Deja de escuchar el teclado."""
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def _on_press(self, tecla: Any) -> None:
        # Solo las teclas especiales (F1, Esc...) tienen nombre. No se devuelve
        # el resultado de la accion: un False haria que pynput dejase de escuchar.
        accion = self._acciones.get(getattr(tecla, "name", ""))
        if accion is not None:
            accion()
