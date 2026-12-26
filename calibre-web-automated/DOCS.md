# Calibre-Web-Automated

Biblioteca de livros no browser. O que cair em `/media/books/ingest` é
importado e apagado dessa pasta.

## Primeira vez

1. Arranca o add-on. A primeira vez demora mais.
2. Abre **Open Web UI** e entra com `admin` / `admin123`.
3. **Muda logo a palavra-passe**, porque a de origem é pública.

## Kobo

1. Em **Admin → Edit Basic Configuration → Feature Configuration**, liga
   **Enable Kobo sync**.
2. No teu perfil, cria o endereço do Kobo.
3. Liga o Kobo ao computador e, em `.kobo/Kobo/Kobo eReader.conf`, põe esse
   endereço em `api_endpoint`.

O Kobo tem de estar na mesma rede que o servidor quando sincroniza.

## Livros lidos

Um livro acabado no Kobo, marcado como lido no browser, ou removido do Kobo é
apagado sozinho. Primeiro sai do Kobo, na sincronização seguinte ao prazo, e só
depois se apaga o ficheiro. Não há reciclagem: para o voltar a ter, pede-se outra vez.

Com vários Kobos, cada pessoa precisa da sua conta. Um livro só é apagado quando
todos os que o têm no Kobo o acabaram ou removeram.

| Opção | Default | Função |
| ----- | ------- | ------ |
| `apagar_lidos` | `true` | Apaga os livros lidos |
| `horas_depois_de_lido` | `24` | Prazo para mudares de ideias |

## Pastas

| Pasta | Para quê |
| ----- | -------- |
| `/media/books/ingest` | O que chega para importar |
| `/media/books/library` | Biblioteca do Calibre |

A configuração fica na pasta do add-on e entra nas cópias de segurança. Os
livros, em `/media`, não entram.
