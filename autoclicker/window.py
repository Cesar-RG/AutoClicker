"""Ventana principal del AutoClicker."""

from __future__ import annotations

import logging
from itertools import product

from PySide6.QtCore import QLocale, QPoint, QRect, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QCursor, QGuiApplication, QKeyEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from autoclicker.config import (
    CPS_DEFAULT,
    CPS_MAX,
    CPS_MIN,
    CUENTA_ATRAS_SEGUNDOS,
    IS_WAYLAND,
    STYLESHEET,
    TECLA_DETENER,
    TECLA_EMERGENCIA,
    TECLA_INICIAR,
    USE_GLOBAL_HOTKEYS,
)
from autoclicker.hotkeys import GlobalHotkeys
from autoclicker.thread import ClickThread

logger = logging.getLogger("autoclicker")

ANCHO = 420
FAILSAFE_INTERVALO_MS = 50

# Las mismas teclas de config, para cuando solo hay hotkeys de ventana
TECLAS_QT = {
    "esc": Qt.Key.Key_Escape,
    **{f"f{n}": Qt.Key(Qt.Key.Key_F1 + n - 1) for n in range(1, 13)},
}


def posicion_mouse() -> QPoint:
    """Posicion actual del mouse en el escritorio."""
    return QCursor.pos()


def en_esquina(pos: QPoint, pantallas: list[QRect]) -> bool:
    """Indica si `pos` esta en una esquina exterior del escritorio.

    No cuentan las esquinas que tocan otra pantalla: el mouse pasa por ellas al
    cruzar de un monitor a otro. Se tolera 1 px por el redondeo del escalado.
    """
    for pantalla in pantallas:
        bordes_x = ((pantalla.left(), -1), (pantalla.right(), 1))
        bordes_y = ((pantalla.top(), -1), (pantalla.bottom(), 1))
        for (x, dx), (y, dy) in product(bordes_x, bordes_y):
            if abs(pos.x() - x) > 1 or abs(pos.y() - y) > 1:
                continue
            vecinos = (QPoint(x + dx, y), QPoint(x, y + dy), QPoint(x + dx, y + dy))
            if not any(p.contains(v) for p in pantallas for v in vecinos):
                return True
    return False


class AutoclickerWindow(QMainWindow):
    """Interfaz grafica principal del autoclicker.

    El boton Iniciar da unos segundos para llevar el mouse al objetivo; la
    hotkey empieza al momento, porque el mouse ya esta donde hace falta.
    """

    # Las hotkeys globales llegan desde otro hilo: estas signals las pasan al
    # hilo principal de Qt de forma segura.
    hotkey_start = Signal()
    hotkey_stop = Signal()
    hotkey_emergency = Signal()

    def __init__(self, settings: QSettings | None = None) -> None:
        super().__init__()
        self.setWindowTitle("AutoClicker")
        self.setStyleSheet(STYLESHEET)

        self.clicking: bool = False
        self.click_thread: ClickThread | None = None
        self._cuenta: int = 0
        self._settings = settings or QSettings("AutoClicker", "AutoClicker")

        self._cuenta_timer = QTimer(self, interval=1000)
        self._cuenta_timer.timeout.connect(self._avanzar_cuenta)
        self._failsafe_timer = QTimer(self, interval=FAILSAFE_INTERVALO_MS)
        self._failsafe_timer.timeout.connect(self._revisar_failsafe)

        self.hotkey_start.connect(self.start_clicking)
        self.hotkey_stop.connect(self.stop_clicking)
        self.hotkey_emergency.connect(self.emergency_stop)
        self._hotkeys = self._registrar_hotkeys()

        self._init_ui()
        self._restore_settings()
        self._mostrar_estado(
            "Listo",
            "Pulsa Iniciar y lleva el mouse al objetivo."
            if self._hotkeys is None
            else f"Pon el mouse sobre el objetivo y pulsa {TECLA_INICIAR.upper()}.",
        )

    # -- Construccion de la interfaz ------------------------------------------

    def _init_ui(self) -> None:
        """Construye todos los widgets y layouts de la ventana."""
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(12)
        layout.setContentsMargins(24, 24, 24, 24)

        if IS_WAYLAND:
            aviso = QLabel(
                "Wayland no permite hacer clic en otras ventanas. "
                "Cierra la sesión y entra con una sesión X11 (Xorg)."
            )
            aviso.setObjectName("aviso")
            aviso.setWordWrap(True)
            layout.addWidget(aviso)

        layout.addWidget(self._crear_panel())
        layout.addSpacing(8)
        layout.addLayout(self._crear_selector_cps())
        layout.addSpacing(8)
        layout.addLayout(self._crear_botones())

        emergencia = TECLA_EMERGENCIA.capitalize()
        texto = (
            f"{emergencia} o llevar el mouse a una esquina de la pantalla "
            "también detiene los clics."
        )
        if self._hotkeys is None:
            texto += " Las teclas solo funcionan con esta ventana enfocada."
        nota = QLabel(texto)
        nota.setObjectName("nota")
        nota.setWordWrap(True)
        layout.addWidget(nota)

        # Sitio para dos lineas: que un error largo no descoloque la ventana
        self.detail_label.ensurePolished()
        self.detail_label.setFixedHeight(
            2 * self.detail_label.fontMetrics().lineSpacing()
        )
        # Alto segun el contenido: con un alto fijo los textos se solapaban
        self.setFixedSize(ANCHO, layout.totalHeightForWidth(ANCHO))

    def _crear_panel(self) -> QFrame:
        """Panel con el estado actual y el contador de clics."""
        self.panel = QFrame()
        self.panel.setObjectName("panel")
        layout = QVBoxLayout(self.panel)
        layout.setSpacing(2)
        layout.setContentsMargins(20, 16, 20, 16)

        self.status_label = QLabel()
        self.status_label.setObjectName("estado")
        self.clicks_label = QLabel("0")
        self.clicks_label.setObjectName("contador")
        self.clicks_label.setAccessibleName("Clics hechos")
        self.detail_label = QLabel()
        self.detail_label.setWordWrap(True)
        self.detail_label.setAlignment(Qt.AlignmentFlag.AlignTop)

        for label in (self.status_label, self.clicks_label, self.detail_label):
            layout.addWidget(label)
        return self.panel

    def _crear_selector_cps(self) -> QVBoxLayout:
        """Selector de clics por segundo: deslizador y campo sincronizados."""
        self.cps_spin = QSpinBox()
        self.cps_spin.setRange(CPS_MIN, CPS_MAX)
        self.cps_spin.setValue(CPS_DEFAULT)
        self.cps_spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.cps_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cps_spin.setFixedWidth(64)

        self.cps_slider = QSlider(Qt.Orientation.Horizontal)
        self.cps_slider.setRange(CPS_MIN, CPS_MAX)
        self.cps_slider.setValue(CPS_DEFAULT)
        self.cps_slider.setAccessibleName("Clics por segundo")

        self.cps_slider.valueChanged.connect(self.cps_spin.setValue)
        self.cps_spin.valueChanged.connect(self.cps_slider.setValue)
        self.cps_spin.valueChanged.connect(self._aplicar_cps)

        etiqueta = QLabel("Clics por segundo")
        etiqueta.setBuddy(self.cps_spin)
        fila = QHBoxLayout()
        fila.addWidget(etiqueta)
        fila.addStretch()
        fila.addWidget(self.cps_spin)

        layout = QVBoxLayout()
        layout.setSpacing(6)
        layout.addLayout(fila)
        layout.addWidget(self.cps_slider)
        return layout

    def _crear_botones(self) -> QHBoxLayout:
        """Botones Iniciar y Detener, con su hotkey a la vista."""
        self.start_btn = QPushButton(f"Iniciar ({TECLA_INICIAR.upper()})")
        self.start_btn.setObjectName("iniciar")
        self.start_btn.clicked.connect(self.start_countdown)

        self.stop_btn = QPushButton(f"Detener ({TECLA_DETENER.upper()})")
        self.stop_btn.setObjectName("detener")
        self.stop_btn.clicked.connect(self.stop_clicking)

        layout = QHBoxLayout()
        layout.setSpacing(12)
        layout.addWidget(self.start_btn)
        layout.addWidget(self.stop_btn)
        return layout

    def _mostrar_estado(self, titulo: str, detalle: str, estado: str = "") -> None:
        """Actualiza el panel y los botones.

        `estado` elige el color del panel: "" (parado), "cuenta", "activo" o
        "error".
        """
        self.status_label.setText(titulo)
        self.detail_label.setText(detalle)
        self.panel.setProperty("estado", estado)
        self.panel.style().unpolish(self.panel)
        self.panel.style().polish(self.panel)

        en_marcha = estado in ("cuenta", "activo")
        self.start_btn.setEnabled(not en_marcha)
        self.stop_btn.setEnabled(en_marcha)

    def _mostrar_contador(self, clicks: int) -> None:
        self.clicks_label.setText(QLocale().toString(clicks))

    # -- Hotkeys --------------------------------------------------------------

    def _registrar_hotkeys(self) -> GlobalHotkeys | None:
        """Activa las hotkeys globales, o devuelve None si no es posible."""
        if not USE_GLOBAL_HOTKEYS:
            return None
        hotkeys = GlobalHotkeys(
            {
                TECLA_INICIAR: self.hotkey_start.emit,
                TECLA_DETENER: self.hotkey_stop.emit,
                TECLA_EMERGENCIA: self.hotkey_emergency.emit,
            }
        )
        return hotkeys if hotkeys.start() else None

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """Atiende las hotkeys con la ventana enfocada si no hay globales."""
        if self._hotkeys is None:
            if event.key() == TECLAS_QT[TECLA_INICIAR]:
                self.start_clicking()
                return
            if event.key() == TECLAS_QT[TECLA_DETENER]:
                self.stop_clicking()
                return
            if event.key() == TECLAS_QT[TECLA_EMERGENCIA]:
                self.emergency_stop()
                return
        super().keyPressEvent(event)

    # -- Persistencia de configuracion ----------------------------------------

    def _restore_settings(self) -> None:
        """Carga el CPS guardado de la sesion anterior."""
        guardado = self._settings.value("cps", CPS_DEFAULT)
        try:
            self.cps_spin.setValue(int(str(guardado)))
        except ValueError:
            logger.warning("CPS guardado no valido: %r", guardado)

    def _save_settings(self) -> None:
        """Guarda el CPS actual para la proxima sesion."""
        self._settings.setValue("cps", self.cps_spin.value())
        self._settings.sync()

    # -- Control del autoclicker ----------------------------------------------

    def start_countdown(self) -> None:
        """Empieza tras una cuenta atras, para poder mover el mouse."""
        if self.clicking or self._cuenta_timer.isActive():
            return
        self._cuenta = CUENTA_ATRAS_SEGUNDOS
        self._mostrar_cuenta()
        self._cuenta_timer.start()

    def _avanzar_cuenta(self) -> None:
        self._cuenta -= 1
        if self._cuenta > 0:
            self._mostrar_cuenta()
        else:
            self.start_clicking()

    def _mostrar_cuenta(self) -> None:
        self._mostrar_estado(
            f"Empieza en {self._cuenta}", "Lleva el mouse al objetivo.", "cuenta"
        )

    def start_clicking(self) -> None:
        """Inicia el hilo de clics con la frecuencia configurada."""
        if self.clicking:
            return
        self._cuenta_timer.stop()
        self._save_settings()

        # El padre conserva vivo el hilo hasta que termina: destruir un QThread
        # en marcha aborta el programa.
        self.click_thread = ClickThread(1.0 / self.cps_spin.value(), self)
        self.click_thread.clicks_updated.connect(self._on_clicks_updated)
        self.click_thread.failed.connect(self._on_failed)
        self.click_thread.finished.connect(self.click_thread.deleteLater)

        self.clicking = True
        self._mostrar_contador(0)
        self._mostrar_activo()
        self._failsafe_timer.start()
        self.click_thread.start()
        logger.info("Clics iniciados (CPS=%d)", self.cps_spin.value())

    def _mostrar_activo(self) -> None:
        detener = (
            "Lleva el mouse a una esquina para detener."
            if self._hotkeys is None
            else f"Pulsa {TECLA_DETENER.upper()} para detener."
        )
        self._mostrar_estado(
            "Haciendo clic", f"{self.cps_spin.value()} por segundo. {detener}", "activo"
        )

    def _aplicar_cps(self, cps: int) -> None:
        """Aplica el nuevo CPS al momento si ya se estan haciendo clics."""
        if self.click_thread is not None:
            self.click_thread.set_interval(1.0 / cps)
            self._mostrar_activo()

    def stop_clicking(self) -> None:
        """Detiene los clics o cancela la cuenta atras."""
        self._detener(
            "Detenido", f"Pulsa {TECLA_INICIAR.upper()} para volver a empezar."
        )

    def emergency_stop(self) -> None:
        """Parada de emergencia con la tecla Esc."""
        self._detener("Parada de emergencia", "Detenido con Esc.")

    def _revisar_failsafe(self) -> None:
        """Detiene todo si el mouse esta en una esquina del escritorio."""
        pantallas = [p.geometry() for p in QGuiApplication.screens()]
        if en_esquina(posicion_mouse(), pantallas):
            self._detener(
                "Parada de emergencia", "El mouse llegó a una esquina de la pantalla."
            )

    def _detener(self, titulo: str, detalle: str, estado: str = "") -> None:
        """Para lo que este en marcha y muestra el motivo.

        Si no hay nada en marcha no hace nada: las hotkeys son globales y F2 o
        Esc se usan a menudo en otros programas.
        """
        if not self.clicking and not self._cuenta_timer.isActive():
            return
        self._cuenta_timer.stop()
        self._failsafe_timer.stop()

        hilo, self.click_thread = self.click_thread, None
        self.clicking = False
        if hilo is not None:
            hilo.stop()
            if not hilo.wait(2000):
                logger.error("El hilo de clics no respondio a tiempo")
            self._mostrar_contador(hilo.clicks)
            logger.info("%s (total=%d)", titulo, hilo.clicks)
        self._mostrar_estado(titulo, detalle, estado)

    # -- Avisos del hilo de clics ---------------------------------------------

    def _es_del_hilo_actual(self) -> bool:
        """Descarta avisos en cola de un hilo que ya se detuvo."""
        return self.click_thread is not None and self.sender() is self.click_thread

    def _on_clicks_updated(self, clicks: int) -> None:
        if self._es_del_hilo_actual():
            self._mostrar_contador(clicks)

    def _on_failed(self, mensaje: str) -> None:
        if self._es_del_hilo_actual():
            self._detener("No se pudo hacer clic", mensaje, "error")

    # -- Cierre de la ventana -------------------------------------------------

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        """Guarda la configuracion y libera el teclado y el hilo de clics."""
        self._save_settings()
        if self._hotkeys is not None:
            self._hotkeys.stop()
        self.stop_clicking()
        event.accept()
