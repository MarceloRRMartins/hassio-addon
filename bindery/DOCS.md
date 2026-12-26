# Bindery

Segue autores, procura livros nos indexadores e entrega-os ao
Calibre-Web-Automated.

## Primeira vez

1. Arranca o add-on e abre **Open Web UI**.
2. Cria a conta de administrador.
3. Em **Settings → File Naming**, escolhe **Import Mode: External** e põe
   `/media/books/ingest` em **Drop folder**.
4. Em **Settings → Download Clients**, junta o qBittorrent com a categoria
   `books` (tem de existir no qBittorrent).
5. Em **Settings → Indexers**, junta o Jackett como **Torznab**.

## Pastas

| Pasta | Para quê |
| ----- | -------- |
| `/media/torrents/books` | Onde o qBittorrent deixa os livros |
| `/media/books/ingest` | Entrega ao Calibre-Web-Automated |
| `/media/books/library` | Biblioteca, escrita só pelo Calibre-Web-Automated |
| `/media/books/audiobooks` | Audiolivros |

A configuração fica na pasta do add-on e entra nas cópias de segurança. Os
livros, em `/media`, não entram.
