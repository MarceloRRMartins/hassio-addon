"""Apaga os livros já lidos, depois de os tirar do Kobo.

Um livro passa por três momentos:
  1. alguém o acaba (ou o remove no Kobo) e começa a contar o prazo;
  2. acabado o prazo, fica arquivado, e a sincronização seguinte manda o Kobo
     retirá-lo;
  3. quando a base de dados mostra que esse aviso seguiu, apaga-se o ficheiro.

Apagar logo no primeiro momento deixava-o para sempre no Kobo: o CWA só manda
retirar livros que ainda existem na biblioteca.
"""
import json
import os
import pathlib
import sqlite3
import subprocess
import time
from contextlib import closing

BIBLIOTECA = "/media/books/library"
APP = "/config/app.db"
CWA = "/config/cwa.db"
ESTADO = pathlib.Path("/config/apaga-lidos.json")
HORAS = float(os.environ.get("APAGA_HORAS", 24))
INTERVALO = float(os.environ.get("APAGA_INTERVALO", 300))
# Tempo para o Kobo acabar a sincronização em que recebeu o aviso.
MARGEM = float(os.environ.get("APAGA_MARGEM", 600))
# Um Kobo avariado ou vendido não pode segurar um livro para sempre.
DESISTE = 30 * 86400

LIDO, A_LER = 1, 2


def diz(*a):
    print("[apaga-lidos]", *a, flush=True)


def liga(caminho, so_ler=False):
    modo = "ro" if so_ler else "rw"
    return sqlite3.connect(f"file:{caminho}?mode={modo}", uri=True, timeout=30)


def ids(c, sql, *a):
    return {r[0] for r in c.execute(sql, a)}


def le_estado():
    try:
        return json.loads(ESTADO.read_text())
    except FileNotFoundError:
        return {"livros": {}}


def guarda(e):
    novo = ESTADO.with_suffix(".novo")
    novo.write_text(json.dumps(e))
    novo.replace(ESTADO)


def sem_copias(e):
    """O CWA guarda uma cópia de tudo o que importa. Desliga-se uma só vez,
    para respeitar quem a volte a ligar."""
    if e.get("copias_desligadas"):
        return
    with closing(liga(CWA)) as c, c:
        n = c.execute("update cwa_settings set auto_backup_imports=0,"
                      " auto_backup_conversions=0, auto_backup_epub_fixes=0").rowcount
    if n:
        e["copias_desligadas"] = True
        guarda(e)
        diz("cópias dos livros importados desligadas")


def avisa_kobos(c, livro):
    """Prepara a retirada em cada Kobo que tem o livro. Devolve quem espera."""
    espera = []
    for (u, so_estantes) in c.execute(
            "select distinct k.user_id, u.kobo_only_shelves_sync from kobo_synced_books k"
            " join user u on u.id = k.user_id where k.book_id=?", (livro,)).fetchall():
        if so_estantes:
            # Aqui o CWA retira o que já não está numa estante sincronizada.
            c.execute("delete from book_shelf_link where book_id=? and shelf in"
                      " (select id from shelf where user_id=? and kobo_sync=1)", (livro, u))
        else:
            # Sem o registo de sincronizado, o livro volta a ser enviado, agora
            # com a indicação de que foi removido.
            if not c.execute("update archived_book set is_archived=1, last_modified=datetime('now')"
                             " where book_id=? and user_id=?", (livro, u)).rowcount:
                c.execute("insert into archived_book (user_id, book_id, is_archived, last_modified)"
                          " values (?,?,1,datetime('now'))", (u, livro))
            c.execute("delete from kobo_synced_books where book_id=? and user_id=?", (livro, u))
        espera.append([u, bool(so_estantes)])
    return espera


def desfaz(c, livro, espera):
    for u, so_estantes in espera:
        if not so_estantes:
            c.execute("update archived_book set is_archived=0, last_modified=datetime('now')"
                      " where book_id=? and user_id=?", (livro, u))
            c.execute("delete from kobo_synced_books where book_id=? and user_id=?", (livro, u))


def falta_avisar(c, livro, espera):
    tem = ids(c, "select user_id from kobo_synced_books where book_id=?", livro)
    # Nas estantes o registo desaparece com o aviso; nos outros reaparece.
    return [u for u, so_estantes in espera if (u in tem) == so_estantes]


def apaga(livro, titulo):
    r = subprocess.run(["calibredb", "remove", "--permanent", str(livro),
                        f"--with-library={BIBLIOTECA}"], capture_output=True, text=True, timeout=300)
    with closing(liga(f"{BIBLIOTECA}/metadata.db", True)) as m:
        if m.execute("select 1 from books where id=?", (livro,)).fetchone():
            diz(f"não consegui apagar «{titulo}»: {(r.stderr or r.stdout).strip()[-300:]}")
            return False
    with closing(liga(APP)) as c, c:
        estados = ids(c, "select id from kobo_reading_state where book_id=?", livro)
        for e in estados:
            c.execute("delete from kobo_bookmark where kobo_reading_state_id=?", (e,))
            c.execute("delete from kobo_statistics where kobo_reading_state_id=?", (e,))
        for t in ("kobo_reading_state", "book_read_link", "archived_book",
                  "kobo_synced_books", "book_shelf_link", "downloads"):
            c.execute(f"delete from {t} where book_id=?", (livro,))
    return True


def volta(e, agora):
    livros = e["livros"]
    with closing(liga(f"{BIBLIOTECA}/metadata.db", True)) as m:
        existe = {i: (u, t) for i, u, t in m.execute("select id, uuid, title from books")}
    with closing(liga(APP)) as c, c:
        lidos = ids(c, "select book_id from book_read_link where read_status=?", LIDO)
        # Está por ler enquanto alguém o tiver a meio, ou o tiver no Kobo sem o
        # ter acabado nem removido.
        a_ler = ids(c, "select book_id from book_read_link where read_status=?", A_LER)
        a_ler |= ids(c, "select k.book_id from kobo_synced_books k where not exists"
                        " (select 1 from book_read_link r where r.book_id=k.book_id"
                        "  and r.user_id=k.user_id and r.read_status=?) and not exists"
                        " (select 1 from archived_book a where a.book_id=k.book_id"
                        "  and a.user_id=k.user_id and a.is_archived=1)", LIDO)
        tirados = ids(c, "select book_id from archived_book where is_archived=1")
        for k in list(livros):
            # O uuid protege de uma biblioteca trocada por outra com os mesmos números.
            if existe.get(int(k), (None,))[0] != livros[k]["uuid"]:
                del livros[k]
        for i, (uuid, titulo) in existe.items():
            k, l = str(i), livros.get(str(i))
            acabado = i in lidos or (i in tirados and not (l and "espera" in l))
            if i in a_ler or not acabado:
                # Alguém ainda o lê, ou deixou de estar marcado como lido. Um
                # livro removido no Kobo e já avisado não volta atrás por aqui.
                if l and (i in a_ler or l["lido"] or "espera" not in l):
                    desfaz(c, i, l.get("espera", []))
                    del livros[k]
                    diz(f"«{titulo}» fica, afinal")
                    continue
                if not l:
                    continue
            if not l:
                l = livros[k] = {"uuid": uuid, "desde": agora, "lido": i in lidos}
                diz(f"«{titulo}» acabado; sai daqui a {HORAS:g} h")
            if "espera" not in l and agora - l["desde"] >= HORAS * 3600:
                l["espera"], l["pedido"] = avisa_kobos(c, i), agora
                if l["espera"]:
                    diz(f"«{titulo}» sai do Kobo na próxima sincronização")
            if "espera" in l and "avisado" not in l:
                if not falta_avisar(c, i, l["espera"]):
                    l["avisado"] = agora if l["espera"] else 0
                elif agora - l["pedido"] > DESISTE:
                    l["avisado"] = 0
    guarda(e)
    for k, l in list(livros.items()):
        if "avisado" in l and agora - l["avisado"] >= MARGEM:
            titulo = existe[int(k)][1]
            if apaga(int(k), titulo):
                del livros[k]
                guarda(e)
                diz(f"«{titulo}» apagado")


def main():
    diz(f"a vigiar; os lidos saem ao fim de {HORAS:g} h")
    e = le_estado()
    while True:
        try:
            sem_copias(e)
            volta(e, time.time())
        except sqlite3.OperationalError as erro:
            # No arranque as bases de dados ainda podem não existir.
            diz("tento outra vez:", erro)
        except Exception as erro:
            diz("erro:", repr(erro))
        time.sleep(INTERVALO)


if __name__ == "__main__":
    main()
