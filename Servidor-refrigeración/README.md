# FROST-CTRL – Servidor OPC UA de refrigeración

**Autor:** Vicent Briones  
**Asignatura:** Control de Producción Distribuida

## 1. Descripción

Este servidor forma parte del proyecto FROST-CTRL, un sistema distribuido de monitorización de una cámara frigorífica industrial mediante OPC UA.

Su función es simular el funcionamiento del sistema de refrigeración, proporcionando información sobre el estado del compresor, su temperatura y su consumo eléctrico.

El servidor se ha desarrollado en Python mediante la librería `asyncua`.

## 2. Modelo de información

Se ha definido un objeto denominado `Compresor`, que agrupa las siguientes variables:

| Variable | Tipo de dato | Unidad | Descripción |
|---|---|---|---|
| CompressorOn | Boolean | — | Estado del compresor: encendido o apagado. |
| TemperatureC | Double | °C | Temperatura del compresor. |
| PowerConsumptionKW | Double | kW | Potencia eléctrica instantánea del compresor. |

El modelo incorpora atributos DisplayName y Description, referencias HasComponent y HasProperty, y propiedades EngineeringUnits para representar las unidades de ingeniería.

**Namespace:** `urn:frost-ctrl:servidor-refrigeracion`

## 3. Funcionamiento de la simulación

El servidor simula automáticamente ciclos de funcionamiento del compresor:

- Encendido durante aproximadamente 30 segundos.
- Apagado durante aproximadamente 20 segundos.
- Actualización de las variables cada 2 segundos.
- Temperatura comprendida entre 25 y 75 °C.
- Potencia eléctrica comprendida entre 1,5 y 2,2 kW durante el funcionamiento.
- Potencia eléctrica nula cuando el compresor está apagado.

Cuando el compresor está encendido, su temperatura aumenta progresivamente. Cuando se apaga, la temperatura disminuye.

Los valores utilizados son simulados y no corresponden a mediciones de un equipo industrial real.

## 4. Requisitos

- Python 3.12.
- Librería asyncua.
- Prosys OPC UA Browser para la comprobación del servidor.

Para instalar la dependencia necesaria:

```cmd
py -m pip install asyncua
```

## 5. Ejecución

Desde la terminal, dentro del directorio del proyecto, ejecutar:

```cmd
py servidor_refrigeracion.py
```

El servidor comenzará a actualizar las variables automáticamente y generará el archivo XML correspondiente al modelo de información.

## 6. Conexión OPC UA

**Nombre del servidor:** FROST-CTRL - Servidor Refrigeracion

**Endpoint:** `opc.tcp://localhost:4842/frostctrl/refrigeracion/`

**Puerto:** 4842

**Security Mode:** None

**Autenticación:** Anonymous

La configuración sin seguridad se utiliza exclusivamente para las pruebas locales durante el desarrollo.

## 7. Modelo NodeSet XML

El archivo `ServidorRefrigeracion.NodeSet2.xml` se genera automáticamente durante la ejecución del programa.

Este archivo contiene la estructura del modelo de información, incluyendo los nodos, identificadores, tipos de datos, referencias, descripciones, valores iniciales y unidades de ingeniería.

Su finalidad es facilitar el intercambio y la integración del modelo con otros sistemas OPC UA.

## 8. Validación del funcionamiento

La comprobación del servidor se ha realizado mediante Prosys OPC UA Browser.

Se ha verificado:

- Conexión correcta con el servidor OPC UA.
- Visualización del objeto Compresor.
- Acceso a las tres variables.
- Recepción de datos con estado GOOD.
- Monitorización de los valores.
- Cambio automático del estado del compresor.
- Generación del archivo NodeSet XML.

## 9. Archivos del proyecto

| Archivo | Descripción |
|---|---|
| servidor_refrigeracion.py | Código fuente del servidor OPC UA. |
| ServidorRefrigeracion.NodeSet2.xml | Modelo de información OPC UA. |
| README.md | Documentación del servidor. |

## 10. Conclusión

Se ha desarrollado un servidor OPC UA capaz de simular y monitorizar el funcionamiento del sistema de refrigeración de una cámara frigorífica.

El servidor dispone de un modelo de información propio y permite consultar sus variables mediante clientes OPC UA, facilitando su futura integración con el resto de servidores del proyecto FROST-CTRL.
