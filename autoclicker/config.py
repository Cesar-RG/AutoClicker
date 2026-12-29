"""Deteccion del sistema operativo, constantes, logging y tema visual."""

from __future__ import annotations

import logging
import os
import platform
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

# -- Sistema operativo --------------------------------------------------------

SYSTEM: str = platform.system()  # "Windows" o "Linux"
IS_WINDOWS: bool = SYSTEM == "Windows"
IS_LINUX: bool = SYSTEM == "Linux"

# Wayland no deja que una aplicacion haga clic ni lea teclas fuera de su ventana
IS_WAYLAND: bool = (
    IS_LINUX and os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
)

# En Wayland solo quedan las hotkeys de ventana (necesitan el foco)
USE_GLOBAL_HOTKEYS: bool = IS_WINDOWS or (IS_LINUX and not IS_WAYLAND)

# -- Clics --------------------------------------------------------------------

CPS_MIN: int = 1
CPS_MAX: int = 20
CPS_DEFAULT: int = 2

# Margen para llevar el mouse al objetivo despues de pulsar el boton Iniciar
CUENTA_ATRAS_SEGUNDOS: int = 3

# -- Hotkeys ------------------------------------------------------------------

# Nombres de tecla de pynput. Se evita F1 para iniciar: al ser globales, pedir
# ayuda en cualquier otro programa pondria en marcha los clics.
TECLA_INICIAR: str = "f6"
TECLA_DETENER: str = "f2"
TECLA_EMERGENCIA: str = "esc"

# -- Logging ------------------------------------------------------------------

logger = logging.getLogger("autoclicker")


def configurar_logging(carpeta: Path) -> None:
    """Registra en consola y en un archivo rotativo dentro de `carpeta`.

    El ejecutable se compila sin consola (sys.stderr es None), asi que el
    archivo es la unica forma de saber que fallo.
    """
    formato = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    handlers: list[logging.Handler] = []
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(
                carpeta / "autoclicker.log",
                maxBytes=256_000,
                backupCount=1,
                encoding="utf-8",
            )
        )
    except OSError:
        pass  # Sin permisos de escritura se sigue solo con la consola

    logger.setLevel(logging.INFO)
    for handler in handlers:
        handler.setFormatter(formato)
        logger.addHandler(handler)


# -- Tema visual de la aplicacion ---------------------------------------------

# El panel de estado cambia de color entero segun la propiedad "estado", para
# saber de un vistazo si se estan haciendo clics. Todo lo demas queda neutro.
STYLESHEET: str = """
    QMainWindow {
        background: #22303d;
    }
    QLabel {
        color: #ecf0f1;
        font-size: 14px;
    }
    QLabel#nota {
        color: #b4c2ce;
        font-size: 13px;
    }
    QLabel#aviso {
        background: #f5c86b;
        color: #22303d;
        border-radius: 6px;
        padding: 10px 12px;
        font-size: 13px;
    }

    QFrame#panel {
        background: #2c3e50;
        border-radius: 12px;
    }
    QFrame#panel[estado="cuenta"] {
        background: #8a5300;
    }
    QFrame#panel[estado="activo"] {
        background: #1b7346;
    }
    QFrame#panel[estado="error"] {
        background: #a93226;
    }
    QFrame#panel QLabel#estado {
        font-size: 16px;
        font-weight: 600;
    }
    QFrame#panel QLabel#contador {
        font-size: 44px;
        font-weight: 700;
    }

    QPushButton {
        border: 2px solid transparent;
        border-radius: 8px;
        color: white;
        padding: 12px;
        font-size: 15px;
        font-weight: 600;
    }
    QPushButton#iniciar {
        background: #2273ad;
    }
    QPushButton#iniciar:hover {
        background: #1d659a;
    }
    QPushButton#detener {
        background: #c0392b;
    }
    QPushButton#detener:hover {
        background: #a93226;
    }
    QPushButton#iniciar:disabled, QPushButton#detener:disabled {
        background: #34485a;
        color: #93a4b3;
    }
    QPushButton:focus {
        border-color: #ecf0f1;
    }

    QSpinBox {
        background: #ecf0f1;
        border: 2px solid #ecf0f1;
        border-radius: 6px;
        color: #22303d;
        padding: 6px;
        font-size: 15px;
        font-weight: 600;
        selection-background-color: #2273ad;
        selection-color: white;
    }
    QSpinBox:focus {
        border-color: #5dade2;
    }
    QSlider {
        min-height: 26px;
    }
    QSlider::groove:horizontal {
        height: 6px;
        border-radius: 3px;
        background: #4a6076;
    }
    QSlider::sub-page:horizontal {
        border-radius: 3px;
        background: #5dade2;
    }
    QSlider::handle:horizontal {
        width: 16px;
        margin: -7px 0;
        border: 2px solid #5dade2;
        border-radius: 10px;
        background: #ecf0f1;
    }
    QSlider::handle:horizontal:focus {
        background: #5dade2;
        border-color: #ecf0f1;
    }
"""
