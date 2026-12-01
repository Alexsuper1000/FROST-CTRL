# FROST-CTRL · Cliente OPC UA

Cliente de terminal para comprobar la comunicación con los sensores de la cámara frigorífica. Abre una sesión por servidor activo, lee cada variable al conectar y muestra los cambios que recibe por suscripción.

## Instalación y ejecución

Desde la raíz del repositorio en PowerShell, con Python disponible:

```powershell
python -m venv carlos_cliente-opcua\.venv
.\carlos_cliente-opcua\.venv\Scripts\python.exe -m pip install -r carlos_cliente-opcua\requirements.txt
```

Arranca el servidor ambiental en una terminal. Al iniciar, el script del servidor vuelve a generar su NodeSet XML junto a su archivo Python.

```powershell
.\carlos_cliente-opcua\.venv\Scripts\python.exe -X utf8 servidor-ambiental\servidor_ambiental.py
```

En otra terminal, desde la misma carpeta:

```powershell
.\carlos_cliente-opcua\.venv\Scripts\python.exe -X utf8 carlos_cliente-opcua\cliente_opcua.py
```

Pulsa **Ctrl+C** para detener cada proceso. El cliente muestra primero una lectura marcada como `inicial`. La primera notificación de la suscripción puede repetir ese valor. El cliente pide un intervalo de publicación de 500 ms y el servidor ambiental genera datos cada 2 s.

## Tabla de comunicación

| Servidor | Endpoint y puerto | Namespace URI | Objeto en `Objects` | Variables, tipos y unidades | Actualización |
|---|---|---|---|---|---|
| Ambiental · Alex | `opc.tcp://localhost:4841/frostctrl/ambiental/` (4841) | `urn:frost-ctrl:servidor-ambiental` | `Ambiente` | `TemperatureC` · `Double` · °C. `HumidityPct` · `Double` · %. | 2 s |
| Refrigeración · Vicent | Por confirmar | Por confirmar | Por confirmar | Estado del compresor, temperatura del compresor y consumo eléctrico. BrowseNames, tipos y unidades por confirmar. | Por confirmar |
| Acceso y carga · Alejandro | Por confirmar | Por confirmar | Por confirmar | Estado de la puerta, tiempo de apertura y temperatura de los productos. BrowseNames, tipos y unidades por confirmar. | Por confirmar |

En el NodeSet ambiental, los NodeIds de `Ambiente`, `TemperatureC` y `HumidityPct` son `ns=1;i=1`, `ns=1;i=2` y `ns=1;i=3`, respectivamente. Ese índice corresponde a la tabla del XML. En la sesión probada, el servidor publicó el namespace con índice 2. El cliente obtiene el índice a partir de la URI y navega por los BrowseNames que usa el código del servidor.

La estructura propuesta para acordar con el equipo es `Objects → objeto de subsistema → variables`, con URI propia por servidor, BrowseNames y tipos documentados, y `EngineeringUnits` para las magnitudes con unidad. Hay que confirmar la compatibilidad con los modelos de refrigeración y acceso cuando estén disponibles.

## Configuración

El cliente lee `config.json` junto al script. Para usar otra configuración, añade `--config ruta\del\archivo.json`. Para incorporar un servidor, completa su endpoint, URI, BrowseName del objeto y variables. Para cada variable, usa su BrowseName como clave y añade `tipo` y, si corresponde, `unidad`. Después pon `activo` a `true`.

El endpoint ambiental actual se usa en local. Para probar con otro equipo, el servidor debe escuchar en una dirección accesible en la red del grupo y el cliente debe utilizar la dirección y el puerto publicados. Confirma los datos con el responsable de cada servidor.

## Pruebas y estado

| Prueba | Resultado |
|---|---|
| Servidor ambiental del repositorio en localhost | Arrancó desde una copia temporal que permitió generar el XML fuera del repositorio. |
| Lectura y suscripción desde la terminal | Se recibieron ambos nodos como `Double` y sus valores cambiaron. Por ejemplo, la temperatura pasó de 4,39 a 4,51 °C y la humedad de 84,48 a 84,53 %. |
| Desconexión y reinicio | Tras cerrar el servidor, el cliente registró el fallo, reintentó y recibió datos al reiniciarlo. |
| Dos conexiones simultáneas | Un segundo servidor simulado de prueba, con un nodo `Boolean` y un índice de namespace distinto, siguió enviando cambios durante la caída del ambiental. |
| Cierre | La cancelación cerró las sesiones de la prueba y Ctrl+C en la terminal mostró `Cliente detenido`. |
| Prosys OPC UA Browser | El navegador encontró el endpoint ambiental. Queda completar el diálogo de conexión y comprobar los valores en el árbol. |
| Refrigeración y acceso | Pendientes de recibir sus servidores y NodeSets. |

Para validar en Prosys, inicia el servidor, conecta a su endpoint y confirma el diálogo de la sesión local. Abre `Objects` y despliega el objeto del subsistema, que para el ambiental se muestra como **Ambiente de la camara frigorifica**. Comprueba los BrowseNames, tipos y valores desde **Attributes and References**, y monitoriza las variables para comprobar los cambios. Repite con los tres servidores durante la prueba conjunta.

## Reutilización en el middleware

`monitorizar_servidor(config, entregar)` acepta una función que recibe el servidor, la variable, el valor, la unidad y el origen de la lectura. La terminal usa esa función para mostrar los datos. En el siguiente sprint el middleware puede usarla para guardar la última lectura o entregarla al cálculo de alertas.
