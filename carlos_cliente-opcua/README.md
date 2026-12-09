Cliente OPC UA - Carlos

Se conecta a los tres servidores, recibe sus valores y le dice al ambiental si la puerta está abierta y si el compresor está encendido.

Abre FROST-CTRL en VS Code. Todos estos comandos son para Linux y se ponen desde la carpeta FROST-CTRL.

Esto se hace solo la primera vez:

python3 -m venv carlos_cliente-opcua/.venv

carlos_cliente-opcua/.venv/bin/python -m pip install -r carlos_cliente-opcua/requirements.txt

Abre cuatro terminales. En la primera arranca el ambiental:

carlos_cliente-opcua/.venv/bin/python -u servidor-ambiental/servidor-ambiental/servidor_ambiental.py

En la segunda, refrigeración:

carlos_cliente-opcua/.venv/bin/python -u "Servidor-refrigeración/servidor_refrigeracion.py"

En la tercera, acceso:

carlos_cliente-opcua/.venv/bin/python -u servidor-acceso/servidor_acceso.py

En la cuarta, este cliente:

carlos_cliente-opcua/.venv/bin/python -u carlos_cliente-opcua/cliente_opcua.py

Déjalas abiertas. El cliente va mostrando los valores que recibe. Para parar cada programa, pulsa Ctrl+C en su terminal.

Para abrir la puerta desde una quinta terminal, también en FROST-CTRL:

carlos_cliente-opcua/.venv/bin/python carlos_cliente-opcua/cliente_opcua.py --orden abrir

Para cerrarla:

carlos_cliente-opcua/.venv/bin/python carlos_cliente-opcua/cliente_opcua.py --orden cerrar

Puedes cambiar abrir por cargar 3, descargar 2, encender, apagar, automatico o manual, según lo que quieras hacer.

Para verlo en Browser, abre una pestaña por servidor y pon estas direcciones:

opc.tcp://localhost:4841/frostctrl/ambiental/

opc.tcp://localhost:4842/frostctrl/refrigeracion/

opc.tcp://localhost:4843/frostctrl/acceso/

Elige None y Anonymous en las tres conexiones. Busca el objeto de cada servidor, selecciona sus variables y dale a Monitor Data con el botón derecho. El cliente de Carlos no tiene una dirección propia para Browser; las conexiones son a los tres servidores.

Mantén el cliente abierto mientras usas Browser para que siga pasando los estados al ambiental. Las direcciones actuales son para tenerlo todo en el mismo ordenador.
