# Zuvro

A bus ticket booking system built with microservices. Its core problem: **when many people try to book the same seat at the same moment, exactly one of them gets it.**

Zuvro is a learning project. Some technologies are here for hands-on exposure rather than because this scale needs them, and [Why each technology](#why-each-technology) says which.

> **Status: early development.** Only the gateway and the auth service's health check exist today. Everything else below is the planned design. See [ROADMAP.md](ROADMAP.md) for progress.

## Architecture

```mermaid
flowchart LR
    B[Browser] --> G[nginx gateway]
    GPS[Fake GPS script] --> TR

    G --> A[auth - Python]
    G --> C[catalog - Python]
    G --> BK[booking - Python]
    G --> P[payment - Python]
    G --> RT[realtime - Rust]

    A --> PG[(Postgres)]
    C --> PG
    C --> M[(MongoDB)]
    C --> R[(Redis)]
    BK --> R
    BK --> PGS[(Postgres shards)]
    P --> PG

    BK <--> Q[[RabbitMQ]]
    P <--> Q
    Q --> N[notification - Python]

    R --> RT
    TR[tracking - Rust] --> CS[(Cassandra)]
    TR --> R
```

| Service | Responsibility | Stores data in | Status |
|---|---|---|---|
| gateway | Single entry point, routing, rate limiting | none | Routing only |
| auth | Signup, login, tokens, roles | Postgres | Health check only |
| catalog | Buses, routes, trips, search, reviews | Postgres, MongoDB, Redis cache | Planned |
| booking | Seat holds, bookings, tickets | Redis, sharded Postgres | Planned |
| payment | Sandbox payments, refunds | Postgres | Planned |
| realtime | Pushes seat and bus updates to browsers | none | Planned |
| notification | Email tickets and alerts | none | Planned |
| tracking | Receives GPS positions | Cassandra | Planned |

**Rule:** a service never reads another service's tables. It calls that service's API or listens to its events.

## How things flow

### 1. Login

1. The browser sends an email and password to auth.
2. Auth checks the Argon2 password hash, then returns a short-lived access token and a longer-lived refresh token.
3. The browser sends the access token with each request. Each service verifies it without calling auth.

### 2. Search

1. The browser asks catalog for trips between two stops on a date.
2. Catalog returns the result from Redis if it is cached. Otherwise it queries Postgres and caches the result briefly.
3. Opening a trip also loads the bus layout, amenities and reviews from MongoDB.

### 3. Booking and payment

```mermaid
sequenceDiagram
    actor U as User
    participant B as booking
    participant R as Redis
    participant D as Postgres
    participant P as payment
    participant Q as RabbitMQ
    participant N as notification

    U->>B: Hold seat 12, Delhi to Jaipur
    B->>R: Reserve every leg for 5 minutes
    alt Already held
        B-->>U: 409 Seat taken
    else Free
        B-->>U: Seat held
        U->>B: Checkout
        B->>D: Insert PENDING booking
        Note over D: Constraint rejects overlapping seats
        U->>P: Pay with a card token
        P->>Q: payment.succeeded or payment.failed
        Q->>B: Payment result
        alt Payment succeeded
            B->>D: Mark CONFIRMED
            B->>Q: booking.confirmed
            Q->>N: Send ticket
        else Failed or timed out
            B->>D: Mark CANCELLED
            Note over B,D: Seat is free again
        end
    end
```

Two layers protect a seat:

- **The Redis hold** gives quick feedback and expires by itself. It can be lost if Redis restarts, so it is never the final word.
- **The Postgres constraint** is the guarantee. Even with Redis down, two overlapping bookings cannot both be saved.

A payment that succeeds after its booking has expired is refunded automatically.

#### Selling one seat twice, correctly

On a Delhi → Jaipur → Udaipur trip, a seat sold from Delhi to Jaipur can be sold again from Jaipur to Udaipur. Each booking stores the legs it covers as a range, and Postgres rejects overlaps:

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE bookings ADD CONSTRAINT no_overlapping_seats
EXCLUDE USING gist (
    trip_id WITH =,
    seat_no WITH =,
    legs    WITH &&      -- int4range, e.g. [0,1) for Delhi to Jaipur
) WHERE (status IN ('PENDING', 'CONFIRMED'));
```

### 4. Live seat map

1. The browser loads the current seats from booking, then opens a WebSocket to realtime.
2. When a seat changes, booking publishes it on Redis and realtime sends it to everyone viewing that trip.
3. After a dropped connection, the browser reloads the seats, because missed messages are not replayed.

Realtime only broadcasts. If it goes down, live updates stop but booking still works.

### 5. Live bus tracking

1. A script sends fake GPS positions to tracking.
2. Tracking saves each one to Cassandra and publishes the latest on Redis.
3. Realtime sends it to everyone following that bus.

## Why each technology

| Technology | Used for | Needed at this scale? |
|---|---|---|
| Postgres | Users, trips, bookings, payments | **Yes.** Bookings need transactions and constraints |
| Redis | Seat holds, caching, live messages | **Useful.** Expiring holds are simple with it |
| RabbitMQ | Reliable events between services | **Useful.** Retries survive a service being down |
| Rust | WebSockets and GPS intake | **For exposure.** Python would cope at this size |
| MongoDB | Bus layouts, amenities, reviews | **For exposure.** Postgres `JSONB` would work |
| Cassandra | GPS history | **For exposure.** Postgres would cope at this size |
| Sharding | Splitting bookings by `trip_id` | **For exposure.** One database would be enough |

Redis pub/sub and RabbitMQ do different jobs. A lost seat-map update is harmless, so it uses Redis. A lost "payment succeeded" is not, so it uses RabbitMQ.

## Quick start

You need Docker with Compose, and a Postgres database.

```bash
git clone https://github.com/Gauravkumar6617/Zuvro.git
cd Zuvro
cp .env.example .env      # then fill in your own values
docker compose up --build
```

Create the auth schema in your database once:

```sql
CREATE SCHEMA IF NOT EXISTS auth_service;
```

Check that it works:

```bash
curl http://localhost:8080/api/auth/health
# {"service":"auth","db":"connected","schema_found":true}
```

| Variable | Meaning |
|---|---|
| `DATABASE_URL` | Postgres connection string |
| `JWT_SECRET_KEY` | Secret for signing tokens. Generate one with `openssl rand -hex 32` |
| `JWT_ALGORITHM` | Signing algorithm, `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime |

## Project structure

```
Zuvro/
├── docker-compose.yml
├── gateway/
│   └── nginx.conf
└── service/
    └── auth_service/
        ├── Dockerfile
        ├── requirements.txt
        └── app/
            ├── main.py
            └── core/        # settings and database
```

Each new service gets its own folder under `service/`.
