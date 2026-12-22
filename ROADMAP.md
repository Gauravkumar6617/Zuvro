# Roadmap

The goal is **exposure to many industry concepts**, not mastery of each. Build the smallest version that works, see why it exists, then move on.

**How to use this**

- Finish a phase's **Done when** check before starting the next.
- After each phase, write a short note: the problem, what you chose, and its downside.
- Phases 0–4 make a working product. Everything after that is an upgrade, so stopping there is still a finished project.

| Phase | Build | Main concepts |
|---|---|---|
| 0 | Foundation | Containers, migrations, CI |
| 1 | Booking core | Concurrency, locking, constraints |
| 2 | Auth | JWT, password hashing, rate limiting |
| 3 | Catalog | Caching, indexing, MongoDB |
| 4 | Payment | Tokenization, idempotency, webhooks |
| | **Working product** | |
| 5 | Realtime | Rust, WebSockets, pub/sub |
| 6 | Events | RabbitMQ, saga, outbox |
| 7 | Sharding | Shard keys, cross-shard reads |
| 8 | Tracking | Cassandra, time-series data |
| 9 | Operations | Metrics, tracing, load testing |

---

## Phase 0: Foundation

- [x] Auth service skeleton with a database health check
- [x] nginx gateway and Docker Compose
- [x] `.gitignore` and `.env.example`
- [ ] Pin versions in `requirements.txt`
- [ ] Load settings in `config.py`, failing at startup if one is missing
- [ ] Fill in `.dockerignore`
- [ ] Local Postgres container in Compose
- [ ] Alembic migrations
- [ ] GitHub Actions running tests on each push

**Done when:** a fresh clone starts with one command and no outside database.

## Phase 1: Booking core

The heart of the project. Take your time here. Use one made-up trip and fake user IDs, so it does not wait for auth or catalog.

- [ ] Redis container in Compose
- [ ] Hold seats in Redis for 5 minutes, reserving all legs together with a Lua script
- [ ] Bookings table with the overlap constraint from the README
- [ ] Booking states: `PENDING`, `CONFIRMED`, `CANCELLED`
- [ ] Background job that cancels expired `PENDING` bookings
- [ ] The seat 12 test: 500 simultaneous requests for one seat, with Redis holds on and off
- [ ] Test: the same seat sold on two separate legs

**Done when:** exactly one of the 500 requests succeeds and the other 499 get a clean `409`, every time, including with Redis holds switched off.

**Learn:** race conditions, optimistic and pessimistic locking, and why a cache cannot be the source of truth.

## Phase 2: Auth

- [ ] Signup and login, with Argon2 password hashing
- [ ] Access tokens, plus refresh tokens that rotate and can be revoked
- [ ] Roles: passenger, operator, admin
- [ ] Rate limit login in nginx
- [ ] Sign tokens with RS256, so other services hold only the public key and cannot create tokens
- [ ] Booking takes the user from the token instead of a fake ID

**Done when:** a protected endpoint accepts a valid token and rejects an expired or altered one, and a revoked refresh token no longer works.

**Learn:** why JWTs are hard to revoke, and how short lifetimes reduce that problem.

## Phase 3: Catalog

- [ ] Routes with ordered stops, buses and trips in Postgres
- [ ] Trip search with pagination and the right indexes
- [ ] Redis cache for search results
- [ ] Bus layouts, amenities and reviews in MongoDB
- [ ] Seed script with realistic sample data
- [ ] Booking uses real catalog trips instead of the made-up one

**Done when:** you can show the same search with and without the index, and with and without the cache, with timings.

**Learn:** cache invalidation, reading `EXPLAIN ANALYZE`, and when a document database helps.

## Phase 4: Payment

- [ ] Sandbox payment provider such as Razorpay or Stripe test mode
- [ ] Store only the provider's token, never a card number
- [ ] Idempotency keys, so a retry never charges twice
- [ ] Verify webhook signatures, and handle repeated webhooks
- [ ] Refund payments that arrive after a booking has expired
- [ ] Simple web page: search, pick a seat, pay, see the ticket

Payment calls booking directly over HTTP for now. Phase 6 replaces that with events.

**Done when:** you can book a ticket in the browser, and sending the same webhook twice changes nothing.

### Working product reached

Record a short demo and add it to the README before going further.

---

## Phase 5: Realtime (Rust)

Read chapters 1–10 of [The Rust Book](https://doc.rust-lang.org/book/) before this phase.

- [ ] WebSocket service with `axum` and `tokio`
- [ ] Check the user's token when they connect
- [ ] Booking publishes seat changes to Redis, and realtime broadcasts them per trip
- [ ] Browser reconnects and reloads the seats after a dropped connection
- [ ] Optional: build the same service in Python and compare memory and latency

**Done when:** a seat held in one browser turns grey in another, and booking still works with realtime stopped.

**Learn:** ownership, async Rust, and handling slow clients.

## Phase 6: Events

- [ ] RabbitMQ in Compose
- [ ] Payment result and booking confirmation sent as events
- [ ] Notification service that emails the ticket
- [ ] Retries with a dead-letter queue
- [ ] Outbox table, so a saved booking can never lose its event
- [ ] Waitlist: offer a cancelled seat to the next person

| Event | Sent by | Received by |
|---|---|---|
| `payment.succeeded` | payment | booking |
| `payment.failed` | payment | booking |
| `booking.confirmed` | booking | notification |
| `booking.cancelled` | booking | notification, payment (refund if paid) |

**Done when:** you stop notification, book a ticket, start it again, and the email still arrives.

**Learn:** the saga pattern, at-least-once delivery, and eventual consistency.

## Phase 7: Sharding

- [ ] Two Postgres containers for bookings
- [ ] Choose the shard from `trip_id`, so all seats for a trip stay together
- [ ] Put the shard number in the booking ID, so a booking can be found without searching both
- [ ] "My bookings" reads both shards and merges the results

**Done when:** the Phase 1 tests still pass, and bookings are spread over both shards.

**Learn:** choosing a shard key, hot shards, and why adding a third shard later is painful.

## Phase 8: Tracking

- [ ] Rust service that receives GPS positions
- [ ] Script that simulates moving buses
- [ ] Cassandra table partitioned by trip, sorted by time, with automatic expiry
- [ ] Live map in the browser, fed through realtime

Run one Cassandra node with a capped heap, behind a Compose profile so it only starts when needed.

**Done when:** a bus moves on the map, and you can replay its past route.

**Learn:** designing tables around queries, and tunable consistency.

## Phase 9: Operations

- [ ] Prometheus metrics and Grafana dashboards
- [ ] OpenTelemetry tracing across services
- [ ] Structured logs sharing a request ID
- [ ] Load test with k6, with results in the README
- [ ] Failure demo: stop payment mid-booking and show the seat being released

**Done when:** you can follow one booking through every service in a single trace.

---

## Maybe later

- Signed QR tickets a conductor can check offline
- Dynamic pricing
- Kubernetes
- Kafka
