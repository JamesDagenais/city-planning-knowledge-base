# Phase 0

## Endpoints
Endpoints are like little access point where a program can talk to another program.
So a health endpoint is where you can access information about the health of the program.
Other endpoints handle other kinds of requests, but basically they are allowing programs to talk to each other.

# Containers find each other by name
Each container has its own local host. To find other containers on the docker
network you need to specify its name. ie. n8n. Thats why when we asked for localhost:8000
on n8n it doesn't work, because that's looking for the localhost of n8n and not
of the kb-service; so we need to specify the container we want to reach by name ie.
kb-service:8000.

# init scripts and postgres
Init scripts in postgres only run when the volume is empty. If we add an .sql file
to our db folder, the init script won't run because the database is populated.

# ongoing health

compose stops watching postgres after startup. Thats why we got a 503 instead
of it stopping kb-service, because it already started up fine. The the service
routine I wrote is what checks the service when someone calls it, and when
the connection fails it throws a 503.
