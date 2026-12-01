import argparse
import asyncio
import json
import logging
from pathlib import Path

from asyncua import Client, ua


LOG = logging.getLogger("frostctrl")
CONFIG_PREDETERMINADA = Path(__file__).with_name("config.json")
PUBLICACION_MS = 500
REINTENTO_S = 5


def cargar_configuracion(ruta):
    with ruta.open(encoding="utf-8") as archivo:
        servidores = json.load(archivo)["servidores"]

    activos = [servidor for servidor in servidores if servidor["activo"]]
    if not activos:
        raise ValueError("Debe haber al menos un servidor activo")

    for servidor in activos:
        for campo in ("nombre", "endpoint", "namespace_uri", "objeto", "variables"):
            if not servidor.get(campo):
                raise ValueError(f"{servidor.get('nombre', '?')}: falta {campo}")
        for nombre, variable in servidor["variables"].items():
            if variable["tipo"] not in ua.VariantType.__members__:
                raise ValueError(f"{servidor['nombre']}/{nombre}: tipo OPC UA inválido")

    return activos


def mostrar_lectura(servidor, variable, valor, unidad, origen):
    texto = f"{valor} {unidad}" if unidad else str(valor)
    LOG.info("[%s] %s = %s (%s)", servidor, variable, texto, origen)


class Notificaciones:
    def __init__(self, servidor, variables, entregar):
        self.servidor = servidor
        self.variables = variables
        self.entregar = entregar

    def datachange_notification(self, nodo, valor, datos):
        nombre, unidad = self.variables[nodo.nodeid]
        estado = datos.monitored_item.Value.StatusCode
        if estado is not None and not estado.is_good():
            LOG.warning("[%s] %s: calidad %s", self.servidor, nombre, estado.name)
            return
        self.entregar(self.servidor, nombre, valor, unidad, "suscripción")

    def status_change_notification(self, notificacion):
        LOG.warning("[%s] Estado de la suscripción: %s", self.servidor, notificacion.Status.name)


async def escuchar_servidor(config, entregar):
    nombre_servidor = config["nombre"]
    async with Client(config["endpoint"], timeout=4) as cliente:
        try:
            indice = await cliente.get_namespace_index(config["namespace_uri"])
        except ValueError as error:
            raise ValueError(f"Namespace no publicado: {config['namespace_uri']}") from error

        objeto = await cliente.nodes.objects.get_child([f"{indice}:{config['objeto']}"])
        LOG.info("[%s] Conectado a %s (ns=%d)", nombre_servidor, config["endpoint"], indice)

        nodos = []
        variables = {}
        for nombre, variable in config["variables"].items():
            nodo = await objeto.get_child([f"{indice}:{nombre}"])
            tipo = await nodo.read_data_type_as_variant_type()
            if tipo.name != variable["tipo"]:
                raise ValueError(f"{nombre}: se esperaba {variable['tipo']} y se recibió {tipo.name}")

            unidad = variable.get("unidad", "")
            valor = await nodo.read_value()
            entregar(nombre_servidor, nombre, valor, unidad, f"inicial, {tipo.name}")
            nodos.append(nodo)
            variables[nodo.nodeid] = (nombre, unidad)

        notificaciones = Notificaciones(nombre_servidor, variables, entregar)
        async with await cliente.create_subscription(PUBLICACION_MS, notificaciones) as suscripcion:
            for nodo in nodos:
                await suscripcion.subscribe_data_change(nodo)

            while True:
                await asyncio.sleep(1)
                await cliente.check_connection()


async def monitorizar_servidor(config, entregar=mostrar_lectura):
    """Reabre la sesión y resuelve los nodos de nuevo si se pierde la conexión."""
    while True:
        try:
            await escuchar_servidor(config, entregar)
        except (OSError, TimeoutError, ua.UaError, ValueError) as error:
            LOG.warning("[%s] %s: %s (%s). Reintento en %d s.",
                        config["nombre"], config["endpoint"], type(error).__name__,
                        error, REINTENTO_S)
        await asyncio.sleep(REINTENTO_S)


async def ejecutar(servidores):
    await asyncio.gather(*(monitorizar_servidor(config) for config in servidores))


def main():
    parser = argparse.ArgumentParser(description="Monitor de sensores OPC UA de FROST-CTRL")
    parser.add_argument("--config", type=Path, default=CONFIG_PREDETERMINADA)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("asyncua").setLevel(logging.WARNING)

    try:
        servidores = cargar_configuracion(args.config)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(f"Configuración inválida ({args.config}): {error}")

    try:
        asyncio.run(ejecutar(servidores))
    except KeyboardInterrupt:
        LOG.info("Cliente detenido")


if __name__ == "__main__":
    main()
