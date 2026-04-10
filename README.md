# LinkedIn Distributed Systems

Minimal DevOps foundation for the distributed systems class project.

## Tech Stack

- Kafka
- MySQL
- MongoDB
- Redis
- Docker

## Docker Version Recommendations

- Docker Engine 24.0 or later
- Docker Compose v2.20 or later

## Run the Infrastructure

Start all infrastructure services in detached mode:

```bash
docker compose up -d
```

Check container status:

```bash
docker compose ps
```

Stop and remove the running containers:

```bash
docker compose down
```

To also remove the named data volumes for MySQL and MongoDB:

```bash
docker compose down -v
```
