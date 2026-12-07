"""FROST-CTRL — servidor OPC UA de refrigeración (Sprint 2).
Vicent Briones. Control, configuración y gestión de modelos en un solo Python.
Los NodeSet2 XML son archivos de información OPC UA, no módulos Python.
"""
import argparse
import asyncio
from contextlib import suppress
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import random
import time
import urllib.request
import xml.etree.ElementTree as ET

try:
    from asyncua import Client, Server, ua, uamethod
except ModuleNotFoundError as e:
    if e.name != 'asyncua':
        raise
    Client = Server = ua = uamethod = None

# 1. Configuración (modificar aquí las direcciones si se usan varios equipos).
BASE = Path(__file__).resolve().parent
URI = 'urn:frost-ctrl:servidor-refrigeracion'
NODESET = BASE / 'ServidorRefrigeracion.NodeSet2.xml'
CONFIG = {
    'endpoint': 'opc.tcp://localhost:4842/frostctrl/refrigeracion/',
    'ambiental_endpoint': 'opc.tcp://localhost:4841/frostctrl/ambiental/',
    'ambiental_namespace': 'urn:frost-ctrl:servidor-ambiental',
    'periodo_segundos': 2.0,
    'umbral_encendido_c': 6.0,
    'umbral_apagado_c': 3.0,
    'alarma_c': 70.0,
    'rearme_c': 60.0,
}
METODOS = {30:'StartCompressor',31:'StopCompressor',32:'EnableAutomatic',33:'EnableManual'}


def cargar_config():
    cfg = CONFIG.copy()
    nums = [cfg[x] for x in ('periodo_segundos','umbral_apagado_c','umbral_encendido_c','rearme_c','alarma_c')]
    if not all(isinstance(v,(float,int)) and math.isfinite(v) for v in nums):
        raise ValueError('Configuración numérica inválida')
    periodo, bajo, alto, rearme, alarma = nums
    if not 0.1 <= periodo <= 10 or not bajo < alto or not 25 <= rearme < alarma <= 75:
        raise ValueError('Revisar periodo y umbrales de CONFIG')
    return cfg


# 2. Companion Specifications: descarga, dependencias e importación.
UA = 'http://opcfoundation.org/UA/'
DI, IA, MACH = (UA + x + '/' for x in ('DI', 'IA', 'Machinery'))
NS = {'n': 'http://opcfoundation.org/UA/2011/03/UANodeSet.xsd'}
FILES = {DI: 'DI/Opc.Ua.Di.NodeSet2.xml', IA: 'IA/Opc.Ua.IA.NodeSet2.xml', MACH: 'Machinery/Opc.Ua.Machinery.NodeSet2.xml'}
# Instantánea anterior a los modelos que exigen Core 1.05.07.
FECHA = '2024-12-01T23:59:59Z'

# Los XML oficiales pueden estar junto al Python (como en el servidor ambiental)
# o en la carpeta CompanionSpecs del Sprint 2 anterior. No mezclar versiones.
CARPETA = BASE / 'CompanionSpecs' if (BASE / 'CompanionSpecs').is_dir() else BASE
if all((BASE / Path(ruta).name).is_file() for ruta in FILES.values()):
    CARPETA = BASE


def obtener(url):
    req = urllib.request.Request(url, headers={'User-Agent':'FROST-CTRL-Sprint2'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

def version(texto):
    v = tuple(int(x) for x in texto.split('.'))
    return (v + (0, 0, 0, 0))[:4]

def leer_modelo(ruta, uri):
    raiz = ET.parse(ruta).getroot()
    if raiz.tag != '{' + NS['n'] + '}UANodeSet':
        raise ValueError(f'{ruta.name}: no es un NodeSet2')
    modelo = next((x for x in raiz.findall('n:Models/n:Model', NS) if x.get('ModelUri') == uri), None)
    if modelo is None:
        raise ValueError(f'{ruta.name}: falta el modelo {uri}')
    return raiz, modelo

def validar():
    modelos = {}
    for uri, ruta in FILES.items():
        p = CARPETA / Path(ruta).name
        raiz, m = leer_modelo(p, uri)
        modelos[uri] = (p, raiz, m)
    orden, activos, core = [], set(), []
    def visitar(uri):
        if uri in orden: return
        if uri in activos: raise ValueError('Dependencia circular: ' + uri)
        activos.add(uri)
        p, raiz, m = modelos[uri]
        for req in m.findall('n:RequiredModel', NS):
            dep = req.get('ModelUri')
            minimo = req.get('Version', '0')
            if dep == UA:
                core.append((uri, minimo, req.get('PublicationDate', '')))
                continue
            if dep not in modelos: raise ValueError(f'Falta dependencia: {dep}')
            disponible = modelos[dep][2]
            if version(disponible.get('Version','0')) < version(minimo):
                raise ValueError(f'{dep}: se requiere {minimo}, disponible {disponible.get("Version")}')
            if disponible.get('PublicationDate','') < req.get('PublicationDate',''):
                raise ValueError(f'{dep}: fecha de publicación anterior a la requerida')
            visitar(dep)
        activos.remove(uri)
        orden.append(uri)
    for uri in FILES: visitar(uri)
    # Comprobar el tipo oficial en su XML, no sólo el nombre del archivo.
    raiz = modelos[MACH][1]
    uris = [UA] + [e.text for e in raiz.findall('n:NamespaceUris/n:Uri',NS)]
    tipo = next((e for e in raiz.findall('n:UAObjectType',NS) if e.get('BrowseName') == f'{uris.index(MACH)}:MachineryComponentIdentificationType'), None)
    if tipo is None or tipo.get('NodeId') != f'ns={uris.index(MACH)};i=1005':
        raise ValueError('No se encuentra el tipo oficial MachineryComponentIdentificationType (i=1005)')
    return [(u, modelos[u][0], modelos[u][2]) for u in orden], core

def preparar(ref=None):
    CARPETA.mkdir(exist_ok=True)
    if ref is None:
        url = f'https://api.github.com/repos/OPCFoundation/UA-Nodeset/commits?sha=latest&until={FECHA}&per_page=1'
        ref = json.loads(obtener(url))[0]['sha']
    registro = {'ref':ref, 'archivos':{}}
    for uri, ruta in FILES.items():
        url = f'https://raw.githubusercontent.com/OPCFoundation/UA-Nodeset/{ref}/{ruta}'
        destino = CARPETA / Path(ruta).name
        data = obtener(url)
        tmp = destino.with_suffix('.tmp')
        tmp.write_bytes(data)
        leer_modelo(tmp, uri)
        tmp.replace(destino)
        registro['archivos'][destino.name] = {'url':url,'sha256':hashlib.sha256(data).hexdigest()}
    orden, core = validar()
    registro['modelos'] = {u: m.attrib for u, _, m in orden}
    (CARPETA/'manifest.json').write_text(json.dumps(registro,indent=2),encoding='utf-8')
    return orden, core

async def importar(server):
    """Strict import: cualquier error de dependencias impide arrancar."""
    from asyncua import ua
    orden, core = validar()
    # Si el SDK publica NamespaceVersion del Core, se compara explícitamente.
    core_version = None
    try:
        carpeta = server.get_node(ua.NodeId(ua.ObjectIds.Server_Namespaces,0))
        for n in await carpeta.get_children():
            try:
                uri = await (await n.get_child(['0:NamespaceUri'])).read_value()
                if uri == UA:
                    core_version = await (await n.get_child(['0:NamespaceVersion'])).read_value()
                    break
            except Exception:
                continue
    except Exception:
        pass
    if core_version:
        for uri, minimo, _ in core:
            if version(core_version) < version(minimo):
                raise RuntimeError(f'Core {core_version} insuficiente para {uri}: requiere {minimo}')
        print('Core informado por el SDK:',core_version)
    else:
        print('Core sin metadato de versión; se comprobarán referencias e importación estricta (no certifica la versión Core).')
    # Comprobar referencias al Core antes de importar modelos de terceros.
    referencias = set()
    for uri, path, model in orden:
        root = ET.parse(path).getroot()
        for e in root.iter():
            for val in [e.text, *e.attrib.values()]:
                if isinstance(val,str):
                    val=val.strip()
                    if val.startswith('i=') and val[2:].isdigit() and int(val[2:]) != 0: referencias.add(int(val[2:]))
    faltan=[]
    for i in sorted(referencias):
        try: await server.get_node(ua.NodeId(i,0)).read_node_class()
        except Exception: faltan.append(i)
    if faltan: raise RuntimeError(f'Core del SDK sin nodos requeridos: {faltan[:30]}. Actualiza asyncua o usa modelos compatibles.')
    for uri, path, model in orden:
        print('Importando', path.name, model.get('Version'))
        await server.import_xml(str(path), strict_mode=True)
        await server.get_namespace_index(uri)
    return orden


# 3. Lógica del compresor: histéresis, alarma y energía.
@dataclass
class Control:
    automatico: bool = True
    encendido: bool = False
    demanda: bool = False
    manual: bool = False
    temperatura: float = 25.0
    potencia: float = 0.0
    energia: float = 0.0
    alarma: bool = False
    error_comunicacion: bool = True
    ambiental: float = 0.0
    inferior: float = 3.0
    superior: float = 6.0
    umbral_alarma: float = 70.0
    umbral_rearme: float = 60.0

    def integrar(self, segundos):
        # Se integra la potencia del intervalo anterior, no la nueva.
        self.energia += self.potencia * max(0.0, segundos) / 3600.0

    def decidir(self):
        if self.temperatura >= self.umbral_alarma:
            self.alarma = True
            self.manual = False
        elif self.temperatura <= self.umbral_rearme:
            self.alarma = False
        if self.automatico:
            if self.error_comunicacion:
                self.demanda = False
            elif self.ambiental >= self.superior:
                self.demanda = True
            elif self.ambiental <= self.inferior:
                self.demanda = False
            deseado = self.demanda
        else:
            deseado = self.manual
        anterior = self.encendido
        self.encendido = deseado and not self.alarma
        if not self.encendido:
            self.potencia = 0.0
        elif not anterior:
            self.potencia = 1.8

    def muestra(self, valor):
        self.error_comunicacion = valor is None or not math.isfinite(valor)
        if not self.error_comunicacion:
            self.ambiental = valor
        self.decidir()

    def paso(self, segundos, rng=random, integrar=True):
        if integrar:
            self.integrar(segundos)
        cambio = rng.uniform(1.0, 3.0) * min(max(segundos, 0), 4) / 2
        self.temperatura = max(25.0, min(75.0, self.temperatura + cambio if self.encendido else self.temperatura - cambio))
        self.decidir()
        if self.encendido:
            self.potencia = rng.uniform(1.5, 2.2)

    def orden(self, nombre):
        if nombre == 'StartCompressor':
            if self.alarma or self.temperatura >= self.umbral_alarma:
                return False
            self.automatico, self.manual = False, True
        elif nombre == 'StopCompressor':
            self.automatico, self.manual = False, False
        elif nombre == 'EnableAutomatic':
            self.automatico, self.manual = True, False
            self.demanda = self.encendido
        elif nombre == 'EnableManual':
            self.automatico, self.manual = False, self.encendido
        else:
            raise ValueError(nombre)
        self.decidir()
        return True


# 4. Servidor OPC UA, comunicación ambiental y métodos.
class Refrigeracion:
    def __init__(self,cfg, temperatura_inicial=25.0):
        if Server is None:
            raise RuntimeError("Instala asyncua antes de arrancar: py -m pip install asyncua")
        self.cfg = cfg
        self.control = Control(temperatura=temperatura_inicial,
            inferior=cfg['umbral_apagado_c'],superior=cfg['umbral_encendido_c'],
            umbral_alarma=cfg['alarma_c'],umbral_rearme=cfg['rearme_c'])
        self.control.decidir()
        self.lock = asyncio.Lock()
        self.ultimo = time.monotonic()
        self.ultima_termica = self.ultimo
        self.server = Server()
        self.nodes = {}

    async def preparar(self):
        await self.server.init()
        self.server.set_endpoint(self.cfg['endpoint'])
        self.server.set_server_name('FROST-CTRL - Servidor Refrigeracion')
        self.server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
        # Registrar primero el namespace propio: mantiene ns=2 en el SDK habitual.
        self.idx = await self.server.register_namespace(URI)
        self.modelos = await importar(self.server)
        # El NodeSet de aplicación es la fuente del modelo; el código aporta su comportamiento.
        await self.server.import_xml(str(NODESET), strict_mode=True)
        self.idx = await self.server.get_namespace_index(URI)
        for i in [1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,30,31,32,33,100,101,102,103,104]:
            n = self.server.get_node(ua.NodeId(i,self.idx))
            await n.read_node_class()
            self.nodes[i] = n
        # Verificar que se reutiliza el tipo oficial, no sólo nombres parecidos.
        machinery = await self.server.get_namespace_index(MACH)
        di = await self.server.get_namespace_index(DI)
        tipo = ua.NodeId(1005,machinery)
        if await self.nodes[100].read_type_definition() != tipo:
            raise RuntimeError('Identification no usa el tipo oficial Machinery')
        if (await self.server.get_node(tipo).read_browse_name()).Name != 'MachineryComponentIdentificationType':
            raise RuntimeError('Tipo oficial inesperado')
        for i,nombre in [(101,'Manufacturer'),(102,'Model'),(103,'SerialNumber'),(104,'ProductCode')]:
            if await self.nodes[i].read_browse_name() != ua.QualifiedName(nombre,di):
                raise RuntimeError('BrowseName DI incorrecto: '+nombre)
        # Los métodos importados de XML requieren callbacks Python explícitos.
        for i,nombre in METODOS.items():
            self.server.link_method(self.nodes[i], self.callback(nombre))
            for attr in (ua.AttributeIds.Executable,ua.AttributeIds.UserExecutable):
                await self.nodes[i].write_attribute(attr,ua.DataValue(ua.Variant(True,ua.VariantType.Boolean)))
        # Garantizar los valores y unidades aun si el importador no restaura el valor complejo.
        for i,codigo,simbolo,desc in [(5,'CEL','°C','Grado Celsius'),(6,'KWT','kW','Kilovatio'),(16,'CEL','°C','Grado Celsius'),(17,'KWH','kWh','Kilovatio hora'),(18,'CEL','°C','Grado Celsius'),(19,'CEL','°C','Grado Celsius'),(20,'CEL','°C','Grado Celsius'),(21,'CEL','°C','Grado Celsius')]:
            eu=ua.EUInformation()
            eu.NamespaceUri='http://www.opcfoundation.org/UA/units/un/cefact'
            eu.UnitId=int.from_bytes(codigo.encode(),'big')
            eu.DisplayName=ua.LocalizedText(Text=simbolo,Locale='es-ES')
            eu.Description=ua.LocalizedText(Text=desc,Locale='es-ES')
            await self.nodes[i].write_value(ua.Variant(eu,ua.VariantType.ExtensionObject))
        for i,nombre in [(101,'FROST-CTRL (simulado)'),(102,'FC-2026')]:
            await self.nodes[i].write_value(ua.Variant(ua.LocalizedText(Text=nombre,Locale='es-ES'),ua.VariantType.LocalizedText))
        for i,v in [(103,'COMP-001'),(104,'FC-COMP')]:
            await self.nodes[i].write_value(ua.Variant(v,ua.VariantType.String))
        refs=await self.nodes[1].get_references(refs=ua.ObjectIds.HasAddIn)
        if not any(r.NodeId.Identifier==100 and r.NodeId.NamespaceIndex==self.idx for r in refs):
            raise RuntimeError('No se encuentra la referencia HasAddIn de Identification')
        await self.publicar()
        print('NodeSet Sprint 2 cargado; identificación Machinery verificada.')

    def integrar(self):
        ahora=time.monotonic()
        self.control.integrar(ahora-self.ultimo)
        self.ultimo=ahora
        return ahora

    async def publicar(self):
        c=self.control
        vals={2:c.encendido,3:round(c.temperatura,2),4:round(c.potencia,2),7:c.automatico,
              8:round(c.ambiental,2),9:c.error_comunicacion,10:round(c.energia,8),11:c.alarma,
              12:c.superior,13:c.inferior,14:c.umbral_alarma,15:c.umbral_rearme}
        for i,v in vals.items():
            t=ua.VariantType.Boolean if isinstance(v,bool) else ua.VariantType.Double
            await self.nodes[i].write_value(ua.Variant(v if isinstance(v,bool) else float(v),t))

    def callback(self,nombre):
        @uamethod
        async def ejecutar(parent):
            async with self.lock:
                self.integrar()
                aceptado=self.control.orden(nombre)
                await self.publicar()
                print(f'Método {nombre}: {"OK" if aceptado else "rechazado por alarma"}')
                if not aceptado:
                    return ua.StatusCode(ua.StatusCodes.BadInvalidState)
            return None
        return ejecutar

    async def muestra(self, valor):
        async with self.lock:
            self.integrar()
            anterior=self.control.error_comunicacion
            self.control.muestra(valor)
            if anterior != self.control.error_comunicacion:
                print('Ambiental:', 'sin comunicación (automático detenido)' if self.control.error_comunicacion else 'conectado')
            await self.publicar()

    async def leer_ambiente(self):
        """Lectura periódica con timeout y reconexión. URI en vez de ns fijo."""
        cfg=self.cfg
        while True:
            cliente=Client(cfg['ambiental_endpoint'], timeout=3)
            try:
                async with cliente:
                    idx=await cliente.get_namespace_index(cfg['ambiental_namespace'])
                    nodo=await cliente.nodes.objects.get_child([f'{idx}:Ambiente',f'{idx}:TemperatureC'])
                    while True:
                        dv=await asyncio.wait_for(nodo.read_data_value(), timeout=3)
                        dv.StatusCode.check()
                        valor=dv.Value.Value
                        if isinstance(valor,bool) or not isinstance(valor,(float,int)) or not math.isfinite(valor):
                            raise ValueError('Temperatura ambiental inválida')
                        await self.muestra(float(valor))
                        await asyncio.sleep(cfg['periodo_segundos'])
            except asyncio.CancelledError:
                raise
            except Exception as e:
                await self.muestra(None)
                print('Reintento ambiental:',str(e))
                await asyncio.sleep(3)

    async def simular(self):
        while True:
            await asyncio.sleep(self.cfg['periodo_segundos'])
            async with self.lock:
                ahora=self.integrar()
                # Energía integrada arriba. El paso térmico sólo actualiza temperatura/potencia.
                self.control.paso(ahora-self.ultima_termica, integrar=False)
                self.ultima_termica=ahora
                await self.publicar()
                c=self.control
                print(f'{"AUTO" if c.automatico else "MANUAL"} | Compresor {"ON" if c.encendido else "OFF"} | '
                      f'T ambiente {c.ambiental:.2f} C {"(sin dato válido)" if c.error_comunicacion else ""} | '
                      f'T compresor {c.temperatura:.2f} C | {c.potencia:.2f} kW | {c.energia:.6f} kWh | alarma={c.alarma}')

    async def exportar(self):
        # La exportación del SDK es una evidencia aparte; no sobrescribe el modelo fuente.
        ruta=BASE/'ServidorRefrigeracion.Exportado.NodeSet2.xml'
        await self.server.export_xml_by_ns(str(ruta),namespaces=[URI],export_values=True)
        print('Exportación de la instancia:',ruta.name)

    async def ejecutar(self, solo_modelo=False):
        await self.preparar()
        if solo_modelo:
            await self.exportar()
            return
        async with self.server:
            self.ultimo=self.ultima_termica=time.monotonic()
            print('Servidor iniciado:',self.cfg['endpoint'])
            print('Servidor ambiental:',self.cfg['ambiental_endpoint'])
            print('Pruebas locales sin seguridad. Ctrl+C para cerrar.')
            tarea=asyncio.create_task(self.leer_ambiente())
            try:
                await self.simular()
            finally:
                tarea.cancel()
                with suppress(asyncio.CancelledError): await tarea


# 5. Arranque y utilidades.

def main():
    p = argparse.ArgumentParser(description=__doc__)
    acciones = p.add_mutually_exclusive_group()
    acciones.add_argument('--solo-modelo', action='store_true', help='Validar y exportar el NodeSet sin abrir puerto')
    acciones.add_argument('--descargar-modelos', action='store_true', help='Descargar los XML oficiales compatibles y validar dependencias')
    acciones.add_argument('--validar-modelos', action='store_true', help='Validar los XML oficiales locales')
    p.add_argument('--ref', help='Commit/tag oficial alternativo para --descargar-modelos')
    p.add_argument('--temperatura-inicial', type=float, default=25.0, help='Sólo para pruebas térmicas')
    args = p.parse_args()
    if args.ref and not args.descargar_modelos:
        p.error('--ref requiere --descargar-modelos')
    if not 25 <= args.temperatura_inicial <= 75:
        p.error('Temperatura inicial entre 25 y 75')
    try:
        if args.descargar_modelos or args.validar_modelos:
            orden, core = preparar(args.ref) if args.descargar_modelos else validar()
            for uri, ruta, m in orden:
                print('OK', ruta.name, m.get('Version'))
            print('Dependencias Core declaradas:', core)
            return
        if Server is None:
            p.error('Falta asyncua. Instala la versión indicada en el README.')
        faltan = [Path(ruta).name for ruta in FILES.values() if not (CARPETA / Path(ruta).name).is_file()]
        if faltan:
            p.error('Faltan modelos oficiales en ' + str(CARPETA) + ': ' + ', '.join(faltan) + '. Usa --descargar-modelos.')
        asyncio.run(Refrigeracion(cargar_config(), args.temperatura_inicial).ejecutar(args.solo_modelo))
    except KeyboardInterrupt:
        print('\nServidor detenido.')


if __name__ == '__main__':
    main()
