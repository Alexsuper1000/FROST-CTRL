import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from time import monotonic

from asyncua import Server, ua
from asyncua.server.history_sql import HistorySQLite

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modelos_senales import SENALES, cargar_senales, copiar_senal, metadatos


ENDPOINT = "opc.tcp://localhost:4844/frostctrl/middleware/"
URI = "urn:frost-ctrl:middleware"
VALORES_INICIALES = {"Boolean": False, "Double": 0.0, "Int64": 0}

# Los nodos históricos conservan su identificador al reiniciar.
HISTORICOS = {
    ("ambiental", "TemperatureC"): 101,
    ("ambiental", "HumidityPct"): 102,
    ("refrigeracion", "TemperatureC"): 103,
    ("acceso", "DoorOpen"): 104,
}


class HistorialSQLite(HistorySQLite):
    def __init__(self, ruta, fuentes_eventos):
        super().__init__(str(ruta))
        self.fuentes_eventos = {objeto.nodeid for objeto in fuentes_eventos}

    def _get_table_name(self, node_id):
        # Los eventos conservan su origen real y se consultan juntos desde Server.
        if node_id in self.fuentes_eventos:
            node_id = ua.NodeId(ua.ObjectIds.Server)
        if isinstance(node_id.Identifier, str):
            # SQLite en asyncua no admite las comillas del identificador textual.
            return f"{node_id.NamespaceIndex}_s_{node_id.Identifier.encode().hex()}"
        return super()._get_table_name(node_id)


def reenviar_metodo(central, id_, nombre):
    async def llamar(parent, *argumentos):
        try:
            await central.llamar(id_, nombre, *argumentos)
        except ConnectionError:
            return ua.StatusCode(ua.StatusCodes.BadNoCommunication)
        except ua.UaStatusCodeError as error:
            return ua.StatusCode(error.code)
        return []

    return llamar


async def publicar_eventos(central, generador, objetos):
    while True:
        id_, evento = await central.eventos.get()
        generador.event.SourceNode = objetos[id_].nodeid
        generador.event.SourceName = central.servidores[id_]["nombre"]
        generador.event.Severity = evento.Severity
        await generador.trigger(time_attr=evento.Time, message=evento.Message.Text)
        print(f"[EVENTO] {generador.event.SourceName}: {evento.Message.Text}", flush=True)


async def publicar_datos(central, nodos, conexiones, alerta, reloj):
    anteriores = {}
    inicio = monotonic()
    hora_inicial = datetime.now(timezone.utc).replace(hour=8, minute=0, second=0, microsecond=0)
    while True:
        estado = central.instantanea()["servidores"]
        alarmas = []
        for id_, servidor in estado.items():
            conectado = servidor["conectado"]
            if anteriores.get(id_) != conectado:
                await conexiones[id_].write_value(conectado)
                anteriores[id_] = conectado
            for nombre, dato in servidor["variables"].items():
                clave = (id_, nombre)
                valor = dato["valor"]
                if central.servidores[id_]["variables"][nombre].get("alarma"):
                    alarmas.append(valor)
                if clave in anteriores and anteriores[clave] == dato:
                    continue

                nodo, tipo = nodos[clave]
                if valor is None:
                    calidad = getattr(ua.StatusCodes, dato["calidad"], ua.StatusCodes.BadNoCommunication)
                    await nodo.write_value(ua.DataValue(StatusCode=ua.StatusCode(calidad)))
                else:
                    await nodo.write_value(valor, tipo)
                anteriores[clave] = dato

        if True in alarmas or (alarmas and None not in alarmas):
            estado_alerta = True in alarmas
        else:
            estado_alerta = None
        if "alerta" not in anteriores or anteriores["alerta"] != estado_alerta:
            if estado_alerta is None:
                await alerta.write_value(ua.DataValue(StatusCode=ua.StatusCode(ua.StatusCodes.BadNoCommunication)))
            else:
                await alerta.write_value(estado_alerta)
            anteriores["alerta"] = estado_alerta

        await reloj.write_value(hora_inicial + timedelta(seconds=int(monotonic() - inicio)))
        await asyncio.sleep(0.5)


async def servir(central, historial, ordenes):
    servidor = Server()
    await servidor.init()
    servidor.set_endpoint(ENDPOINT)
    servidor.set_server_name("FROST-CTRL - Middleware")
    await servidor.set_application_uri("urn:frost-ctrl:aplicacion:middleware")
    indice = await servidor.register_namespace(URI)
    await cargar_senales(servidor)

    camara = await servidor.nodes.objects.add_object(ua.NodeId("FrostCtrl", indice), f"{indice}:FrostCtrl")
    alerta = await camara.add_variable(ua.NodeId(100, indice), f"{indice}:AlertaGlobal", False)
    reloj = await camara.add_variable(ua.NodeId("HoraSimulada", indice), f"{indice}:HoraSimulada", datetime.now(timezone.utc))
    historizados = [alerta]
    nodos, conexiones, objetos = {}, {}, {}
    for id_, origen in central.servidores.items():
        objeto = await camara.add_object(ua.NodeId(id_, indice), f"{indice}:{origen['objeto']}")
        objetos[id_] = objeto
        conexiones[id_] = await objeto.add_variable(ua.NodeId(f"{id_}.Conectado", indice), f"{indice}:Conectado", False)
        for nombre, datos in origen["variables"].items():
            clave = (id_, nombre)
            identificador = HISTORICOS.get(clave, f"{id_}.{nombre}")
            tipo = getattr(ua.VariantType, datos["tipo"])
            nodeid = ua.NodeId(identificador, indice)
            inicial = VALORES_INICIALES[tipo.name]
            if nombre in SENALES:
                nodo = await copiar_senal(servidor, objeto, nodeid, nombre, inicial, metadatos(id_, nombre))
            else:
                nodo = await objeto.add_variable(nodeid, f"{indice}:{nombre}", inicial, tipo)
            nodos[clave] = nodo, tipo
            historizados.append(nodo)

    for orden, (id_, nombre) in ordenes.items():
        if id_ in objetos:
            argumentos = [ua.VariantType.Int64] if orden in ("cargar", "descargar") else []
            await objetos[id_].add_method(indice, nombre, reenviar_metodo(central, id_, nombre), argumentos, [])

    for nodo in historizados:
        await nodo.write_value(ua.DataValue(StatusCode=ua.StatusCode(ua.StatusCodes.BadNoCommunication)))
    generador = await servidor.get_event_generator(ua.ObjectIds.BaseEventType)
    almacenamiento = HistorialSQLite(historial, objetos.values())
    await almacenamiento.init()
    servidor.iserver.history_manager.set_storage(almacenamiento)
    async with servidor:
        await servidor.historize_node_data_change(historizados)
        await servidor.historize_node_event(servidor.nodes.server, period=None)
        print(f"Middleware: {ENDPOINT}", flush=True)
        async with asyncio.TaskGroup() as tareas:
            tareas.create_task(publicar_datos(central, nodos, conexiones, alerta, reloj))
            tareas.create_task(publicar_eventos(central, generador, objetos))
