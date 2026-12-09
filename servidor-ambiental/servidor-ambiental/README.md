# FROST-CTRL – Servidor ambiental simplificado

## Instalación

Conserva una copia de la versión anterior. Sustituye `servidor_ambiental.py` y `ServidorAmbiental.NodeSet2.xml` por los archivos de esta carpeta. Conserva el `Opc.Ua.Di.NodeSet2.xml` oficial que ya tienes (el del repositorio ambiental declara DI 1.03.0). Los tres deben estar juntos. No se modifica ningún otro servidor ni el cliente de Carlos.

Con el entorno virtual habitual activado:

```powershell
python servidor_ambiental.py
```

Endpoint local: `opc.tcp://localhost:4841/frostctrl/ambiental/`. Namespace: `urn:frost-ctrl:servidor-ambiental`.

## Modelo y funcionamiento

El programa importa DI y después el modelo propio, que contiene las instancias, las variables, las descripciones, las unidades y el método. Python recupera los nodos existentes y vincula la función del método mediante `server.link_method`. Los atributos de ejecución se habilitan expresamente para el método importado. El XML propio ya no se sobrescribe durante el arranque.

Se conservan los NodeIds propios numéricos 1–21, los BrowseNames y las seis variables originales: `TemperatureC`, `HumidityPct`, `HighTemperatureAlarm`, `ProcessStateValid`, `ReceivedDoorOpen`, `ReceivedCompressorOn`. `UpdateProcessState(DoorOpen, CompressorOn)` conserva los dos booleanos en ese orden, sin resultados. El sensor DI comparte las mediciones originales y no las duplica. Los índices de namespace en ejecución se resuelven por URI; el XML usa sus propios índices.

La temperatura comienza en 4 °C y la humedad en 85 %. Cada 2 segundos, con estados vigentes, la temperatura varía +0,05 °C (puerta cerrada/compresor apagado), +0,55 °C (abierta/apagado), -0,30 °C (cerrada/encendido), +0,20 °C (abierta/encendido). Límites 2–8 °C. Humedad aleatoria ±0,4 puntos, limitada a 70–95 %. Alarma activa desde 6 °C y recuperación a 5,5 °C o menos. Tras 60 segundos sin estados válidos se congela la evolución térmica y `ProcessStateValid` pasa a False; los últimos estados recibidos no deben interpretarse como actuales.

## Temario

Práctica 5, págs. 9–12: asyncio, servidor y namespace; págs. 17–18: importar XML y recuperar instancias con `get_node` y `get_child`; pág. 13: simulación con `random.uniform` y `write_value`. `@uamethod`, `link_method` y los atributos de ejecución son operaciones de la API necesarias para mantener el método del proyecto; no se muestran literalmente en esa práctica. `time.monotonic`, `Path` y `nonlocal` son auxiliares ya utilizados en el programa anterior.

## Validación

Se comprobó la sintaxis de Python, la estructura XML, las referencias internas, los seis nombres y tipos, los argumentos del método y nueve casos aislados de simulación (cuatro combinaciones, activación y recuperación de alarma, caducidad y límites). No se realizó una prueba real de importación OPC UA ni de integración: asyncua no está instalado en el entorno de revisión. Antes de publicar, probar en Prosys la conexión, las unidades, la identificación DI, el método y las alarmas; posteriormente ejecutar los otros tres programas. Uso local sin cifrado, no exponer a redes no confiables.
