"""Arranca os dois add-ons como o Home Assistant e segue um livro de teste."""

import pathlib
import re
import subprocess
import sqlite3
import tempfile
import time
import urllib.request
import zipfile



RAIZ = pathlib.Path(tempfile.mkdtemp())
MEDIA = RAIZ / "media"
(MEDIA / "torrents" / "books").mkdir(parents=True)


def sh(*a):
    return subprocess.run(a, check=True, text=True, capture_output=True).stdout


def ambiente(pasta):
    """Lê o bloco environment do config.yaml, para testar o que vai ser usado."""
    texto = pathlib.Path(pasta, "config.yaml").read_text()
    bloco = texto.split("\nenvironment:\n", 1)[1]
    return re.findall(r'^  (\w+): "?([^"\n]+)"?$', bloco, re.M)


def arranca(nome, pasta, porta):
    conf = RAIZ / nome
    conf.mkdir(exist_ok=True)
    env = [x for k, v in ambiente(pasta) for x in ("-e", f"{k}={v}")]
    sh("docker", "run", "-d", "--name", nome, "-p", f"{porta}:{porta}",
       "-v", f"{conf}:/config", "-v", f"{MEDIA}:/media", *env, nome)


def espera(o_que, f, seg=180):
    fim = time.time() + seg
    while time.time() < fim:
        try:
            if r := f():
                print("ok:", o_que, r if r is not True else "")
                return r
        except Exception as e:
            erro = e
        time.sleep(3)
    raise SystemExit(f"FALHOU: {o_que} ({locals().get('erro')})")


def http(url):
    return urllib.request.urlopen(url, timeout=5).status == 200


def epub(caminho, titulo):
    with zipfile.ZipFile(caminho, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="c.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr("c.opf", f'<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="i"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{titulo}</dc:title><dc:creator>Autor Teste</dc:creator><dc:language>pt</dc:language><dc:identifier id="i">{titulo}</dc:identifier></metadata><manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="a"/></spine></package>')
        z.writestr("a.xhtml", '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>a</title></head><body><p>Um livro de teste.</p></body></html>')


def titulos():
    bd = MEDIA / "books/library/metadata.db"
    copia = RAIZ / "copia.db"
    subprocess.run(["sudo", "cp", str(bd), str(copia)], check=True)
    subprocess.run(["sudo", "chmod", "a+rw", str(copia)], check=True)
    c = sqlite3.connect(copia)
    try:
        return [t for (t,) in c.execute("select title from books")]
    finally:
        c.close()


def entrega(titulo):
    """Root escreve na pasta de entrega, tal como o Bindery faz no servidor."""
    origem = RAIZ / f"{titulo}.epub"
    epub(origem, titulo)
    sh("sudo", "install", "-o", "root", "-g", "root", "-m", "0644", str(origem),
       str(MEDIA / "books/ingest" / origem.name))
    espera(f"{titulo} na biblioteca", lambda: titulo in titulos())
    espera(f"{titulo} saiu da entrega", lambda: not (MEDIA / "books/ingest" / origem.name).exists())


arranca("cwa", "calibre-web-automated", 8083)
arranca("bindery", "bindery", 8787)
espera("Bindery responde", lambda: http("http://localhost:8787/api/v1/health"))
espera("CWA responde", lambda: http("http://localhost:8083/login"))
entrega("Livro Um")
if not (RAIZ / "bindery/bindery.db").exists():
    raise SystemExit("FALHOU: o Bindery não guardou a base de dados em /config")

# Um contentor novo com as mesmas pastas, como numa atualização do add-on.
for n in ("cwa", "bindery"):
    sh("docker", "rm", "-f", n)
arranca("cwa", "calibre-web-automated", 8083)
arranca("bindery", "bindery", 8787)
espera("Bindery volta", lambda: http("http://localhost:8787/api/v1/health"))
espera("CWA volta", lambda: http("http://localhost:8083/login"))
entrega("Livro Dois")
if sorted(titulos()) != ["Livro Dois", "Livro Um"]:
    raise SystemExit(f"FALHOU: biblioteca com {titulos()}")
print("ok: a biblioteca aguentou a atualização")
