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
        "opc.tcp://localhost:4842/frostctrl/refrigeracion/"
    )

    server.set_server_name(
        "FROST-CTRL - Servidor Refrigeracion"
    )

    server.set_security_policy([
        ua.SecurityPolicyType.NoSecurity
    ])

    # 3. Registrar espacio de nombres
    uri = "urn:frost-ctrl:servidor-refrigeracion"
    idx = await server.register_namespace(uri)

    # 4. Crear objeto Compresor
    compresor = await server.nodes.objects.add_object(
        idx, "Compresor"
    )

    # 5. Crear variables del compresor
    estado = await compresor.add_variable(
        idx,
        "CompressorOn",
        ua.Variant(False, ua.VariantType.Boolean)
    )

    temperatura = await compresor.add_variable(
        idx,
        "TemperatureC",
        ua.Variant(25.0, ua.VariantType.Double)
    )

    consumo = await compresor.add_variable(
        idx,
        "PowerConsumptionKW",
        ua.Variant(0.0, ua.VariantType.Double)
    )

    # 6. Configurar descripciones del modelo

    await configurar_texto(
        compresor,
        ua.AttributeIds.DisplayName,
        "Compresor del sistema de refrigeracion"
    )

    await configurar_texto(
        compresor,
        ua.AttributeIds.Description,
        "Objeto que agrupa las variables del compresor."
    )

    await configurar_texto(
        estado,
        ua.AttributeIds.DisplayName,
        "Estado del compresor"
    )

    await configurar_texto(
        estado,
        ua.AttributeIds.Description,
        "Indica si el compresor esta encendido o apagado."
    )

    await configurar_texto(
        temperatura,
        ua.AttributeIds.DisplayName,
        "Temperatura del compresor"
    )

    await configurar_texto(
        temperatura,
        ua.AttributeIds.Description,
        "Temperatura del compresor en grados Celsius."
    )

    await configurar_texto(
        consumo,
        ua.AttributeIds.DisplayName,
        "Consumo electrico"
    )

    await configurar_texto(
        consumo,
        ua.AttributeIds.Description,
        "Potencia electrica instantanea del compresor en kW."
    )

    # 7. Incorporar unidades de ingenieria OPC UA

    unidad_temperatura = crear_unidad(
        4408652,
        "°C",
        "Grado Celsius"
    )

    unidad_consumo = crear_unidad(
        4937556,
        "kW",
        "Kilovatio"
    )

    await temperatura.add_property(
        idx,
        "EngineeringUnits",
        unidad_temperatura,
        varianttype=ua.VariantType.ExtensionObject,
        datatype=ua.ObjectIds.EUInformation
    )

    await consumo.add_property(
        idx,
        "EngineeringUnits",
        unidad_consumo,
        varianttype=ua.VariantType.ExtensionObject,
        datatype=ua.ObjectIds.EUInformation
    )

    # 8. Exportar modelo de informacion a NodeSet XML

    ruta_nodeset = (
        Path(__file__).resolve().parent
        / "ServidorRefrigeracion.NodeSet2.xml"
    )

    await server.export_xml_by_ns(
        str(ruta_nodeset),
        namespaces=[uri],
        export_values=True
    )

    # 9. Valores iniciales
    temperatura_actual = 25.0
    consumo_actual = 0.0
    contador = 0

    # 10. Arrancar servidor y simular variables

    async with server:

        print("--------------------------------------")
        print(" FROST-CTRL - SERVIDOR REFRIGERACION")
        print("--------------------------------------")
        print("Servidor iniciado correctamente")
        print("Modelo de informacion configurado")
        print("Unidades de ingenieria configuradas")
        print("NodeSet XML generado correctamente")
        print("Archivo:", ruta_nodeset.name)
        print("Actualizacion cada 2 segundos")
        print("--------------------------------------")

        while True:

            # 30 segundos encendido y 20 apagado
            encendido = contador % 25 < 15

            if encendido:

                temperatura_actual += random.uniform(
                    1.0, 3.0
                )

                consumo_actual = random.uniform(
                    1.5, 2.2
                )

            else:

                temperatura_actual -= random.uniform(
                    1.0, 3.0
                )

                consumo_actual = 0.0

            temperatura_actual = max(
                25.0, min(75.0, temperatura_actual)
            )

            await estado.write_value(
                ua.Variant(
                    encendido,
                    ua.VariantType.Boolean
                )
            )

            await temperatura.write_value(
                ua.Variant(
                    round(temperatura_actual, 2),
                    ua.VariantType.Double
                )
            )

            await consumo.write_value(
                ua.Variant(
                    round(consumo_actual, 2),
                    ua.VariantType.Double
                )
            )

            print(
                f"Compresor: {'ON' if encendido else 'OFF'} | "
                f"Temperatura: {temperatura_actual:.2f} °C | "
                f"Consumo: {consumo_actual:.2f} kW"
            )

            contador += 1

            await asyncio.sleep(2)


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("\nServidor detenido correctamente.")