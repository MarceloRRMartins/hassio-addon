"""Arranca os dois add-ons como o Home Assistant e segue um livro de teste."""

import json
import pathlib
import re
import subprocess
import sqlite3
import tempfile
import time
import urllib.request
import uuid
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


def arranca(nome, pasta, porta, *extra):
    conf = RAIZ / nome
    conf.mkdir(exist_ok=True)
    dados = RAIZ / f"{nome}-data"
    dados.mkdir(exist_ok=True)
    # Prazo a zero, para não esperar um dia pelo ensaio.
    (dados / "options.json").write_text('{"apagar_lidos": true, "horas_depois_de_lido": 0}')
    env = [x for k, v in ambiente(pasta) for x in ("-e", f"{k}={v}")]
    sh("docker", "run", "-d", "--name", nome, "-p", f"{porta}:{porta}",
       "-v", f"{conf}:/config", "-v", f"{MEDIA}:/media", "-v", f"{dados}:/data", *env, *extra, nome)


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
    # O CWA põe a base em modo WAL: o que acabou de mudar pode estar só no -wal.
    subprocess.run(["sudo", "rm", "-f", f"{copia}-wal", f"{copia}-shm"], check=True)
    subprocess.run(["sudo", "cp", str(bd), str(copia)], check=True)
    if pathlib.Path(f"{bd}-wal").exists():
        subprocess.run(["sudo", "cp", f"{bd}-wal", f"{copia}-wal"], check=True)
        subprocess.run(["sudo", "chmod", "a+rw", f"{copia}-wal"], check=True)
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



class Kobo:
    """O que um Kobo pede ao servidor, com a mesma memória da última sincronização."""

    def __init__(self):
        self.base = f"http://localhost:8083/kobo/{uuid.uuid4().hex}"
        self.memoria = {}

    def pede(self, metodo, caminho, corpo=None):
        r = urllib.request.Request(self.base + caminho, method=metodo, headers=dict(self.memoria),
                                   data=None if corpo is None else json.dumps(corpo).encode())
        r.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(r, timeout=30) as resposta:
            if t := resposta.headers.get("x-kobo-synctoken"):
                self.memoria["x-kobo-synctoken"] = t
            return resposta.read()

    def sincroniza(self):
        """Devolve {título: (uuid, removido)} do que veio nesta sincronização."""
        veio = {}
        for r in json.loads(self.pede("GET", "/v1/library/sync")):
            for e in r.values():
                if "BookEntitlement" in e:
                    b = e["BookEntitlement"]
                    veio[e["BookMetadata"]["Title"]] = (b["Id"], b["IsRemoved"])
        return veio

    def acaba(self, livro):
        self.pede("PUT", f"/v1/library/{livro}/state", {"ReadingStates": [{
            "CurrentBookmark": {"ProgressPercent": 100, "ContentSourceProgressPercent": 100},
            "Statistics": {"SpentReadingMinutes": 1, "RemainingTimeMinutes": 0},
            "StatusInfo": {"Status": "Finished"}}]})


def verifica(o_que, certo, visto=""):
    if not certo:
        raise SystemExit(f"FALHOU: {o_que} {visto}")
    print("ok:", o_que)


# Um contentor novo com as mesmas pastas, como numa atualização do add-on.
for n in ("cwa", "bindery"):
    sh("docker", "rm", "-f", n)

# Liga a sincronização e dá um Kobo a cada uma de duas pessoas.
kobo, outro = Kobo(), Kobo()
sh("sudo", "chmod", "-R", "a+rwX", str(RAIZ / "cwa"))
c = sqlite3.connect(RAIZ / "cwa/app.db")
colunas = [r[1] for r in c.execute("pragma table_info(user)") if r[1] not in ("id", "name", "email")]
c.execute(f"insert into user (name, email, {','.join(colunas)}) select 'outra', 'outra', {','.join(colunas)} from user where id=1")
pessoa = c.execute("select id from user where name='outra'").fetchone()[0]
c.execute("update settings set config_kobo_sync=1, config_kobo_proxy=0")
for u, k in ((1, kobo), (pessoa, outro)):
    c.execute("insert into remote_auth_token (auth_token, user_id, verified, expiration, token_type)"
              " values (?,?,0,'9999-12-31 23:59:59.999999',1)", (k.base.rsplit("/", 1)[1], u))
c.commit()
c.close()
arranca("cwa", "calibre-web-automated", 8083, "-e", "APAGA_INTERVALO=3", "-e", "APAGA_MARGEM=5")
arranca("bindery", "bindery", 8787)
espera("Bindery volta", lambda: http("http://localhost:8787/api/v1/health"))
espera("CWA volta", lambda: http("http://localhost:8083/login"))
entrega("Livro Dois")
if sorted(titulos()) != ["Livro Dois", "Livro Um"]:
    raise SystemExit(f"FALHOU: biblioteca com {titulos()}")
print("ok: a biblioteca aguentou a atualização")

veio = kobo.sincroniza()
verifica("o Kobo recebe os dois livros", {t: r for t, (_, r) in veio.items()} == {"Livro Um": False, "Livro Dois": False}, veio)
um, dois = veio["Livro Um"][0], veio["Livro Dois"][0]

kobo.acaba(um)
time.sleep(20)
verifica("um livro lido fica até o Kobo saber", "Livro Um" in titulos())
veio = kobo.sincroniza()
verifica("o Kobo é avisado para o retirar", veio.get("Livro Um") == (um, True), veio)
espera("Livro Um apagado", lambda: "Livro Um" not in titulos(), 60)
restos = [str(p) for p in (MEDIA / "books").rglob("*Livro Um*")]
verifica("não sobram ficheiros do Livro Um", not restos, restos)
verifica("o Livro Dois, por ler, ficou", "Livro Dois" in titulos())

outro.sincroniza()
kobo.pede("DELETE", f"/v1/library/{dois}")
time.sleep(20)
verifica("fica enquanto a outra pessoa não o acabar", "Livro Dois" in titulos())
outro.acaba(dois)
time.sleep(10)
veio = outro.sincroniza()
verifica("a outra pessoa também é avisada", veio.get("Livro Dois") == (dois, True), veio)
espera("Livro Dois apagado", lambda: titulos() == [], 60)

entrega("Livro Três")
copias = [p.name for p in (RAIZ / "cwa/processed_books").rglob("*Três*")]
verifica("não ficam cópias do que se importa", not copias, copias)
