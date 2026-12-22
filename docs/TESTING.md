# Validación

Desde la raíz en Debian, con las dependencias de [instalación](../dependencies.md):

```bash
PYTHONPATH=src python3 tools/test-controller-handoff.py
PYTHONPATH=src python3 tools/test-tile-catalog.py
bash tools/test-native-login.sh
for mode in classic widget quick; do
    PYTHONPATH=src python3 tools/test-ui-stability.py "$mode" || break
done
```

Para validación visual, usa VNC `:2` con perfil de prueba y `QT_QPA_PLATFORM=xcb`. Comprueba navegación, foco, geometría, cambio de tema, lanzamiento y retorno. Prueba Qt Quick con el backend de software si la pantalla virtual carece de GPU. Verifica previamente que el servidor de pruebas no sustituya una sesión activa. Los procedimientos físicos y de reversión están en [Supervisor](SUPERVISOR.md) e [inicio nativo](NATIVE_LOGIN.md).

## Resultados históricos

- **8f0019e, VNC :2.** Pasaron los tres modos con fondo prerender, cambios de tema y pruebas de recuperación. A 1080p el tiempo de mostrar el menú pasó de 122 a 91 ms (clásico), de 130 a 103 ms (QWidget) y de 165 a 127 ms (Qt Quick). Se observó más PSS tras cambios repetidos en Qt Quick. La prueba no acredita una reducción sostenida de memoria.
- **Partículas, X11.** Con 75 partículas a 4K, la mediana de CPU por fotograma pasó de 1,390 a 1,324 ms en la prueba de avance, repintado y eventos. Las capturas comparadas coincidieron. El repintado completo registró 10,028 ms en el mismo montaje.
- **0.0.11.2, según el changelog.** Pasaron 24 pruebas automatizadas, el lanzador con servicios simulados y los tres modos en VNC. La medición de búsqueda por sysfs está en [Supervisor](SUPERVISOR.md#controller-ownership-across-handoffs). Se hizo sin un Xbox accesible.
- **Validación física pendiente.** Verifica arranque y GPU, mando conectado y reconectado, retorno de Moonlight, XFCE y volúmenes, recuperación X11 y ausencia de procesos residuales. Registra RAM, PSS y CPU con el mismo escenario antes y después y observa la memoria tras 20 ciclos.

Para la auditoría REV2, registrar CPU, RSS/PSS, GPU, tiempos de arranque, apertura, handoff y fotograma. Objetivos orientativos de 60 FPS en carrusel, 30 FPS en partículas si mantienen calidad y p95 de escaneo inferior a 5 ms. Indicar plataforma, casos simulados y casos físicos.
