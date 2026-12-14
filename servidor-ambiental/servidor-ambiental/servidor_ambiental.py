import asyncio
import random
import time
from pathlib import Path
import sys
from asyncua import Server, ua, uamethod


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from modelos_senales import PADIM, cargar_senales, nodo_senal

async def main():
    # 1. Crear y configurar el servidor OPC UA
    server = Server()
    await server.init()
    server.set_endpoint("opc.tcp://localhost:4841/frostctrl/ambiental/")
    server.set_server_name("FROST-CTRL - Servidor Ambiental")
    await server.set_application_uri("urn:frost-ctrl:aplicacion:ambiental")

    # 2. Registrar el namespace e importar los modelos XML
    uri = "urn:frost-ctrl:servidor-ambiental"
    idx = await server.register_namespace(uri)
    carpeta = Path(__file__).resolve().parent
    await cargar_senales(server)
    padim = await server.get_namespace_index(PADIM)
    await server.import_xml(str(carpeta / "ServidorAmbiental.NodeSet2.xml"))

    # 3. Obtener el objeto y las variables que ya existen en el XML
    ambiente = server.get_node(ua.NodeId(1, idx))
    sensor = server.get_node(ua.NodeId(13, idx))

    temperatura = await nodo_senal(ambiente, idx, padim, "TemperatureC")
    humedad = await nodo_senal(ambiente, idx, padim, "HumidityPct")
    alarma = await ambiente.get_child(f"{idx}:HighTemperatureAlarm")
    estado_valido = await ambiente.get_child(f"{idx}:ProcessStateValid")
    puerta_recibida = await ambiente.get_child(f"{idx}:ReceivedDoorOpen")
    compresor_recibido = await ambiente.get_child(f"{idx}:ReceivedCompressorOn")

    # 4. Configurar el generador de eventos OPC UA
    evento_alarma = await server.get_event_generator(
        ua.ObjectIds.BaseEventType, sensor.nodeid
    )

    # 5. Estados que recibe el servidor del cliente central
    puerta_abierta = False
    compresor_encendido = False
    ultima_actualizacion = None

    @uamethod
    async def actualizar_estado(parent, puerta, compresor):
        nonlocal puerta_abierta, compresor_encendido, ultima_actualizacion
        puerta_abierta = puerta
        compresor_encendido = compresor
        ultima_actualizacion = time.monotonic()

    # El XML define el metodo; Python le asigna su funcionamiento.
    metodo = await ambiente.get_child(f"{idx}:UpdateProcessState")
    server.link_method(metodo, actualizar_estado)

    # Habilitar la ejecucion del metodo importado en asyncua.
    await metodo.write_attribute(
        ua.AttributeIds.Executable, ua.DataValue(ua.Variant(True))
    )
    await metodo.write_attribute(
        ua.AttributeIds.UserExecutable, ua.DataValue(ua.Variant(True))
    )

    # 6. Valores iniciales
    temperatura_actual = 4.0
    humedad_actual = 85.0
    alarma_activa = False

    # 7. Arrancar y simular el ambiente cada 2 segundos
    async with server:
        print("FROST-CTRL - Servidor ambiental iniciado")
        print("Modelo ambiental, DI, PA-DIM y Process Values cargados")
        print("Generador de eventos OPC UA configurado")
        print("Esperando estados por UpdateProcessState")

        while True:
            # Los estados dejan de ser validos tras 60 segundos.
            valido = (
                ultima_actualizacion is not None
                and time.monotonic() - ultima_actualizacion < 60
            )

            puerta = puerta_abierta
            compresor = compresor_encendido

            # La puerta calienta y el compresor enfria.
            if valido:
                temperatura_actual += 0.05

                if puerta:
                    temperatura_actual += 0.5

                if compresor:
                    temperatura_actual -= 0.35

            temperatura_actual = round(
                max(2.0, min(8.0, temperatura_actual)), 2
            )

            humedad_actual += random.uniform(-0.4, 0.4)
            humedad_actual = max(70.0, min(95.0, humedad_actual))

            # Guardar el estado anterior de la alarma.
            alarma_anterior = alarma_activa

            # Alarma con histeresis: activar a 6 y desactivar a 5.5 grados.
            if temperatura_actual >= 6.0:
                alarma_activa = True
            elif temperatura_actual <= 5.5:
                alarma_activa = False

            # Actualizar las seis variables OPC UA.
            await temperatura.write_value(temperatura_actual)
            await humedad.write_value(round(humedad_actual, 2))
            await alarma.write_value(alarma_activa)
            await estado_valido.write_value(valido)
            await puerta_recibida.write_value(puerta)
            await compresor_recibido.write_value(compresor)

            # 8. Generar un evento cuando cambia el estado de la alarma.
            if alarma_activa != alarma_anterior:

                if alarma_activa:
                    evento_alarma.event.Severity = 700
                    mensaje = (
                        f"Temperatura alta: {temperatura_actual:.2f} °C"
                    )
                else:
                    evento_alarma.event.Severity = 100
                    mensaje = (
                        f"Temperatura normalizada: {temperatura_actual:.2f} °C"
                    )

                await evento_alarma.trigger(message=mensaje)
                print("Evento OPC UA:", mensaje)

            print(
                f"T: {temperatura_actual:.2f} °C | "
                f"HR: {humedad_actual:.2f} % | "
                f"Puerta: {puerta} | "
                f"Compresor: {compresor} | "
                f"Estado valido: {valido} | "
                f"Alarma: {alarma_activa}"
            )

            await asyncio.sleep(2)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nServidor detenido correctamente.")
