FROM crocodilestick/calibre-web-automated:v4.0.8

# A imagem original só conhece /calibre-library e /cwa-book-ingest, que aqui
# ficariam fora de /media e se perdiam. O grep falha a construção se uma versão
# nova mudar estes ficheiros, em vez de deixar os livros no sítio errado.
RUN set -e; app=/app/calibre-web-automated; \
    sed -i 's#self.library_dir = "/calibre-library"#self.library_dir = "/media/books/library"#' "$app/scripts/auto_library.py"; \
    sed -i -e 's#"/cwa-book-ingest"#"/media/books/ingest"#' -e 's#"/calibre-library"#"/media/books/library"#' "$app/dirs.json"; \
    grep -q '"/media/books/library"' "$app/scripts/auto_library.py"; \
    grep -q '"/media/books/library"' "$app/dirs.json"; \
    grep -q '"/media/books/ingest"' "$app/dirs.json"

COPY run.sh /run.sh
COPY rootfs /
RUN chmod a+x /run.sh /etc/s6-overlay/s6-rc.d/apaga-lidos/run

ENTRYPOINT [ "/run.sh" ]
CMD []
