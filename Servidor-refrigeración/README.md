# FROST-CTRL – Servidor de refrigeración (Sprint 2)

**Responsable:** Vicent Briones Cano  
**Tecnología:** Python y OPC UA (asyncua)

Servidor simulado del sistema de refrigeración de una cámara frigorífica industrial. Controla el compresor a partir de la temperatura ambiental, permite órdenes manuales y publica variables para el cliente central.

## Archivos

| Archivo | Función |
| --- | --- |
| `servidor_refrigeracion.py` | Toda la programación: configuración, validación e importación de modelos oficiales, control, métodos OPC UA y comunicación ambiental. |
| `ServidorRefrigeracion.NodeSet2.xml` | Modelo de información propio del servidor (fuente que importa el Python). |
| `Opc.Ua.Di.NodeSet2.xml` | Modelo oficial OPC UA for Devices (DI). |
| `Opc.Ua.IA.NodeSet2.xml` | Modelo oficial OPC UA for Industrial Automation (IA). |
| `Opc.Ua.Machinery.NodeSet2.xml` | Modelo oficial OPC UA for Machinery. |
| `manifest.json` | Si se usa la descarga integrada, registra la revisión oficial, versiones y hashes SHA-256 de los modelos descargados. |
| `requirements.txt` | Dependencia Python; se puede utilizar el archivo general del repositorio si es compatible. |

Los tres XML oficiales y el manifiesto pueden estar junto al Python o dentro de la carpeta `CompanionSpecs/` de la versión anterior. Mantener los tres XML juntos y conservar sus avisos de licencia. No se necesitan `control.py`, `modelos.py` ni un `config.json` para este servidor: su contenido se ha incorporado al Python principal. El NodeSet propio sigue siendo un archivo XML separado, porque es el modelo de información OPC UA.

## Instalación y ejecución

Desde la carpeta del servidor:

```cmd
py -m pip install -r requirements.txt
```

La versión requerida en el Sprint 2 anterior es `asyncua>=2.0.1,<3`. Si el repositorio tiene un requirements general compatible, utilizar ese archivo. Si se conservan los XML oficiales ya instalados, no es necesario descargarlos de nuevo. Si faltan, ejecutar:

```cmd
py servidor_refrigeracion.py --descargar-modelos
```

Se descargan de OPCFoundation/UA-Nodeset, usando la misma referencia temporal del Sprint 2 anterior (2024-12-01), y se valida su relación de dependencias. Se puede validar una instalación existente mediante:

```cmd
py servidor_refrigeracion.py --validar-modelos
```

Arrancar primero el servidor ambiental real o el servidor ambiental de prueba del Sprint 2 anterior, y después:

```cmd
py servidor_refrigeracion.py
```

Conectar Prosys OPC UA Browser al endpoint `opc.tcp://localhost:4842/frostctrl/refrigeracion/`. En las pruebas locales se utiliza conexión sin seguridad y acceso anónimo; no se trata de una configuración de producción.

Para validar y exportar el modelo cargado sin abrir el puerto:

```cmd
py servidor_refrigeracion.py --solo-modelo
```

La exportación `ServidorRefrigeracion.Exportado.NodeSet2.xml` es una evidencia opcional; no sustituye al NodeSet fuente. Para probar el sobrecalentamiento desde una temperatura inicial elevada se puede arrancar con `--temperatura-inicial 75`.

## Configuración e integración

| Parámetro | Valor por defecto |
| --- | --- |
| Endpoint refrigeración | `opc.tcp://localhost:4842/frostctrl/refrigeracion/` |
| Namespace refrigeración | `urn:frost-ctrl:servidor-refrigeracion` |
| Endpoint ambiental | `opc.tcp://localhost:4841/frostctrl/ambiental/` |
| Namespace ambiental | `urn:frost-ctrl:servidor-ambiental` |
| Ruta de lectura ambiental | `Objects/Ambiente/TemperatureC` |
| Periodo de simulación y lectura | 2 s |
| Umbral de encendido / apagado | 6 °C / 3 °C |
| Alarma térmica / recuperación | 70 °C / 60 °C |

Los parámetros están al inicio de `servidor_refrigeracion.py`, en `CONFIG`. Para ejecutar en equipos separados, adaptar endpoints y direcciones de red, y verificar conectividad. El servidor resuelve el namespace ambiental por URI, sin asumir un índice fijo. La integración con el servidor ambiental real de Alex y el método `UpdateProcessState` a través del middleware de Carlos queda pendiente de prueba conjunta.

## Modelo OPC UA

Objeto `Compresor`. Los identificadores numéricos de los nodos anteriores se conservan. El índice de namespace de ejecución se debe resolver por URI (habitualmente `ns=2`); en el XML de aplicación el índice propio es `ns=1`.

| BrowseName | ID numérico | Tipo / unidad |
| --- | ---: | --- |
| `CompressorOn` | 2 | Boolean |
| `TemperatureC` | 3 | Double, °C |
| `PowerConsumptionKW` | 4 | Double, kW |
| `AutomaticMode` | 7 | Boolean |
| `AmbientTemperatureC` | 8 | Double, °C |
| `CommunicationError` | 9 | Boolean |
| `EnergyConsumptionKWh` | 10 | Double, kWh |
| `OverheatingAlarm` | 11 | Boolean |
| `StartThresholdC` | 12 | Double, °C |
| `StopThresholdC` | 13 | Double, °C |
| `OverheatingThresholdC` | 14 | Double, °C |
| `RecoveryThresholdC` | 15 | Double, °C |

La identificación `Identification` (ID 100) utiliza el tipo oficial `MachineryComponentIdentificationType`, con propiedades Manufacturer, Model, SerialNumber y ProductCode. Se validan los modelos requeridos, versiones, fechas, referencias al Core e importación estricta. Se verifica el tipo oficial y los BrowseNames DI. Si el SDK no comunica la versión del Core, se indica expresamente; la comprobación de referencias no certifica una versión del Core. Esta incorporación no equivale a certificar toda la Companion Specification Machinery.

## Funcionamiento

- **Automático:** enciende con temperatura ambiental mayor o igual a 6 °C; apaga con temperatura menor o igual a 3 °C. Entre ambos límites conserva la demanda anterior.
- **Manual:** las órdenes de encendido y apagado no dependen de la temperatura ambiental. La protección térmica permanece activa.
- **Sobrecalentamiento:** a partir de 70 °C se activa la alarma booleana y se detiene el compresor. Se desactiva a 60 °C o menos. En manual se requiere una nueva orden de arranque; en automático puede reanudarse si existe demanda válida. No se implementa el sistema completo de OPC UA Alarms & Conditions.
- **Energía:** se integra la potencia del intervalo anterior multiplicada por el tiempo transcurrido en segundos y dividida por 3600. El resultado en kWh permanece constante con el compresor apagado y se reinicia al reiniciar el proceso.
- **Comunicación:** si falla la lectura ambiental, se activa `CommunicationError` y se detiene el compresor en automático. Se reintenta la conexión. El modo manual permite control explícito con protección térmica.

### Métodos OPC UA

| Método | ID | Acción |
| --- | ---: | --- |
| `StartCompressor` | 30 | Pasa a manual y arranca si no hay sobrecalentamiento; en caso contrario devuelve BadInvalidState. |
| `StopCompressor` | 31 | Pasa a manual y detiene el compresor. |
| `EnableAutomatic` | 32 | Activa el control automático. |
| `EnableManual` | 33 | Activa el control manual, manteniendo el estado actual si la protección lo permite. |

Los cuatro métodos no requieren argumentos de entrada ni devuelven valores de salida.

## Pruebas realizadas

El 7 de diciembre de 2026 se realizaron las siguientes comprobaciones con Prosys OPC UA Browser y el servidor ambiental de prueba, sobre la versión modular del Sprint 2:

| Prueba | Resultado comunicado |
| --- | --- |
| Identificación mediante Machinery | Tipo oficial comprobado en la prueba de integración y visible en Prosys. |
| Encendido manual | Compresor activo; 1,63 kW y temperatura del compresor de 45,38 °C observados. |
| Activación de automático | `AutomaticMode = true`. |
| Histéresis ambiental | 7 → 4 → 2 → 4 → 7 °C: ON → ON → OFF → OFF → ON. |
| Sobrecalentamiento | Al alcanzar el límite superior se activa la alarma y se apaga el compresor. |
| Recuperación térmica | Al descender a 60 °C se desactiva la alarma; en manual el compresor permanece apagado. |
| Energía acumulada | Aumentó de aproximadamente 0,1190 a 0,1327 kWh (0,0137 kWh); se mantuvo constante después de la parada. |
| Pérdida y recuperación de comunicación | Detectada; parada en automático y recuperación de la conexión confirmadas. |

Tras unificar los archivos Python y la configuración, se volvieron a ejecutar las 13 pruebas unitarias adaptadas de control, estructura XML y validación de dependencias mediante fixtures sintéticos: todas superadas. También se verificó la sintaxis del Python. La prueba OPC UA en vivo de esta versión unificada debe repetirse en el entorno local con asyncua y los modelos oficiales instalados antes de considerar confirmada la equivalencia completa. Las pruebas previas de Prosys no se atribuyen a la nueva versión sin repetirlas.

## Subida al repositorio

Subir el Python principal, este README, el NodeSet propio, los XML oficiales y su manifiesto si está disponible. Conservar requirements local si no existe uno compartido compatible. No subir `.venv/`, `__pycache__/`, `*.pyc`, ZIP ni exportaciones temporales. Los archivos de pruebas antiguos son opcionales y necesitan adaptar sus imports si se eliminan los módulos separados.
