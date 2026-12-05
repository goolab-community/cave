# Use SQLite for local development with host persistence

Local development will use SQLite rather than PostgreSQL, and the SQLite database file will be mounted from the host machine into the application container. This keeps data outside the container lifecycle and avoids losing inventory data when containers are recreated.

The full implementation milestone sequence remains priority, with PostgreSQL still a possible production or later-development database rather than a requirement for local use.
