"""Tests unitarios de AutoClicker."""

from __future__ import annotations

import logging
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest

from autoclicker import config, thread, window
from autoclicker.hotkeys import GlobalHotkeys
from autoclicker.thread import ClickThread


class TestClickThread:
    """Pruebas del hilo de clics."""

    @pytest.mark.parametrize("cps", [5, 10, 20])
    def test_frecuencia_real(self, qtbot, clic, cps) -> None:  # noqa: ANN001
        """La frecuencia real es la pedida, aunque cada clic tarde un poco."""
        clic.side_effect = lambda: time.sleep(0.01)
        hilo = ClickThread(1 / cps)
        inicio = time.perf_counter()
        hilo.start()
        time.sleep(2)
        hilo.stop()
        assert hilo.wait(2000)
        real = hilo.clicks / (time.perf_counter() - inicio)
        assert real == pytest.approx(cps, rel=0.15)

    def test_stop_interrumpe_la_espera(self, qtbot, clic) -> None:  # noqa: ANN001
        """Detener no espera a que acabe el intervalo entre clics."""
        hilo = ClickThread(10)
        with qtbot.waitSignal(hilo.clicks_updated, timeout=2000):
            hilo.start()
        inicio = time.perf_counter()
        hilo.stop()
        assert hilo.wait(2000)
        assert time.perf_counter() - inicio < 0.5

    def test_un_error_termina_el_hilo_y_avisa(self, qtbot, clic) -> None:  # noqa: ANN001
        clic.side_effect = RuntimeError("Fallo simulado")
        hilo = ClickThread(0.01)
        with qtbot.waitSignal(hilo.failed, timeout=2000) as aviso:
            hilo.start()
        assert aviso.args == ["Fallo simulado"]
        assert hilo.wait(2000)


class TestVentana:
    """Pruebas de la ventana principal."""

    def test_estado_inicial(self, ventana) -> None:  # noqa: ANN001
        assert ventana.clicking is False
        assert ventana.start_btn.isEnabled()
        assert not ventana.stop_btn.isEnabled()
        assert ventana.status_label.text() == "Listo"

    def test_iniciar_y_detener(self, qtbot, ventana) -> None:  # noqa: ANN001
        ventana.cps_spin.setValue(20)
        ventana.start_clicking()
        hilo = ventana.click_thread
        assert ventana.clicking is True
        assert hilo.interval == 1 / 20
        assert not ventana.start_btn.isEnabled()
        assert ventana.stop_btn.isEnabled()
        qtbot.waitUntil(lambda: ventana.clicks_label.text() == "3", timeout=3000)

        ventana.stop_clicking()
        assert ventana.clicking is False
        assert hilo.isFinished()
        assert ventana.start_btn.isEnabled()
        assert not ventana.stop_btn.isEnabled()
        assert ventana.status_label.text() == "Detenido"
        assert ventana.clicks_label.text() == str(hilo.clicks)

    def test_iniciar_dos_veces_no_crea_otro_hilo(self, ventana) -> None:  # noqa: ANN001
        ventana.start_clicking()
        hilo = ventana.click_thread
        ventana.start_clicking()
        assert ventana.click_thread is hilo
        ventana.stop_clicking()

    def test_detener_e_iniciar_muy_seguido(self, qtbot, ventana) -> None:  # noqa: ANN001
        """Los avisos en cola del hilo viejo no afectan al nuevo.

        Antes la ventana se daba por detenida mientras seguia haciendo clics, y
        volver a iniciar abortaba el programa.
        """
        ventana.start_clicking()

        def pulsar_hotkeys() -> None:
            for _ in range(20):
                ventana.hotkey_stop.emit()
                ventana.hotkey_start.emit()

        teclado = threading.Thread(target=pulsar_hotkeys)
        teclado.start()
        qtbot.wait(500)
        teclado.join()

        assert ventana.clicking is True
        assert ventana.click_thread.isRunning()
        assert ventana.stop_btn.isEnabled()
        assert ventana.status_label.text() == "Haciendo clic"
        ventana.stop_clicking()

    def test_ignora_avisos_de_un_hilo_ya_detenido(self, qtbot, ventana) -> None:  # noqa: ANN001
        """Un error tardio del hilo viejo no detiene al nuevo."""
        ventana.start_clicking()
        viejo = ventana.click_thread
        # Emitido desde otro hilo, el aviso queda en cola hasta qtbot.wait()
        otro = threading.Thread(target=lambda: viejo.failed.emit("error tardio"))
        otro.start()
        otro.join()
        ventana.stop_clicking()
        ventana.start_clicking()
        qtbot.wait(100)
        assert ventana.clicking is True
        assert ventana.status_label.text() == "Haciendo clic"
        ventana.stop_clicking()

    def test_cambiar_cps_en_marcha(self, ventana) -> None:  # noqa: ANN001
        ventana.start_clicking()
        ventana.cps_slider.setValue(10)
        assert ventana.cps_spin.value() == 10
        assert ventana.click_thread.interval == 0.1
        assert "10 por segundo" in ventana.detail_label.text()
        ventana.stop_clicking()

    def test_error_al_hacer_clic(self, qtbot, ventana, clic) -> None:  # noqa: ANN001
        clic.side_effect = RuntimeError("Fallo simulado")
        ventana.start_clicking()
        qtbot.waitUntil(lambda: not ventana.clicking, timeout=3000)
        assert ventana.status_label.text() == "No se pudo hacer clic"
        assert ventana.detail_label.text() == "Fallo simulado"
        assert ventana.start_btn.isEnabled()

    def test_cerrar_detiene_y_guarda(self, ventana, settings) -> None:  # noqa: ANN001
        ventana.cps_spin.setValue(7)
        ventana.start_clicking()
        hilo = ventana.click_thread
        assert ventana.close()
        assert ventana.clicking is False
        assert hilo.isFinished()
        assert int(settings.value("cps")) == 7

    def test_recuerda_el_cps(self, crear_ventana) -> None:  # noqa: ANN001
        primera = crear_ventana()
        primera.cps_spin.setValue(15)
        primera.close()
        assert crear_ventana().cps_spin.value() == 15

    def test_cps_guardado_no_valido(self, crear_ventana, settings) -> None:  # noqa: ANN001
        settings.setValue("cps", "abc")
        assert crear_ventana().cps_spin.value() == config.CPS_DEFAULT


class TestCuentaAtras:
    """El boton Iniciar da tiempo a mover el mouse."""

    def test_empieza_al_terminar(self, qtbot, ventana, clic) -> None:  # noqa: ANN001
        ventana._cuenta_timer.setInterval(20)
        ventana.start_btn.click()
        assert ventana.status_label.text() == "Empieza en 3"
        assert ventana.clicking is False
        clic.assert_not_called()
        qtbot.waitUntil(lambda: ventana.clicking, timeout=3000)
        ventana.stop_clicking()

    def test_se_puede_cancelar(self, qtbot, ventana, clic) -> None:  # noqa: ANN001
        ventana._cuenta_timer.setInterval(20)
        ventana.start_btn.click()
        ventana.stop_btn.click()
        qtbot.wait(150)
        assert ventana.clicking is False
        assert ventana.status_label.text() == "Detenido"
        clic.assert_not_called()


class TestHotkeys:
    """Hotkeys de ventana y globales."""

    def test_de_ventana(self, ventana) -> None:  # noqa: ANN001
        QTest.keyClick(ventana.cps_spin, Qt.Key.Key_F6)
        assert ventana.clicking is True
        QTest.keyClick(ventana.cps_spin, Qt.Key.Key_F2)
        assert ventana.clicking is False
        ventana.start_clicking()
        QTest.keyClick(ventana, Qt.Key.Key_Escape)
        assert ventana.clicking is False
        assert ventana.status_label.text() == "Parada de emergencia"

    def test_detener_en_reposo_no_hace_nada(self, ventana) -> None:  # noqa: ANN001
        """F2 y Esc se usan en otros programas: no deben cambiar el estado."""
        ventana.hotkey_stop.emit()
        ventana.hotkey_emergency.emit()
        assert ventana.status_label.text() == "Listo"

    def test_globales_llaman_a_su_accion(self) -> None:
        # Un signal.emit() puede devolver False, y eso apagaria el listener
        accion = MagicMock(return_value=False)
        hotkeys = GlobalHotkeys({"f6": accion})
        assert hotkeys._on_press(SimpleNamespace(name="f6")) is None
        hotkeys._on_press(SimpleNamespace(name="f7"))
        hotkeys._on_press(SimpleNamespace(char="a"))  # Las letras no tienen nombre
        hotkeys._on_press(None)
        accion.assert_called_once_with()

    def test_si_fallan_se_usan_las_de_ventana(
        self,
        crear_ventana,  # noqa: ANN001
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(window, "USE_GLOBAL_HOTKEYS", True)
        monkeypatch.setattr(GlobalHotkeys, "start", lambda self: False)
        ventana = crear_ventana()
        QTest.keyClick(ventana, Qt.Key.Key_F6)
        assert ventana.clicking is True
        ventana.stop_clicking()


class TestFailsafe:
    """Parada al llevar el mouse a una esquina."""

    def test_detiene_los_clics(self, qtbot, ventana, monkeypatch) -> None:  # noqa: ANN001
        ventana.start_clicking()
        esquina = ventana.screen().geometry().topLeft()
        monkeypatch.setattr(window, "posicion_mouse", lambda: esquina)
        qtbot.waitUntil(lambda: not ventana.clicking, timeout=2000)
        assert ventana.status_label.text() == "Parada de emergencia"
        assert "esquina" in ventana.detail_label.text()

    @pytest.mark.parametrize(
        ("x", "y", "esperado"),
        [
            (0, 0, True),
            (3839, 0, True),
            (0, 1079, True),
            (3839, 1079, True),
            (1919, 0, False),  # Esquinas entre los dos monitores
            (1920, 1079, False),
            (960, 0, False),
            (500, 500, False),
        ],
    )
    def test_esquinas_con_dos_monitores(self, x: int, y: int, esperado: bool) -> None:
        pantallas = [QRect(0, 0, 1920, 1080), QRect(1920, 0, 1920, 1080)]
        assert window.en_esquina(QPoint(x, y), pantallas) is esperado


class TestLogging:
    """El ejecutable no tiene consola: el log debe ir a un archivo."""

    @pytest.fixture(autouse=True)
    def _restaurar_logger(self, monkeypatch: pytest.MonkeyPatch):  # noqa: ANN202
        monkeypatch.setattr(config.logger, "handlers", [])
        yield
        for handler in config.logger.handlers:
            handler.close()

    def test_sin_consola_escribe_en_archivo(self, tmp_path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.setattr(sys, "stderr", None)
        config.configurar_logging(tmp_path / "logs")
        config.logger.error("algo fallo")
        texto = (tmp_path / "logs" / "autoclicker.log").read_text(encoding="utf-8")
        assert "algo fallo" in texto

    def test_sin_permisos_no_impide_arrancar(self, tmp_path) -> None:  # noqa: ANN001
        ocupado = tmp_path / "archivo"
        ocupado.write_text("")
        config.configurar_logging(ocupado)
        assert not any(
            isinstance(h, logging.FileHandler) for h in config.logger.handlers
        )


def test_sin_pynput_el_error_llega_a_la_ventana(monkeypatch) -> None:  # noqa: ANN001
    """Sin servidor X pynput falla al importarse: la app debe abrir y avisar."""
    monkeypatch.setitem(sys.modules, "pynput.mouse", None)
    with pytest.raises(RuntimeError, match="no permite controlar el mouse"):
        thread.crear_clic()
