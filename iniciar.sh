#!/usr/bin/env bash
set -eu

cd -- "$(dirname -- "$0")"
python="${FROST_PYTHON:-carlos_cliente-opcua/.venv/bin/python}"
procesos=()

cerrar() {
    kill "${procesos[@]}" 2>/dev/null || true
    wait 2>/dev/null || true
}

trap cerrar EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

"$python" -u servidor-ambiental/servidor-ambiental/servidor_ambiental.py &
procesos+=("$!")
"$python" -u Servidor-refrigeración/servidor_refrigeracion.py &
procesos+=("$!")
"$python" -u servidor-acceso/servidor_acceso.py &
procesos+=("$!")
"$python" -u carlos_cliente-opcua/cliente_opcua.py "$@" &
procesos+=("$!")

wait -n
