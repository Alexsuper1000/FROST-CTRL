# FROST-CTRL - Servidor de acceso

**Responsable: Alejandro Salido.**

Servidor OPC UA que simula la apertura y el cierre de la puerta de una cámara
frigorífica. No utiliza sensores físicos. Esta versión publica únicamente
`DoorOpen`.

## Instalación y ejecución

Probado en Linux con Python 3.14.8 y `asyncua` 2.1.0.
Desde la raíz del repositorio:

```bash
cd servidor-acceso
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python servidor_acceso.py
```

Si el entorno ya está creado, basta con activarlo y ejecutar el programa.
Hay que activarlo de nuevo al abrir otra terminal. Para detener el servidor,
pulsar **Ctrl+C**.

En Windows, desde PowerShell dentro de `servidor-acceso`:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe servidor_acceso.py
```

## Modelo y conexión

| Parámetro | Valor |
|---|---|
| Nombre | FROST-CTRL - Servidor de Acceso |
| Endpoint | `opc.tcp://localhost:4843/frostctrl/acceso/` |
| Namespace URI | `urn:frost-ctrl:servidor-acceso` |
| Objeto bajo Objects | `Acceso` |
| Seguridad de la prueba local | None, usuario anónimo |

```text
Objects
└── Acceso
    └── DoorOpen
```

| Variable | Tipo OPC UA | Valor inicial | Significado |
|---|---|---|---|
| `DoorOpen` | Boolean | `False` | `True`: abierta; `False`: cerrada |

La puerta comienza cerrada y cambia de estado cada 10 segundos. El servidor
actualiza la variable; los clientes solo pueden leerla o suscribirse a sus cambios.

Al iniciar se genera `ServidorAcceso.NodeSet2.xml` junto al programa. Describe el
modelo y el valor inicial, no un historial. El archivo Python ejecuta la simulación.

## Prueba con Prosys OPC UA Browser

1. Dejar el servidor ejecutándose y conectar al endpoint indicado.
2. Seleccionar seguridad `None` y usuario anónimo.
3. Abrir `Objects → Acceso → DoorOpen`.
4. Pulsar con el botón derecho en `DoorOpen` y seleccionar **Monitor Data**.
5. Comprobar que cambia entre `True` y `False` cada 10 segundos, con calidad `GOOD`.

Alejandro ha realizado esta prueba local y confirmado la recepción de los cambios.
También se ha comprobado que el XML está bien formado y contiene el objeto,
la variable Boolean y su valor inicial `False`.

## Integración con Carlos

El cliente debe resolver el índice del namespace a partir de su URI y navegar por
los BrowseNames `Acceso` y `DoorOpen`. No debe fijar el índice numérico del namespace.
La tabla anterior contiene los datos de conexión y el significado de la variable.

`localhost` se refiere al ordenador que ejecuta el cliente. Para conectar desde
otro equipo habrá que acordar la dirección de escucha y la dirección de conexión
en la red del grupo. La integración con el middleware sigue pendiente.
