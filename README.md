# Zuvro

A bus ticket booking system built with microservices. Its core problem: **when many people try to book the same seat at the same moment, exactly one of them gets it.**

Zuvro is a learning project. Some technologies are here for hands-on exposure rather than because this scale needs them, and [Why each technology](#why-each-technology) says which.

> **Status: early development.** Only the gateway and the auth service exist today. Everything else below is the planned design. See [ROADMAP.md](ROADMAP.md) for progress.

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
| gateway | Single entry point, routing, rate limiting | none | Routing, login rate limit |
| auth | Signup, login, tokens, roles | Postgres | Working |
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

## System design

Written in simple words, using topics from the [System Design Primer](https://github.com/donnemartin/system-design-primer). The [Architecture](#architecture) diagram above is the goal. This section starts from what runs today.

### What exists today

```mermaid
flowchart LR
    B[Browser] -->|port 8080| G[nginx gateway]
    G -->|/api/auth/| A[auth - one FastAPI process]
    A -->|up to 8 connections| PG[(Postgres)]
```

nginx is the front door, also called a [reverse proxy](https://github.com/donnemartin/system-design-primer#reverse-proxy-web-server). The browser only talks to nginx, and nginx passes the request to auth. Auth handles signup, login, tokens and roles, and `/health` checks that Postgres answers.

There is one copy of each part, so if any one stops, the whole app stops. That is fine for now.

### How a seat hold works (planned)

Think of a shop. Redis is the "reserved" sticky note on an item. Postgres is the sales book. The note is fast and helpful, but only the book decides who owns the item.

1. **Hold.** You pick seat 12. Booking writes one Redis key per leg of your journey, only if none of them exist yet. Each key deletes itself after 5 minutes. A small Lua script does the check and the write as one step, so nobody can slip in between.
2. **Taken.** Anyone else who tries an overlapping leg gets `409 Seat taken` straight away, without touching Postgres.
3. **Checkout.** Booking inserts a `PENDING` row in Postgres. The [overlap rule](#selling-one-seat-twice-correctly) refuses it if another active booking has the same trip, the same seat and an overlapping leg.
4. **Finish.** Payment turns the row into `CONFIRMED`. If payment fails or takes too long, it becomes `CANCELLED` and the seat is free again.

| What goes wrong | Why the seat is still sold only once |
|---|---|
| Redis restarts and forgets a hold | Two people may reach checkout, but Postgres accepts only one |
| A hold expires while you are paying | Your `PENDING` row already blocks the seat |
| Two inserts arrive at the same moment | Postgres makes one wait for the other, then rejects the loser |

Checking first with `SELECT` and then inserting is not safe: two requests can both see "free" before either one writes. The rule has to live in the database.

### What breaks as users grow

"Users" here means people online at the same time. Assuming each sends one request every 10 seconds, that is about 100, 10,000 and 100,000 requests per second. These are estimates to be replaced by load test results.

| Users | What breaks first | Fix | Primer topic |
|---|---|---|---|
| **1k** | Everyone repeats the same searches, and Postgres does the same work each time | Add indexes, and keep search results in Redis for a short time | [Cache-aside](https://github.com/donnemartin/system-design-primer#cache-aside) |
| **1k** | One bot or a burst of clicks uses up the 8 database connections | Rate limit each client in nginx and reply `429` | [Reverse proxy](https://github.com/donnemartin/system-design-primer#reverse-proxy-web-server) |
| **100k** | One gateway and one copy of each service cannot keep up | Run several copies behind a load balancer | [Horizontal scaling](https://github.com/donnemartin/system-design-primer#horizontal-scaling) |
| **100k** | One Postgres server handles every read and write | Send searches to read replicas. Keep bookings on the primary | [Replication](https://github.com/donnemartin/system-design-primer#master-slave-replication) |
| **100k** | Requests wait for slow work such as sending emails | Put the work in RabbitMQ and reply without waiting | [Message queues](https://github.com/donnemartin/system-design-primer#message-queues) |
| **1M** | Too many writes for one primary, and replicas only help reads | Split bookings by `trip_id` | [Sharding](https://github.com/donnemartin/system-design-primer#sharding) |
| **1M** | A huge crowd wants one popular bus | Waiting room: let people in a few at a time | [Back pressure](https://github.com/donnemartin/system-design-primer#back-pressure) |

The primer has no section on rate limiting or waiting rooms, so those two rows link to the closest topic.

Three things to remember:

- **nginx has a limit today.** It allows 1,024 connections, and each request it passes on uses two: one to the browser and one to auth. So it can handle about 500 requests at once.
- **Replicas run slightly behind.** A replica may show seat 12 as free just after it was sold. That is fine for a search page, but never for deciding a sale.
- **Sharding does not help one popular bus.** All its seats live on the same shard. The waiting room helps, because a 40-seat bus does not need 100,000 people in checkout.

A popular bus can cause trouble at any size, even with 1k users.

### What to build next

1. **Booking core.** Redis holds, the bookings table with the overlap rule, and the job that cancels expired `PENDING` rows. Use one made-up trip and fake user IDs, so it does not wait for auth or catalog.
2. **The seat 12 test.** 500 users try to book seat 12 on the same trip and legs at once. Run it many times, with Redis holds on and off. It passes only if exactly 1 succeeds, the other 499 get a clean `409`, and the database has 1 active booking.
3. **Everything else,** following [ROADMAP.md](ROADMAP.md). Add each fix from the table when a load test shows it is needed.

Running the test with holds off matters most. It proves that Postgres protects the seat, not Redis.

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
cp .env.example service/auth_service/.env      # then fill in your own values

# Create the key that signs tokens
printf '\nJWT_PRIVATE_KEY=%s\n' "$(openssl genrsa 2048 | base64 | tr -d '\n')" >> service/auth_service/.env

# Create the tables. Run this again whenever a migration is added
docker compose run --rm --build auth alembic upgrade head

docker compose up --build
```

Check that it works:

```bash
curl http://localhost:8080/api/auth/health
# {"service":"auth","db":"connected","schema_found":true}
```

Try the endpoints at <http://localhost:8080/api/auth/docs>.

| Endpoint | What it does |
|---|---|
| `POST /signup` | Creates a passenger account |
| `POST /login` | Returns an access token and a refresh token. 5 wrong passwords lock the account for 15 minutes |
| `POST /refresh` | Swaps a refresh token for a new pair. Using an old one again ends that login |
| `POST /logout` | Revokes the refresh token |
| `GET /me` | The logged-in user |
| `PATCH /users/{id}/role` | Admins only. Sets passenger, operator or admin |

Make the first admin by hand, in SQL:

```sql
UPDATE auth_service.users SET role = 'admin' WHERE email = 'you@example.com';
```

| Variable | Meaning |
|---|---|
| `DATABASE_URL` | Postgres connection string |
| `JWT_PRIVATE_KEY` | RSA key that signs tokens (RS256), base64-encoded. Only auth has it |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | How long a login lasts. Default 7 |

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
        ├── test_auth.py
        ├── migrations/      # Alembic
        └── app/
            ├── main.py
            ├── core/          # settings, database, tokens
            ├── model/         # tables
            ├── schema/        # request and response shapes
            ├── repositories/  # queries
            └── router/        # endpoints
```

Each new service gets its own folder under `service/`.
