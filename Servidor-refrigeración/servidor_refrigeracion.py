import argparse
import asyncio
import math
import random
from pathlib import Path
import sys
from time import monotonic

from asyncua import Client, Server, ua, uamethod


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modelos_senales import PADIM, cargar_senales, nodo_senal

CARPETA = Path(__file__).resolve().parent
ENDPOINT = "opc.tcp://localhost:4842/frostctrl/refrigeracion/"
AMBIENTAL = "opc.tcp://localhost:4841/frostctrl/ambiental/"
URI = "urn:frost-ctrl:servidor-refrigeracion"
MODELOS = ("Opc.Ua.Di.NodeSet2.xml", "Opc.Ua.IA.NodeSet2.xml",
           "Opc.Ua.Machinery.NodeSet2.xml")
ENCENDIDO_C, APAGADO_C = 6.0, 3.0
ALARMA_C, REARME_C = 70.0, 60.0
PERIODO = 2


async def cargar_modelos(servidor):
    # Primero van los modelos oficiales. El modelo del compresor los usa.
    for archivo in MODELOS:
        await servidor.import_xml(str(CARPETA / "CompanionSpecs" / archivo), strict_mode=True)
    await cargar_senales(servidor)
    await servidor.import_xml(str(CARPETA / "ServidorRefrigeracion.NodeSet2.xml"), strict_mode=True)


async def main(temperatura):
    servidor = Server()
    await servidor.init()
    servidor.set_endpoint(ENDPOINT)
    servidor.set_server_name("FROST-CTRL - Refrigeración")
    await servidor.set_application_uri("urn:frost-ctrl:aplicacion:refrigeracion")
    servidor.set_security_policy([ua.SecurityPolicyType.NoSecurity])
    indice = await servidor.register_namespace(URI)
    await cargar_modelos(servidor)
    padim = await servidor.get_namespace_index(PADIM)
    compresor = await servidor.nodes.objects.get_child(f"{indice}:Compresor")
    evento = await servidor.get_event_generator(ua.ObjectIds.BaseEventType, compresor)

    ambiente = 0.0
    sin_ambiente = True
    automatico = True
    encendido = False
    pedido_manual = False
    demanda = False
    alarma = temperatura >= ALARMA_C
    potencia = 0.0
    energia = 0.0

    @uamethod
    async def encender(parent):
        nonlocal automatico, pedido_manual
        if alarma:
            return ua.StatusCode(ua.StatusCodes.BadInvalidState)
        automatico, pedido_manual = False, True

    @uamethod
    async def apagar(parent):
        nonlocal automatico, pedido_manual
        automatico, pedido_manual = False, False

    @uamethod
    async def modo_automatico(parent):
        nonlocal automatico, demanda
        automatico, demanda = True, encendido

    @uamethod
    async def modo_manual(parent):
        nonlocal automatico, pedido_manual
        automatico, pedido_manual = False, encendido

    for nombre, funcion in {
        "StartCompressor": encender, "StopCompressor": apagar,
        "EnableAutomatic": modo_automatico, "EnableManual": modo_manual,
    }.items():
        metodo = await compresor.get_child(f"{indice}:{nombre}")
        servidor.link_method(metodo, funcion)
        for atributo in (ua.AttributeIds.Executable, ua.AttributeIds.UserExecutable):
            await metodo.write_attribute(atributo, ua.DataValue(ua.Variant(True)))

    async def leer_ambiente():
        nonlocal ambiente, sin_ambiente
        while True:
            try:
                async with Client(AMBIENTAL, timeout=3) as cliente:
                    ns = await cliente.get_namespace_index("urn:frost-ctrl:servidor-ambiental")
                    fuente = await cliente.nodes.objects.get_child(f"{ns}:Ambiente")
                    ns_padim = await cliente.get_namespace_index(PADIM)
                    nodo = await nodo_senal(fuente, ns, ns_padim, "TemperatureC")
                    while True:
                        valor = await nodo.read_value()
                        if type(valor) is not float or not math.isfinite(valor):
                            raise ValueError("Temperatura ambiental inválida")
                        ambiente, sin_ambiente = valor, False
                        await asyncio.sleep(PERIODO)
            except (OSError, ua.UaError, ValueError):
                sin_ambiente = True
                await asyncio.sleep(3)

    nombres = ("CompressorOn", "TemperatureC", "PowerConsumptionKW", "AutomaticMode",
               "AmbientTemperatureC", "CommunicationError", "EnergyConsumptionKWh",
               "OverheatingAlarm", "StartThresholdC", "StopThresholdC",
               "OverheatingThresholdC", "RecoveryThresholdC")
    nodos = [await nodo_senal(compresor, indice, padim, nombre) for nombre in nombres]

    async with servidor:
        print("Servidor de refrigeración:", ENDPOINT)
        tarea_ambiente = asyncio.create_task(leer_ambiente())
        anterior = monotonic()
        try:
            while True:
                ahora = monotonic()
                segundos = ahora - anterior
                anterior = ahora
                # kWh = potencia en kW por tiempo en horas.
                energia += potencia * segundos / 3600
                cambio = random.uniform(1, 3) * min(segundos / PERIODO, 2)
                temperatura += cambio if encendido else -cambio
                temperatura = max(25.0, min(75.0, temperatura))

                alarma_anterior = alarma
                if temperatura >= ALARMA_C:
                    alarma, pedido_manual = True, False
                elif temperatura <= REARME_C:
                    alarma = False

                if sin_ambiente:
                    demanda = False
                elif ambiente >= ENCENDIDO_C:
                    demanda = True
                elif ambiente <= APAGADO_C:
                    demanda = False

                encendido = (demanda if automatico else pedido_manual) and not alarma
                potencia = random.uniform(1.5, 2.2) if encendido else 0.0

                valores = (encendido, round(temperatura, 2), round(potencia, 2),
                           automatico, ambiente, sin_ambiente, round(energia, 8),
                           alarma, ENCENDIDO_C, APAGADO_C, ALARMA_C, REARME_C)
                for nodo, valor in zip(nodos, valores):
                    await nodo.write_value(valor)
                if alarma != alarma_anterior:
                    evento.event.Severity = 700 if alarma else 100
                    estado = "Sobrecalentamiento del compresor" if alarma else "Temperatura del compresor normalizada"
                    await evento.trigger(message=f"{estado}: {temperatura:.1f} °C")
                print(f"Compresor: {encendido} | {temperatura:.1f} °C | {potencia:.2f} kW | alarma: {alarma}")
                await asyncio.sleep(PERIODO)
        finally:
            tarea_ambiente.cancel()
            await asyncio.gather(tarea_ambiente, return_exceptions=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Servidor OPC UA de refrigeración")
    parser.add_argument("--temperatura-inicial", type=float, default=25.0)
    args = parser.parse_args()
    if not 25 <= args.temperatura_inicial <= 75:
        parser.error("La temperatura inicial debe estar entre 25 y 75 °C")
    try:
        asyncio.run(main(args.temperatura_inicial))
    except KeyboardInterrupt:
        print("Servidor detenido.")
