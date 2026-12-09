Servidor de refrigeración - Vicent

Lee la temperatura del ambiental y controla el compresor. En automático enciende a 6 grados y apaga a 3. También muestra la temperatura del compresor, la potencia y la energía gastada.

Desde la carpeta FROST-CTRL, en una terminal de Linux, prepara el entorno si todavía no lo tienes:

python3 -m venv carlos_cliente-opcua/.venv

carlos_cliente-opcua/.venv/bin/python -m pip install -r carlos_cliente-opcua/requirements.txt

Arranca primero el ambiental. Después abre otra terminal en FROST-CTRL y pon:

carlos_cliente-opcua/.venv/bin/python -u "Servidor-refrigeración/servidor_refrigeracion.py"

Los XML oficiales están en CompanionSpecs y el modelo del compresor está junto al programa. Se cargan al arrancar. Déjalos en esas carpetas. Para parar el servidor, Ctrl+C.

En Prosys Browser pon:

opc.tcp://localhost:4842/frostctrl/refrigeracion/

Conecta con None y Anonymous. Abre Objects y Compresor. Selecciona las variables que quieras ver y pulsa botón derecho y Monitor Data.

Para manejarlo a mano, llama a StartCompressor o StopCompressor con botón derecho y Call Method. EnableAutomatic lo vuelve a poner en automático y EnableManual deja el control en manual.

Si el compresor llega a 70 grados se apaga y activa OverheatingAlarm. El aviso se quita cuando baja a 60 grados.
