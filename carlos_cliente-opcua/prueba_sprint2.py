"""Prueba integral de las copias oficiales. No ejecutar contra servidores del equipo."""
import argparse
import asyncio
from contextlib import suppress
from datetime import datetime
import logging
from pathlib import Path
import shutil
import socket
import sys
import tempfile
from time import monotonic

from asyncua import Client, ua
from cliente_opcua import ClienteCentral, cargar_configuracion, ejecutar

BASE = Path(__file__).resolve().parent
CARPETA_PRUEBAS = BASE / ".pruebas-sprint2"
MODELOS_REFRIGERACION = ("Opc.Ua.Di.NodeSet2.xml", "Opc.Ua.IA.NodeSet2.xml", "Opc.Ua.Machinery.NodeSet2.xml")
# Envía al programa original la misma interrupción que Ctrl+C, sin requerir una consola.
LANZADOR = """
import _thread
import runpy
import sys
from threading import Thread

def esperar_cierre():
    if sys.stdin.readline().strip() == "salir":
        _thread.interrupt_main()

Thread(target=esperar_cierre, daemon=True).start()
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
GUIONES = {
    "ambiental": ("servidor-ambiental", "servidor_ambiental.py"),
    "acceso": ("servidor-acceso", "servidor_acceso.py"),
    "refrigeracion": ("Servidor-refrigeración", "servidor_refrigeracion.py"),
}


async def esperar(condicion, segundos=22):
    limite = monotonic() + segundos
    while not (resultado := condicion()):
        if monotonic() >= limite:
            raise AssertionError("Condición no alcanzada: " + str(condicion))
        await asyncio.sleep(0.2)
    return resultado


async def detener(proceso):
    if proceso.returncode is None:
        proceso.terminate()
    await proceso.wait()


def registro(texto):
    print(f"{datetime.now().astimezone().isoformat(timespec='seconds')} | {texto}", flush=True)


async def metadatos(central):
    # Leer en el servidor las firmas de los métodos, unidades y los namespaces publicados.
    for id_, cfg in central.servidores.items():
        async with Client(cfg["endpoint"], timeout=4) as cliente:
            uris = await cliente.get_namespace_array()
            ns = uris.index(cfg["namespace_uri"])
            padre = await cliente.nodes.objects.get_child(f"{ns}:{cfg['objeto']}")
            registro(f"{id_}: ns={ns}, objeto={padre.nodeid}, namespaces={uris}")
            for nombre in cfg["variables"]:
                nodo = await padre.get_child(f"{ns}:{nombre}")
                dato = await nodo.read_data_value()
                unidad = None
                for prop in await nodo.get_properties():
                    if (await prop.read_browse_name()).Name == "EngineeringUnits":
                        unidad = (await prop.read_value()).DisplayName.Text
                registro(f"  {nombre} {nodo.nodeid} {dato.Value.VariantType.name} "
                         f"{dato.StatusCode.name} {dato.Value.Value!r} unidad={unidad}")
            for nombre in cfg["metodos"]:
                nodo = await padre.get_child(f"{ns}:{nombre}")
                argumentos = {}
                for prop in await nodo.get_properties():
                    clase = (await prop.read_browse_name()).Name
                    argumentos[clase] = [(a.Name, str(a.DataType), a.ValueRank) for a in await prop.read_value()]
                registro(f"  Método {nombre} {nodo.nodeid}: {argumentos}")
            if id_ == "ambiental":
                di = uris.index("http://opcfoundation.org/UA/DI/")
                sensor = await cliente.get_node(ua.NodeId(5001, di)).get_child(f"{ns}:EnvironmentalSensor")
                for nombre in ("TemperatureC", "HumidityPct"):
                    assert (await sensor.get_child(f"{ns}:{nombre}")).nodeid == (await padre.get_child(f"{ns}:{nombre}")).nodeid
                registro("DI: EnvironmentalSensor referencia los mismos NodeIds de temperatura y humedad")
            elif id_ == "refrigeracion":
                di = uris.index("http://opcfoundation.org/UA/DI/")
                ia = uris.index("http://opcfoundation.org/UA/IA/")
                machinery = uris.index("http://opcfoundation.org/UA/Machinery/")
                identificacion = await padre.get_child(f"{di}:Identification")
                assert await identificacion.read_type_definition() == ua.NodeId(1005, machinery)
                registro(f"DI={di}, IA={ia}, Machinery={machinery}: Identification con tipo oficial i=1005")


def preparar_copias(servidores, modelos):
    CARPETA_PRUEBAS.mkdir(exist_ok=True)
    carpeta = Path(tempfile.mkdtemp(prefix="integracion-", dir=CARPETA_PRUEBAS))
    for servidor, (nombre, guion) in GUIONES.items():
        destino = carpeta / nombre
        destino.mkdir()
        shutil.copy2(servidores / nombre / guion, destino)
        if servidor == "ambiental":
            shutil.copy2(servidores / nombre / "Opc.Ua.Di.NodeSet2.xml", destino)
        if servidor == "refrigeracion":
            shutil.copy2(servidores / nombre / "ServidorRefrigeracion.NodeSet2.xml", destino)
            for modelo in MODELOS_REFRIGERACION:
                shutil.copy2(modelos / modelo, destino)
    return carpeta


async def prueba(servidores, modelos):
    for port in (4841, 4842, 4843):
        with socket.socket() as sock:
            sock.settimeout(0.4)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise RuntimeError(f"El puerto {port} está ocupado. No se toca el servidor existente.")

    config = cargar_configuracion(BASE / "config.json")
    config["reintento_s"] = 2
    origenes, estados = set(), []

    def recibir(servidor, nombre, valor, unidad, origen):
        origenes.add((servidor, origen))
        if servidor == "Ambiental" and nombre == "ProcessStateValid":
            estados.append(valor)

    central = ClienteCentral(config, recibir)
    procesos = {}
    carpeta_logs = preparar_copias(servidores, modelos)
    registro("Procesos y archivos de prueba en " + str(carpeta_logs.relative_to(BASE)))

    async def iniciar(id_, sufijo="", *argumentos):
        carpeta, guion = GUIONES[id_]
        ruta = carpeta_logs / carpeta
        log = carpeta_logs / (id_ + sufijo + ".log")
        with log.open("wb") as archivo:
            procesos[id_] = await asyncio.create_subprocess_exec(
                sys.executable, "-B", "-X", "utf8", "-u", "-c", LANZADOR, str(ruta / guion), *argumentos,
                cwd=ruta, stdin=asyncio.subprocess.PIPE, stdout=archivo, stderr=asyncio.subprocess.STDOUT
            )

    async def cerrar_servidor(id_, sufijo):
        proceso = procesos[id_]
        proceso.stdin.write(b"salir\n")
        await proceso.stdin.drain()
        assert await asyncio.wait_for(proceso.wait(), 12) == 0
        log = (carpeta_logs / (id_ + sufijo + ".log")).read_text(encoding="utf-8")
        assert "Servidor detenido" in log
        registro(f"OK cierre ordenado de {id_}")

    def valor(id_, nombre):
        return central.valor(id_, nombre)

    def entregas():
        return (carpeta_logs / "ambiental.log").read_text(encoding="utf-8").count("Estado recibido:")

    tarea = None
    try:
        for id_ in GUIONES:
            await iniciar(id_)
        tarea = asyncio.create_task(ejecutar(central, con_terminal=False))
        await esperar(lambda: all(central.sesion_vigente(id_) for id_ in GUIONES), 35)
        await esperar(lambda: len(origenes) == 6)
        instantanea = central.instantanea()
        assert sum(len(s["variables"]) for s in instantanea["servidores"].values()) == 22
        registro("OK 3 sesiones, 22 señales, lecturas iniciales y notificaciones de los tres servidores")
        await metadatos(central)
        await esperar(lambda: valor("ambiental", "ProcessStateValid") is True
                      and valor("refrigeracion", "CommunicationError") is False)
        inicio_vigente, marca = monotonic(), len(estados)
        await esperar(lambda: valor("ambiental", "TemperatureC") == valor("refrigeracion", "AmbientTemperatureC"))
        registro("OK eco de temperatura ambiental en Vicent por su enlace directo")

        await central.llamar("refrigeracion", "EnableManual")
        await esperar(lambda: valor("refrigeracion", "AutomaticMode") is False)
        await central.llamar("refrigeracion", "StartCompressor")
        await esperar(lambda: valor("ambiental", "ReceivedCompressorOn") is True)
        await central.llamar("refrigeracion", "StopCompressor")
        await esperar(lambda: valor("ambiental", "ReceivedCompressorOn") is False)
        await central.llamar("refrigeracion", "EnableAutomatic")
        await esperar(lambda: valor("refrigeracion", "AutomaticMode") is True)
        await central.llamar("acceso", "CargarMercancia", ua.Variant(3, ua.VariantType.Int64))
        await esperar(lambda: valor("acceso", "ProductQuantity") == 3)
        await central.llamar("acceso", "DescargarMercancia", ua.Variant(2, ua.VariantType.Int64))
        await esperar(lambda: valor("acceso", "ProductQuantity") == 1)
        registro("OK modo manual/automático, encendido/apagado y mercancía 0 → 3 → 1")

        anterior = valor("ambiental", "TemperatureC")
        await central.llamar("acceso", "AbrirPuerta")
        await esperar(lambda: valor("ambiental", "ReceivedDoorOpen") is True)
        await esperar(lambda: valor("ambiental", "TemperatureC") > anterior)
        await esperar(lambda: valor("ambiental", "HighTemperatureAlarm") is True)
        await esperar(lambda: valor("refrigeracion", "AutomaticMode") is True
                      and valor("refrigeracion", "CompressorOn") is True
                      and valor("ambiental", "ReceivedCompressorOn") is True)
        registro(f"OK puerta transmitida, calentamiento {anterior} → {valor('ambiental','TemperatureC')} °C, "
                 "alarma ambiental y arranque automático recibido por Alex")
        await esperar(lambda: valor("acceso", "DoorOpenAlarm") is True, 38)
        caliente = valor("ambiental", "TemperatureC")
        await central.llamar("acceso", "CerrarPuerta")
        await esperar(lambda: valor("ambiental", "ReceivedDoorOpen") is False
                      and valor("acceso", "DoorOpenAlarm") is False)
        await esperar(lambda: valor("ambiental", "TemperatureC") < caliente)
        await esperar(lambda: valor("ambiental", "HighTemperatureAlarm") is False, 32)
        assert valor("refrigeracion", "EnergyConsumptionKWh") > 0
        registro(f"OK cierre, rearme de alarma de puerta, enfriamiento {caliente} → "
                 f"{valor('ambiental','TemperatureC')} °C y recuperación de alarma ambiental")
        while monotonic() - inicio_vigente < 65:
            assert valor("ambiental", "ProcessStateValid") is True
            await asyncio.sleep(0.25)
        assert valor("ambiental", "ProcessStateValid") is True and False not in estados[marca:]
        registro(f"OK ProcessStateValid continuo durante {monotonic() - inicio_vigente:.1f} s, {entregas()} envíos observados")

        await detener(procesos["acceso"])
        await esperar(lambda: central.sesion_vigente("acceso") is None)
        assert valor("acceso", "DoorOpen") is None
        assert central.sesion_vigente("ambiental") and central.sesion_vigente("refrigeracion")
        cuenta = entregas()
        await asyncio.sleep(6)
        assert entregas() == cuenta
        registro("OK acceso caído, estados desconocidos, dos sesiones operativas y sin reenvíos obsoletos")

        # El argumento oficial permite probar una alarma térmica real de forma reproducible.
        await detener(procesos["refrigeracion"])
        await esperar(lambda: central.sesion_vigente("refrigeracion") is None)
        await iniciar("refrigeracion", "-caliente", "--temperatura-inicial", "75")
        await esperar(lambda: valor("refrigeracion", "OverheatingAlarm") is True, 35)
        try:
            await central.llamar("refrigeracion", "StartCompressor")
        except ua.UaStatusCodeError as error:
            assert error.code == ua.StatusCodes.BadInvalidState
        else:
            raise AssertionError("Vicent no rechazó un encendido con sobrecalentamiento")
        await esperar(lambda: valor("refrigeracion", "OverheatingAlarm") is False, 30)
        registro("OK reconexión de refrigeración, alarma térmica, rechazo de arranque y rearme")

        await esperar(lambda: valor("ambiental", "ProcessStateValid") is False, 65)
        assert entregas() == cuenta
        ecos = central.instantanea()["servidores"]["ambiental"]["variables"]
        assert ecos["ReceivedDoorOpen"]["valor"] is None and ecos["ReceivedCompressorOn"]["valor"] is None
        registro("OK caducidad ambiental real sin estados de acceso y ecos marcados como no vigentes")
        await iniciar("acceso", "-reinicio")
        await esperar(lambda: valor("acceso", "DoorOpen") is False)
        await esperar(lambda: valor("ambiental", "ProcessStateValid") is True)
        await central.llamar("acceso", "AbrirPuerta")
        await esperar(lambda: valor("acceso", "DoorOpen") is True
                      and valor("ambiental", "ReceivedDoorOpen") is True)
        await central.llamar("acceso", "CerrarPuerta")
        await esperar(lambda: valor("ambiental", "ReceivedDoorOpen") is False)
        registro("OK reconexión del acceso, nueva suscripción y coordinación recuperada")

        await detener(procesos["ambiental"])
        await esperar(lambda: central.sesion_vigente("ambiental") is None)
        assert valor("ambiental", "TemperatureC") is None
        await esperar(lambda: valor("refrigeracion", "CommunicationError") is True
                      and central.sesion_vigente("acceso") is not None)
        await iniciar("ambiental", "-reinicio")
        await esperar(lambda: valor("ambiental", "ProcessStateValid") is True
                      and valor("refrigeracion", "CommunicationError") is False, 32)
        registro("OK caída de Ambiental, continuidad de los otros dos y recuperación de suscripción y enlace directo")
        tarea.cancel()
        with suppress(asyncio.CancelledError):
            await tarea
        assert not central.sesiones
        tarea = None

        cli = await asyncio.create_subprocess_exec(
            sys.executable, "-B", "-X", "utf8", "cliente_opcua.py", cwd=BASE,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        async def leer_hasta(texto):
            async with asyncio.timeout(16):
                while linea := await cli.stdout.readline():
                    if texto in linea:
                        return
                raise AssertionError(f"El cliente cerró antes de mostrar {texto!r}")

        try:
            for _ in range(3):
                await leer_hasta(b" Conectado a ")
            for orden, resultado in ((b"estado", b"[ESTADO]"), (b"abrir", b"[ORDEN] abrir aceptada"),
                                     (b"cerrar", b"[ORDEN] cerrar aceptada"), (b"salir", b"Cliente detenido")):
                cli.stdin.write(orden + b"\n")
                await cli.stdin.drain()
                await leer_hasta(resultado)
            assert await asyncio.wait_for(cli.wait(), 10) == 0
            registro("OK teclado, mandos abrir/cerrar y cierre limpio de las sesiones por terminal")
        finally:
            await detener(cli)
        await asyncio.gather(cerrar_servidor("ambiental", "-reinicio"),
                             cerrar_servidor("acceso", "-reinicio"),
                             cerrar_servidor("refrigeracion", "-caliente"))
    finally:
        if tarea is not None:
            tarea.cancel()
            await asyncio.gather(tarea, return_exceptions=True)
        await asyncio.gather(*(detener(p) for p in procesos.values()))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("asyncua").setLevel(logging.ERROR)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--servidores", type=Path, default=BASE.parent, help="raíz con las tres carpetas oficiales")
    parser.add_argument("--modelos-refrigeracion", type=Path, help="carpeta con DI, IA y Machinery oficiales")
    args = parser.parse_args()
    servidores = args.servidores.resolve()
    modelos = args.modelos_refrigeracion or servidores / GUIONES["refrigeracion"][0]
    asyncio.run(prueba(servidores, modelos.resolve()))
