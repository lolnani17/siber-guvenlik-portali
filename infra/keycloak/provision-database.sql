SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'keycloak_db_user', :'keycloak_db_password')
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname = :'keycloak_db_user'
)
\gexec

SELECT format('ALTER ROLE %I LOGIN PASSWORD %L', :'keycloak_db_user', :'keycloak_db_password')
\gexec

SELECT format('CREATE DATABASE %I OWNER %I', :'keycloak_db_name', :'keycloak_db_user')
WHERE NOT EXISTS (
    SELECT 1 FROM pg_database WHERE datname = :'keycloak_db_name'
)
\gexec

SELECT format('ALTER DATABASE %I OWNER TO %I', :'keycloak_db_name', :'keycloak_db_user')
\gexec
