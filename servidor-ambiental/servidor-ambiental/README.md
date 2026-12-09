Servidor ambiental - Alex

Simula la temperatura y la humedad de la cámara. La puerta abierta calienta y el compresor encendido enfría. El cliente de Carlos le pasa esos dos estados.

Abre una terminal en la carpeta FROST-CTRL. Estos comandos son para Linux.

La primera vez prepara el entorno:

python3 -m venv carlos_cliente-opcua/.venv

carlos_cliente-opcua/.venv/bin/python -m pip install -r carlos_cliente-opcua/requirements.txt

Para arrancarlo:

carlos_cliente-opcua/.venv/bin/python -u servidor-ambiental/servidor-ambiental/servidor_ambiental.py

La carpeta servidor-ambiental sale dos veces porque así está colocado ahora en el repositorio. Deja los dos XML junto al programa, que los necesita al arrancar. Para parar, Ctrl+C.

En Browser conecta a:

opc.tcp://localhost:4841/frostctrl/ambiental/

Elige None y Anonymous. Busca Ambiente de la cámara frigorífica, selecciona las variables y pulsa botón derecho y Monitor Data.

Para que cambie la temperatura tienen que estar funcionando también acceso, refrigeración y el cliente de Carlos. ProcessStateValid indica si está recibiendo los estados: True significa que están vigentes. Si pasan 60 segundos sin recibirlos, se queda en False y la temperatura deja de avanzar.
