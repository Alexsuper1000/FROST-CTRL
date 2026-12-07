import asyncio
from pathlib import Path
from asyncua import Server, ua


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
        indice,
        "DoorOpen",
        ua.Variant(False, ua.VariantType.Boolean)
    )

    # Exportar el modelo XML junto al programa
    ruta_xml = Path(__file__).resolve().parent / "ServidorAcceso.NodeSet2.xml"

    await servidor.export_xml_by_ns(
        str(ruta_xml),
        namespaces=[uri],
        export_values=True
    )

    print("Modelo XML exportado:", ruta_xml.name)

    # Arrancar el servidor y simular la puerta
    async with servidor:
        print("Servidor de acceso iniciado. Pulsa Ctrl+C para detenerlo.")

        puerta_abierta = False
        print("Puerta: CERRADA")

        while True:
            await asyncio.sleep(10)

            puerta_abierta = not puerta_abierta

            await puerta.write_value(
                ua.Variant(puerta_abierta, ua.VariantType.Boolean)
            )

            if puerta_abierta:
                print("Puerta: ABIERTA")
            else:
                print("Puerta: CERRADA")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nServidor detenido.")