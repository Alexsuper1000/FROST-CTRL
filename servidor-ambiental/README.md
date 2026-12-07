# FROST-CTRL – Servidor OPC UA ambiental

**Autor:** Alex Marco  
**Asignatura:** Control de Producción Distribuida  
**Sprint:** 2

## 1. Descripción

Servidor OPC UA desarrollado en Python con `asyncua` para monitorizar las condiciones ambientales de una cámara frigorífica industrial. Simula la temperatura y la humedad y recibe los estados de la puerta y del compresor mediante un método OPC UA.

En el Sprint 2 se incorpora el modelo oficial OPC UA for Devices (DI), una alarma de temperatura elevada y la comprobación de la vigencia de los estados externos.

## 2. Requisitos y ejecución

- Python 3 (probado localmente con Python 3.13.1).
- Librería `asyncua`.
- Prosys OPC UA Browser para las pruebas individuales.

Desde la carpeta del servidor, con el entorno virtual activado:

```powershell
python -m pip install asyncua
python servidor_ambiental.py
```

El archivo `Opc.Ua.Di.NodeSet2.xml` debe encontrarse junto al programa Python. El programa genera automáticamente `ServidorAmbiental.NodeSet2.xml` al arrancar.

## 3. Conexión OPC UA

| Parámetro | Valor |
|---|---|
| Endpoint local | `opc.tcp://localhost:4841/frostctrl/ambiental/` |
| Puerto | 4841 |
| Namespace URI | `urn:frost-ctrl:servidor-ambiental` |
| Objeto | `Ambiente` |
| Seguridad de las pruebas locales | None / Anonymous |

La configuración actual es para pruebas locales. Para la integración desde otros ordenadores será necesario configurar un endpoint accesible en la red, los permisos correspondientes y acordar la seguridad. No se recomienda exponer el servidor sin cifrado a redes no confiables.

## 4. Modelo de información

| BrowseName | Tipo | Unidad | Descripción |
|---|---|---|---|
| `TemperatureC` | Double | °C | Temperatura ambiental simulada. |
| `HumidityPct` | Double | % HR | Humedad relativa simulada. |
| `HighTemperatureAlarm` | Boolean | — | Alarma básica de temperatura elevada. |
| `ProcessStateValid` | Boolean | — | Indica si los estados externos siguen vigentes. |
| `ReceivedDoorOpen` | Boolean | — | Último estado de la puerta recibido. |
| `ReceivedCompressorOn` | Boolean | — | Último estado del compresor recibido. |

Las variables son de lectura para los clientes. Las mediciones incluyen propiedades `EngineeringUnits` con estructuras `EUInformation`.

Los clientes deben resolver el índice de namespace mediante su URI y localizar los nodos por sus BrowseNames. El índice observado en Prosys es 2, pero no debe considerarse fijo.

## 5. Método OPC UA

`Ambiente.UpdateProcessState(DoorOpen, CompressorOn)` recibe dos booleanos en este orden:

| Argumento | True | False |
|---|---|---|
| `DoorOpen` | Puerta abierta | Puerta cerrada |
| `CompressorOn` | Compresor encendido | Compresor apagado |

El método no devuelve valores de salida. Los argumentos incluyen nombres y descripciones visibles en Prosys.

El cliente central deberá enviar ambos estados válidos al recibir cambios y también periódicamente, aunque no cambien (intervalo propuesto: 5 segundos). Si alguno de los estados de origen deja de ser fiable, no debe seguir renovando datos obsoletos como si fueran válidos.

## 6. Simulación ambiental

La simulación parte de 4 °C y 85 % de humedad relativa, con actualizaciones cada 2 segundos. La temperatura se limita al intervalo de 2 a 8 °C y la humedad al de 70 a 95 %.

| Puerta | Compresor | Variación térmica por actualización |
|---|---|---:|
| Cerrada | Apagado | +0,05 °C |
| Abierta | Apagado | +0,55 °C |
| Cerrada | Encendido | -0,30 °C |
| Abierta | Encendido | +0,20 °C |

La humedad conserva una variación aleatoria de hasta ±0,4 puntos porcentuales por actualización.

La alarma se activa a partir de 6 °C y se desactiva al alcanzar 5,5 °C o menos. La diferencia entre ambos umbrales constituye una histéresis que evita cambios repetitivos de la alarma cerca del límite.

Antes de la primera llamada al método y tras 60 segundos sin recibir estados, `ProcessStateValid` es `False` y la evolución térmica se detiene. Una llamada válida permite reanudarla. La humedad sigue actualizándose. Los valores recibidos no deben interpretarse como estados actuales cuando `ProcessStateValid` es `False`.

Los coeficientes y límites son didácticos y no representan un modelo térmico industrial certificado. La alarma es una variable booleana básica, no una implementación completa de OPC UA Alarms & Conditions.

## 7. Companion Specification: OPC UA for Devices (DI)

Se importa el NodeSet oficial de DI y se crea un subtipo propio, `EnvironmentalSensorType`, derivado de `DeviceType`. Su instancia `EnvironmentalSensor` se encuentra en `DeviceSet` y contiene propiedades normalizadas de identificación:

- Manufacturer: FROST-CTRL.
- Model: Environmental Sensor.
- SerialNumber: ENV-001.
- HardwareRevision: 1.0.
- SoftwareRevision: 2.0.
- DeviceRevision: 1.0.
- DeviceManual: vacío.
- RevisionCounter: -1.

Los identificadores corresponden a un dispositivo simulado. La temperatura y la humedad se vinculan al sensor mediante referencias a los nodos originales, sin duplicar las mediciones.

Fuente del modelo oficial: [OPC Foundation – UA-Nodeset, rama v1.04, DI](https://github.com/OPCFoundation/UA-Nodeset/tree/v1.04/DI). Se deben conservar los avisos de licencia del archivo oficial y acordar la versión de DI con el resto del equipo.

## 8. NodeSet XML

- `Opc.Ua.Di.NodeSet2.xml`: modelo oficial importado por el servidor.
- `ServidorAmbiental.NodeSet2.xml`: modelo propio exportado al iniciar el programa.

El modelo propio utiliza referencias al namespace `http://opcfoundation.org/UA/DI/`. Para reutilizarlo en otro entorno se necesita también el modelo DI compatible. Los índices de namespace del XML pueden diferir de los índices durante la ejecución.

La exportación revisada antes del cambio de nombres de argumentos no incluía la declaración formal `Models/RequiredModel`. La reimportación independiente y la validación completa contra el esquema XSD están pendientes. El XML describe el modelo de información; la lógica de simulación y del método se encuentra en Python.

## 9. Pruebas

En las pruebas individuales con Prosys se ha comprobado:

- Conexión al servidor y monitorización de las seis variables con estado GOOD.
- Ejecución del método OPC UA.
- Calentamiento de 4 a 8 °C con la puerta abierta y el compresor apagado.
- Enfriamiento hasta 2 °C con la puerta cerrada y el compresor encendido.
- Activación y recuperación de la alarma de temperatura.
- Caducidad de los estados externos y recuperación tras una nueva llamada.
- Importación de DI, visualización del sensor y comprobación de sus propiedades y referencias.
- Visualización de los nombres y descripciones de los argumentos.
- Calentamiento y activación de la alarma tras incorporar DI y nombrar los argumentos (7,30 °C en la captura de comprobación).

Quedan pendientes la prueba final de enfriamiento tras la última modificación, la revisión de la exportación definitiva, la verificación de las restantes combinaciones térmicas y la integración conjunta con el cliente central y los otros servidores.

## 10. Archivos

| Archivo | Función |
|---|---|
| `servidor_ambiental.py` | Servidor, modelo y simulación. |
| `ServidorAmbiental.NodeSet2.xml` | Modelo de información propio. |
| `Opc.Ua.Di.NodeSet2.xml` | Modelo oficial DI. |
| `README.md` | Documentación e instrucciones. |
