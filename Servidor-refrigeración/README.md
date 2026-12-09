# Servidor de refrigeración · Sprint 2

El servidor lee la temperatura del aire del servidor ambiental. En automático, enciende el compresor a partir de 6 °C y lo apaga a 3 °C. Entre ambos límites conserva la decisión anterior. En manual se puede encender y apagar desde el cliente de Carlos.

La temperatura del compresor sube cuando está encendido y baja cuando está apagado. Si llega a 70 °C se activa la alarma y el equipo se apaga. La alarma se desactiva a 60 °C. El servidor también publica la potencia en kW y acumula la energía en kWh.

## Arranque

Desde la raíz, con el entorno del proyecto preparado:

```powershell
.\carlos_cliente-opcua\.venv\Scripts\python.exe -X utf8 'Servidor-refrigeración\servidor_refrigeracion.py'
```

Conéctate a `opc.tcp://localhost:4842/frostctrl/refrigeracion/` y abre el objeto `Compresor`. Sin comunicación con el ambiental el modo automático deja de pedir frío. Usa `--temperatura-inicial 75` si quieres probar la alarma al arrancar.

## Modelos XML

El servidor carga, por orden, DI, IA, Machinery y el NodeSet propio. Los tres modelos oficiales ya están en `CompanionSpecs`. El propio contiene las variables, los métodos y la identificación del compresor. El Python enlaza cada método con la función que lo ejecuta.

Los archivos oficiales proceden de esta [revisión de OPC Foundation](https://github.com/OPCFoundation/UA-Nodeset/tree/49ad7277f31ff789104d40f455541d340058e18c).
