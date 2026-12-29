"""AutoClicker para Windows y Linux: PySide6 + pynput."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from autoclicker.config import IS_WAYLAND, SYSTEM, configurar_logging, logger
from autoclicker.window import AutoclickerWindow


def main() -> None:
    """Punto de entrada principal de la aplicacion."""
    app = QApplication(sys.argv)
    app.setApplicationName("AutoClicker")
    app.setDesktopFileName("autoclicker")  # Asocia la ventana a su icono en Linux
    configurar_logging(
        Path(
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.AppDataLocation
            )
        )
    )

    logger.info("SO: %s%s", SYSTEM, " (Wayland)" if IS_WAYLAND else "")
    window = AutoclickerWindow()
    window.show()
    sys.exit(app.exec())
