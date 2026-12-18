FROM postgres:16-alpine AS schema
COPY db/00_create_databases.sql db/01_schema.sql /schema/

FROM postgres:16-alpine
COPY --from=schema /schema/ /docker-entrypoint-initdb.d/
COPY --chmod=755 docker/postgres-entrypoint.sh /usr/local/bin/shion-postgres
RUN sed -i 's/\r$//' /usr/local/bin/shion-postgres
USER postgres
ENTRYPOINT ["shion-postgres"]
CMD ["postgres"]
