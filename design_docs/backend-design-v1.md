# Trading Bot Backend Design — Version 1

## 1. Purpose

This document is the implementation baseline for the NIFTY positional dynamic short-strangle application. It consolidates the approved workflow, domain model, process model, API boundaries, execution behavior, and extensibility decisions.

The design prioritizes readability and simplicity while supporting FastAPI, Jinja templates, SQLite, paper/live execution, Zerodha market data, controlled order execution, future strategies, and future brokers.

## 2. Technology and process decisions

- FastAPI provides pure HTTP RESTful API routes and dependency injection.
- Always use python virtual environment using VENV package.
- Modern React Single-Page Application (SPA) served natively from `app/static/` (React 18, Tailwind CSS, Lucide icons) with zero Node.js build requirement to run out-of-the-box.
- All backend controllers return 100% JSON (Jinja server-side template rendering has been completely retired).
- Centralized constants in `app/constants.py` eliminate all hardcoded magic numbers.
- SQLite is the initial database (WAL mode, UUID primary keys).
- Zerodha Kite Connect is the production broker gateway.
- Market data gateway selection is strictly explicit via `MARKET_DATA_PROVIDER` (`zerodha` or `mock`).
- Fail-fast architecture: In `zerodha` mode, the worker exits cleanly with clear instructions if no valid token is authenticated, never silently falling back to mock ticks. Mock market data gateway is strictly isolated in `tests/mocks/`.
- A separate runner process executes strategy runs, including local paper runs.
- JSON stores strategy-specific parameters; typed Python/Pydantic models validate them before use.
- Factories are retained for selecting strategy, broker, and market data gateway implementations.
- Global Singleton services are not used; dependencies are supplied explicitly.
- Always follow fixed structure while coding: Controller -> Application Service -> Domain Strategy/Risk Rules -> Repository/External Gateway.

The local processes are:

```text
Web process:    FastAPI REST API, React SPA static server, auth, broker, runs, monitoring
Runner process: market data streaming, strategy evaluation, risk checks, reconciliation
```

Start them separately:

```text
uvicorn app.main:app --workers 1
python -m app.engine.worker
```

Uvicorn workers are separate processes. The runner must not start once per Uvicorn worker because that could duplicate WebSocket connections, strategy evaluation, and orders.

## 3. Layered architecture

```text
Controller
    ↓
Application Service
    ↓
Domain Strategy / Risk Rules
    ↓
Repository or External Gateway
    ↓
SQLite or Broker
```

Controllers translate HTTP requests into service calls. Services coordinate workflows. Repositories own database access. Gateways translate external broker behavior into application models.

Controllers must not contain SQL, strategy calculations, direct Zerodha calls, retries, or risk decisions.

## 4. Modules

### Authentication

Manages application login, logout, sessions/JWTs, and user status. User states are `ACTIVE` and `INACTIVE`.

### Broker connection

Manages broker authorization, request-token exchange, access-token expiry, validation, and availability. Token validity and broker availability are separate values: `VALID`/`EXPIRED` and `CONNECTED`/`UNAVAILABLE`.

### Strategy catalog

Registers available strategies and exposes their names, codes, versions, and supported configuration fields.

### Configuration templates

Creates, edits, validates, and stores reusable strategy configuration templates.

### Strategy runs

Creates draft runs, copies immutable configuration snapshots, starts runs, requests exits, and records terminal status.

### Strategy execution

Creates entry/rebalance/exit order groups, submits controlled orders, retries eligible failures, and reconciles orders and fills.

### Market data

Owns broker WebSocket connections, instrument subscriptions, latest quotes, and internal quote events.

### Positions and P&L

Maintains strategy legs, reconciles live or simulated positions, calculates P&L, and stores P&L snapshots.

### Logging and audit

Stores technical logs and readable strategy-run events without exposing secrets.

## 5. Domain model

```text
User
 ├── BrokerConnection
 ├── StrategyConfigurationTemplate
 └── StrategyRun
        ├── StrategyRunConfigurationSnapshot
        ├── StrategyLeg → Order → Fill
        ├── OrderGroup
        ├── RebalanceAction
        ├── StrategyEvent
        └── PnlSnapshot
```

### User

Fields: `id`, `email`, `status`, and timestamps.

### BrokerConnection

Represents one user's connection to one broker. Fields include user ID, broker code, broker user ID, encrypted credential references, token status, token expiry, broker status, and last validation time.

### Strategy

Represents a registered strategy with code, name, version, and active status.

### StrategyConfigurationTemplate

Contains user ID, strategy code, display name, JSON parameters, and timestamps. It remains editable until used to create a run snapshot.

### StrategyRun

Contains user ID, broker connection ID, strategy code, mode (`PAPER` or `LIVE`), timestamps, and lifecycle state.

Run states are:

```text
DRAFT → ACTIVE → EXITED
                 └→ COMPLETED
```

`EXITED` means closure resulted from manual exit, target, stop-loss, trailing stop, or intervention. `COMPLETED` means the normal strategy lifecycle ended and reconciliation finished. Failed starts remain `DRAFT` with failure details.

### StrategyRunConfigurationSnapshot

Contains the strategy version and copied JSON parameters. It is frozen when the run starts and is the only configuration used by the runner.

### StrategyLeg

Represents logical exposure rather than one broker order. Initial leg types are `SHORT_CE`, `SHORT_PE`, `HEDGE_CE`, and `HEDGE_PE`.

### OrderGroup

Represents one logical multi-order operation: `ENTRY`, `REBALANCE`, or `EXIT`. It stores group status, attempt count, failure reason, and timestamps.

### Order

Represents one broker or simulated order. It stores the related run leg, broker order ID when live, operation, status, quantities, rejection reason, execution mode, and timestamps.

Order does not own strategy stop-loss rules. Those belong to the run configuration or leg-risk context.

### Fill

Represents an actual execution. It stores quantity, price, fill timestamp, broker trade ID when live, source (`BROKER` or `SIMULATED`), and the quote timestamp used for paper execution.

### RebalanceAction

Records action reason, old instrument, new instrument, imbalance percentage, related order group, status, and timestamps.

### StrategyEvent and PnlSnapshot

`StrategyEvent` stores run ID, action reason, readable message, details, and timestamp. `PnlSnapshot` stores realized, unrealized, and net P&L with a timestamp.

## 6. Strategy extensibility

`StrategyRunService` obtains the strategy implementation using the strategy code:

```text
StrategyRunService → StrategyFactory.get(strategy_code) → strategy implementation
```

The strategy contract should remain small:

```text
validate_configuration(parameters)
build_entry_plan(context)
evaluate(context)
build_exit_plan(context, action_reason)
```

Adding a strategy requires a new implementation, validation model, and factory registration. Run, order, fill, position, P&L, logging, and controller infrastructure should be reused.

## 7. Broker extensibility

The application uses a broker-neutral gateway contract with operations for login URL creation, request-token exchange, connection validation, order placement, order lookup, positions, market data, and cancellation.

Implementations are:

```text
ZerodhaBrokerGateway
PaperBrokerGateway
```

`BrokerGatewayFactory` selects the gateway. Strategy code never calls Zerodha directly.

## 8. Configuration parameters

Strategy-specific parameters are stored as JSON and converted into typed Python models before use:

```text
JSON in SQLite → Pydantic model → strategy implementation
```

Raw `**kwargs` should not flow through every layer. A typed configuration object keeps strategy code readable and validates missing or invalid values early.

The run snapshot includes entry timing, expiry rules, position quantity, target, stop-loss, trailing stop, imbalance threshold, maximum rebalances, retry count, hedge instruments, hedge quantities, and paper/live mode.

## 9. Paper and live execution

Both modes use the same strategy, risk, order-group, position, and P&L workflow.

### Paper mode

Paper mode connects to Zerodha for market data but never submits trading orders to Zerodha. `PaperBrokerGateway` creates simulated order and fill records.

The paper fill price is the latest available LTP at simulated execution time. The quote timestamp is stored. If no current quote exists, the order remains unresolved rather than using stale data.

### Live mode

`ZerodhaBrokerGateway` submits real orders and reconciles broker statuses and fills. The application stores its internal order ID and Zerodha's broker order ID.

Both modes use the same order lifecycle: planned, submission attempted, accepted/rejected, partially filled/filled, and final outcome.

## 10. Market data and tick processing

The runner owns one WebSocket per broker connection, not one per strategy run. All runs using that connection share the subscription set.

```text
Run A instruments + Run B instruments
        ↓
unique subscription set
        ↓
one WebSocket connection
```

The tick buffer stores the latest quote per instrument. It does not convert ticks into one-minute data.

Evaluation policy:

```text
Receive and cache quotes: every incoming tick batch
Critical risk checks: every tick batch
Premium-imbalance/rebalance check: at most once per second
P&L snapshot persistence: every 1–5 seconds
Orders and important events: immediately
```

Critical checks include target, overall stop-loss, trailing stop, and individual-leg stop-loss. Rebalance evaluation is throttled to prevent quote noise from creating repeated actions. Only one order group may be active for a run at a time.

Ticks are not all written to SQLite. Only meaningful events and periodic P&L snapshots are persisted.

## 11. Background runner

The runner process loads active runs from SQLite, validates broker connections, builds instrument subscriptions, receives ticks, evaluates strategies, creates order groups, executes paper/live orders, reconciles positions, writes events and P&L, and recovers after restart.

The database is the source of truth for runs, orders, fills, positions, and events. In-memory quote state is temporary and rebuilt after restart.

At startup the runner:

1. Loads `ACTIVE` runs.
2. Loads unresolved order groups.
3. Reconciles live broker orders and positions.
4. Rebuilds subscriptions.
5. Rebuilds the quote cache.
6. Resumes evaluation after reconciliation.

## 12. Controlled order execution

The application does not assume atomic basket execution. Every logical operation is an `OrderGroup` containing individual orders.

### Entry

Entry contains short CE, short PE, CE hedge, and PE hedge. The execution service creates planned orders, submits them in a controlled safety sequence, records broker IDs immediately, reconciles every order, confirms final exposure, and marks the run `ACTIVE` only after all required entry conditions succeed.

### Rebalance

The workflow is: create rebalance action, create order group, close or adjust old exposure, enter replacement exposure, ensure hedge coverage, reconcile final exposure, and complete the action.

### Exit

The exit service addresses all short and hedge positions, reconciles broker state, and marks the run terminal only after intended exposure is confirmed closed.

## 13. Failure and retry handling

Retry count is stored in the frozen run configuration. Retry only genuine placement or rejection failures. Never retry an order with unknown status until the original order is reconciled.

If any required entry order or hedge fails, the run does not become `ACTIVE`. The system stops further submissions where possible, reconciles submitted orders, detects partial exposure, attempts cleanup or neutralization, stores the failure reason, and leaves the run non-active.

If a rebalance partially completes, normal actions for that run stop while actual exposure is reconciled. The visible lifecycle remains intentionally small.

## 14. Services and repositories

Services:

```text
AuthenticationService
BrokerConnectionService
ConfigurationService
StrategyRunService
StrategyExecutionService
RiskService
MarketDataService
PositionService
PnlService
LoggingService
```

`RiskService` replaces the earlier Trigger Service. `StrategyRunService` owns lifecycle. `StrategyExecutionService` owns order groups, sequencing, retries, and reconciliation.

Repositories:

```text
UserRepository
BrokerConnectionRepository
StrategyRepository
StrategyConfigurationRepository
StrategyRunRepository
StrategyRunSnapshotRepository
StrategyLegRepository
OrderGroupRepository
OrderRepository
FillRepository
RebalanceActionRepository
StrategyEventRepository
PnlSnapshotRepository
```

Repositories expose readable domain methods such as `get_active_runs`, `get_unresolved_orders`, `get_active_order_group`, and `append_event`. A generic database service or generic query repository is not used.

## 15. API boundaries

All application API endpoints use the `/api` prefix. The browser-only
`/broker/callback` route is retained for Zerodha OAuth redirects; `/dashboard`
serves the browser application shell.

The approved application APIs remain:

```http
POST /api/auth/login
POST /api/auth/logout
GET  /api/auth/me

GET  /api/broker/status
GET  /api/broker/login-url
GET  /broker/callback
POST /api/broker/validate
POST /api/broker/disconnect

GET /api/strategies
GET /api/strategies/{strategyCode}

GET    /api/strategy-configurations
POST   /api/strategy-configurations
GET    /api/strategy-configurations/{id}
PATCH  /api/strategy-configurations/{id}
DELETE /api/strategy-configurations/{id}
POST   /api/strategy-configurations/{id}/validate

GET  /api/strategy-runs
POST /api/strategy-runs
GET  /api/strategy-runs/{runId}
POST /api/strategy-runs/{runId}/start
POST /api/strategy-runs/{runId}/exit
GET  /api/strategy-runs/{runId}/status
GET  /api/strategy-runs/{runId}/configuration

GET /api/strategy-runs/{runId}/orders
GET /api/strategy-runs/{runId}/positions
GET /api/strategy-runs/{runId}/legs
GET /api/strategy-runs/{runId}/hedges
GET /api/strategy-runs/{runId}/pnl
GET /api/strategy-runs/{runId}/summary
GET /api/strategy-runs/{runId}/logs
GET /api/strategy-runs/{runId}/events
```

Order placement and strategy decisions remain internal execution-service operations.

## 16. Logging and audit

Technical logs cover startup, shutdown, database errors, WebSocket connection/reconnection, worker exceptions, and unexpected broker responses.

Strategy-run events cover run creation, entry, planned/submitted/filled/rejected orders, retries, hedge confirmation, imbalance, rebalancing, target, stop-loss, manual exit, and completion.

Every event includes run ID, timestamp, severity, event type, readable message, related order ID when applicable, and details when applicable. Secrets, access tokens, passwords, and authorization headers must never appear in logs.

## 17. SQLite and recovery assumptions

SQLite is approved for the initial version. The implementation should use WAL mode, short transactions, a busy timeout, fresh database sessions for runner operations, and careful handling of write contention.

Only one runner may execute a particular broker connection/run set. Repositories hide database-specific details so migration to PostgreSQL remains possible later.

## 18. Security boundaries

The browser must never call Zerodha directly, receive the API secret, store the access token in local storage, submit arbitrary broker orders, decide whether a run is safe to start, or treat order placement as proof of execution.

The backend owns authentication, token exchange, run state, order groups, retries, reconciliation, positions, P&L, and exits.

## 19. Implementation sequence

1. Project structure and configuration.
2. SQLite setup and repositories.
3. User authentication.
4. Zerodha connection and token validation.
5. Strategy catalog and factory.
6. Configuration templates and validation.
7. Draft runs and frozen snapshots.
8. Legs, order groups, orders, and fills.
9. Paper gateway using latest LTP.
10. Separate runner process.
11. WebSocket market-data manager.
12. Strategy and risk evaluation.
13. Controlled entry execution.
14. Rebalancing execution.
15. Exit and reconciliation.
16. P&L, logs, and monitoring pages.
17. Live Zerodha execution after paper behavior is verified.

## 20. Deferred items

The first implementation does not include pause/resume, automatic re-entry, a separate SPA, backend WebSockets, distributed queues, multiple runners for the same broker connection, forced expiry-day exit, advanced user states, or atomic broker-side multi-order execution.

## 21. Final design summary

```text
FastAPI + Jinja
    → authentication, configuration, monitoring

Separate runner process
    → market data, strategy evaluation, execution

One WebSocket per broker connection
    → shared by all runs using that connection

Latest quote cache
    → updated on every tick

Critical risk checks
    → every tick batch

Rebalance checks
    → at most once per second, one active action per run

Paper mode
    → Zerodha market data + simulated fill at latest traded price

Live mode
    → Zerodha market data + real broker execution

SQLite
    → source of truth for runs, orders, fills, positions, P&L, and events

Factories
    → retained for strategy and broker extensibility

Singleton services
    → avoided in favor of explicit dependency injection
```
