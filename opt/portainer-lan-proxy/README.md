# Proxy LAN HTTPS opcional para Portainer

Este módulo opcional (`opt/portainer-lan-proxy/`) configura un proxy inverso HTTPS ligero con `nginx` y un servicio `systemd` de usuario para acceder a Portainer desde Whale (kiosco WPE/Cog) y desde otros equipos de la red local sin errores de certificado ni desactivar la verificación TLS.

## ¿Por qué falla el certificado de Portainer?

1. El contenedor de Portainer (`portainer/portainer-ce:lts`) expone HTTPS en el puerto `9443` con un certificado autofirmado cuyo SAN (`Subject Alternative Name`) solo incluye `DNS:localhost` e `IP:0.0.0.0`.
2. Al abrir `https://<ip-lan>:9443/` desde Whale (`cog` / WPE WebKit + GnuTLS) o desde otro navegador en la LAN, la conexión falla por dos motivos: el certificado es autofirmado (no confiable) y el SAN no coincide con la IP LAN.
3. Si en el equipo ya existe un proxy previo (como `cockpit-portainer-proxy.service` en `:9444`) con un certificado autofirmado (`CA:FALSE`) que no está respaldado por una CA de confianza, WPE/Cog sigue rechazando la conexión porque GnuTLS exige una cadena válida hacia una CA de confianza del sistema.

## Qué instala este módulo

- **No se ejecuta con `install.sh`:** Portainer es una integración opcional (ver [docs/DECISIONS.md](../../docs/DECISIONS.md)).
- Instala `nginx-light` (salvo que indiques `--no-apt` o ya exista `nginx`).
- Captura y fija el certificado actual de Portainer (`certs/upstream.pem`) y valida el upstream contra `https://127.0.0.1:9443` con `proxy_ssl_name localhost`.
- Genera una **CA raíz local** (`certs/ca.crt`, con `CA:TRUE`, reutilizada en actualizaciones) y un certificado de servidor (`certs/tls.crt`) con SAN para la IP LAN, `127.0.0.1`, `localhost`, `<hostname>` y `<hostname>.local`.
- Instala `ca.crt` en `/usr/local/share/ca-certificates/` y ejecuta `sudo update-ca-certificates` para que `cog` (WPE/Cog) y `curl` confíen automáticamente en el proxy.
- Configura el servicio `systemd` de usuario `whale-portainer-proxy.service` escuchando en `<ip-lan>:9444` y `127.0.0.1:9444`, restringido a `127.0.0.1/32` y la subred LAN `/24` (configurable con `--allow`).
- Expone únicamente los archivos públicos de instalación de la CA bajo las mismas reglas `allow`/`deny all` (bloqueando `/certs/` con `404` para que ninguna clave privada quede accesible):
  - `https://<ip-lan>:<puerto>/ca.crt`: certificado público de la CA (`application/x-x509-ca-cert`).
  - `https://<ip-lan>:<puerto>/install-ca-windows.cmd`: script autocontenido para Windows que comprueba permisos de Administrador e instala la CA con `certutil -addstore -f Root`.
- Opcionalmente (`--install-cockpit-link` / `--no-cockpit-link`, o pregunta interactiva en terminal) instala el panel de Portainer en Cockpit (`~/.local/share/cockpit/portainer-link/`) con enlace al proxy, huella SHA-256 actualizada y botones de descarga directa de la CA.
- Conserva copias de seguridad con marca temporal antes de sobrescribir y revierte automáticamente si falla `nginx -t` o el arranque del servicio.

## Uso

Simular primero sin aplicar cambios:

```bash
bash opt/portainer-lan-proxy/install.sh --dry-run
```

Instalar con autodetección de IP LAN y subred `/24`:

```bash
bash opt/portainer-lan-proxy/install.sh
```

Ejemplo explícito (incluyendo subred VPN adicional, incrustación en Cockpit desde varios orígenes repetibles con `--cockpit-origin` e instalación del panel de Cockpit con `--install-cockpit-link`):

```bash
bash opt/portainer-lan-proxy/install.sh \
  --lan-ip 192.168.0.13 \
  --port 9444 \
  --allow 192.168.0.0/24 \
  --allow 10.6.0.0/24 \
  --cockpit-origin https://192.168.0.13 \
  --cockpit-origin https://media-srv \
  --cockpit-origin https://media-srv.local \
  --install-cockpit-link
```

En modo no interactivo, si no pasas `--install-cockpit-link` ni `--no-cockpit-link`, el panel de Cockpit no se instala por defecto. En terminal interactiva, el instalador pregunta antes de instalarlo.

> **Nota si ya existe `cockpit-portainer-proxy.service` en el puerto `9444`:** detén y deshabilita primero el servicio anterior (`systemctl --user disable --now cockpit-portainer-proxy.service`) antes de ejecutar el instalador en el puerto `9444`, o elige otro puerto con `--port`.

## Verificación y uso en Whale

1. Comprueba el TLS sin `-k` desde el propio equipo:
   ```bash
   curl -fsSI https://192.168.0.13:9444/
   ```
2. En el gestor de tiles de Whale (o en `~/.config/media-center-ui/tiles.json`), apunta el tile de Portainer a `https://<ip-lan>:9444/` (por ejemplo `xdg-open https://192.168.0.13:9444/`).
3. Para evitar avisos TLS en otros ordenadores o móviles de la LAN, descarga directamente la CA desde el propio proxy:
   - `https://<ip-lan>:9444/ca.crt` (Android, iOS/iPadOS, Linux, macOS).
   - `https://<ip-lan>:9444/install-ca-windows.cmd` (Windows: clic derecho → *Ejecutar como administrador*).
4. **Sesión larga en Portainer (recomendado):** en Portainer (*Settings → Authentication*), configura *Session lifetime = 30 días* para reducir inicios de sesión sin guardar contraseñas ni activar auto-login.

## Mantenimiento, actualización y reinstalación

Ubicación del instalador:
- **En el repositorio:** `opt/portainer-lan-proxy/install.sh`
- **En el NUC (desplegado):** `~/whale-native/opt/portainer-lan-proxy/install.sh`

El instalador guarda automáticamente los parámetros efectivos de la última instalación en `~/.local/share/whale-portainer-proxy/install.env` (`chmod 600`). Según el caso:

1. **Actualizar el contenedor Docker de Portainer conservando su volumen de datos:** no hace falta ejecutar nada; el certificado upstream de Portainer no cambia.
2. **Recrear el contenedor Docker de Portainer con certificado nuevo (`:9443`):** refresca únicamente `certs/upstream.pem` sin `sudo` ni tocar la CA local ni `tls.crt`:
   ```bash
   bash ~/whale-native/opt/portainer-lan-proxy/install.sh --refresh-upstream
   ```
3. **Reaplicar o actualizar toda la configuración sin recordar parámetros** (reutiliza `ca.crt`, refresca `upstream.pem`, regenera `tls.crt`, `nginx.conf`, `.cmd` y el panel de Cockpit con la huella SHA-256 sincronizada; admite sobrescribir flags adicionales):
   ```bash
   bash ~/whale-native/opt/portainer-lan-proxy/install.sh --reapply --dry-run
   bash ~/whale-native/opt/portainer-lan-proxy/install.sh --reapply
   ```
4. **Reinstalación desde cero o desinstalación:**
   ```bash
   bash ~/whale-native/opt/portainer-lan-proxy/install.sh --uninstall
   ```
   El desinstalador detiene y deshabilita `whale-portainer-proxy.service`, elimina la CA del almacén del sistema (`update-ca-certificates --fresh`), elimina el panel de Cockpit solo si tiene el marcador gestionado y conserva copias de seguridad fuera de `~/.local/share/cockpit/`.
