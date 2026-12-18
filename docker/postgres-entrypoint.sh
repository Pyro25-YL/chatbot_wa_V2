#!/bin/sh
set -eu

if [ -s "${PGDATA}/PG_VERSION" ]; then
    exec docker-entrypoint.sh "$@"
fi

# Create the database in a directory owned by postgres on newly mounted volumes.
export PGDATA="${PGDATA}/pgdata"
exec docker-entrypoint.sh "$@"
