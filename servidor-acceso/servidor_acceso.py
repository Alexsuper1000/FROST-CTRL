import asyncio
from pathlib import Path
from time import monotonic
from asyncua import Server, ua, uamethod


async def main():
    # Crear y configurar el servidor
    servidor = Server()
    await servidor.init()

    servidor.set_endpoint("opc.tcp://localhost:4843/frostctrl/acceso/")
    servidor.set_server_name("FROST-CTRL - Servidor de Acceso")

    # Crear el modelo de información
    uri = "urn:frost-ctrl:servidor-acceso"
    indice = await servidor.register_namespace(uri)

    acceso = await servidor.nodes.objects.add_object(indice, "Acceso")

    puerta = await acceso.add_variable(
        indice, "DoorOpen", False
    )

    mercancia = await acceso.add_variable(
        indice, "ProductQuantity", 0
    )

    tiempo = await acceso.add_variable(
        indice, "DoorOpenTime", 0.0
    )

    alarma = await acceso.add_variable(
        indice, "DoorOpenAlarm", False
    )

    limite_apertura = 30
    inicio_apertura = 0.0

    # Métodos para controlar la puerta
    @uamethod
    async def abrir_puerta(parent):
        nonlocal inicio_apertura

        if not await puerta.read_value():
            inicio_apertura = monotonic()

        await puerta.write_value(True)

    @uamethod
    async def cerrar_puerta(parent):
        await puerta.write_value(False)
        await tiempo.write_value(0.0)
        await alarma.write_value(False)

    # Métodos para cargar y descargar mercancía
    @uamethod
    async def cargar_mercancia(parent, cantidad):
        cantidad_actual = await mercancia.read_value()
        await mercancia.write_value(cantidad_actual + cantidad)

    @uamethod
    async def descargar_mercancia(parent, cantidad):
        cantidad_actual = await mercancia.read_value()
        await mercancia.write_value(cantidad_actual - cantidad)

    # Publicar los métodos en OPC UA
    await acceso.add_method(
        indice, "AbrirPuerta", abrir_puerta, [], []
    )

    await acceso.add_method(
        indice, "CerrarPuerta", cerrar_puerta, [], []
    )

    await acceso.add_method(
        indice,
        "CargarMercancia",
        cargar_mercancia,
        [ua.VariantType.Int64],
        []
    )

    await acceso.add_method(
        indice,
        "DescargarMercancia",
        descargar_mercancia,
        [ua.VariantType.Int64],
        []
    )

    # Exportar el modelo XML junto al programa
    ruta_xml = Path(__file__).resolve().parent / "ServidorAcceso.NodeSet2.xml"

    await servidor.export_xml_by_ns(
        str(ruta_xml),
        namespaces=[uri],
        export_values=True
    )

    print("Modelo XML exportado:", ruta_xml.name)

    # Arrancar el servidor
    async with servidor:
        print("Servidor de acceso iniciado. Pulsa Ctrl+C para detenerlo.")

        while True:
            if await puerta.read_value():
                segundos = round(monotonic() - inicio_apertura, 1)
            else:
                segundos = 0.0

            await tiempo.write_value(segundos)
            await alarma.write_value(segundos >= limite_apertura)

            await asyncio.sleep(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nServidor detenido.")
