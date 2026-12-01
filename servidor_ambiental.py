import asyncio
import random
from pathlib import Path
from asyncua import Server, ua


# Configurar las descripciones de los nodos
async def configurar_texto(nodo, atributo, texto):
    await nodo.write_attribute(
        atributo,
        ua.DataValue(
            ua.Variant(
                ua.LocalizedText(Text=texto, Locale="es-ES"),
                ua.VariantType.LocalizedText
            )
        )
    )


# Crear informacion estandar de unidades OPC UA
def crear_unidad(unit_id, simbolo, descripcion):

    unidad = ua.EUInformation()

    unidad.NamespaceUri = (
        "http://www.opcfoundation.org/UA/units/un/cefact"
    )

    unidad.UnitId = unit_id

    unidad.DisplayName = ua.LocalizedText(
        Text=simbolo,
        Locale="es-ES"
    )

    unidad.Description = ua.LocalizedText(
        Text=descripcion,
        Locale="es-ES"
    )

    return unidad


async def main():

    # 1. Crear servidor OPC UA
    server = Server()
    await server.init()

    # 2. Configurar endpoint
    server.set_endpoint(
        "opc.tcp://localhost:4841/frostctrl/ambiental/"
    )

    server.set_server_name(
        "FROST-CTRL - Servidor Ambiental"
    )

    # 3. Registrar espacio de nombres
    uri = "urn:frost-ctrl:servidor-ambiental"
    idx = await server.register_namespace(uri)

    # 4. Crear objeto Ambiente
    ambiente = await server.nodes.objects.add_object(
        idx, "Ambiente"
    )

    # 5. Crear variables ambientales
    temperatura = await ambiente.add_variable(
        idx,
        "TemperatureC",
        ua.Variant(4.0, ua.VariantType.Double)
    )

    humedad = await ambiente.add_variable(
        idx,
        "HumidityPct",
        ua.Variant(85.0, ua.VariantType.Double)
    )

    # 6. Configurar descripciones del modelo

    await configurar_texto(
        ambiente,
        ua.AttributeIds.DisplayName,
        "Ambiente de la camara frigorifica"
    )

    await configurar_texto(
        ambiente,
        ua.AttributeIds.Description,
        "Objeto que agrupa las variables ambientales de la camara frigorifica."
    )

    await configurar_texto(
        temperatura,
        ua.AttributeIds.DisplayName,
        "Temperatura ambiental"
    )

    await configurar_texto(
        temperatura,
        ua.AttributeIds.Description,
        "Temperatura interior de la camara frigorifica, medida en grados Celsius."
    )

    await configurar_texto(
        humedad,
        ua.AttributeIds.DisplayName,
        "Humedad ambiental"
    )

    await configurar_texto(
        humedad,
        ua.AttributeIds.Description,
        "Humedad relativa del interior de la camara frigorifica, expresada en porcentaje."
    )

    # 7. Incorporar unidades de ingenieria OPC UA

    unidad_temperatura = crear_unidad(
        4408652,
        "°C",
        "Grado Celsius"
    )

    unidad_humedad = crear_unidad(
        20529,
        "%",
        "Porcentaje"
    )

    await temperatura.add_property(
        idx,
        "EngineeringUnits",
        unidad_temperatura,
        varianttype=ua.VariantType.ExtensionObject,
        datatype=ua.ObjectIds.EUInformation
    )

    await humedad.add_property(
        idx,
        "EngineeringUnits",
        unidad_humedad,
        varianttype=ua.VariantType.ExtensionObject,
        datatype=ua.ObjectIds.EUInformation
    )

    # 8. Exportar el modelo de informacion a NodeSet XML

    ruta_nodeset = (
        Path(__file__).resolve().parent
        / "ServidorAmbiental.NodeSet2.xml"
    )

    await server.export_xml_by_ns(
        str(ruta_nodeset),
        namespaces=[uri],
        export_values=True
    )

    print("--------------------------------------")
    print(" FROST-CTRL - SERVIDOR AMBIENTAL")
    print("--------------------------------------")
    print("Modelo de informacion configurado")
    print("Unidades de ingenieria configuradas")
    print("NodeSet XML generado correctamente")
    print("Archivo:", ruta_nodeset.name)
    print("--------------------------------------")

    # 9. Valores iniciales de simulacion
    temperatura_actual = 4.0
    humedad_actual = 85.0

    print("Servidor iniciado correctamente")
    print("Simulacion ambiental activa")
    print("Actualizacion cada 2 segundos")
    print("--------------------------------------")

    # 10. Arrancar servidor y simular variables
    async with server:

        while True:

            temperatura_actual += random.uniform(
                -0.15, 0.15
            )

            humedad_actual += random.uniform(
                -0.4, 0.4
            )

            temperatura_actual = max(
                2.0, min(8.0, temperatura_actual)
            )

            humedad_actual = max(
                70.0, min(95.0, humedad_actual)
            )

            await temperatura.write_value(
                ua.Variant(
                    round(temperatura_actual, 2),
                    ua.VariantType.Double
                )
            )

            await humedad.write_value(
                ua.Variant(
                    round(humedad_actual, 2),
                    ua.VariantType.Double
                )
            )

            print(
                f"Temperatura: {temperatura_actual:.2f} °C | "
                f"Humedad: {humedad_actual:.2f} %"
            )

            await asyncio.sleep(2)


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("\nServidor detenido correctamente.")


