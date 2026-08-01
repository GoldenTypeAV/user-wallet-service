#!/bin/bash
# Create a dedicated database for the test suite so that running tests never
# touches development data. Executed once, when the data volume is empty.
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE DATABASE "${POSTGRES_TEST_DB:-wallet_test}" OWNER "$POSTGRES_USER";
EOSQL
