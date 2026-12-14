import asyncio
from pathlib import Path
import sys
from time import monotonic

from asyncua import Server, ua, uamethod


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modelos_senales import PADIM, cargar_senales, nodo_senal

async def main():
    servidor = Server()
    await servidor.init()
    servidor.set_endpoint("opc.tcp://localhost:4843/frostctrl/acceso/")
    servidor.set_server_name("FROST-CTRL - Servidor de Acceso")
    await servidor.set_application_uri("urn:frost-ctrl:aplicacion:acceso")

    indice = await servidor.register_namespace("urn:frost-ctrl:servidor-acceso")
    await cargar_senales(servidor, analogicas=False)
    padim = await servidor.get_namespace_index(PADIM)
    await servidor.import_xml(Path(__file__).with_name("ServidorAcceso.NodeSet2.xml"))
    acceso = await servidor.nodes.objects.get_child(f"{indice}:Acceso")
    puerta = await nodo_senal(acceso, indice, padim, "DoorOpen")
    mercancia = await acceso.get_child(f"{indice}:ProductQuantity")
    tiempo = await acceso.get_child(f"{indice}:DoorOpenTime")
    alarma = await acceso.get_child(f"{indice}:DoorOpenAlarm")
    evento = await servidor.get_event_generator(ua.ObjectIds.BaseEventType, acceso)

    inicio_apertura = None
    alarma_activa = False

    async def actualizar_alarma(activa):
        nonlocal alarma_activa
        if activa == alarma_activa:
            return

        alarma_activa = activa
        await alarma.write_value(activa)
        evento.event.Severity = 500 if activa else 100
        await evento.trigger(message="Puerta abierta demasiado tiempo" if activa else "Alarma de puerta rearmada")

    @uamethod
    async def abrir_puerta(parent):
        nonlocal inicio_apertura
        if inicio_apertura is None:
            inicio_apertura = monotonic()
            await puerta.write_value(True)

    @uamethod
    async def cerrar_puerta(parent):
        nonlocal inicio_apertura
        inicio_apertura = None
        await puerta.write_value(False)
        await tiempo.write_value(0.0)
        await actualizar_alarma(False)

    @uamethod
    async def cargar_mercancia(parent, cantidad):
        total = await mercancia.read_value() + cantidad
        if cantidad <= 0 or total >= 2**63:
            return ua.StatusCode(ua.StatusCodes.BadOutOfRange)
        await mercancia.write_value(total)

    @uamethod
    async def descargar_mercancia(parent, cantidad):
        disponible = await mercancia.read_value()
        if not 0 < cantidad <= disponible:
            return ua.StatusCode(ua.StatusCodes.BadOutOfRange)
        await mercancia.write_value(disponible - cantidad)

    for nombre, funcion in {
        "AbrirPuerta": abrir_puerta,
        "CerrarPuerta": cerrar_puerta,
        "CargarMercancia": cargar_mercancia,
        "DescargarMercancia": descargar_mercancia,
    }.items():
        metodo = await acceso.get_child(f"{indice}:{nombre}")
        servidor.link_method(metodo, funcion)
        for atributo in (ua.AttributeIds.Executable, ua.AttributeIds.UserExecutable):
            await metodo.write_attribute(atributo, ua.DataValue(ua.Variant(True)))

    async with servidor:
        print("Servidor de acceso iniciado. Pulsa Ctrl+C para detenerlo.")
        while True:
            if inicio_apertura is not None:
                segundos = round(monotonic() - inicio_apertura, 1)
                await tiempo.write_value(segundos)
                await actualizar_alarma(segundos >= 30)
            await asyncio.sleep(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nServidor detenido.")
