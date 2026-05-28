# Microservices Architecture — SDT Lab

A microservices-based university platform built for the Software Design Technologies course. The system is split into 4 independent services that communicate via REST, with an API Gateway as the single entry point.

## Services

| Service | Port | Responsibility |
|---------|------|---------------|
| `student_service` | 5001 | Student CRUD |
| `professor_service` | 5002 | Professor CRUD |
| `course_service` | 5003 | Course management |
| `grading_service` | 5004 | Grades |
| `api_gateway` | 5000 | Routing + load balancing |

## Architecture Patterns

- **API Gateway** — single entry point, routes requests to the correct service
- **Service Registry** — services register themselves on startup (`service_registry.py`)
- **Circuit Breaker** — prevents cascade failures when a service is down (`circuit_breaker.py`)

## Tech Stack

Python, Flask, SQLite, Docker, docker-compose

## Run with Docker

```bash
docker-compose up --build
```

## Run locally

```bash
bash start_all.sh
```

## Testing

```bash
python test_services.py
python test_integration.py
```

The `postman_collection.json` file can be imported in Postman to test all endpoints.
