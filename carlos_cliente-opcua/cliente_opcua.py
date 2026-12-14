import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path
import sys
from time import monotonic

from asyncua import Client, ua


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modelos_senales import PADIM, nodo_senal
from servidor_middleware import ENDPOINT, URI, servir


CONFIG = Path(__file__).with_name("config.json")
ERRORES = (OSError, ua.UaError, ValueError)
ORDENES = {
    "abrir": ("acceso", "AbrirPuerta"),
    "cerrar": ("acceso", "CerrarPuerta"),
    "cargar": ("acceso", "CargarMercancia"),
    "descargar": ("acceso", "DescargarMercancia"),
    "encender": ("refrigeracion", "StartCompressor"),
    "apagar": ("refrigeracion", "StopCompressor"),
    "automatico": ("refrigeracion", "EnableAutomatic"),
    "manual": ("refrigeracion", "EnableManual"),
}


def cargar_configuracion(ruta):
    return json.loads(ruta.read_text(encoding="utf-8-sig"))


async def buscar_objeto(cliente, config):
    indice = await cliente.get_namespace_index(config["namespace_uri"])
    objeto = await cliente.nodes.objects.get_child(f"{indice}:{config['objeto']}")
    return indice, objeto


class Suscripcion:
    def __init__(self, guardar, nombres, enviar_evento):
        self.guardar = guardar
        self.nombres = nombres
        self.enviar_evento = enviar_evento
        self.fallo = False

    def datachange_notification(self, nodo, valor, datos):
        nombre = self.nombres[nodo.nodeid]
        self.guardar(nombre, datos.monitored_item.Value, "suscripción")

    def event_notification(self, evento):
        self.enviar_evento(evento)

    def status_change_notification(self, aviso):
        self.fallo = not aviso.Status.is_good()


class ClienteCentral:
    def __init__(self, config, entregar=None):
        self.config = config
        self.servidores = {s["id"]: s for s in config["servidores"] if s["activo"]}
        self.datos = {id_: {} for id_ in self.servidores}
        self.sesiones = {}
        self.eventos = asyncio.Queue()
        self.entregar = entregar

    def guardar(self, id_, nombre, dato, origen):
        servidor = self.servidores[id_]
        info = servidor["variables"][nombre]
        anterior = self.datos[id_].get(nombre, {}).get("valor")
        valido = dato.StatusCode.is_good() and dato.Value.VariantType.name == info["tipo"]
        valor = dato.Value.Value if valido else None
        self.datos[id_][nombre] = {
            "valor": valor, "tipo": info["tipo"], "unidad": info.get("unidad", ""),
            "calidad": dato.StatusCode.name if valido or not dato.StatusCode.is_good() else "BadTypeMismatch",
            "recibido": datetime.now().isoformat(timespec="seconds"), "origen": origen,
        }
        if valido and self.entregar:
            self.entregar(servidor["nombre"], nombre, valor, info.get("unidad", ""), origen)
        if valido and info.get("alarma") and valor != anterior:
            print(f"[ALARMA] {servidor['nombre']} / {nombre}: {valor}", flush=True)

    def sesion_vigente(self, id_):
        sesion = self.sesiones.get(id_)
        if sesion and not sesion["gestor"].fallo:
            ultimo = sesion["suscripcion"].last_publish_at or sesion["inicio"]
            if monotonic() - ultimo < self.config["caducidad_s"]:
                return sesion
        return None

    def valor(self, id_, nombre):
        if self.sesion_vigente(id_):
            return self.datos[id_].get(nombre, {}).get("valor")
        return None

    def instantanea(self):
        salida = {}
        for id_, servidor in self.servidores.items():
            conectado = self.sesion_vigente(id_) is not None
            variables = {}
            for nombre in servidor["variables"]:
                dato = self.datos[id_].get(nombre)
                registro = dict(dato) if conectado and dato else {"valor": None, "calidad": "No disponible"}
                if id_ == "ambiental" and nombre in ("ReceivedDoorOpen", "ReceivedCompressorOn"):
                    if self.valor(id_, "ProcessStateValid") is not True:
                        registro.update(valor=None, calidad="Estado ambiental caducado")
                if id_ == "refrigeracion" and nombre == "AmbientTemperatureC":
                    if self.valor(id_, "CommunicationError") is not False:
                        registro.update(valor=None, calidad="Sin lectura ambiental")
                variables[nombre] = registro
            salida[id_] = {"nombre": servidor["nombre"], "conectado": conectado, "variables": variables}
        return {"servidores": salida}

    async def escuchar(self, id_, servidor):
        async with Client(servidor["endpoint"], timeout=4) as cliente:
            indice, objeto = await buscar_objeto(cliente, servidor)
            padim = await cliente.get_namespace_index(PADIM)
            self.datos[id_].clear()
            nodos = {}
            for nombre, info in servidor["variables"].items():
                try:
                    nodo = await nodo_senal(objeto, indice, padim, nombre)
                except (ua.uaerrors.BadNoMatch, ua.uaerrors.BadNodeIdUnknown):
                    if info.get("opcional"):
                        continue
                    raise
                if (await nodo.read_data_type_as_variant_type()).name != info["tipo"]:
                    raise ValueError(f"{nombre}: se esperaba {info['tipo']}")
                nodos[nodo.nodeid] = nombre
                dato = await nodo.read_data_value(raise_on_bad_status=False)
                self.guardar(id_, nombre, dato, "inicial")

            def guardar(nombre, dato, origen):
                self.guardar(id_, nombre, dato, origen)

            def enviar_evento(evento):
                self.eventos.put_nowait((id_, evento))

            gestor = Suscripcion(guardar, nodos, enviar_evento)
            # La suscripción también responde si los valores siguen iguales.
            parametros = ua.CreateSubscriptionParameters(
                RequestedPublishingInterval=500, RequestedLifetimeCount=80,
                RequestedMaxKeepAliveCount=8, PublishingEnabled=True
            )
            async with await cliente.create_subscription(parametros, gestor) as suscripcion:
                for nodo in nodos:
                    await suscripcion.subscribe_data_change(cliente.get_node(nodo))
                if "origen_eventos" in servidor:
                    origen = cliente.get_node(ua.NodeId(servidor["origen_eventos"], indice))
                    await suscripcion.subscribe_events(origen)
                self.sesiones[id_] = {"objeto": objeto, "indice": indice, "gestor": gestor,
                                      "suscripcion": suscripcion, "inicio": monotonic()}
                print(f"[{servidor['nombre']}] Conectado ({len(nodos)} variables)", flush=True)
                try:
                    while self.sesion_vigente(id_):
                        await asyncio.sleep(1)
                        await cliente.check_connection()
                    raise ConnectionError("La suscripción ha dejado de responder")
                finally:
                    self.sesiones.pop(id_, None)

    async def monitorizar(self, id_, servidor):
        while True:
            try:
                await self.escuchar(id_, servidor)
            except ERRORES as error:
                motivo = str(error) or type(error).__name__
                print(f"[{servidor['nombre']}] {motivo}. Reintentando…", flush=True)
                await asyncio.sleep(self.config["reintento_s"])

    async def llamar(self, id_, metodo, *argumentos):
        sesion = self.sesion_vigente(id_)
        if sesion is None:
            raise ConnectionError(f"{id_}: sin conexión")
        return await sesion["objeto"].call_method(f"{sesion['indice']}:{metodo}", *argumentos)

    async def coordinar(self):
        anterior = None
        ultimo = 0.0
        while True:
            puerta = self.valor("acceso", "DoorOpen")
            compresor = self.valor("refrigeracion", "CompressorOn")
            ambiental = self.sesion_vigente("ambiental")
            if puerta is None or compresor is None or ambiental is None:
                anterior = None
            else:
                estados = (puerta, compresor, ambiental["objeto"])
                if estados != anterior or monotonic() - ultimo >= self.config["actualizacion_s"]:
                    ultimo = monotonic()
                    try:
                        await self.llamar("ambiental", "UpdateProcessState", puerta, compresor)
                        if estados != anterior:
                            print(f"[COORDINACIÓN] puerta={puerta}, compresor={compresor}", flush=True)
                        anterior = estados
                    except ERRORES as error:
                        print(f"[COORDINACIÓN] {error}", flush=True)
            await asyncio.sleep(1)


async def ejecutar(central, historial):
    async with asyncio.TaskGroup() as tareas:
        tareas.create_task(servir(central, historial, ORDENES))
        tareas.create_task(central.coordinar())
        for id_, servidor in central.servidores.items():
            tareas.create_task(central.monitorizar(id_, servidor))


async def enviar_orden(config, orden):
    accion, *argumentos = orden
    id_, metodo = ORDENES[accion]
    servidor = next((s for s in config["servidores"] if s["id"] == id_ and s["activo"]), None)
    if servidor is None:
        raise ValueError(f"{id_}: servidor desactivado")

    valores = []
    if accion in ("cargar", "descargar"):
        if len(argumentos) != 1 or not 0 < int(argumentos[0]) < 2**63:
            raise ValueError("Indica una cantidad entera positiva")
        valores.append(ua.Variant(int(argumentos[0]), ua.VariantType.Int64))
    elif argumentos:
        raise ValueError("Esta orden no lleva argumentos")

    async with Client(ENDPOINT, timeout=4) as cliente:
        indice = await cliente.get_namespace_index(URI)
        objeto = await cliente.nodes.objects.get_child([f"{indice}:FrostCtrl", f"{indice}:{servidor['objeto']}"])
        await objeto.call_method(f"{indice}:{metodo}", *valores)
    print(f"Orden aceptada: {accion}")


def mostrar_lectura(servidor, nombre, valor, unidad, origen):
    print(f"[{servidor}] {nombre} = {valor} {unidad} ({origen})", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Middleware OPC UA")
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--historial", type=Path, default=CONFIG.with_name("historial.db"))
    parser.add_argument("--orden", nargs="+", metavar="ORDEN",
                        help="abrir, cerrar, cargar N, descargar N, encender, apagar, automatico o manual")
    args = parser.parse_args()
    try:
        config = cargar_configuracion(args.config)
        if args.orden:
            asyncio.run(enviar_orden(config, args.orden))
        else:
            central = ClienteCentral(config, mostrar_lectura)
            if not central.servidores:
                raise ValueError("Activa al menos un servidor")
            asyncio.run(ejecutar(central, args.historial))
    except KeyboardInterrupt:
        print("Cliente detenido.")
    except (OSError, ua.UaError, KeyError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")
