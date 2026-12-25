# Validación

Desde la raíz en Debian, con las dependencias de [instalación](../dependencies.md):

```bash
PYTHONPATH=src python3 tools/test-controller-handoff.py
PYTHONPATH=src python3 tools/test-kiosk-overlay.py
PYTHONPATH=src python3 tools/test-tile-catalog.py
bash tools/test-native-login.sh
PYTHONPATH=src python3 tools/test-x11-layer.py
PYTHONPATH=src python3 tools/test-qml-views.py
PYTHONPATH=src python3 tools/test-system-layer.py
PYTHONPATH=src python3 tools/test-responsive-metrics.py
PYTHONPATH=src python3 tools/test-updater.py
for mode in classic quick; do
    PYTHONPATH=src python3 tools/test-ui-stability.py "$mode" || break
done
```

Para validación visual, usa VNC `:2` con perfil de prueba y `QT_QPA_PLATFORM=xcb`. Comprueba navegación, foco, geometría, cambio de tema, lanzamiento y retorno. Prueba Qt Quick con el backend de software si la pantalla virtual carece de GPU. Verifica previamente que el servidor de pruebas no sustituya una sesión activa. Los procedimientos físicos y de reversión están en [Supervisor](SUPERVISOR.md) e [inicio nativo](NATIVE_LOGIN.md).

## Protocolo para 0.0.13

Tomar una línea base en VNC `:2` con perfil aislado para `classic`, `widget` y `quick`. Anotar revisión, backend gráfico, resolución, fondo y catálogo para repetir cada comparación. Medir por separado el arranque hasta el primer menú visible, la primera apertura de Opciones y las reaperturas. Usar al menos cinco arranques independientes por modo y registrar la mediana y el rango. Para CPU en reposo, observar 60 s por estado. Para memoria, leer PSS de `/proc/<pid>/smaps_rollup` antes de abrir, tras la primera visita y tras 5 ciclos.

| Bloque | Escenario y medición | Comprobación funcional |
|---|---|---|
| Páginas secundarias | `MainWindow.open_options` ya difiere el diálogo. Su constructor crea color, idioma, almacenamiento y otras páginas en la primera apertura. Cronometrar hasta el primer pintado de Opciones y de cada subpágina. Medir aparte el coste de `ResyncPanel`, que se construye al inicio. Priorizar una página solo si aparece un coste reproducible. | Abrir, volver y reabrir. Comprobar foco inicial y de retorno, escala, idioma y conservación de selecciones con teclado, ratón y mando simulado. |
| Consultas y temporizadores | Contar solicitudes, ejecuciones y entregas de `BackgroundQuery`, así como disparos de los relojes de inicio y Opciones, con Opciones visible, cerrada y Whale suspendido. Incluir una consulta en curso al suspender y al volver. | El reloj y la identidad se actualizan al volver. El observador de ventanas detecta la salida de la aplicación externa y el mando conserva su función de retorno. |
| Marquee | `MarqueeLabel` tiene un temporizador de 33 ms por etiqueta y lo detiene al ocultarse. Contar disparos y repintados con textos cortos, largos y envueltos, incluida una tarjeta fuera del área visible del carrusel QWidget. | Verificar pausas en ambos extremos, cambio de tamaño, ocultación y reaparición. El texto que cabe permanece quieto. |
| Composición | Repetir el mismo recorrido con fondo fijo, primero en reposo y después durante desplazamientos y fundidos. Registrar CPU y mediana/p95 del intervalo entre fotogramas durante el movimiento. Mantener el backend fijo en cada comparación e identificar las muestras con renderizado por software. | Comprobar geometría, capas y foco en los tres modos y el último fotograma negro del cierre supervisado. Reservar la evaluación de iGPU para una sesión con aceleración comprobada. |
| Suspensión QML | En `quick`, iniciar un desplazamiento y suspender durante los 240 ms de la animación. Contar fotogramas del `QQuickWindow` interno antes, durante y después de la suspensión. Repetir desde reposo. El congelado de widgets por sí solo no mide la actividad de Qt Quick. | Al volver, verificar posición final, tile seleccionado por ID, primera pulsación y ausencia de saltos tras 5 ciclos. |

Ejecutar la regresión de los tres modos indicada arriba después de cada cambio. Registrar la diferencia frente a la misma línea base y el coste de la primera visita antes de decidir si conservar la optimización.

## Resultados 0.0.13 (línea base en VNC :2)

Entorno: NUC `media-srv`, revisión `125ab98` (`0.0.11.3`), VNC `:2` (`1920x1080`, 24 bit), `QT_QPA_PLATFORM=xcb`, `QT_QUICK_BACKEND=software`, perfil aislado con [bench-0013.py](../tools/bench-0013.py).

| Métrica | `classic` | `widget` | `quick` |
|---|---|---|---|
| Arranque al primer menú (ms) | 135,27 | 126,08 | 150,47 |
| Construcción `ResyncPanel` (ms) | 1,03 | 1,05 | 1,24 |
| Primera apertura de Opciones (ms) | 211,38 | 199,52 | 228,12 |
| Reapertura Opciones, mediana 5 ciclos (ms) | 28,48 | 25,83 | 27,07 |
| PSS antes / tras 1.ª visita / tras 5 ciclos (KiB) | 59997 / 71448 / 71452 | 60941 / 72393 / 72433 | 86288 / 97692 / 97696 |
| `BackgroundQuery` (2 s cerrada / abierta / suspendida) | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| `MarqueeLabel` (instancias / temporizadores activos) | 28 / 0 | 28 / 0 | 22 / 0 |
| CPU en reposo (5 s, %) | 0,11 | 0,11 | 0,11 |
| CPU en movimiento (%) | 28,01 | 62,48 | 39,59 |
| Intervalo fotograma en movimiento, mediana / p95 (ms) | 40,40 / 46,19 | 39,12 / 45,04 | 33,80 / 37,41 |
| Suspensión QML (`frameSwapped` antes / durante / después) | — | — | 0 / 0 / 0 |

Observaciones clave:
- La **primera apertura de Opciones** es el mayor coste puntual (~200–228 ms y ~11,4 MiB de PSS adicionales en los tres modos), mientras que `ResyncPanel` al inicio solo cuesta ~1 ms.
- El **PSS se estabiliza** tras la primera visita a Opciones (variación ≤40 KiB tras 5 ciclos de apertura/cierre).
- En **reposo**, la CPU es 0,11 % y no hay temporizadores `MarqueeLabel` activos ni consultas `BackgroundQuery` disparadas en 2 s.
- En **movimiento**, `widget` consume más CPU (62,48 %) que `quick` (39,59 %) y `classic` (28,01 %), aunque `quick` mantiene menor intervalo de fotograma (33,80 ms mediana / 37,41 ms p95).
- En `quick`, con `QT_QUICK_BACKEND=software` no se emitieron señales `frameSwapped` durante la ventana medida; para validar la suspensión QML real convendrá repetir con backend con aceleración o instrumentando el bucle de animación QML.

### Desglose por subpágina de Opciones (`ThemeOptionsDialog`)

Medido con [bench-0013-details.py](../tools/bench-0013-details.py) (`options classic|widget|quick`) en VNC `:2` (`1920x1080`, `xcb`, `QT_QUICK_BACKEND=software`).

| Subpágina / fase | `classic` build (ms) | `widget` build (ms) | `quick` build (ms) | Primera visita mediana (ms) |
|---|---:|---:|---:|---:|
| `options_page` | 13,67 | 14,93 | 14,55 | 17,65 |
| `theme_page` | 13,85 | 12,18 | 15,17 | 16,37 |
| `language_page` | 2,96 | 2,83 | 2,73 | 15,60 |
| `interface_page` | 4,29 | 4,35 | 4,59 | 21,42 |
| `color_page` | 10,65 | 10,82 | 11,36 | 19,92 |
| `about_page` | **39,72** | **40,02** | **39,96** | 17,21 |
| `storage_page` | 4,17 | 4,50 | 4,20 | 14,33 |
| `mapping_page` | 2,47 | 3,13 | 2,50 | 15,89 |
| `background_page` | 1,10 | 1,49 | 1,13 | 16,59 |
| Sobrecoste final antes de `show()` | **88,28** | **85,78** | **88,53** | — |
| Primer pintado tras `show()` | 32,85 | 20,21 | 17,72 | — |
| **Total apertura inicial** | **214,01** | **200,23** | **202,44** | — |

Recomendación: **`about_page`** es la única subpágina con un coste de construcción relevante (~40 ms, ~20 % del total). El resto de páginas (salvo `options_page`, `theme_page` y `color_page`, que suman ~38 ms entre las tres) cuestan <5 ms cada una y no justifican carga bajo demanda por sí solas. El mayor bloque (~86–89 ms) está en el sobrecoste final de `ThemeOptionsDialog` tras añadir las páginas (hoja de estilos/repolish/layout inicial).

### Validación de «Acerca de» bajo demanda

Medido con [bench-0013-about.py](../tools/bench-0013-about.py) en VNC `:2` (`1920x1080`, `xcb`, `QT_QUICK_BACKEND=software`, `PYTHONPATH=/tmp/whale-src-0013` con el `main_window.py` actualizado sin tocar `~/whale-native/src`).

| Métrica | `classic` | `widget` | `quick` |
|---|---:|---:|---:|
| Primera apertura Opciones: línea base → bajo demanda (ms) | 211,38 → **170,39** (−41,0) | 199,52 → **171,81** (−27,7) | 228,12 → **156,24** (−71,9) |
| Reapertura Opciones, mediana 5 ciclos (ms) | 26,40 | 23,77 | 20,12 |
| Primera visita a «Acerca de» vía `activate_option(6)` (ms) | 55,82 | 55,52 | 53,72 |
| Reapertura de «Acerca de», mediana 4 ciclos (ms) | 16,39 | 15,20 | 13,98 |
| `about_page` no creada antes / creada al visitar / reutilizada | OK / OK / OK | OK / OK / OK | OK / OK / OK |
| Geometría válida / retorno de foco (`Escape`) / cierre limpio | OK / OK / OK | OK / OK / OK | OK / OK / OK |

Conclusión: la carga diferida de «Acerca de» reduce de forma reproducible la primera apertura de Opciones en los tres modos (−28 a −72 ms), reutiliza la misma instancia en visitas posteriores (~14–16 ms) y mantiene intactos el cierre y el retorno de foco.

### Suspensión QML en 5 ciclos (`quick`)

Medido con [bench-0013-details.py](../tools/bench-0013-details.py) (`qml`) en VNC `:2` (`xcb`, `QT_QUICK_BACKEND=software`).
- **5 ciclos completos:** la selección alternó correctamente (`0 → 1 → 0 → 1 → 0 → 1`) y se mantuvo intacta antes, durante (250 ms suspendido) y después (300 ms tras reanudar).
- **Observación del backend:** con `QT_QUICK_BACKEND=software`, `QQuickWindow.frameSwapped` devolvió `0 / 0 / 0` en los 5 ciclos; la verificación visual del frenado de la animación en GPU requiere una sesión acelerada (EGLFS/iGPU) o instrumentar directamente la propiedad animada interna de la cinta QML.

### Movimiento de la cinta QML durante la suspensión (`quick`)

Medido por Claude con [bench-0013-qml-motion.py](../tools/bench-0013-qml-motion.py) en VNC `:2` del NUC (`xcb`, `QT_QUICK_BACKEND=software`, `GraphicsApi.Software`, 1920x1080, escala 1,0), perfil aislado en un `HOME` temporal, `WHALE_QUICK_CAROUSEL=1`, 5 ciclos. Se muestrea directamente `x` de la `Row` de la cinta cada ~4 ms. Cada ciclo pulsa Derecha, confirma movimiento, llama a `suspend_visuals()` antes de que acabe el desplazamiento (240 ms), muestrea 450 ms suspendido, llama a `resume_visuals()`, comprueba posición, ID del tile y primera pulsación (Izquierda). El `:2` estaba libre y no había procesos de Gemini; el producto en EGLFS y la TV no se tocaron.

**Corrección de la prueba anterior.** [bench-0013-details.py](../tools/bench-0013-details.py) (`qml`) nunca suspendía: buscaba `set_visuals_suspended`, que no existe, y solo ponía el atributo `_visuals_suspended`, sin llamar a `suspend_visuals()`. Además `frameSwapped` no sirve con el backend software. Ese «0 / 0 / 0» y la conclusión de selección intacta no demuestran la suspensión.

**Fallo confirmado (antes de la corrección).** `suspend_visuals()` solo pausa los `QAbstractAnimation` de la jerarquía de widgets; los `Behavior` de Qt Quick siguen corriendo. En los 5 ciclos:

| Ciclo | Posiciones previas distintas (x) | Suspensión (ms / x) | x tras 450 ms suspendido | Avance durante la suspensión |
|---|---|---|---|---|
| 1 | 12 → −43,0 → −87,6 → −125,9 | 63,8 / −125,88 | −266,00 | −140,12 |
| 2 | 12 → −43,0 → −87,6 → −123,7 | 64,5 / −123,66 | −266,00 | −142,34 |
| 3 | 12 → −43,0 → −85,0 → −125,9 | 64,8 / −125,88 | −266,00 | −140,12 |
| 4 | 12 → −43,0 → −87,6 → −125,9 | 60,5 / −125,88 | −266,00 | −140,12 |
| 5 | 12 → −43,0 → −87,6 → −125,9 | 63,0 / −125,88 | −266,00 | −140,12 |

La animación terminó suspendida en ~250 ms (13 valores distintos de `x`). `frameSwapped` siguió en 0, de modo que solo la lectura directa de `x` lo detecta. Tras reanudar, la posición final (−266) y el tile (`builtin-0` → `builtin-1`) eran correctos y la primera pulsación respondió en 22,6–25,2 ms.

**Corrección mínima.** En [quick_carousel.qml](../src/media_center/ui/quick_carousel.qml): propiedad `suspended`; `x` de la cinta pasa de `Behavior` a una `NumberAnimation` explícita (`slide`) que se pausa/reanuda al cambiar `suspended` (los `Behavior` no admiten `paused`); si cambia el destino con la interfaz suspendida, o antes de 100 ms de arranque, la cinta salta sin animar. Los `Behavior` de ancho, alto y color tienen `enabled: !root.suspended`; los que ya estaban en curso terminan en ≤300 ms y no se pausan. En [main_window.py](../src/media_center/ui/main_window.py), `suspend_visuals()` / `resume_visuals()` ponen `suspended` en la raíz QML (`_set_quick_suspended`).

**Tras la corrección (mismo banco, 5 ciclos).**

| Ciclo | Posiciones previas distintas (x) | Suspensión (ms / x) | x suspendido (inicio → fin, 450 ms) | Reanudación (ms) | x final / destino | Tile por ID | 1.ª pulsación (ms) |
|---|---|---|---|---|---|---|---|
| 1 | 12 → −40,0 → −85,0 → −123,7 | 64,6 / −123,66 | −123,66 → −123,66 | 516,4 | −266 / −266 | `builtin-1` | 24,1 |
| 2 | 12 → −40,0 → −85,0 → −123,7 | 62,6 / −123,66 | −123,66 → −123,66 | 514,3 | −266 / −266 | `builtin-1` | 24,0 |
| 3 | 12 → −43,0 → −85,0 → −123,7 | 64,7 / −123,66 | −123,66 → −123,66 | 520,3 | −266 / −266 | `builtin-1` | 24,7 |
| 4 | 12 → −43,0 → −85,0 → −123,7 | 60,4 / −123,66 | −123,66 → −123,66 | 512,8 | −266 / −266 | `builtin-1` | 23,0 |
| 5 | 12 → −43,0 → −87,6 → −123,7 | 63,4 / −123,66 | −123,66 → −123,66 | 514,3 | −266 / −266 | `builtin-1` | 23,5 |

`x` permanece congelada durante la suspensión y alcanza el destino tras reanudar; en cada ciclo la primera pulsación inicia el movimiento inverso (primer cambio de `x` en −211…−214). Según el orquestador y la fila de Codex/Gemini en STATUS, la regresión (`test-tile-catalog.py` 13/13, `test-ui-stability.py` 15/15 tras el fix de `transitions.py`), la selección suspendida y la verificación en EGLFS (5 ciclos) quedaron cerradas por ellos; el fallo de `check_handoff` era ajeno a este parche. Claude no repitió esas pruebas. Dato adicional: la prueba EGLFS de Gemini solo cuenta `frameSwapped`; una medición directa de `x` en EGLFS no se ha hecho.

## Resultados históricos

### Comparación del fotograma de cierre en VNC

Gemini/Antigravity repetirá la prueba en la sesión VNC `:2` recién reiniciada. Preparar dos copias aisladas de la misma revisión con los mismos cambios locales. Aplicar en una la corrección de suspensión de Claude y excluir de la otra únicamente esa corrección en `main_window.py` y `quick_carousel.qml`. Mantener intacto el árbol compartido.

En cada copia, ejecutar `tools/test-ui-stability.py` por separado para `classic`, `widget` y `quick`, con `PYTHONPATH=src`, `DISPLAY=:2`, `QT_QPA_PLATFORM=xcb`, backend Quick por software y perfiles de prueba equivalentes. Registrar la revisión, el diferencial entre las copias y el resultado de `check_window` y `check_handoff` por modo. Si vuelve a fallar la comparación con negro, conservar la captura que activó la aserción. Comparar ambos grupos con el fallo observado antes del reinicio.

**Resultados tras reiniciar VNC `:2` (`1920x1080`, `xcb`, `QT_QUICK_BACKEND=software`):**

| Copia | Modo | `check_window` | `check_handoff` |
|---|---|---|---|
| `con_fix` (`/tmp/whale-src-0013`) | `classic` | PASS | FAIL (`Handoff closed before the window was fully black`) |
| `con_fix` (`/tmp/whale-src-0013`) | `widget` | PASS | FAIL (`Handoff closed before the window was fully black`) |
| `con_fix` (`/tmp/whale-src-0013`) | `quick` | PASS | FAIL (`Handoff closed before the window was fully black`) |
| `sin_fix` (`/tmp/whale-src-base`) | `classic` | PASS | FAIL (`Handoff closed before the window was fully black`) |
| `sin_fix` (`/tmp/whale-src-base`) | `widget` | PASS | FAIL (`Handoff closed before the window was fully black`) |
| `sin_fix` (`/tmp/whale-src-base`) | `quick` | PASS | FAIL (`Handoff closed before the window was fully black`) |

Conclusión: el fallo es idéntico en las 6 ejecuciones (con y sin el fix de suspensión de Claude, y antes y después de reiniciar VNC `:2`), por lo que no está causado por la corrección de suspensión QML.

**Tras la corrección de `transitions.py` (negro exacto antes de cerrar, 5 repeticiones por modo en VNC `:2`, `/tmp/whale-src-0013`):**

| Modo | Repeticiones | Resultado |
|---|---:|---|
| `classic` | 5 | **5/5 PASS** (`check_window` + `check_handoff` negro exacto) |
| `widget` | 5 | **5/5 PASS** (`check_window` + `check_handoff` negro exacto) |
| `quick` | 5 | **5/5 PASS** (`check_window` + `check_handoff` negro exacto) |

- **8f0019e, VNC :2.** Pasaron los tres modos con fondo prerender, cambios de tema y pruebas de recuperación. A 1080p el tiempo de mostrar el menú pasó de 122 a 91 ms (clásico), de 130 a 103 ms (QWidget) y de 165 a 127 ms (Qt Quick). Se observó más PSS tras cambios repetidos en Qt Quick. La prueba no acredita una reducción sostenida de memoria.
- **Partículas, X11.** Con 75 partículas a 4K, la mediana de CPU por fotograma pasó de 1,390 a 1,324 ms en la prueba de avance, repintado y eventos. Las capturas comparadas coincidieron. El repintado completo registró 10,028 ms en el mismo montaje.
- **0.0.11.2, según el changelog.** Pasaron 24 pruebas automatizadas, el lanzador con servicios simulados y los tres modos en VNC. La medición de búsqueda por sysfs está en [Supervisor](SUPERVISOR.md#controller-ownership-across-handoffs). Se hizo sin un Xbox accesible.
- **Validación física pendiente.** Verifica arranque y GPU, mando conectado y reconectado, retorno de Moonlight, XFCE y volúmenes, recuperación X11 y ausencia de procesos residuales. Registra RAM, PSS y CPU con el mismo escenario antes y después y observa la memoria tras 20 ciclos.

Para la auditoría REV2, registrar CPU, RSS/PSS, GPU, tiempos de arranque, apertura, handoff y fotograma. Objetivos orientativos de 60 FPS en carrusel, 30 FPS en partículas si mantienen calidad y p95 de escaneo inferior a 5 ms. Indicar plataforma, casos simulados y casos físicos.

## Validación del proxy LAN HTTPS opcional de Portainer (23/12/2026)

Entorno: NUC `media-srv` (`192.168.0.13`, Debian 13), contenedor Docker `portainer/portainer-ce:lts` en `127.0.0.1:9443`, desplegado desde [opt/portainer-lan-proxy/](../opt/portainer-lan-proxy/README.md) en `~/whale-native/opt/portainer-lan-proxy/` con respaldo de reversión en `/home/user/whale-portainer-proxy-backup-20261223/`.

- **Servicios `systemd` de usuario:** `whale-portainer-proxy.service` `active`, `cockpit-portainer-proxy.service` `inactive` (sustituido en `:9444`).
- **Confianza TLS sin `-k` ni `--cacert`:** `curl -fsSI https://192.168.0.13:9444/` y `curl -fsSI https://127.0.0.1:9444/` devuelven `HTTP/1.1 200 OK` preservando las directivas CSP upstream de Portainer y añadiendo `frame-ancestors 'self' https://192.168.0.13 https://media-srv https://media-srv.local`.
- **Refresco de upstream Docker:** `bash ~/whale-native/opt/portainer-lan-proxy/install.sh --refresh-upstream` finaliza con éxito sin `sudo` (`El certificado upstream de Portainer no ha cambiado.`) y el proxy sigue respondiendo `200 OK`.
- **Tile de Whale:** actualizado `custom-7948c1f587ab47629ab7a096a430de41` (`Portainer`) en `~/.config/media-center-ui/tiles.json` a `xdg-open https://192.168.0.13:9444/` (JSON validado).
- **Integración con Cockpit (`~/.local/share/cockpit/portainer-link/`):** desplegada con `--install-cockpit-link` (respaldo en `/home/user/whale-portainer-proxy-backup-20261223/cockpit-portainer-link/`), botones visibles directamente en `<header>` (`Descargar CA (.crt)` e `Instalador Windows (.cmd)` servidos desde el mismo origen `:443` de Cockpit mediante rutas relativas `ca.crt` e `install-ca-windows.cmd` para evitar el bloqueo TLS cruzado antes de instalar la CA), selector CSS `details > div` corregido, `panel.js` (`#direct.href` → `:9444/`), `index.html` con huella SHA-256 verificada 100 % coincidente con `tls.crt` (`13:BF:D8:7A:...:20:02`), guía Android/iOS/Windows/Linux/macOS y nota de sesión de 30 días en Portainer; marcador `.managed-by-whale-portainer-proxy` presente para desinstalación segura.
- **Endpoints de descarga CA y aislamiento:** `curl -fsSI https://192.168.0.13:9444/ca.crt` → `200 OK` (`application/x-x509-ca-cert`, `Content-Disposition: attachment; filename="whale-portainer-ca.crt"`); `curl -fsSI https://192.168.0.13:9444/install-ca-windows.cmd` → `200 OK` (script CRLF autocontenido con `net session` + `certutil -addstore -f Root`); `https://192.168.0.13:9444/certs/ca.key` → `404`.
- **Persistencia `install.env` y `--reapply`:** validado en el NUC que la instalación guarda `~/.local/share/whale-portainer-proxy/install.env` (`-rw-------`), y que tanto `install.sh --reapply --dry-run` como `install.sh --reapply` en vivo se completan sin `sudo`, pasan `nginx -t` y dejan `whale-portainer-proxy.service` activo.

## Validación del menú flotante XFCE, backend de teclado unificado y Cog

1. **Pruebas automatizadas (en el NUC o entorno Debian con PySide6 y `evdev`):**
   ```bash
   PYTHONPATH=src python3 tools/test-kiosk-overlay.py
   PYTHONPATH=src python3 tools/test-controller-handoff.py
   PYTHONPATH=src python3 tools/test-x11-layer.py
   PYTHONPATH=src python3 tools/test-qml-views.py
   PYTHONPATH=src python3 tools/test-system-layer.py
   PYTHONPATH=src python3 tools/test-responsive-metrics.py
   for mode in classic quick; do
       PYTHONPATH=src python3 tools/test-ui-stability.py "$mode" || break
   done
   ```
   - `test-kiosk-overlay.py` valida `KeyboardBackend` (layout, movimiento 2D por centro `x`, capas `Mayús`/símbolos/tildes, `Aceptar`/`Cancelar`/`Borrar`), `--close-on-accept` y `wpe_kiosk_launch(..., keyboard_close_on_accept=True)`.
   - `test-controller-handoff.py` incluye la regresión `test_xfce_shortcuts_imports_and_uses_background_query` para evitar que vuelva a fallar el arranque del overlay XFCE por `ImportError`.

2. **XFCE bajo demanda en VNC `:2` (`--xfce-nested`, perfil aislado):**
   ```bash
   DISPLAY=:2 PYTHONPATH=src python3 -m media_center.supervisor --platform xcb --xfce-nested --config config/defaults.toml
   ```
   - Al entrar en **Ver escritorio**, confirmar que aparece el aviso inicial del atajo (`DesktopReturnHint`) y que permanece visible sobre `xfwm4`/`xfdesktop` tras contraerse.
   - Pulsar `Ctrl + Alt + M`: debe abrirse `ShortcutMenu` abajo a la derecha sin bloquear XFCE.
   - Seleccionar **Abrir teclado**: debe abrirse `FloatingKeyboard` como ventana independiente abajo centrada (ocultando el menú). Comprobar que `Aceptar` envía `Return` sin cerrar el teclado cuando `keyboard/close_on_accept` está en `False`, y que `Cancelar` / `Esc` lo cierra.
   - Volver a abrir el menú y elegir **Volver a Media Center**: comprobar que ejecuta `xfce4-session-logout --logout --fast`, cierra `Xephyr`/XFCE y el supervisor relanza Whale en el mismo tile sin sesiones anidadas.

3. **WPE/Cog en `labwc` (`kiosk_bar.py`):**
   - Comprobar en VNC `:2` (y posteriormente en TV a 4K60) que `KioskBar` muestra el aviso del atajo (`Ctrl + Alt + M  ·  Menú`) en la barra superior.
   - Pulsar `Ctrl + Alt + M` (o enviar `SIGUSR1` a `media_center.ui.kiosk_bar`): `WaylandShortcutMenu` debe abrirse abajo a la derecha con estética equivalente a `ShortcutMenu` (`Media Center` + botones navegables).
   - Abrir el teclado (`WaylandKeyboard`): debe mostrarse abajo centrado con estética equivalente a `TextKeyboard` (25 columnas, `Aceptar` en azul `#3756e8`, leyenda inferior) e inyectar teclas vía `wtype`.
   - En **Opciones → Teclado**, probar la casilla **«Cerrar el teclado automáticamente al pulsar Aceptar»** (`keyboard/close_on_accept`): desmarcada (`False`, por defecto) solo envía `Return`; marcada (`True`) añade `--close-on-accept`, envía `Return` y cierra el teclado.

4. **Bloque 2 (mando Xbox en Cog — `evdev` + `evdev.UInput`):**
   - Regla udev: instalar `packaging/72-whale-uinput.rules` en `/etc/udev/rules.d/` (ya incluido en `install.sh`) y recargar con `udevadm control --reload-rules && udevadm trigger --action=change --subsystem-match=misc --sysname-match=uinput` para que el usuario de la sesión local tenga acceso a `/dev/uinput`.
   - Automatizadas: `PYTHONPATH=src python3 tools/test-kiosk-overlay.py` valida `WaylandControllerBridge` (sticks analógicos siempre activos para cursor/scroll, navegación D-pad + `A`/`B` en menú y teclado sin clicar la web, `View`/`Menu` para `BackSpace`/`Aceptar`, `LB`/`RB` para `Shift+Tab`/`Tab`, `BTN_THUMBL` para clic izquierdo con teclado abierto), `build_wtype_command` y el aislamiento de `WHALE_CONTROLLER_POLICY` solo para `kiosk_bar`.
   - Física en TV (`labwc` + `cog` + mando Xbox): comprobar que al abrir Cog el aviso cambia a `View + Menu  /  Ctrl + Alt + M`, que el stick izquierdo mueve el puntero y el derecho hace scroll incluso con el teclado abierto, que `View + Menu` abre el menú flotante, que el D-pad + `A`/`B` navegan el menú y el teclado, y que al volver a Whale el mando se recupera limpiamente sin teclas pegadas.

### Resultados de pruebas automatizadas y visuales en TigerVNC `:2` (24/12/2026)

Ejecutadas en `media-srv` sobre copia aislada `/tmp/whale-validate-kiosk` (sin tocar `~/whale-native/src` ni la sesión activa en `tty3`):

- `tools/test-controller-handoff.py`: **39/39 OK** (1,499 s).
- `tools/test-kiosk-overlay.py`: **13/13 OK** (0,007 s). Se corrigió `test_navigation_and_actions` para invocar `backend.move_focus(0, 1)` dos veces en lugar de `move_focus(0, 2)`, ya que `KeyboardBackend.move_focus` normaliza `dy` a `±1`.
- `tools/test-ui-stability.py` (`QT_QPA_PLATFORM=offscreen`, `QT_QUICK_BACKEND=software`): **`classic OK`**, **`widget OK`**, **`quick OK`**.
- **XFCE overlay en TigerVNC `:2` (`1920x1080`, `xcb`):**
  - `DesktopReturnHint` expandido (`Ctrl + Alt + M  ·  Volver al Media Center`, `(1545, 520, 350, 38)`) y contraído (`Ctrl + Alt + M`, `(1757, 1025, 146, 38)`).
  - `ShortcutMenu` abierto abajo a la derecha (`(1579, 907, 320, 152)`).
  - `FloatingKeyboard` independiente abierto abajo centrado (`(172, 745, 1574, 310)`) con `ShortcutMenu` oculto.
  - `Aceptar` con `keyboard/close_on_accept=False` envía `Return` y mantiene abierto el teclado; con `True` envía `Return` y lo cierra; `Cancelar` cierra el teclado y el menú.
- **Cog / `kiosk_bar.py` en TigerVNC `:2` (`1920x1080`, GTK3 + stub `GtkLayerShell`):**
  - `KioskBar` muestra `WHALE · Portainer`, `Ctrl + Alt + M · Menú` y `✕ Volver a Whale`.
  - `WaylandShortcutMenu` y `WaylandKeyboard` (1614×384) replican la estética de Qt (25 columnas, `Aceptar` en `#3756e8`, leyenda inferior).
  - `Aceptar` con `close_on_accept=False` inyecta `Return` y permanece visible; con `True` inyecta `Return` y se oculta; `Cancelar` oculta el teclado; `q` y `Borrar` inyectan las teclas esperadas.

Queda pendiente únicamente el despliegue a `~/whale-native/src` y la verificación en compositores reales (`xfwm4` y `labwc` en TV).

### Resultados de pruebas del bloque 2 en `media-srv` (24/12/2026)

Ejecutadas en copia aislada `/tmp/whale-validate-kiosk` (sin tocar la sesión activa en `tty3`):

- `tools/test-kiosk-overlay.py`: **17/17 OK** (0,013 s).
- `tools/test-controller-handoff.py`: **39/39 OK** (2,058 s).
- `tools/test-ui-stability.py` (`QT_QPA_PLATFORM=offscreen`, `QT_QUICK_BACKEND=software`): **`classic OK`**, **`widget OK`**, **`quick OK`**.
- `udevadm verify packaging/72-whale-uinput.rules`: **Success: 1, Fail: 0**.
- Degradación de `UInputPointer` sin acceso a `/dev/uinput` (`0600 root:root`): detectado y corregido que `evdev.UInput(...)` lanza `evdev.uinput.UInputError` (no `OSError`); tras el parche en `input/wayland_controller.py`, el puente degrada limpiamente (`uinput_available: False`, `bridge_graceful_ok`).

- **Despliegue en `/home/user/whale-native/src` y `uinput` activo (24/12/2026):**
  - Respaldo previo: `/home/user/whale-kiosk-menu-backup-20261224-0945`.
  - Instalados los 11 archivos modificados/nuevos en `/home/user/whale-native/src/media_center/` (`user:user`, `0644`).
  - Instalada `/etc/udev/rules.d/72-whale-uinput.rules`, cargado el módulo `uinput` (`modprobe uinput`) y persistido en `/etc/modules-load.d/whale-uinput.conf`; ACL verificada: `user:user:rw-` en `/dev/uinput`.
  - Pruebas ejecutadas **como `user`** contra `/home/user/whale-native/src`: `test-kiosk-overlay.py` **17/17 OK**, `test-controller-handoff.py` **39/39 OK**, y `UInputPointer().available == True`.
  - `xfce_shortcuts.py` y `kiosk_bar.py` se cargan en cada apertura; `MainWindow` (nuevo tile **Teclado**) y `supervisor.py` se aplicarán al reiniciar Whale/el supervisor en `tty3`.

Queda pendiente únicamente la prueba física con el mando Xbox real en `labwc` + `cog` y en XFCE en la TV.

## Resultados 0.0.14 (motor QML único en VNC :2 multi-resolución)

Entorno: NUC `media-srv`, copia aislada `/tmp/whale-m5b-vnc` (sin tocar `~/whale-native/src` ni la sesión física), `Xtigervnc :2` (`24 bit`, `xcb`, `QT_QUICK_BACKEND=software`, perfil `HOME` temporal). `tools/test-ui-stability.py` verifica escala (`window._scale == whale_controller.scaleFactor == compute_scale(...)`), 20 ciclos `classic` ↔ `carousel`, foco cabecera/Opciones, consultas asíncronas, lanzamiento/retorno y fotograma negro exacto en `check_handoff`.

| Resolución | Escala | `test-ui-stability.py classic` | `test-ui-stability.py quick` | Capturas visuales (`classic` y `carousel`) |
|---|---:|---|---|---|
| `1280x720` | `0.75` | **OK** (`check_handoff` negro exacto) | **OK** (`check_handoff` negro exacto) | OK: sin solapes ni recortes, texto legible |
| `1920x1080` | `1.00` | **OK** (`check_handoff` negro exacto) | **OK** (`check_handoff` negro exacto) | OK: proporciones base intactas |
| `2560x1440` | `1.33` | **OK** (`check_handoff` negro exacto) | **OK** (`check_handoff` negro exacto) | OK: iconos y tipografía nítidos |
| `3840x2160` | `2.00` | **OK** (`check_handoff` negro exacto) | **OK** (`check_handoff` negro exacto) | OK: iconos 4K (`requested_size`) y layout limpio |

Suites adicionales ejecutadas bajo `xcb` (`DISPLAY=:2`, `1920x1080`, `QT_QUICK_BACKEND=software`):
- `tools/test-responsive-metrics.py`: **4/4 OK** (`720p`, `1080p`, `1440p`, `2160p` × `carousel`/`classic` × `3`/`7`/`9` tiles).
- `tools/test-qml-views.py`: **6/6 OK** (sin errores ni advertencias QML).
- `tools/test-system-layer.py`: **5/5 OK**.

## Resultados 0.0.14.1 M4 (`QQuickWindow` puro y overlays QML)

- **Windows (`offscreen`/`software`, `.venv\Scripts\python.exe`):**
  - `tools/test-quick-window.py`: **7/7 OK** (incluye `test_runtime_startup_does_not_load_qtwidgets`: ni `PySide6.QtWidgets` ni `PySide6.QtQuickWidgets` se cargan en `sys.modules` en el arranque por defecto).
  - `tools/test-qml-background.py`: **5/5 OK** (`WhaleBackgroundItem` / `BackgroundLayer.qml` en `QQuickView` puro).
  - `tools/test-qml-overlays.py`: **5/5 OK** (`PowerConfirmationOverlay`, `ResyncOverlay`, `TextKeyboardOverlay`, `ThemeOptionsOverlay`).
  - `tools/test-qml-management-overlays.py`: **4/4 OK** (`IconPickerOverlay`, `TileManagerOverlay`, `BluetoothOverlay`).
  - `tools/test-qml-views.py`: **6/6 OK**, `tools/test-system-layer.py`: **5/5 OK**, `tools/test-x11-layer.py`: **10/10 OK**, `tools/test-display-sleep.py`: **4/4 OK**.
- **NUC (`media-srv`, copia aislada limpiada):**
  - `tools/test-quick-window.py` (`offscreen`/`software`): **6/6 OK**.
  - `tools/test-tile-catalog.py`: **14/14 OK**, `tools/test-controller-handoff.py`: **39/39 OK**, `tools/test-kiosk-overlay.py`: **17/17 OK**.
  - Prueba real `SIGUSR1` sobre `--quick-window --controller-policy disabled`: exit **`44`** con `focus.json` (`{"tile_id": "builtin-0"}`).
  - Arranque real por defecto en `Xtigervnc :2` (`1920x1080`, `xcb`, `QT_QUICK_BACKEND=software`, perfil aislado): `DEFAULT_HOST_TYPE: QuickWindow`, `APP_TYPE: QGuiApplication`, `QML_ERRORS: []`, `VNC2_DEFAULT_HOST_OK`.
  - *Limpieza `sys.modules` completada:* tras mover `load_layout_config` a `ui/responsive.py` y hacer perezosos los imports de `DesktopInput` y `QQuickWidget`, el arranque por defecto en `QuickWindow` no carga `PySide6.QtWidgets` ni `PySide6.QtQuickWidgets`.
