import argparse
import asyncio
from datetime import datetime
import json
import logging
import math
from pathlib import Path
from threading import Thread
from time import monotonic

from asyncua import Client, ua


LOG = logging.getLogger("frostctrl")
CONFIG_PREDETERMINADA = Path(__file__).with_name("config.json")
PUBLICACION_MS = 500
ERRORES_OPC = (OSError, TimeoutError, ua.UaError, ValueError)
NODO_AUSENTE = (ua.StatusCodes.BadNoMatch, ua.StatusCodes.BadNodeIdUnknown)
ORDENES = {
    "abrir": ("acceso", "AbrirPuerta"),
    "cerrar": ("acceso", "CerrarPuerta"),
    "automatico": ("refrigeracion", "EnableAutomatic"),
    "manual": ("refrigeracion", "EnableManual"),
    "encender": ("refrigeracion", "StartCompressor"),
    "apagar": ("refrigeracion", "StopCompressor"),
    "cargar": ("acceso", "CargarMercancia"),
    "descargar": ("acceso", "DescargarMercancia"),
}


def cargar_configuracion(ruta):
    with ruta.open(encoding="utf-8-sig") as archivo:
        config = json.load(archivo)
    servidores = [s for s in config["servidores"] if s["activo"]]
    if not servidores or len({s["id"] for s in servidores}) != len(servidores):
        raise ValueError("Se necesita al menos un servidor activo y un id único por servidor")
    for campo, defecto, minimo, maximo in (
        ("actualizacion_s", 5, 1, 45), ("reintento_s", 5, 1, 60), ("caducidad_s", 15, 8, 45)
    ):
        valor = config.setdefault(campo, defecto)
        if type(valor) not in (int, float) or not minimo <= valor <= maximo:
            raise ValueError(f"{campo} debe estar entre {minimo} y {maximo} segundos")
    for servidor in servidores:
        for campo in ("id", "nombre", "endpoint", "namespace_uri", "objeto", "variables"):
            if not servidor.get(campo):
                raise ValueError(f"{servidor.get('nombre', '?')}: falta {campo}")
        for nombre, variable in servidor["variables"].items():
            if variable["tipo"] not in ("Boolean", "Double", "Int64"):
                raise ValueError(f"{servidor['nombre']}/{nombre}: tipo OPC UA inválido")
    return config


async def buscar_hijo(padre, indice, nombre, opcional=False):
    try:
        return await padre.get_child([f"{indice}:{nombre}"])
    except ua.UaStatusCodeError as error:
        if opcional and error.code in NODO_AUSENTE:
            return None
        raise


def hora():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def tipo_correcto(valor, tipo):
    if tipo == "Boolean":
        return type(valor) is bool
    if tipo == "Int64":
        return type(valor) is int
    return type(valor) is float and math.isfinite(valor)


class Notificaciones:
    def __init__(self, central, servidor, sesion, nombres):
        self.central = central
        self.servidor = servidor
        self.sesion = sesion
        self.nombres = nombres

    def datachange_notification(self, nodo, valor, datos):
        nombre = self.nombres.get(nodo.nodeid)
        if nombre and self.central.sesiones.get(self.servidor["id"]) is self.sesion:
            self.central.recibir(self.servidor, nombre, datos.monitored_item.Value, "suscripción")

    def status_change_notification(self, notificacion):
        if not notificacion.Status.is_good():
            self.sesion["fallo"] = True
            self.central.cambio.set()
            LOG.warning("[COMUNICACIÓN][%s] Suscripción: %s", self.servidor["nombre"], notificacion.Status.name)


class ClienteCentral:
    def __init__(self, config, entregar=None):
        self.config = config
        self.servidores = {s["id"]: s for s in config["servidores"] if s["activo"]}
        self.datos = {id_: {} for id_ in self.servidores}
        self.sesiones = {}
        self.alarmas = {}
        self.cambio = asyncio.Event()
        self.entregar = entregar
        self.coordinacion = "esperando datos"

    def recibir(self, servidor, nombre, dato, origen):
        id_ = servidor["id"]
        variable = servidor["variables"][nombre]
        variante = dato.Value
        valor = variante.Value if variante is not None else None
        calidad = dato.StatusCode.name if dato.StatusCode is not None else "StatusCode ausente"
        if dato.StatusCode is not None and dato.StatusCode.is_good() and (
            variante is None or variante.VariantType.name != variable["tipo"]
            or not tipo_correcto(valor, variable["tipo"])
        ):
            calidad = "BadTypeMismatch"
        valido = dato.StatusCode is not None and dato.StatusCode.is_good() and calidad != "BadTypeMismatch"
        anterior = self.datos[id_].get(nombre)
        registro = {
            "servidor": servidor["nombre"], "valor": valor if valido else None,
            "tipo": variable["tipo"], "unidad": variable.get("unidad", ""), "calidad": calidad,
            "valido": valido, "recibido": hora(), "origen": origen,
        }
        self.datos[id_][nombre] = registro
        if not valido and (not anterior or anterior["calidad"] != calidad):
            LOG.warning("[COMUNICACIÓN][%s] %s: %s", servidor["nombre"], nombre, calidad)
        if valido and variable.get("alarma"):
            clave = (id_, nombre)
            if self.alarmas.get(clave) is not valor:
                self.alarmas[clave] = valor
                LOG.info("[ALARMA][%s] %s %s · %s", servidor["nombre"], nombre,
                         "ACTIVA" if valor else "desactivada", registro["recibido"])
        if (id_, nombre) in (("acceso", "DoorOpen"), ("refrigeracion", "CompressorOn")):
            if anterior is None or anterior["valor"] is not registro["valor"]:
                self.cambio.set()
        if valido and self.entregar:
            self.entregar(servidor["nombre"], nombre, valor, registro["unidad"], origen)

    def sesion_vigente(self, id_):
        sesion = self.sesiones.get(id_)
        if sesion and sesion["lista"] and not sesion["fallo"]:
            ultimo = sesion["suscripcion"].last_publish_at or sesion["inicio"]
            if monotonic() - ultimo < self.config["caducidad_s"]:
                return sesion
        return None

    def valor(self, id_, nombre):
        # Un Boolean puede no cambiar durante minutos. Vigila Publish, no la edad del último cambio.
        registro = self.datos.get(id_, {}).get(nombre)
        if self.sesion_vigente(id_) and registro and registro["valido"]:
            return registro["valor"]
        return None

    def instantanea(self):
        """Datos para el futuro middleware, agrupados por servidor y BrowseName."""
        salida = {}
        for id_, servidor in self.servidores.items():
            conectado = self.sesion_vigente(id_) is not None
            lecturas = {}
            for nombre, variable in servidor["variables"].items():
                dato = self.datos[id_].get(nombre)
                if dato is None:
                    dato = {"servidor": servidor["nombre"], "valor": None, "valido": False,
                            "tipo": variable["tipo"], "unidad": variable.get("unidad", ""),
                            "calidad": "No disponible", "recibido": None, "origen": None}
                elif not conectado:
                    dato = {**dato, "valor": None, "valido": False, "calidad": "Conexión no vigente"}
                # Vicent conserva el último eco (o 0 al inicio) cuando su entrada falla.
                if id_ == "refrigeracion" and nombre == "AmbientTemperatureC" and self.valor(id_, "CommunicationError") is not False:
                    dato = {**dato, "valor": None, "valido": False, "calidad": "Entrada ambiental no confirmada"}
                if id_ == "ambiental" and nombre in ("ReceivedDoorOpen", "ReceivedCompressorOn"):
                    if self.valor(id_, "ProcessStateValid") is not True:
                        dato = {**dato, "valor": None, "valido": False, "calidad": "Estado ambiental no vigente"}
                lecturas[nombre] = dict(dato)
            salida[id_] = {"nombre": servidor["nombre"], "conectado": conectado, "variables": lecturas}
        return {"servidores": salida, "coordinacion": self.coordinacion}

    async def escuchar(self, servidor):
        id_ = servidor["id"]
        async with Client(servidor["endpoint"], timeout=4) as cliente:
            indice = await cliente.get_namespace_index(servidor["namespace_uri"])
            objeto = await buscar_hijo(cliente.nodes.objects, indice, servidor["objeto"])
            nodos, nombres = [], {}
            for nombre, variable in servidor["variables"].items():
                nodo = await buscar_hijo(objeto, indice, nombre, variable.get("opcional", False))
                if nodo is None:
                    LOG.warning("[MODELO][%s] No disponible: %s", servidor["nombre"], nombre)
                    continue
                tipo = await nodo.read_data_type_as_variant_type()
                if tipo.name != variable["tipo"]:
                    raise ValueError(f"{nombre}: se esperaba {variable['tipo']} y se recibió {tipo.name}")
                nodos.append(nodo)
                nombres[nodo.nodeid] = nombre

            metodos = {}
            for nombre in servidor.get("metodos", []):
                nodo = await buscar_hijo(objeto, indice, nombre, opcional=True)
                if nodo is not None and await nodo.read_node_class() == ua.NodeClass.Method:
                    metodos[nombre] = nodo
                else:
                    LOG.warning("[MODELO][%s] Método no disponible: %s", servidor["nombre"], nombre)

            self.datos[id_].clear()
            for nodo in nodos:
                dato = await nodo.read_data_value(raise_on_bad_status=False)
                self.recibir(servidor, nombres[nodo.nodeid], dato, "inicial")

            sesion = {"objeto": objeto, "metodos": metodos, "fallo": False, "lista": False,
                      "token": object(), "inicio": monotonic()}
            parametros = ua.CreateSubscriptionParameters(
                RequestedPublishingInterval=PUBLICACION_MS,
                RequestedLifetimeCount=80, RequestedMaxKeepAliveCount=8, PublishingEnabled=True
            )
            handler = Notificaciones(self, servidor, sesion, nombres)
            async with await cliente.create_subscription(parametros, handler) as suscripcion:
                sesion["suscripcion"] = suscripcion
                self.sesiones[id_] = sesion
                try:
                    handles = await suscripcion.subscribe_data_change(nodos, queuesize=10)
                    for handle in handles:
                        if isinstance(handle, ua.StatusCode):
                            handle.check()
                    sesion["lista"] = True
                    self.cambio.set()
                    LOG.info("[COMUNICACIÓN][%s] Conectado a %s (ns=%d, %d variables)",
                             servidor["nombre"], servidor["endpoint"], indice, len(nodos))
                    while self.sesion_vigente(id_):
                        await asyncio.sleep(1)
                        await cliente.check_connection()
                    raise ConnectionError("suscripción sin publicaciones vigentes")
                finally:
                    self.sesiones.pop(id_, None)
                    self.cambio.set()

    async def monitorizar(self, servidor):
        while True:
            try:
                await self.escuchar(servidor)
            except ERRORES_OPC as error:
                LOG.warning("[COMUNICACIÓN][%s] %s: %s. Reintento en %s s",
                            servidor["nombre"], type(error).__name__, str(error) or "sin respuesta",
                            self.config["reintento_s"])
            await asyncio.sleep(self.config["reintento_s"])

    def informar_coordinacion(self, estado):
        if self.coordinacion != estado:
            self.coordinacion = estado
            LOG.info("[COORDINACIÓN] %s", estado)

    async def coordinar(self):
        anterior = None
        ultimo = 0.0
        while True:
            self.cambio.clear()
            puerta = self.valor("acceso", "DoorOpen")
            compresor = self.valor("refrigeracion", "CompressorOn")
            ambiental = self.sesion_vigente("ambiental")
            if ambiental is None or puerta is None or compresor is None:
                anterior = None
                self.informar_coordinacion("en espera de sesiones y estados válidos")
            elif "UpdateProcessState" not in ambiental["metodos"]:
                anterior = None
                self.informar_coordinacion("UpdateProcessState no publicado")
            else:
                envio = (puerta, compresor, *(self.sesiones[id_]["token"]
                         for id_ in ("ambiental", "acceso", "refrigeracion")))
                if envio != anterior or monotonic() - ultimo >= self.config["actualizacion_s"]:
                    cambio = envio != anterior
                    anterior, ultimo = envio, monotonic()
                    try:
                        await ambiental["objeto"].call_method(ambiental["metodos"]["UpdateProcessState"],
                                                               ua.Variant(puerta, ua.VariantType.Boolean),
                                                               ua.Variant(compresor, ua.VariantType.Boolean))
                        self.informar_coordinacion("estados entregados al ambiental")
                        if cambio:
                            LOG.info("[COORDINACIÓN] DoorOpen=%s, CompressorOn=%s", puerta, compresor)
                    except ERRORES_OPC as error:
                        self.informar_coordinacion(f"envío fallido: {type(error).__name__} {error}".rstrip())
            try:
                await asyncio.wait_for(self.cambio.wait(), timeout=0.25)
            except TimeoutError:
                pass

    async def llamar(self, id_, metodo, *argumentos):
        sesion = self.sesion_vigente(id_)
        if sesion is None:
            raise ValueError(f"{id_}: servidor sin conexión vigente")
        if metodo not in sesion["metodos"]:
            raise ValueError(f"{id_}: método {metodo} no publicado")
        # No se reenvía automáticamente una orden manual cuyo resultado sea incierto.
        return await sesion["objeto"].call_method(sesion["metodos"][metodo], *argumentos)

    def mostrar_estado(self):
        datos = self.instantanea()
        conexiones = [s["nombre"] + (" OK" if s["conectado"] else " sin datos")
                      for s in datos["servidores"].values()]
        principales = (
            ("ambiental", "TemperatureC", "T ambiente"), ("ambiental", "HumidityPct", "HR"),
            ("acceso", "DoorOpen", "Puerta"), ("refrigeracion", "CompressorOn", "Compresor"),
            ("refrigeracion", "TemperatureC", "T compresor"), ("refrigeracion", "PowerConsumptionKW", "Potencia"),
            ("refrigeracion", "EnergyConsumptionKWh", "Energía"), ("ambiental", "ProcessStateValid", "Estado ambiental válido"),
            ("refrigeracion", "CommunicationError", "Fallo enlace Vicent/Alex"),
        )
        lecturas = []
        for id_, nombre, etiqueta in principales:
            dato = datos["servidores"].get(id_, {}).get("variables", {}).get(nombre, {})
            valor = dato.get("valor")
            texto = "—" if valor is None else f"{valor} {dato.get('unidad', '')}".strip()
            lecturas.append(f"{etiqueta}={texto}")
        activas = [f"{s['nombre']}/{nombre}" for id_, s in self.servidores.items()
                   for nombre, v in s["variables"].items() if v.get("alarma") and self.valor(id_, nombre) is True]
        LOG.info("[ESTADO] %s | %s | alarmas activas: %s | %s", ", ".join(conexiones),
                 " · ".join(lecturas), ", ".join(activas) or "ninguna recibida", datos["coordinacion"])

    async def resumen_periodico(self):
        while True:
            await asyncio.sleep(5)
            self.mostrar_estado()


async def terminal(central):
    cola = asyncio.Queue()
    bucle = asyncio.get_running_loop()

    def leer():
        # El hilo es daemon para que Ctrl+C pueda cerrar aunque input esté esperando.
        try:
            while True:
                orden = input()
                bucle.call_soon_threadsafe(cola.put_nowait, orden)
                if orden.strip().lower() == "salir":
                    break
        except (EOFError, RuntimeError):
            pass

    Thread(target=leer, daemon=True).start()
    ayuda = "estado, abrir, cerrar, automatico, manual, encender, apagar, cargar N, descargar N, salir"
    LOG.info("Órdenes: %s", ayuda)
    while True:
        partes = (await cola.get()).strip().lower().split()
        if not partes:
            continue
        orden = partes[0].replace("á", "a")
        if orden == "salir":
            return
        if orden == "estado":
            central.mostrar_estado()
            continue
        if orden not in ORDENES:
            LOG.info("Órdenes: %s", ayuda)
            continue
        try:
            argumentos = []
            if orden in ("cargar", "descargar"):
                if len(partes) != 2 or not 0 < int(partes[1]) < 2**63:
                    raise ValueError("indica una cantidad positiva Int64")
                argumentos.append(ua.Variant(int(partes[1]), ua.VariantType.Int64))
            elif len(partes) != 1:
                raise ValueError("esta orden no acepta argumentos")
            await central.llamar(*ORDENES[orden], *argumentos)
            LOG.info("[ORDEN] %s aceptada", orden)
        except ERRORES_OPC as error:
            LOG.warning("[ORDEN] %s: %s", orden, error)


async def ejecutar(central, con_terminal=True):
    tareas = [asyncio.create_task(central.monitorizar(s)) for s in central.servidores.values()]
    tareas += [asyncio.create_task(central.coordinar()), asyncio.create_task(central.resumen_periodico())]
    if con_terminal:
        tareas.append(asyncio.create_task(terminal(central)))
    try:
        terminadas, _ = await asyncio.wait(tareas, return_when=asyncio.FIRST_COMPLETED)
        for tarea in terminadas:
            tarea.result()
    finally:
        for tarea in tareas:
            tarea.cancel()
        await asyncio.gather(*tareas, return_exceptions=True)


def main():
    parser = argparse.ArgumentParser(description="Cliente central OPC UA de FROST-CTRL")
    parser.add_argument("--config", type=Path, default=CONFIG_PREDETERMINADA)
    parser.add_argument("--detalle", action="store_true", help="muestra cada lectura inicial y por suscripción")
    parser.add_argument("--sin-terminal", action="store_true", help="solo monitorización y coordinación")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("asyncua").setLevel(logging.WARNING)
    try:
        config = cargar_configuracion(args.config)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(f"Configuración inválida ({args.config}): {error}")

    def mostrar_lectura(servidor, variable, valor, unidad, origen):
        LOG.info("[%s] %s = %s %s (%s)", servidor, variable, valor, unidad, origen)

    try:
        asyncio.run(ejecutar(ClienteCentral(config, mostrar_lectura if args.detalle else None), not args.sin_terminal))
    except KeyboardInterrupt:
        pass
    LOG.info("Cliente detenido")


if __name__ == "__main__":
    main()
