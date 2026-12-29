# AutoClicker para Windows y Linux

Auto-clicker de escritorio para Windows y Linux construido con Python y PySide6 (Qt). Hace clic automaticamente en la posicion actual del mouse a una frecuencia configurable, con hotkeys para iniciar, detener y parada de emergencia.

## Descargas rapidas

| Plataforma | Descargar |
|------------|-----------|
| Windows | [AutoClicker.exe](https://github.com/Cesar-RG/AutoClicker/releases/latest/download/AutoClicker.exe) |

> Si los enlaces no funcionan, ve a [Releases](https://github.com/Cesar-RG/AutoClicker/releases) o descarga el artefacto desde la pestana **Actions** del repositorio.

## Funcionalidades

- **Frecuencia configurable** -- de 1 a 20 clics por segundo, ajustable tambien en marcha
- **Hotkeys globales** -- F6 (iniciar), F2 (detener) y Esc (parada de emergencia) funcionan aunque la ventana no tenga el foco
- **Cuenta atras** -- el boton Iniciar da 3 segundos para llevar el mouse al objetivo
- **Estado a la vista** -- el panel cambia de color si esta parado, a punto de empezar, haciendo clics o con un error
- **Failsafe** -- llevar el mouse a una esquina de la pantalla detiene los clics

![Ventana de AutoClicker haciendo clics](docs/captura.png)

## Requisitos

- Windows, o Linux con una sesion X11
- Python 3.12+ (no hace falta para usar el .exe)

Dependencias, que se instalan solas:

- [PySide6](https://pypi.org/project/PySide6/) -- interfaz grafica (Qt)
- [pynput](https://pypi.org/project/pynput/) -- clics y hotkeys globales

> **Wayland:** no permite que una aplicacion haga clic en las ventanas de otras. Hace falta una sesion X11, por ejemplo con i3 o Xfce. La app muestra un aviso si detecta Wayland.

## Instalacion

### Arch Linux

El paquete esta en `packaging/arch`. Su dependencia `python-pynput` viene del AUR, asi que primero hay que instalarla (aqui con `paru`, sirve cualquier ayudante):

```bash
paru -S python-pynput
cd packaging/arch
makepkg -si
```

Requiere que el tag de la version ya este publicado en GitHub. Para usar la app sin empaquetarla, sigue los pasos de abajo.

### 1. Clonar el repositorio

```bash
git clone https://github.com/Cesar-RG/AutoClicker.git
cd AutoClicker
```

### 2. Instalar uv (recomendado)

[uv](https://docs.astral.sh/uv/) es un gestor de paquetes rapido para Python:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
uv sync
```

Alternativamente, con pip + venv:

```bash
python -m venv venv
source venv/bin/activate  # En Windows: venv\Scripts\activate
pip install .
```

> **Nota:** En Linux, pip compila `evdev`, una dependencia de `pynput` que esta app no usa, y necesita `gcc` y las cabeceras del kernel. Con uv no hace falta.

## Uso

Ejecutar la aplicacion:

```bash
uv run python autoclicker.py
# O directamente:
uv run autoclicker
```

### Controles

| Accion               | Hotkey | Boton   |
|----------------------|--------|---------|
| Iniciar clics        | F6     | Iniciar |
| Detener clics        | F2     | Detener |
| Parada de emergencia | Esc    | --      |

F6 empieza al momento, porque el mouse ya esta sobre el objetivo. El boton Iniciar espera 3 segundos para que puedas moverlo.

Las teclas se cambian en `autoclicker/config.py` (`TECLA_INICIAR`, `TECLA_DETENER` y `TECLA_EMERGENCIA`).

### Failsafe

Lleva el mouse a cualquier esquina de la pantalla para detener los clics. Con varios monitores cuentan las esquinas exteriores, no las que tocan otra pantalla.

### Si algo falla

La app guarda un registro en:

- **Windows:** `%APPDATA%\AutoClicker\autoclicker.log`
- **Linux:** `~/.local/share/AutoClicker/autoclicker.log`

## Compilar ejecutables

El proyecto incluye workflows de GitHub Actions para Windows y Linux:

```
.github/workflows/
├── build-windows.yml    # Comprobar y compilar .exe para Windows
├── build-linux.yml      # Comprobar y compilar binario para Linux
└── release.yml          # Publicar el .exe al subir un tag
```

Los dos primeros pasan lint, tipos y tests, compilan y comprueban que el ejecutable arranca. Usan [PyInstaller](https://pypi.org/project/PyInstaller/) mediante `uv`:

```bash
uv run --group build pyinstaller --onefile --windowed --name AutoClicker autoclicker.py
```

> En Linux, compila desde una sesion grafica o con `xvfb-run -a` delante. Sin pantalla, el ejecutable sale sin el modulo que hace los clics.

Para descargar un ejecutable compilado, ve a la pestana **Actions** del repositorio, selecciona la ejecucion mas reciente y descarga el artefacto.

## Estructura del proyecto

```
AutoClicker/
├── autoclicker.py                  # Punto de entrada (wrapper)
├── autoclicker/
│   ├── __init__.py                 # main(): crea la aplicacion Qt
│   ├── config.py                   # Deteccion SO, teclas, logging, tema visual
│   ├── thread.py                   # ClickThread (QThread que hace los clics)
│   ├── hotkeys.py                  # Hotkeys globales (pynput)
│   └── window.py                   # AutoclickerWindow (UI principal)
├── pyproject.toml                  # Configuracion y dependencias (uv)
├── tests/
│   ├── conftest.py                 # Fixtures: clics falsos y configuracion temporal
│   ├── test_autoclicker.py         # Tests unitarios (pytest + pytest-qt)
│   └── test_real.py                # Clics y teclas reales, en pantalla virtual
├── docs/
│   └── captura.png
├── packaging/
│   ├── arch/                       # PKGBUILD para Arch Linux y el AUR
│   └── linux/                      # Acceso directo (.desktop) e icono
├── .github/
│   └── workflows/
│       ├── build-windows.yml       # CI: .exe para Windows
│       ├── build-linux.yml         # CI: binario para Linux
│       └── release.yml             # Publica el .exe en Releases
├── .gitignore
└── README.md
```

## Tests

```bash
uv run pytest
```

Los tests unitarios no mueven el mouse ni tocan tu configuracion. La prueba con clics y teclas reales esta desactivada; para ejecutarla sin que afecte a tu escritorio, usa una pantalla virtual:

```bash
AUTOCLICKER_TEST_REAL=1 xvfb-run -a uv run pytest tests/test_real.py
```

## Como funciona

1. **ClickThread** -- subclase de `QThread` que hace clic en bucle. Programa cada clic respecto al anterior para mantener la frecuencia pedida, y `stop()` interrumpe la espera al momento.
2. **GlobalHotkeys** -- escucha el teclado con `pynput` en su propio hilo y avisa a la ventana mediante signals de Qt. Si el sistema no lo permite, la ventana atiende las teclas cuando tiene el foco.
3. **AutoclickerWindow** -- `QMainWindow` que provee la interfaz, gestiona el hilo de clics y vigila el failsafe.

## Releases automaticos

Al empujar un tag con formato `v*` que coincida con la version de `pyproject.toml` (ej. `v1.1.0`), GitHub Actions compila el .exe para Windows y lo publica en [Releases](https://github.com/Cesar-RG/AutoClicker/releases):

```bash
git tag v1.1.0
git push origin v1.1.0
```

### Actualizar el paquete de Arch

Con el tag ya publicado y `pkgver` al dia en `packaging/arch/PKGBUILD`:

```bash
cd packaging/arch
updpkgsums                            # Rellena sha256sums (paquete pacman-contrib)
makepkg --printsrcinfo > .SRCINFO
```

## Licencia

[MIT](LICENSE) -- haz lo que quieras con el codigo.
