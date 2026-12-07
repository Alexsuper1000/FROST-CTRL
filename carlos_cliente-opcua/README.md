# FROST-CTRL · Cliente central OPC UA

Cliente de terminal de Carlos Cantó para el Sprint 2. Abre una sesión y una suscripción por servidor, mantiene una lectura actual por señal y coordina acceso y refrigeración con el servidor ambiental. Cada servidor sigue siendo responsable de su control.

## Instalación y arranque

Desde la raíz del repositorio en PowerShell, con Python 3.13 (probado con 3.13.1):

```powershell
Set-Location .\carlos_cliente-opcua
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -X utf8 cliente_opcua.py
```

La única dependencia directa es `asyncua==2.1.0`. Usa `--detalle` para mostrar las lecturas, `--sin-terminal` para ejecutar sin teclado y `--config ruta\config.json` para cambiar la configuración. Escribe `salir` o pulsa **Ctrl+C** para cerrar las sesiones.

### Preparar las copias de laboratorio

Ambiental y Acceso regeneran los XML cuando arrancan. Desde la carpeta de Carlos, crea copias locales antes de ejecutar los servidores:

```powershell
$copias = Join-Path (Get-Location) '.pruebas-sprint2\servidores'
New-Item -ItemType Directory -Path $copias
Copy-Item -LiteralPath '..\servidor-ambiental','..\Servidor-refrigeración','..\servidor-acceso' -Destination $copias -Recurse
.\.venv\Scripts\python.exe -B -X utf8 "$copias\Servidor-refrigeración\servidor_refrigeracion.py" --descargar-modelos --ref 49ad7277f31ff789104d40f455541d340058e18c
```

En PowerShell, abre una terminal por programa y sitúate en la carpeta de Carlos. Ejecuta un comando en cada terminal:

```powershell
.\.venv\Scripts\python.exe -B -X utf8 .\.pruebas-sprint2\servidores\servidor-ambiental\servidor_ambiental.py
.\.venv\Scripts\python.exe -B -X utf8 .\.pruebas-sprint2\servidores\Servidor-refrigeración\servidor_refrigeracion.py
.\.venv\Scripts\python.exe -B -X utf8 .\.pruebas-sprint2\servidores\servidor-acceso\servidor_acceso.py
.\.venv\Scripts\python.exe -B -X utf8 .\cliente_opcua.py --detalle
```

Si los servidores están en marcha en los equipos del grupo, basta con configurar sus endpoints y arrancar el cliente. El cliente carga su configuración junto al script y funciona desde una copia limpia con los requisitos instalados.


## Contrato de comunicación

| Subsistema | Endpoint de laboratorio | Namespace URI | Objeto en Objects | Periodo |
|---|---|---|---|---|
| Ambiental · Alex | `opc.tcp://localhost:4841/frostctrl/ambiental/` | `urn:frost-ctrl:servidor-ambiental` | `Ambiente` | Simula y publica cada 2 s. Estados externos válidos durante 60 s desde el último envío. |
| Refrigeración · Vicent | `opc.tcp://localhost:4842/frostctrl/refrigeracion/` | `urn:frost-ctrl:servidor-refrigeracion` | `Compresor` | Simula y consulta al ambiental cada 2 s. Al fallar la lectura desactiva la demanda automática y vuelve a intentar tras 3 s. |
| Acceso · Alejandro | `opc.tcp://localhost:4843/frostctrl/acceso/` | `urn:frost-ctrl:servidor-acceso` | `Acceso` | Puerta y mercancía por método. Tiempo y alarma cada 1 s. |

Los identificadores numéricos de la tabla son del **servidor ejecutado**. En la prueba el namespace propio fue `ns=2` en los tres. Los XML de aplicación usan el índice de su propia tabla, en general `ns=1`. El cliente resuelve URI y BrowseName en cada sesión. El objeto de cada subsistema usa `i=1` en su namespace propio.

| Subsistema | BrowseName | i= | Tipo | Unidad | Función |
|---|---|---:|---|---|---|
| Ambiental | `TemperatureC` | 2 | Double | °C | Aire interior |
| Ambiental | `HumidityPct` | 3 | Double | % | Humedad relativa |
| Ambiental | `HighTemperatureAlarm` | 8 | Boolean | — | Activa a ≥6 °C, rearme a ≤5,5 °C |
| Ambiental | `ProcessStateValid` | 9 | Boolean | — | Vigencia de la pareja recibida |
| Ambiental | `ReceivedDoorOpen` | 10 | Boolean | — | Última puerta recibida |
| Ambiental | `ReceivedCompressorOn` | 11 | Boolean | — | Último compresor recibido |
| Refrigeración | `CompressorOn` | 2 | Boolean | — | Estado del compresor |
| Refrigeración | `TemperatureC` | 3 | Double | °C | Temperatura del equipo |
| Refrigeración | `PowerConsumptionKW` | 4 | Double | kW | Potencia instantánea |
| Refrigeración | `AutomaticMode` | 7 | Boolean | — | Modo automático |
| Refrigeración | `AmbientTemperatureC` | 8 | Double | °C | Última temperatura leída de Alex |
| Refrigeración | `CommunicationError` | 9 | Boolean | — | Fallo de lectura Vicent → Alex |
| Refrigeración | `EnergyConsumptionKWh` | 10 | Double | kWh | Energía acumulada |
| Refrigeración | `OverheatingAlarm` | 11 | Boolean | — | Sobrecalentamiento del equipo |
| Refrigeración | `StartThresholdC` | 12 | Double | °C | Arranque automático a ≥6 °C |
| Refrigeración | `StopThresholdC` | 13 | Double | °C | Parada automática a ≤3 °C |
| Refrigeración | `OverheatingThresholdC` | 14 | Double | °C | Alarma a ≥70 °C |
| Refrigeración | `RecoveryThresholdC` | 15 | Double | °C | Rearme a ≤60 °C |
| Acceso | `DoorOpen` | 2 | Boolean | — | Estado de la puerta |
| Acceso | `ProductQuantity` | 3 | Int64 | uds. | Cantidad simulada |
| Acceso | `DoorOpenTime` | 4 | Double | s | Tiempo desde la apertura |
| Acceso | `DoorOpenAlarm` | 5 | Boolean | — | Activa desde 30 s de apertura |

El ambiental y la refrigeración publican `EngineeringUnits` para sus magnitudes. Las unidades de acceso se deducen del código y de su semántica. La copia oficial de acceso no publica `EngineeringUnits` para duración o cantidad.

| Destino | Método | i= | Entradas en orden | Salida | Uso |
|---|---|---:|---|---|---|
| Ambiental | `UpdateProcessState` | 6 | `DoorOpen: Boolean`, `CompressorOn: Boolean` | Ninguna | Enlace automático de Carlos |
| Refrigeración | `StartCompressor` | 30 | Ninguna | Ninguna | `encender`. Pasa a manual, puede devolver `BadInvalidState` si hay sobrecalentamiento. |
| Refrigeración | `StopCompressor` | 31 | Ninguna | Ninguna | `apagar`. Pasa a manual. |
| Refrigeración | `EnableAutomatic` | 32 | Ninguna | Ninguna | `automatico` |
| Refrigeración | `EnableManual` | 33 | Ninguna | Ninguna | `manual` |
| Acceso | `AbrirPuerta` | 6 | Ninguna | Ninguna | `abrir` |
| Acceso | `CerrarPuerta` | 7 | Ninguna | Ninguna | `cerrar` |
| Acceso | `CargarMercancia` | 8 | Cantidad escalar Int64, sin nombre en el atributo OPC UA | Ninguna | `cargar N`, con N positivo |
| Acceso | `DescargarMercancia` | 10 | Cantidad escalar Int64, sin nombre en el atributo OPC UA | Ninguna | `descargar N`, con N positivo |

También puedes escribir `estado` o `ayuda`. Los controles invocan únicamente métodos descubiertos en el servidor. El servidor de acceso permite que una descarga deje un saldo negativo: el cliente valida el argumento positivo, la regla de inventario corresponde al responsable del servidor.

## Cómo se coordinan

1. **Acceso → Carlos** publica `DoorOpen`. **Refrigeración → Carlos** publica `CompressorOn`.
2. **Carlos → Ambiental** llama a `UpdateProcessState` cuando cambia cualquiera de los dos estados o al cumplirse `actualizacion_s` desde el último intento. El valor inicial es 5 s. Una única tarea serializa el envío y agrupa cambios concurrentes.
3. **Ambiental → Refrigeración** se realiza por lectura directa de Vicent sobre `Ambiente/TemperatureC`. El servidor de refrigeración no ofrece un método para recibirla. Carlos lee ambas temperaturas y el eco `AmbientTemperatureC`. Tampoco sustituye la lógica automática de Vicent.
4. Si falta un estado Bueno y vigente, Carlos cesa el envío de la pareja. Alex conserva los ecos antiguos y pone `ProcessStateValid=False` cuando caducan. Durante una avería ese nodo puede seguir en True hasta el vencimiento del plazo local de Alex.

Cada servidor tiene su tarea de conexión y reconexión. Se solicita publicación cada 500 ms y keepalive de 4 s. `caducidad_s` vigila la llegada de publicaciones de la suscripción (15 s por omisión), lo que mantiene válido un Boolean estable. Una notificación mala retira el valor. Al reconectar se redescubren el namespace y los nodos, se leen valores iniciales y se crean suscripciones nuevas. El teclado lo atiende un hilo que solo entrega órdenes al bucle asíncrono.

`ClienteCentral.instantanea()` entrega al futuro middleware las variables agrupadas por servidor, con valor, calidad, tipo, unidad, fecha de recepción y origen. Las señales no disponibles se exponen como `valor=None`. También se puede pasar un callback sencillo a `ClienteCentral(config, entregar)`, con los argumentos servidor, variable, valor, unidad y origen. La terminal diferencia `[ALARMA]`, `[COMUNICACIÓN]`, `[COORDINACIÓN]` y `[ORDEN]`. Cada alarma de proceso se registra al detectar su estado inicial o un cambio.

## Configuración en varios ordenadores

En `config.json`, cambia solo los `endpoint` a los nombres o IP de cada equipo y conserva las rutas y las URI reales. Si un servidor está deshabilitado temporalmente, pon su `activo` a `false`. Los responsables de los servidores deben configurar sus direcciones de escucha y permitir los puertos acordados para la red de prácticas. Vicent tiene además un `ambiental_endpoint` propio que debe apuntar a la máquina de Alex. Cambiar solo el cliente de Carlos no cambia ese enlace.

La prueba con `NoSecurity` se hizo en loopback. La conexión distribuida requiere comprobar conectividad y la configuración de seguridad de cada servidor en la red del equipo. No se verificó entre ordenadores.

## Companion Specifications y diferencias detectadas

- **Ambiental** importa DI 1.03.0. Se navegó hasta `DeviceSet/EnvironmentalSensor` y se verificó que el sensor referencia los mismos NodeIds de temperatura y humedad que el objeto Ambiente.
- **Refrigeración** se validó con Core informado por asyncua 1.05.07 y los modelos oficiales DI 1.04.0, IA 1.01.2 y Machinery 1.03.0. Se comprobó `Identification` mediante el tipo oficial `MachineryComponentIdentificationType` (i=1005 en Machinery). El XML exportado por el SDK emitió un aviso genérico sobre valores complejos. El cliente descubre el modelo en la sesión. Son comprobaciones parciales, sin certificación de conformidad.
- **Acceso** publica el modelo propio. En `7e87196`, su README y su XML versionado siguen describiendo una versión con una sola señal. El Python Sprint 2 exporta el modelo vivo ampliado y sus nueve nodos de proceso entre variables, métodos y objeto. Se verificaron los tipos y métodos en la instancia. El servidor publica cantidad, sin temperatura de mercancías.
- **Versiones locales**. Después de normalizar CRLF/LF, Ambiental y el cliente original coincidían con la versión oficial. Diferían el Python de Acceso y los tres archivos de Refrigeración. Las pruebas usaron copias de `7e87196`; el árbol original del equipo quedó intacto.

## Prueba integral

Con los puertos 4841–4843 libres, sigue la preparación de laboratorio y ejecuta desde la carpeta de Carlos:

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -u prueba_sprint2.py --modelos-refrigeracion '.pruebas-sprint2\servidores\Servidor-refrigeración'
```

La prueba toma los servidores del repositorio contiguo. Puedes cambiar la raíz mediante `--servidores`. Copia los archivos necesarios a una carpeta aislada nueva, arranca cuatro programas y verifica sesiones, lecturas, firmas de métodos, control, alarmas, caducidad, caídas, recuperación y cierre. Guarda los registros localmente en `.pruebas-sprint2`. Una caída deliberada puede producir una traza de transporte en asyncua. El cliente debe seguir atendiendo a los otros servidores y reconectar.

La versión de referencia de los servidores es [7e87196](https://github.com/Alexsuper1000/FROST-CTRL/commit/7e8719617eb3c3932b0094e7ff277e523eab5077). La configuración distribuida entre ordenadores sigue pendiente de prueba. Los registros de laboratorio y las copias de los servidores son locales.

### Resultado de validación del Sprint 2

- Conexión simultánea, 22 señales, 9 métodos, ciclo de puerta y compresor automático, mandos manuales y carga/descarga.
- Activación y rearme de las alarmas de puerta, ambiente y sobrecalentamiento. ProcessStateValid continuo durante 65 s.
- Desconexión y reconexión de los tres servidores, recuperación de suscripciones y coordinación, cierre ordenado del cliente y los tres servidores.
- DI ambiental y tipo de identificación Machinery verificados en vivo, con Python 3.13.1 y asyncua 2.1.0.
