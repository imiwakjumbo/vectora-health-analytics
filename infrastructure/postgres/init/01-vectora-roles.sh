#!/bin/bash
# Runs once when the PostgreSQL container initialises an empty data directory.
# Creates the two application roles (least privilege: the owner runs migrations, the app role
# only receives DML grants from Alembic revision 0002) and the application database.
# Passwords come from the environment of the compose file; nothing is hard-coded.
set -euo pipefail

: "${VECTORA_DB_OWNER_PASSWORD:?VECTORA_DB_OWNER_PASSWORD must be set}"
: "${VECTORA_DB_APP_PASSWORD:?VECTORA_DB_APP_PASSWORD must be set}"

psql -v ON_ERROR_STOP=1 \
     -v owner_pw="$VECTORA_DB_OWNER_PASSWORD" \
     -v app_pw="$VECTORA_DB_APP_PASSWORD" \
     --username "$POSTGRES_USER" --dbname postgres <<-EOSQL
    CREATE ROLE vectora_owner LOGIN PASSWORD :'owner_pw';
    CREATE ROLE vectora_app LOGIN PASSWORD :'app_pw';
    CREATE DATABASE vectora OWNER vectora_owner;
EOSQL
