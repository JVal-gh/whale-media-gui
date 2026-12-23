#!/bin/bash
# Instalador opcional del proxy inverso HTTPS en LAN para Portainer (Debian 13).
# Ejecutar como el usuario de destino (sin sudo); pedirá sudo solo para apt y la CA del sistema.
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
rollback_armed=no
fail() {
    echo "Portainer proxy: $*" >&2
    if [[ $rollback_armed == yes ]]; then
        rollback
    fi
    exit 1
}

fetch_upstream_cert() {
    local dst="$1"
    (openssl s_client -connect "$upstream" -servername "$upstream_sni" -showcerts </dev/null 2>/dev/null \
        | awk 'done{next} /BEGIN CERTIFICATE/{p=1} p{print} /END CERTIFICATE/{p=0; done=1}' \
        > "$dst") || true
    [[ -s "$dst" ]] || fail "No se pudo obtener el certificado TLS de Portainer en https://${upstream}."
}

lan_ip=""
host_name="$(hostname -s 2>/dev/null || echo localhost)"
port="9444"
upstream="127.0.0.1:9443"
upstream_sni="localhost"
nginx_bin=""
service_name="whale-portainer-proxy.service"
install_ca_trust=yes
install_apt=yes
cockpit_link_mode=auto
dry_run=no
uninstall=no
refresh_upstream=no
reapply=no
set_lan_ip=no
set_host_name=no
set_port=no
set_upstream=no
set_upstream_sni=no
set_nginx_bin=no
set_install_ca_trust=no
set_install_apt=no
set_cockpit_link_mode=no
declare -a allow_cidrs=()
declare -a cockpit_origins=()

usage() {
    cat <<'EOF'
Uso: bash opt/portainer-lan-proxy/install.sh [opciones]

Opciones:
  --lan-ip <IP>              IP LAN del equipo (por defecto se autodetecta)
  --hostname <NOMBRE>        Nombre corto del equipo para SAN (por defecto: hostname -s)
  --port <PUERTO>            Puerto HTTPS del proxy (por defecto: 9444)
  --upstream <HOST:PUERTO>   Destino HTTPS de Portainer (por defecto: 127.0.0.1:9443)
  --upstream-sni <NOMBRE>    Nombre TLS/SNI para verificar el upstream (por defecto: localhost)
  --allow <CIDR>             Subred o IP permitida (repetible; por defecto subred /24 de --lan-ip)
  --cockpit-origin <ORIGEN>  Origen HTTPS de Cockpit para permitir iframe (repetible; p. ej. https://192.168.0.13)
  --install-cockpit-link     Instalar el panel de Portainer en Cockpit (~/.local/share/cockpit/portainer-link/)
  --no-cockpit-link          No instalar ni preguntar por el panel de Portainer en Cockpit
  --nginx-bin <RUTA>         Ruta explícita al binario nginx
  --service-name <UNIDAD>    Nombre del servicio systemd de usuario (por defecto: whale-portainer-proxy.service)
  --no-ca-trust              No instalar la CA local en /usr/local/share/ca-certificates/
  --no-apt                   No instalar nginx-light con apt-get
  --dry-run                  Mostrar el plan sin aplicar cambios
  --reapply                  Reaplicar la última configuración guardada en install.env (admite sobrescribir opciones)
  --refresh-upstream         Refrescar solo certs/upstream.pem tras recrear el contenedor Docker de Portainer y recargar nginx
  --uninstall                Detener y eliminar el proxy y su CA (conservando copia de seguridad)
  -h, --help                 Mostrar esta ayuda
EOF
}

while (($#)); do
    case "$1" in
        --lan-ip)
            (($# >= 2)) || fail "--lan-ip requiere un valor."
            lan_ip="$2"; set_lan_ip=yes; shift ;;
        --hostname)
            (($# >= 2)) || fail "--hostname requiere un valor."
            host_name="$2"; set_host_name=yes; shift ;;
        --port)
            (($# >= 2)) || fail "--port requiere un valor."
            port="$2"; set_port=yes; shift ;;
        --upstream)
            (($# >= 2)) || fail "--upstream requiere un valor."
            upstream="$2"; set_upstream=yes; shift ;;
        --upstream-sni)
            (($# >= 2)) || fail "--upstream-sni requiere un valor."
            upstream_sni="$2"; set_upstream_sni=yes; shift ;;
        --allow)
            (($# >= 2)) || fail "--allow requiere un valor."
            allow_cidrs+=("$2"); shift ;;
        --cockpit-origin)
            (($# >= 2)) || fail "--cockpit-origin requiere un valor."
            cockpit_origins+=("$2"); shift ;;
        --install-cockpit-link) cockpit_link_mode=yes; set_cockpit_link_mode=yes ;;
        --no-cockpit-link) cockpit_link_mode=no; set_cockpit_link_mode=yes ;;
        --nginx-bin)
            (($# >= 2)) || fail "--nginx-bin requiere un valor."
            nginx_bin="$2"; set_nginx_bin=yes; shift ;;
        --service-name)
            (($# >= 2)) || fail "--service-name requiere un valor."
            service_name="$2"; shift ;;
        --no-ca-trust) install_ca_trust=no; set_install_ca_trust=yes ;;
        --no-apt) install_apt=no; set_install_apt=yes ;;
        --dry-run) dry_run=yes ;;
        --reapply) reapply=yes ;;
        --refresh-upstream) refresh_upstream=yes ;;
        --uninstall) uninstall=yes ;;
        -h|--help) usage; exit 0 ;;
        *) fail "Opción desconocida: $1" ;;
    esac
    shift
done

((EUID != 0)) || fail "Ejecuta este script como usuario normal, sin sudo."

[[ $service_name == *.service ]] || service_name="${service_name}.service"
service_base="${service_name%.service}"
[[ $service_base =~ ^[A-Za-z0-9._-]+$ ]] || fail "Nombre de servicio no válido: $service_name"
data_dir="${XDG_DATA_HOME:-$HOME/.local/share}/${service_base}"
cockpit_dir="${XDG_DATA_HOME:-$HOME/.local/share}/cockpit/portainer-link"
cockpit_marker="${cockpit_dir}/.managed-by-${service_base}"
units_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
unit_path="${units_dir}/${service_name}"
ca_system_path="/usr/local/share/ca-certificates/${service_base}-ca.crt"
env_path="${data_dir}/install.env"

if [[ $reapply == yes ]]; then
    [[ $uninstall == no && $refresh_upstream == no ]] || fail "--reapply no puede combinarse con --uninstall ni --refresh-upstream."
    [[ -f $env_path ]] || fail "No se encuentra ${env_path}. Ejecuta primero una instalación completa."
    LAN_IP=""
    PROXY_PORT=""
    UPSTREAM_HOST=""
    UPSTREAM_PORT=""
    UPSTREAM_SNI=""
    HOSTNAME_VAL=""
    SERVICE_NAME=""
    NGINX_BIN=""
    INSTALL_CA_TRUST=""
    INSTALL_APT=""
    INSTALL_COCKPIT_LINK=""
    declare -a ALLOW_CIDRS=()
    declare -a COCKPIT_ORIGINS=()
    # shellcheck disable=SC1090
    source "$env_path"
    if [[ $set_lan_ip == no && -n $LAN_IP ]]; then lan_ip="$LAN_IP"; fi
    if [[ $set_port == no && -n $PROXY_PORT ]]; then port="$PROXY_PORT"; fi
    if [[ $set_upstream == no && -n $UPSTREAM_HOST && -n $UPSTREAM_PORT ]]; then upstream="${UPSTREAM_HOST}:${UPSTREAM_PORT}"; fi
    if [[ $set_upstream_sni == no && -n $UPSTREAM_SNI ]]; then upstream_sni="$UPSTREAM_SNI"; fi
    if [[ $set_host_name == no && -n $HOSTNAME_VAL ]]; then host_name="$HOSTNAME_VAL"; fi
    if [[ $set_nginx_bin == no && -n $NGINX_BIN ]]; then nginx_bin="$NGINX_BIN"; fi
    if [[ $set_install_ca_trust == no && -n $INSTALL_CA_TRUST ]]; then install_ca_trust="$INSTALL_CA_TRUST"; fi
    if [[ $set_install_apt == no && -n $INSTALL_APT ]]; then install_apt="$INSTALL_APT"; fi
    if [[ $set_cockpit_link_mode == no && -n $INSTALL_COCKPIT_LINK ]]; then cockpit_link_mode="$INSTALL_COCKPIT_LINK"; fi
    if ((${#allow_cidrs[@]} == 0 && ${#ALLOW_CIDRS[@]} > 0)); then allow_cidrs=("${ALLOW_CIDRS[@]}"); fi
    if ((${#cockpit_origins[@]} == 0 && ${#COCKPIT_ORIGINS[@]} > 0)); then cockpit_origins=("${COCKPIT_ORIGINS[@]}"); fi
fi

if [[ $refresh_upstream == yes ]]; then
    [[ $upstream =~ ^[A-Za-z0-9._-]+:[0-9]+$ ]] || fail "Upstream no válido (usa HOST:PUERTO): $upstream"
    if [[ $dry_run == yes ]]; then
        echo "[dry-run] Capturar certificado TLS desde https://${upstream} (SNI: ${upstream_sni}) en ${data_dir}/certs/upstream.pem"
        echo "[dry-run] Validar nginx.conf y recargar ${service_name} sin modificar la CA ni tls.crt"
        exit 0
    fi
    command -v openssl >/dev/null 2>&1 || fail "Se requiere openssl."
    [[ -f "$data_dir/nginx.conf" ]] || fail "No se encuentra ${data_dir}/nginx.conf. Instala primero el proxy."
    if [[ -z $nginx_bin ]]; then
        nginx_bin="$(command -v nginx || echo /usr/sbin/nginx)"
    fi
    [[ -x $nginx_bin ]] || fail "No se encuentra el binario nginx ($nginx_bin)."
    tmp_up="$(mktemp)"
    trap 'rm -f "$tmp_up"' EXIT
    fetch_upstream_cert "$tmp_up"
    up_dst="$data_dir/certs/upstream.pem"
    up_bak=""
    if [[ -f $up_dst ]]; then
        if cmp -s "$tmp_up" "$up_dst"; then
            echo "El certificado upstream de Portainer no ha cambiado."
            exit 0
        fi
        up_bak="${up_dst}.backup-$(date +%Y%m%d-%H%M%S)"
        cp -a "$up_dst" "$up_bak"
    fi
    install -m 644 "$tmp_up" "$up_dst"
    if ! "$nginx_bin" -t -p "$data_dir/" -c "$data_dir/nginx.conf" -e stderr; then
        if [[ -n $up_bak ]]; then cp -a "$up_bak" "$up_dst"; fi
        fail "Falló la validación de nginx; se restauró upstream.pem anterior."
    fi
    systemctl --user reload-or-restart "$service_name"
    echo "Certificado upstream de Portainer actualizado y servicio ${service_name} recargado."
    exit 0
fi

if [[ $uninstall == yes ]]; then
    uninstall_ts="$(date +%Y%m%d-%H%M%S)"
    backup_dir="${data_dir}.uninstall-${uninstall_ts}"
    cockpit_uninstall_backup="${data_dir}.cockpit-uninstall-${uninstall_ts}"
    if [[ $dry_run == yes ]]; then
        echo "[dry-run] Detener y deshabilitar servicio de usuario: $service_name"
        echo "[dry-run] Respaldar datos en: $backup_dir"
        echo "[dry-run] Eliminar unidad: $unit_path"
        if [[ -f $cockpit_marker ]]; then
            echo "[dry-run] Respaldar y eliminar panel Cockpit gestionado: $cockpit_dir -> $cockpit_uninstall_backup"
        fi
        echo "[dry-run] Eliminar CA del sistema si existe: $ca_system_path y ejecutar update-ca-certificates"
        exit 0
    fi
    systemctl --user disable --now "$service_name" 2>/dev/null || true
    if [[ -d $data_dir ]]; then
        cp -a "$data_dir" "$backup_dir"
        rm -rf "$data_dir"
        echo "Copia de seguridad guardada en: $backup_dir"
    fi
    if [[ -f $cockpit_marker ]]; then
        cp -a "$cockpit_dir" "$cockpit_uninstall_backup"
        rm -rf "$cockpit_dir"
        echo "Panel de Cockpit respaldado en: $cockpit_uninstall_backup y eliminado."
    fi
    if [[ -f $unit_path ]]; then
        rm -f "$unit_path"
        systemctl --user daemon-reload || true
    fi
    if [[ -f $ca_system_path ]]; then
        sudo rm -f "$ca_system_path"
        sudo update-ca-certificates --fresh
    fi
    echo "Proxy desinstalado correctamente."
    exit 0
fi

if [[ -z $lan_ip ]]; then
    lan_ip="$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i=1; i<=NF; i++) if ($i=="src") {print $(i+1); exit}}' || true)"
    if [[ -z $lan_ip ]]; then
        lan_ip="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
    fi
fi
[[ $lan_ip =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || fail "No se pudo determinar una IPv4 LAN válida. Usa --lan-ip <IP>."
[[ $port =~ ^[0-9]+$ ]] && ((port >= 1024 && port <= 65535)) || fail "Puerto no válido (usa un puerto sin privilegios entre 1024 y 65535): $port"
[[ $host_name =~ ^[A-Za-z0-9._-]+$ ]] || fail "Hostname no válido: $host_name"
[[ $upstream =~ ^[A-Za-z0-9._-]+:[0-9]+$ ]] || fail "Upstream no válido (usa HOST:PUERTO): $upstream"
for origin in "${cockpit_origins[@]}"; do
    [[ -n $origin && ! $origin =~ [[:cntrl:]\"\;\\] ]] || fail "Valor de --cockpit-origin no válido: $origin"
done
cockpit_origin_list="${cockpit_origins[*]:-}"

if ((${#allow_cidrs[@]} == 0)); then
    lan_subnet="${lan_ip%.*}.0/24"
    allow_cidrs=("$lan_subnet")
fi

for cidr in "${allow_cidrs[@]}"; do
    [[ $cidr =~ ^[0-9a-fA-F:./]+$ ]] || fail "Valor de --allow no válido: $cidr"
done

# Asegurar que 127.0.0.1 siempre está permitido para accesos locales desde Whale/Cog.
has_loopback=no
for cidr in "${allow_cidrs[@]}"; do
    if [[ $cidr == "127.0.0.1" || $cidr == "127.0.0.1/32" ]]; then
        has_loopback=yes
        break
    fi
done
if [[ $has_loopback == no ]]; then
    allow_cidrs=("127.0.0.1/32" "${allow_cidrs[@]}")
fi

if [[ -z $nginx_bin ]]; then
    if command -v nginx >/dev/null 2>&1; then
        nginx_bin="$(command -v nginx)"
    elif [[ -x /usr/sbin/nginx ]]; then
        nginx_bin="/usr/sbin/nginx"
    else
        nginx_bin="/usr/sbin/nginx"
    fi
fi

host_short="${host_name%%.*}"
server_names="$lan_ip 127.0.0.1 localhost $host_short"
if [[ $host_short != "localhost" ]]; then
    server_names="$server_names ${host_short}.local"
fi
if [[ $host_name != "$host_short" ]]; then
    server_names="$server_names $host_name"
fi

if [[ $cockpit_link_mode == auto ]]; then
    if [[ $dry_run == no && -t 0 ]]; then
        read -r -p "¿Instalar el panel opcional de Portainer en Cockpit (${cockpit_dir})? [s/N]: " reply || reply=""
        if [[ $reply =~ ^[sSyY]$ ]]; then
            cockpit_link_mode=yes
        else
            cockpit_link_mode=no
        fi
    else
        cockpit_link_mode=no
    fi
fi

if [[ $dry_run == yes ]]; then
    echo "[dry-run] Servicio systemd de usuario: $unit_path"
    echo "[dry-run] Directorio de datos: $data_dir"
    echo "[dry-run] Escucha HTTPS: ${lan_ip}:${port} y 127.0.0.1:${port}"
    echo "[dry-run] Descargas CA públicas: https://${lan_ip}:${port}/ca.crt y /install-ca-windows.cmd"
    echo "[dry-run] Upstream Portainer: https://${upstream} (SNI: ${upstream_sni}, cert fijado en certs/upstream.pem)"
    echo "[dry-run] Nombres/SAN: $server_names"
    echo "[dry-run] Redes permitidas: ${allow_cidrs[*]}"
    echo "[dry-run] Binario nginx: $nginx_bin (apt: $install_apt)"
    echo "[dry-run] Instalar CA en sistema ($ca_system_path): $install_ca_trust"
    echo "[dry-run] Instalar panel Cockpit ($cockpit_dir): $cockpit_link_mode"
    if [[ -n $cockpit_origin_list ]]; then
        echo "[dry-run] Cabecera CSP frame-ancestors para Cockpit: 'self' $cockpit_origin_list"
    fi
    exit 0
fi

command -v openssl >/dev/null 2>&1 || fail "Se requiere openssl."
command -v python3 >/dev/null 2>&1 || fail "Se requiere python3."
systemctl --user show-environment >/dev/null 2>&1 || fail "No se puede acceder a systemd de usuario."

# Instalar nginx-light si no existe el binario y apt está habilitado.
if [[ ! -x $nginx_bin ]]; then
    if [[ $install_apt == yes ]]; then
        command -v sudo >/dev/null 2>&1 || fail "Se requiere sudo para instalar nginx-light."
        sudo apt-get update
        sudo apt-get install -y --no-remove nginx-light
        nginx_bin="$(command -v nginx || echo /usr/sbin/nginx)"
    fi
fi
[[ -x $nginx_bin ]] || fail "No se encuentra el binario nginx ($nginx_bin). Instálalo o pasa --nginx-bin."

# Comprobar si otro servicio ocupa el puerto elegido.
if command -v ss >/dev/null 2>&1; then
    port_in_use="$(ss -tlnH "sport = :${port}" 2>/dev/null || true)"
    if [[ -n $port_in_use ]] && ! systemctl --user is-active --quiet "$service_name"; then
        fail "El puerto ${port} ya está en uso por otro proceso/servicio. Detén el servicio anterior (p. ej. cockpit-portainer-proxy.service) o elige otro puerto con --port."
    fi
fi

# Verificar que Portainer responde en el upstream y capturar su certificado para fijarlo.
tmp_dir="$(mktemp -d)"
cleanup_tmp() { rm -rf "$tmp_dir"; }
rollback_armed=no
trap - ERR
trap cleanup_tmp EXIT

fetch_upstream_cert "$tmp_dir/upstream.pem"

# Copia de seguridad antes de modificar una instalación existente.
backup_ts="$(date +%Y%m%d-%H%M%S)"
data_backup=""
unit_backup=""
cockpit_backup=""
was_active=no
if systemctl --user is-active --quiet "$service_name"; then
    was_active=yes
fi
if [[ -d $data_dir ]]; then
    data_backup="${data_dir}.backup-${backup_ts}"
    cp -a "$data_dir" "$data_backup"
fi
if [[ -f $unit_path ]]; then
    unit_backup="${unit_path}.backup-${backup_ts}"
    cp -a "$unit_path" "$unit_backup"
fi
if [[ $cockpit_link_mode == yes && -d $cockpit_dir ]]; then
    cockpit_backup="${data_dir}.cockpit-backup-${backup_ts}"
    cp -a "$cockpit_dir" "$cockpit_backup"
fi

rollback() {
    rollback_armed=no
    trap - ERR
    echo "Error durante la instalación. Revirtiendo cambios..." >&2
    if [[ -n $data_backup && -d $data_backup ]]; then
        rm -rf "$data_dir"
        cp -a "$data_backup" "$data_dir"
    fi
    if [[ -n $unit_backup && -f $unit_backup ]]; then
        cp -a "$unit_backup" "$unit_path"
        systemctl --user daemon-reload || true
    fi
    if [[ -n $cockpit_backup && -d $cockpit_backup ]]; then
        rm -rf "$cockpit_dir"
        cp -a "$cockpit_backup" "$cockpit_dir"
    fi
    if [[ $was_active == yes ]]; then
        systemctl --user restart "$service_name" || true
    fi
    cleanup_tmp
}
rollback_armed=yes
trap rollback ERR

mkdir -p "$data_dir/certs" "$data_dir/public" "$data_dir/tmp/body" "$data_dir/tmp/proxy" "$data_dir/tmp/fastcgi" "$data_dir/tmp/uwsgi" "$data_dir/tmp/scgi" "$units_dir"
chmod 700 "$data_dir/certs"
chmod 755 "$data_dir/public"
install -m 644 "$tmp_dir/upstream.pem" "$data_dir/certs/upstream.pem"

# 1. Crear CA local reutilizable (CA:TRUE) si no existe aún.
ca_key="$data_dir/certs/ca.key"
ca_crt="$data_dir/certs/ca.crt"
if [[ ! -f $ca_key || ! -f $ca_crt ]]; then
    cat > "$tmp_dir/ca.cnf" <<EOF
[req]
distinguished_name = dn
x509_extensions = v3_ca
prompt = no

[dn]
CN = Whale Portainer LAN CA (${host_short})

[v3_ca]
basicConstraints = critical,CA:TRUE,pathlen:0
keyUsage = critical,keyCertSign,cRLSign
subjectKeyIdentifier = hash
EOF
    openssl req -x509 -newkey rsa:4096 -sha256 -nodes -days 3650 \
        -keyout "$ca_key" -out "$ca_crt" -config "$tmp_dir/ca.cnf"
    chmod 600 "$ca_key"
    chmod 644 "$ca_crt"
fi

# 2. Emitir certificado de servidor firmado por la CA local con SAN completo.
san_entries="IP:${lan_ip},IP:127.0.0.1,DNS:localhost,DNS:${host_short}"
if [[ $host_short != "localhost" ]]; then
    san_entries="${san_entries},DNS:${host_short}.local"
fi
if [[ $host_name != "$host_short" ]]; then
    san_entries="${san_entries},DNS:${host_name}"
fi

cat > "$tmp_dir/server.cnf" <<EOF
[req]
distinguished_name = dn
prompt = no

[dn]
CN = ${host_short}

[v3_server]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature,keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = ${san_entries}
EOF

openssl req -newkey rsa:2048 -sha256 -nodes \
    -keyout "$tmp_dir/tls.key" -out "$tmp_dir/tls.csr" -config "$tmp_dir/server.cnf"
openssl x509 -req -in "$tmp_dir/tls.csr" -CA "$ca_crt" -CAkey "$ca_key" -CAcreateserial \
    -CAserial "$data_dir/certs/ca.srl" -out "$tmp_dir/tls.crt" -days 825 -sha256 \
    -extfile "$tmp_dir/server.cnf" -extensions v3_server
install -m 600 "$tmp_dir/tls.key" "$data_dir/certs/tls.key"
install -m 644 "$tmp_dir/tls.crt" "$data_dir/certs/tls.crt"
install -m 644 "$ca_crt" "$data_dir/public/ca.crt"
tls_sha256="$(openssl x509 -in "$data_dir/certs/tls.crt" -noout -fingerprint -sha256 | sed 's/^[^=]*=//')"

# 3. Renderizar nginx.conf, unidad systemd, instalador Windows .cmd y panel Cockpit opcional.
python3 - "$script_dir" "$data_dir" "$unit_path" "$lan_ip" "$port" "$upstream" "$upstream_sni" "$nginx_bin" "$server_names" "$cockpit_origin_list" "$cockpit_link_mode" "$cockpit_dir" "$cockpit_marker" "$tls_sha256" "$host_short" "$host_name" "${allow_cidrs[@]}" <<'PY'
import json
from pathlib import Path
import re
import sys

(
    script_dir,
    data_dir,
    unit_path,
    lan_ip,
    port,
    upstream,
    upstream_sni,
    nginx_bin,
    server_names,
    cockpit_origin_list,
    cockpit_link_mode,
    cockpit_dir,
    cockpit_marker,
    tls_sha256,
    host_short,
    host_name,
    *allow_cidrs,
) = sys.argv[1:]

names = server_names.split()
host_regex = "|".join(re.escape(n) for n in names)
allow_rules = "\n".join(f"        allow {cidr};" for cidr in allow_cidrs)

if cockpit_origin_list:
    ancestors = f"'self' {cockpit_origin_list}"
    cockpit_csp_map = (
        "\n    map $upstream_http_content_security_policy $embedded_policy {\n"
        f'        default "$upstream_http_content_security_policy; frame-ancestors {ancestors}";\n'
        f'        "" "frame-ancestors {ancestors}";\n'
        f'        "~^(?<before>.*)frame-ancestors\\s+[^;]+(?<after>.*)$" "${{before}}frame-ancestors {ancestors}${{after}}";\n'
        "    }\n"
    )
    cockpit_csp = (
        "\n            proxy_hide_header Content-Security-Policy;\n"
        "            add_header Content-Security-Policy $embedded_policy always;"
    )
else:
    cockpit_csp_map = ""
    cockpit_csp = ""

nginx_tpl = (Path(script_dir) / "nginx.conf.template").read_text(encoding="utf-8")
nginx_cfg = (
    nginx_tpl.replace("__DATA_DIR__", data_dir)
    .replace("__LAN_IP__", lan_ip)
    .replace("__PORT__", port)
    .replace("__SERVER_NAMES__", server_names)
    .replace("__ALLOW_RULES__", allow_rules)
    .replace("__HOST_REGEX__", host_regex)
    .replace("__UPSTREAM__", upstream)
    .replace("__UPSTREAM_SNI__", upstream_sni)
    .replace("__COCKPIT_CSP_MAP__", cockpit_csp_map)
    .replace("__COCKPIT_CSP_LINES__", cockpit_csp)
)
Path(data_dir, "nginx.conf").write_text(nginx_cfg, encoding="utf-8")

unit_tpl = (Path(script_dir) / "whale-portainer-proxy.service.template").read_text(encoding="utf-8")
unit_cfg = unit_tpl.replace("__NGINX_BIN__", nginx_bin).replace("__DATA_DIR__", data_dir)
Path(unit_path).write_text(unit_cfg, encoding="utf-8")

# Generar instalador Windows autocontenido (CRLF) con la CA pública incrustada.
ca_lines = [line.strip() for line in Path(data_dir, "public", "ca.crt").read_text(encoding="utf-8").splitlines() if line.strip()]
cmd_lines = [
    "@echo off",
    "setlocal",
    "net session >nul 2>&1",
    "if errorlevel 1 (",
    "  echo.",
    "  echo [ERROR] Este instalador requiere permisos de Administrador.",
    "  echo Haz clic derecho sobre el archivo y elige 'Ejecutar como administrador'.",
    "  echo.",
    "  pause",
    "  exit /b 1",
    ")",
    'set "TMP_CRT=%TEMP%\\whale-portainer-ca-%RANDOM%.crt"',
    'if exist "%TMP_CRT%" del /f /q "%TMP_CRT%" >nul 2>&1',
    "(",
]
for line in ca_lines:
    cmd_lines.append(f"  echo {line}")
cmd_lines.extend([
    ') > "%TMP_CRT%"',
    "echo Instalando certificado CA local de Whale Portainer en Entidades de certificacion raiz de confianza...",
    'certutil -addstore -f Root "%TMP_CRT%"',
    "set RC=%ERRORLEVEL%",
    'del /f /q "%TMP_CRT%" >nul 2>&1',
    "echo.",
    'if "%RC%"=="0" (',
    "  echo [OK] Certificado CA instalado correctamente. Reinicia el navegador si estaba abierto.",
    ") else (",
    "  echo [ERROR] No se pudo instalar el certificado CA (codigo %RC%).",
    ")",
    "echo.",
    "pause",
    "exit /b %RC%",
])
Path(data_dir, "public", "install-ca-windows.cmd").write_bytes(("\r\n".join(cmd_lines) + "\r\n").encode("ascii"))

if cockpit_link_mode == "yes":
    tpl_dir = Path(script_dir) / "cockpit-portainer-link"
    dst_dir = Path(cockpit_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)

    allowed_hosts = []
    for candidate in (host_short, f"{host_short}.local" if host_short != "localhost" else "", host_name):
        if candidate and candidate != "localhost" and candidate not in allowed_hosts:
            allowed_hosts.append(candidate)

    frame_hosts = [lan_ip] + [h for h in allowed_hosts if h != lan_ip]
    frame_src = " ".join(f"https://{h}:{port}" for h in frame_hosts)

    manifest_cfg = (tpl_dir / "manifest.json.template").read_text(encoding="utf-8").replace("__FRAME_SRC__", frame_src)
    json.loads(manifest_cfg)
    (dst_dir / "manifest.json").write_text(manifest_cfg, encoding="utf-8")

    panel_cfg = (
        (tpl_dir / "panel.js.template").read_text(encoding="utf-8")
        .replace("__ALLOWED_HOSTS_JSON__", json.dumps(allowed_hosts))
        .replace("__LAN_IP__", lan_ip)
        .replace("__PORT__", port)
    )
    (dst_dir / "panel.js").write_text(panel_cfg, encoding="utf-8")

    index_cfg = (tpl_dir / "index.html.template").read_text(encoding="utf-8").replace("__TLS_SHA256__", tls_sha256)
    (dst_dir / "index.html").write_text(index_cfg, encoding="utf-8")

    (dst_dir / "style.css").write_text((tpl_dir / "style.css").read_text(encoding="utf-8"), encoding="utf-8")
    (dst_dir / "ca.crt").write_bytes(Path(data_dir, "public", "ca.crt").read_bytes())
    (dst_dir / "install-ca-windows.cmd").write_bytes(Path(data_dir, "public", "install-ca-windows.cmd").read_bytes())
    Path(cockpit_marker).write_text("managed by whale portainer-lan-proxy installer\n", encoding="utf-8")
PY

# 4. Guardar los parámetros efectivos en install.env (chmod 600) y validar nginx.
upstream_host="${upstream%:*}"
upstream_port="${upstream##*:}"
{
    printf '# Parámetros efectivos guardados por opt/portainer-lan-proxy/install.sh\n'
    printf 'LAN_IP=%q\n' "$lan_ip"
    printf 'PROXY_PORT=%q\n' "$port"
    printf 'UPSTREAM_HOST=%q\n' "$upstream_host"
    printf 'UPSTREAM_PORT=%q\n' "$upstream_port"
    printf 'UPSTREAM_SNI=%q\n' "$upstream_sni"
    printf 'HOSTNAME_VAL=%q\n' "$host_name"
    printf 'SERVICE_NAME=%q\n' "$service_name"
    printf 'NGINX_BIN=%q\n' "$nginx_bin"
    printf 'INSTALL_CA_TRUST=%q\n' "$install_ca_trust"
    printf 'INSTALL_APT=%q\n' "$install_apt"
    printf 'INSTALL_COCKPIT_LINK=%q\n' "$cockpit_link_mode"
    printf 'ALLOW_CIDRS=('
    if ((${#allow_cidrs[@]} > 0)); then
        printf ' %q' "${allow_cidrs[@]}"
    fi
    printf ' )\n'
    printf 'COCKPIT_ORIGINS=('
    if ((${#cockpit_origins[@]} > 0)); then
        printf ' %q' "${cockpit_origins[@]}"
    fi
    printf ' )\n'
} > "$tmp_dir/install.env"
install -m 600 "$tmp_dir/install.env" "$env_path"

"$nginx_bin" -t -p "$data_dir/" -c "$data_dir/nginx.conf" -e stderr

# 5. Instalar la CA local en el almacén del sistema para que WPE/Cog y curl confíen en el proxy.
if [[ $install_ca_trust == yes ]]; then
    if [[ ! -f $ca_system_path ]] || ! cmp -s "$ca_crt" "$ca_system_path"; then
        command -v sudo >/dev/null 2>&1 || fail "Se requiere sudo para instalar la CA en $ca_system_path (o usa --no-ca-trust)."
        sudo install -D -o root -g root -m 644 "$ca_crt" "$ca_system_path"
        sudo update-ca-certificates
    fi
fi

# 6. Activar el servicio systemd de usuario.
systemctl --user daemon-reload
systemctl --user enable "$service_name"
systemctl --user restart "$service_name"
systemctl --user is-active --quiet "$service_name" || fail "El servicio $service_name no arrancó."

rollback_armed=no
trap - ERR
trap cleanup_tmp EXIT

echo ""
echo "Proxy LAN de Portainer instalado y activo."
echo "  URL LAN:         https://${lan_ip}:${port}/"
echo "  URL local:       https://127.0.0.1:${port}/"
echo "  CA local:        ${ca_crt}"
echo "  Descarga CA LAN: https://${lan_ip}:${port}/ca.crt"
echo "  Instalador Win:  https://${lan_ip}:${port}/install-ca-windows.cmd"
echo "  Config guardada: ${env_path}"
if [[ $cockpit_link_mode == yes ]]; then
    echo "  Panel Cockpit:   ${cockpit_dir}"
fi
if [[ -n $data_backup ]]; then
    echo "  Copia anterior:  ${data_backup}"
fi
echo ""
echo "Comprobación recomendada:"
echo "  curl -fsSI https://${lan_ip}:${port}/"
echo "En Whale, actualiza el tile de Portainer para apuntar a https://${lan_ip}:${port}/"
if [[ $cockpit_link_mode == yes ]]; then
    echo "Si ya tenías Cockpit abierto, recarga con Ctrl+F5 o vuelve a iniciar sesión para ver el panel actualizado."
fi
