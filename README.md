# FROST-CTRL – Servidor Ambiental OPC UA

## 1. Descripción del proyecto

Servidor OPC UA desarrollado en Python para la monitorización ambiental de una cámara frigorífica.

El servidor simula las condiciones ambientales mediante dos variables: temperatura y humedad relativa. Los valores se actualizan automáticamente cada 2 segundos.

## 2. Tecnologías utilizadas

- Python 3.13.
- Librería `asyncua` para implementar el servidor OPC UA.
- Prosys OPC UA Browser para conectar y visualizar las variables.
- XML NodeSet 2 para exportar el modelo de información.

## 3. Variables ambientales

El servidor contiene un objeto principal denominado `Ambiente`, que agrupa las siguientes variables:

| Variable | Descripción | Tipo | Unidad |
|---|---|---|---|
| TemperatureC | Temperatura ambiental | Double | °C |
| HumidityPct | Humedad relativa | Double | % |

Valores iniciales:
- Temperatura: 4,0 °C.
- Humedad: 85 %.

## 4. Funcionamiento

El servidor genera valores ambientales simulados mediante variaciones aleatorias.

- Actualización cada 2 segundos.
- Temperatura limitada entre 2 y 8 °C.
- Humedad limitada entre 70 y 95 %.
- Publicación de los valores mediante OPC UA.

No se utilizan sensores físicos; los valores son simulados por software.

## 5. Configuración del servidor

**Nombre:** FROST-CTRL - Servidor Ambiental

**Endpoint:**
`opc.tcp://localhost:4841/frostctrl/ambiental/`

**Espacio de nombres:**
`urn:frost-ctrl:servidor-ambiental`

## 6. Modelo de información OPC UA

El servidor configura los nodos y sus propiedades, incluyendo:

- Objeto Ambiente.
- Variables de temperatura y humedad.
- Descripciones de las variables.
- Unidades de ingeniería (EngineeringUnits).

El modelo de información se exporta automáticamente en formato NodeSet XML al iniciar el programa.

Archivo generado: `ServidorAmbiental.NodeSet2.xml`.

## 7. Instalación y ejecución

Activar el entorno virtual desde PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Instalar la dependencia si todavía no está instalada:

```powershell
python -m pip install asyncua
```

Ejecutar el servidor:

```powershell
python servidor_ambiental.py
```

Para detenerlo, pulsar `CTRL + C`.

## 8. Comprobación del funcionamiento

Se ha comprobado el funcionamiento mediante Prosys OPC UA Browser:

- Conexión correcta con el servidor.
- Visualización de las variables ambientales.
- Recepción de valores actualizados.
- Suscripción a las variables.
- Visualización de gráficas en tiempo real.

## 9. Archivos del proyecto

- `servidor_ambiental.py`: implementación del servidor y simulación ambiental.
- `ServidorAmbiental.NodeSet2.xml`: modelo de información exportado.
- `README.md`: documentación del proyecto.