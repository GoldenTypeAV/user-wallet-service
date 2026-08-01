#!/bin/sh
# Bring the schema up to date, then exec the given command. For a multi-replica
# deployment migrations belong in a separate job - see README.
set -eu

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
    echo "[entrypoint] applying database migrations"
    alembic upgrade head
fi

echo "[entrypoint] starting: $*"
exec "$@"
