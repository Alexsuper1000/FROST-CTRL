Servidor de acceso - Alejandro

Este programa lleva la puerta y la mercancía. La puerta empieza cerrada. También guarda cuánto lleva abierta y activa un aviso si pasan 30 segundos.

Abre la carpeta FROST-CTRL en VS Code. Los comandos de aquí son para Linux y se ponen desde esa carpeta.

Si es la primera vez, prepara Python con estos dos comandos, uno detrás de otro:

python3 -m venv carlos_cliente-opcua/.venv

carlos_cliente-opcua/.venv/bin/python -m pip install -r carlos_cliente-opcua/requirements.txt

Para arrancar acceso:

carlos_cliente-opcua/.venv/bin/python -u servidor-acceso/servidor_acceso.py

Deja esa terminal abierta. Para pararlo, pulsa Ctrl+C. Al arrancar se vuelve a guardar el XML del modelo.

En Prosys Browser pon esta dirección:

opc.tcp://localhost:4843/frostctrl/acceso/

Conecta con None y Anonymous. Abre Objects y luego Acceso. Selecciona DoorOpen, ProductQuantity, DoorOpenTime y DoorOpenAlarm. Con el botón derecho, dale a Monitor Data.

Para abrir la puerta, pulsa con el botón derecho en AbrirPuerta, entra en Call Method y ejecútalo. Con CerrarPuerta se cierra, se pone el tiempo a cero y se quita el aviso.

CargarMercancia suma la cantidad que le pongas y DescargarMercancia la resta. Para ver cómo afecta la puerta a la temperatura, deja también encendidos el ambiental, refrigeración y el cliente de Carlos.
