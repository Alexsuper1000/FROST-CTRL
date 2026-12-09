import asyncio
import random
import time
from pathlib import Path
from asyncua import Server, ua, uamethod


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


# Crear unidades de ingenieria
def crear_unidad(unit_id, simbolo, descripcion):
    unidad = ua.EUInformation()
    unidad.NamespaceUri = "http://www.opcfoundation.org/UA/units/un/cefact"
    unidad.UnitId = unit_id
    unidad.DisplayName = ua.LocalizedText(Text=simbolo, Locale="es-ES")
    unidad.Description = ua.LocalizedText(Text=descripcion, Locale="es-ES")
    return unidad


async def crear_sensor_di(server, idx, temperatura, humedad):
    # Importar DI y usar su DeviceType para el sensor de la cámara.
    ruta_di = Path(__file__).resolve().parent / "Opc.Ua.Di.NodeSet2.xml"
    await server.import_xml(str(ruta_di))
    idx_di = await server.get_namespace_index("http://opcfoundation.org/UA/DI/")
    print("Modelo DI importado correctamente")

    # Crear un tipo concreto a partir del DeviceType oficial
    tipo_dispositivo = server.get_node(ua.NodeId(1002, idx_di))
    tipo_sensor = await tipo_dispositivo.add_object_type(idx, "EnvironmentalSensorType")

    # Crear el sensor dentro del DeviceSet oficial
    device_set = server.get_node(ua.NodeId(5001, idx_di))
    sensor = await device_set.add_object(
        idx, "EnvironmentalSensor", tipo_sensor.nodeid,
        instantiate_optional=False
    )

    # Rellenar las propiedades heredadas del modelo DI
    propiedades = {
        "Manufacturer": ua.LocalizedText("FROST-CTRL"),
        "Model": ua.LocalizedText("Environmental Sensor"),
        "SerialNumber": "ENV-001",
        "HardwareRevision": "1.0",
        "SoftwareRevision": "2.0",
        "DeviceRevision": "1.0",
        "DeviceManual": "",
        "RevisionCounter": ua.Variant(-1, ua.VariantType.Int32)
    }

    for nombre, valor in propiedades.items():
        propiedad = await sensor.get_child(f"{idx_di}:{nombre}")
        await propiedad.write_value(valor)

    # Compartir las variables originales, sin duplicarlas
    await sensor.add_reference(temperatura, ua.ObjectIds.HasComponent)
    await sensor.add_reference(humedad, ua.ObjectIds.HasComponent)
    print("Sensor ambiental DI configurado")


async def main():

    # 1. Crear y configurar el servidor
    server = Server()
    await server.init()
    server.set_endpoint("opc.tcp://localhost:4841/frostctrl/ambiental/")
    server.set_server_name("FROST-CTRL - Servidor Ambiental")

    # 2. Registrar el espacio de nombres
    uri = "urn:frost-ctrl:servidor-ambiental"
    idx = await server.register_namespace(uri)

    # 3. Crear el objeto y las variables originales
    ambiente = await server.nodes.objects.add_object(idx, "Ambiente")
    temperatura = await ambiente.add_variable(idx, "TemperatureC", 4.0, ua.VariantType.Double)
    humedad = await ambiente.add_variable(idx, "HumidityPct", 85.0, ua.VariantType.Double)

    # 4. Configurar descripciones
    await configurar_texto(ambiente, ua.AttributeIds.DisplayName, "Ambiente de la camara frigorifica")
    await configurar_texto(ambiente, ua.AttributeIds.Description, "Variables ambientales de la camara frigorifica.")
    await configurar_texto(temperatura, ua.AttributeIds.DisplayName, "Temperatura ambiental")
    await configurar_texto(temperatura, ua.AttributeIds.Description, "Temperatura interior en grados Celsius.")
    await configurar_texto(humedad, ua.AttributeIds.DisplayName, "Humedad ambiental")
    await configurar_texto(humedad, ua.AttributeIds.Description, "Humedad relativa interior en porcentaje.")

    # 5. Unidades de ingenieria
    await temperatura.add_property(
        idx, "EngineeringUnits", crear_unidad(4408652, "°C", "Grado Celsius"),
        varianttype=ua.VariantType.ExtensionObject,
        datatype=ua.ObjectIds.EUInformation
    )
    await humedad.add_property(
        idx, "EngineeringUnits", crear_unidad(20529, "%", "Porcentaje"),
        varianttype=ua.VariantType.ExtensionObject,
        datatype=ua.ObjectIds.EUInformation
    )

    # 6. Estados recibidos de los otros servidores
    puerta_abierta = False
    compresor_encendido = False
    ultima_actualizacion = None

    @uamethod
    async def actualizar_estado(parent, puerta, compresor):
        nonlocal puerta_abierta, compresor_encendido, ultima_actualizacion
        puerta_abierta = puerta
        compresor_encendido = compresor
        ultima_actualizacion = time.monotonic()
        print(f"Estado recibido: puerta={puerta}, compresor={compresor}")

    # Argumento de entrada: estado de la puerta
    argumento_puerta = ua.Argument()
    argumento_puerta.Name = "DoorOpen"
    argumento_puerta.DataType = ua.NodeId(ua.ObjectIds.Boolean)
    argumento_puerta.ValueRank = -1
    argumento_puerta.Description = ua.LocalizedText(
        "True = Puerta abierta, False = Puerta cerrada"
    )

    # Argumento de entrada: estado del compresor
    argumento_compresor = ua.Argument()
    argumento_compresor.Name = "CompressorOn"
    argumento_compresor.DataType = ua.NodeId(ua.ObjectIds.Boolean)
    argumento_compresor.ValueRank = -1
    argumento_compresor.Description = ua.LocalizedText(
        "True = Compresor encendido, False = Compresor apagado"
    )

    # Crear metodo OPC UA
    metodo = await ambiente.add_method(
        idx, "UpdateProcessState", actualizar_estado,
        [argumento_puerta, argumento_compresor], []
    )
    await configurar_texto(metodo, ua.AttributeIds.Description,
                           "Recibe DoorOpen y CompressorOn, en ese orden.")

    # 7. Nuevas variables del Sprint 2 (solo lectura para clientes)
    alarma = await ambiente.add_variable(idx, "HighTemperatureAlarm", False)
    estado_valido = await ambiente.add_variable(idx, "ProcessStateValid", False)
    puerta_recibida = await ambiente.add_variable(idx, "ReceivedDoorOpen", False)
    compresor_recibido = await ambiente.add_variable(idx, "ReceivedCompressorOn", False)
    await configurar_texto(alarma, ua.AttributeIds.Description, "Alarma a partir de 6 grados Celsius.")
    await configurar_texto(estado_valido, ua.AttributeIds.Description, "Estados recibidos hace menos de 60 segundos.")

    await crear_sensor_di(server, idx, temperatura, humedad)

    # 8. Exportar el modelo de informacion
    ruta_nodeset = Path(__file__).resolve().parent / "ServidorAmbiental.NodeSet2.xml"
    await server.export_xml_by_ns(str(ruta_nodeset), namespaces=[uri], export_values=True)
    print("NodeSet XML generado:", ruta_nodeset.name)

    # 9. Valores iniciales
    temperatura_actual = 4.0
    humedad_actual = 85.0
    alarma_activa = False

    # 10. Arrancar servidor y simular variables
    async with server:
        print("FROST-CTRL - Servidor ambiental iniciado")
        print("Esperando estados por UpdateProcessState")

        while True:
            # Comprobar si los datos externos siguen siendo validos
            valido = (ultima_actualizacion is not None
                      and time.monotonic() - ultima_actualizacion < 60)

            puerta = puerta_abierta
            compresor = compresor_encendido

            # Simular temperatura si conocemos el estado del proceso
            if valido:
                temperatura_actual += 0.05

                if puerta:
                    temperatura_actual += 0.5

                if compresor:
                    temperatura_actual -= 0.35

            temperatura_actual = round(max(2.0, min(8.0, temperatura_actual)), 2)

            # Humedad: conservamos la simulacion original
            humedad_actual += random.uniform(-0.4, 0.4)
            humedad_actual = max(70.0, min(95.0, humedad_actual))

            # Alarma con histeresis
            if temperatura_actual >= 6.0:
                alarma_activa = True
            elif temperatura_actual <= 5.5:
                alarma_activa = False

            # Publicar los datos en OPC UA
            await temperatura.write_value(temperatura_actual)
            await humedad.write_value(round(humedad_actual, 2))
            await alarma.write_value(alarma_activa)
            await estado_valido.write_value(valido)
            await puerta_recibida.write_value(puerta)
            await compresor_recibido.write_value(compresor)

            print(f"Temperatura: {temperatura_actual:.2f} °C | "
                  f"Humedad: {humedad_actual:.2f} % | "
                  f"Puerta: {puerta} | Compresor: {compresor} | "
                  f"Estado valido: {valido} | Alarma: {alarma_activa}")

            await asyncio.sleep(2)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nServidor detenido correctamente.")
