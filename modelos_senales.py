from pathlib import Path

from asyncua import ua


CARPETA = Path(__file__).resolve().parent
PADIM = "http://opcfoundation.org/UA/PADIM/"
PROCESS_VALUES = "http://opcfoundation.org/UA/Machinery/ProcessValues/"
DI = "http://opcfoundation.org/UA/DI/"
SENALES = {
    "TemperatureC": "AnalogSignal",
    "HumidityPct": "AnalogSignal",
    "PowerConsumptionKW": "AnalogSignal",
    "AmbientTemperatureC": "AnalogSignal",
    "EnergyConsumptionKWh": "AnalogSignal",
    "CompressorOn": "TwoStateDiscreteSignal",
    "DoorOpen": "TwoStateDiscreteSignal",
}


async def cargar_senales(servidor, analogicas=True):
    if DI not in await servidor.get_namespace_array():
        await servidor.import_xml(CARPETA / "Servidor-refrigeración" / "CompanionSpecs" / "Opc.Ua.Di.NodeSet2.xml")
    # NodeSets oficiales: PA-DIM 1.0.2 y Machinery Process Values 1.00.0.
    carpeta = CARPETA / "CompanionSpecs"
    for archivo in ("Opc.Ua.IRDI.NodeSet2.xml", "Opc.Ua.PADIM.NodeSet2.xml"):
        await servidor.import_xml(carpeta / archivo)
    if analogicas:
        await servidor.import_xml(carpeta / "Opc.Ua.Machinery.ProcessValues.NodeSet2.xml")


async def nodo_senal(objeto, indice, padim, nombre):
    if nombre in SENALES:
        return await objeto.get_child([f"{indice}:{nombre}", f"{padim}:{SENALES[nombre]}"])
    return await objeto.get_child(f"{indice}:{nombre}")


async def agregar_nodo_tipado(servidor, padre, nodeid, nombre, clase, tipo, atributos):
    nodo = ua.AddNodesItem()
    nodo.ParentNodeId = padre.nodeid
    nodo.ReferenceTypeId = ua.NodeId(ua.ObjectIds.HasComponent)
    nodo.RequestedNewNodeId = nodeid
    nodo.BrowseName = nombre
    nodo.NodeClass = clase
    nodo.TypeDefinition = tipo
    atributos.DisplayName = ua.LocalizedText(nombre.Name)
    nodo.NodeAttributes = atributos
    resultado = (await padre.session.add_nodes([nodo]))[0]
    resultado.StatusCode.check()
    return servidor.get_node(resultado.AddedNodeId)


async def copiar_senal(servidor, padre, nodeid, nombre, valor, metadatos):
    indice = nodeid.NamespaceIndex
    padim = await servidor.get_namespace_index(PADIM)
    analogica = SENALES[nombre] == "AnalogSignal"
    if analogica:
        ns_tipo = await servidor.get_namespace_index(PROCESS_VALUES)
        tipo_objeto, tipo_variable = 1003, 1111
    else:
        ns_tipo = padim
        tipo_objeto, tipo_variable = 1037, 1141

    etiqueta = metadatos["tag"]
    senal = await agregar_nodo_tipado(
        servidor, padre, ua.NodeId(f"{etiqueta}.senal", indice),
        ua.QualifiedName(nombre, indice), ua.NodeClass.Object,
        ua.NodeId(tipo_objeto, ns_tipo), ua.ObjectAttributes(),
    )
    await senal.add_variable(ua.NodeId(f"{etiqueta}.tag", indice), f"{padim}:SignalTag", etiqueta)
    atributos = ua.VariableAttributes()
    atributos.Value = ua.Variant(valor)
    atributos.DataType = ua.NodeId(atributos.Value.VariantType.value)
    atributos.ValueRank = ua.ValueRank.Scalar
    variable = await agregar_nodo_tipado(
        servidor, senal, nodeid, ua.QualifiedName(SENALES[nombre], padim),
        ua.NodeClass.Variable, ua.NodeId(tipo_variable, padim), atributos,
    )
    for propiedad, contenido in metadatos["propiedades"].items():
        await variable.add_property(ua.NodeId(f"{etiqueta}.{propiedad}", indice), f"0:{propiedad}", contenido)
    return variable


def metadatos(servidor, nombre):
    etiqueta = f"{servidor}.{nombre}"
    if nombre in ("DoorOpen", "CompressorOn"):
        activa, inactiva = ("Abierta", "Cerrada") if nombre == "DoorOpen" else ("En marcha", "Parado")
        return {"tag": etiqueta, "propiedades": {
            "TrueState": ua.LocalizedText(activa), "FalseState": ua.LocalizedText(inactiva),
        }}

    codigo, simbolo, bajo, alto = {
        "TemperatureC": ("CEL", "°C", -30, 40) if servidor == "ambiental" else ("CEL", "°C", 0, 100),
        "HumidityPct": ("P1", "%", 0, 100),
        "PowerConsumptionKW": ("KWT", "kW", 0, 3),
        "AmbientTemperatureC": ("CEL", "°C", -30, 40),
        "EnergyConsumptionKWh": ("KWH", "kWh", 0, 10000),
    }[nombre]
    unidad = ua.EUInformation(
        NamespaceUri="http://www.opcfoundation.org/UA/units/un/cefact",
        UnitId=int.from_bytes(codigo.encode()),
        DisplayName=ua.LocalizedText(simbolo),
    )
    return {"tag": etiqueta, "propiedades": {"EngineeringUnits": unidad, "EURange": ua.Range(bajo, alto)}}
