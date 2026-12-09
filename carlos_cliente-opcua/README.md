# Cliente OPC UA · Sprint 2

El cliente lee y se suscribe a las variables de los tres servidores. También pasa al servidor ambiental el estado de la puerta y del compresor.

## Arranque en PowerShell

Desde la raíz del proyecto, prepara Python una vez:

```powershell
python -m venv carlos_cliente-opcua\.venv
.\carlos_cliente-opcua\.venv\Scripts\python.exe -m pip install -r carlos_cliente-opcua\requirements.txt
```

Abre cuatro terminales en esa misma carpeta. Ejecuta un comando en cada una:

```powershell
.\carlos_cliente-opcua\.venv\Scripts\python.exe -X utf8 servidor-ambiental\servidor_ambiental.py
.\carlos_cliente-opcua\.venv\Scripts\python.exe -X utf8 'Servidor-refrigeración\servidor_refrigeracion.py'
.\carlos_cliente-opcua\.venv\Scripts\python.exe -X utf8 servidor-acceso\servidor_acceso.py
.\carlos_cliente-opcua\.venv\Scripts\python.exe -X utf8 carlos_cliente-opcua\cliente_opcua.py
```

Ambiental y Acceso regeneran sus XML al arrancar. Si quieres conservar los XML versionados mientras haces la demo, ejecuta sus servidores desde una copia. Refrigeración carga los XML incluidos y puede arrancar sin Internet.

## Prueba de la puerta

Con el cliente recibiendo datos, abre otra terminal en la raíz y ejecuta:

```powershell
$pythonProyecto = '.\carlos_cliente-opcua\.venv\Scripts\python.exe'
& $pythonProyecto -X utf8 carlos_cliente-opcua\cliente_opcua.py --orden abrir
# Espera a ver el cambio de la puerta antes de cerrar.
& $pythonProyecto -X utf8 carlos_cliente-opcua\cliente_opcua.py --orden cerrar
```

Mira la terminal del cliente. Cambia `DoorOpen` y aparece `[COORDINACIÓN]` al informar al ambiental. Si dejas la puerta abierta 30 segundos, aparece `DoorOpenAlarm`. También puedes probar `--orden cargar 3`, `--orden descargar 2`, `--orden manual`, `--orden encender`, `--orden apagar` y `--orden automatico`.

## Cómo funciona

- `config.json` contiene las direcciones, los objetos y las variables. Se busca el índice del namespace por su URI.
- El cliente lee el valor inicial, se suscribe y guarda el último valor de cada variable.
- Si cambian la puerta o el compresor, el cliente llama a `UpdateProcessState`. Mientras haya datos válidos vuelve a enviarlos cada cinco segundos. Refrigeración lee la temperatura ambiental directamente.
- Si un servidor se cae, su conexión se reintenta. `instantanea()` deja sus valores como `None` para que una futura interfaz pueda distinguirlos de valores válidos como `False`.
- `--orden` abre una conexión corta al servidor que ejecuta el método. Pulsa **Ctrl+C** para detener la monitorización.

## Prueba completa

Con los puertos 4841–4843 libres, arranca la prueba desde la raíz. Usa copias de los servidores y guarda sus registros bajo `carlos_cliente-opcua/.pruebas-sprint2/`.

```powershell
.\carlos_cliente-opcua\.venv\Scripts\python.exe -B -X utf8 carlos_cliente-opcua\prueba_sprint2.py
```
