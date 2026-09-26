# Low-Level Backend Diagrams and Models — Version 1

## 1. Purpose

This document defines the low-level class structure, model fields, relationships, service interfaces, and important execution sequences for the trading-bot backend.

It is based on the approved workflow and backend design documents. It is a design artifact for review before implementation.

## 2. Design rules

- The web process handles HTTP requests and Jinja pages.
- The runner process owns market data and strategy execution.
- SQLite is the initial source of truth.
- A strategy run owns its immutable configuration snapshot.
- An order is not the same as a fill or a logical strategy leg.
- Every multi-order action is represented by an order group.
- Paper and live execution use the same application workflow.
- Only the gateway changes between paper and live modes.
- Strategy code never calls Zerodha directly.
- Broker code never decides strategy risk rules.
- A single runner owns execution for a broker connection.

## 3. Package structure

```text
app/
├── main.py
├── config/
├── api/
│   ├── auth_controller.py
│   ├── broker_controller.py
│   ├── strategy_controller.py
│   ├── configuration_controller.py
│   ├── strategy_run_controller.py
│   └── monitoring_controller.py
├── domain/
│   ├── enums.py
│   ├── models/
│   ├── strategies/
│   └── value_objects/
├── services/
│   ├── authentication_service.py
│   ├── broker_connection_service.py
│   ├── configuration_service.py
│   ├── strategy_run_service.py
│   ├── strategy_execution_service.py
│   ├── risk_service.py
│   ├── market_data_service.py
│   ├── position_service.py
│   └── pnl_service.py
├── repositories/
├── gateways/
│   ├── broker_gateway.py
│   ├── zerodha_broker_gateway.py
│   ├── paper_broker_gateway.py
│   ├── market_data_gateway.py
│   └── zerodha_market_data_gateway.py
└── engine/
    ├── worker.py
    ├── runner.py
    └── tick_processor.py
```

## 4. Domain class diagram

```mermaid
classDiagram
    class User {
        +UUID id
        +string email
        +UserStatus status
        +datetime created_at
        +datetime updated_at
    }

    class BrokerConnection {
        +UUID id
        +UUID user_id
        +BrokerCode broker_code
        +string broker_user_id
        +string encrypted_api_key_ref
        +string encrypted_api_secret_ref
        +string encrypted_access_token_ref
        +TokenStatus token_status
        +datetime token_expires_at
        +BrokerStatus broker_status
        +datetime last_validated_at
        +datetime created_at
        +datetime updated_at
    }

    class StrategyDefinition {
        +string code
        +string name
        +string version
        +bool active
    }

    class StrategyConfigurationTemplate {
        +UUID id
        +UUID user_id
        +string strategy_code
        +string name
        +JSON parameters
        +datetime created_at
        +datetime updated_at
    }

    class StrategyRun {
        +UUID id
        +UUID user_id
        +UUID broker_connection_id
        +string strategy_code
        +RunMode mode
        +RunStatus status
        +datetime created_at
        +datetime started_at
        +datetime ended_at
        +string start_failure_reason
        +string exit_reason
        +string completion_reason
    }

    class StrategyRunConfigurationSnapshot {
        +UUID id
        +UUID strategy_run_id
        +string strategy_code
        +string strategy_version
        +JSON parameters
        +datetime frozen_at
    }

    class StrategyLeg {
        +UUID id
        +UUID strategy_run_id
        +LegType leg_type
        +string instrument_token
        +string exchange
        +string tradingsymbol
        +decimal strike
        +OptionType option_type
        +date expiry
        +int intended_quantity
        +int current_quantity
        +LegStatus status
        +datetime opened_at
        +datetime closed_at
    }

    class OrderGroup {
        +UUID id
        +UUID strategy_run_id
        +OrderGroupType group_type
        +OrderGroupStatus status
        +int retry_count
        +string failure_reason
        +datetime created_at
        +datetime completed_at
    }

    class Order {
        +UUID id
        +UUID order_group_id
        +UUID strategy_leg_id
        +string broker_order_id
        +OrderOperation operation
        +OrderStatus status
        +TransactionType transaction_type
        +OrderType order_type
        +int requested_quantity
        +int filled_quantity
        +decimal requested_price
        +decimal average_fill_price
        +string rejection_reason
        +int attempt_number
        +datetime submitted_at
        +datetime completed_at
    }

    class Fill {
        +UUID id
        +UUID order_id
        +string broker_trade_id
        +FillSource source
        +int quantity
        +decimal price
        +datetime quote_timestamp
        +datetime filled_at
    }

    class RebalanceAction {
        +UUID id
        +UUID strategy_run_id
        +UUID order_group_id
        +ActionReason action_reason
        +UUID winning_leg_id
        +UUID losing_leg_id
        +string old_instrument
        +string new_instrument
        +decimal ce_premium
        +decimal pe_premium
        +decimal imbalance_percent
        +RebalanceStatus status
        +datetime created_at
        +datetime completed_at
    }

    class StrategyEvent {
        +UUID id
        +UUID strategy_run_id
        +ActionReason action_reason
        +EventSeverity severity
        +string message
        +JSON details
        +datetime occurred_at
    }

    class PnlSnapshot {
        +UUID id
        +UUID strategy_run_id
        +decimal combined_premium
        +decimal realized_pnl
        +decimal unrealized_pnl
        +decimal net_pnl
        +decimal max_profit_points
        +decimal trailing_floor_points
        +bool trailing_active
        +datetime captured_at
    }

    User "1" --> "many" BrokerConnection
    User "1" --> "many" StrategyConfigurationTemplate
    User "1" --> "many" StrategyRun
    StrategyDefinition "1" --> "many" StrategyConfigurationTemplate
    StrategyDefinition "1" --> "many" StrategyRun
    StrategyRun "1" --> "1" StrategyRunConfigurationSnapshot
    StrategyRun "1" --> "many" StrategyLeg
    StrategyRun "1" --> "many" OrderGroup
    StrategyRun "1" --> "many" RebalanceAction
    StrategyRun "1" --> "many" StrategyEvent
    StrategyRun "1" --> "many" PnlSnapshot
    OrderGroup "1" --> "many" Order
    StrategyLeg "1" --> "many" Order
    Order "1" --> "many" Fill
    OrderGroup "1" --> "zero or one" RebalanceAction
```

## 5. Enumerations

```text
UserStatus:
  ACTIVE
  INACTIVE

BrokerCode:
  ZERODHA

TokenStatus:
  VALID
  EXPIRED

BrokerStatus:
  CONNECTED
  UNAVAILABLE

RunMode:
  PAPER
  LIVE

RunStatus:
  DRAFT
  ACTIVE
  EXITED
  COMPLETED

LegType:
  SHORT_CE
  SHORT_PE
  HEDGE_CE
  HEDGE_PE

LegStatus:
  PLANNED
  OPEN
  PARTIALLY_CLOSED
  CLOSED

OrderGroupType:
  ENTRY
  REBALANCE
  EXIT

OrderGroupStatus:
  PLANNED
  SUBMITTING
  RECONCILING
  COMPLETED
  FAILED
  REQUIRES_ATTENTION

OrderOperation:
  ENTRY
  REBALANCE_EXIT
  REBALANCE_ENTRY
  HEDGE
  EXIT

OrderStatus:
  PLANNED
  SUBMISSION_FAILED
  ACCEPTED
  OPEN
  PARTIALLY_FILLED
  FILLED
  REJECTED
  CANCELLED
  UNKNOWN

TransactionType:
  BUY
  SELL

OrderType:
  MARKET
  LIMIT

FillSource:
  BROKER
  SIMULATED

ActionReason:
  ENTRY
  PREMIUM_IMBALANCE
  INDIVIDUAL_LEG_STOP
  OVERALL_STOP_LOSS
  TARGET_ACTIVATION
  TRAILING_STOP
  MANUAL_EXIT
  COMPLETION
  OPERATIONAL_FAILURE
```

## 6. Strategy configuration model

The database stores strategy-specific parameters as JSON. The application converts the JSON into a typed strategy configuration model.

```text
PositionalStrangleParameters:
  underlying: string
  expiry_rule: string
  entry_day: string
  entry_time: time
  position_quantity: int
  target_points: decimal
  overall_stop_loss_points: decimal
  trailing_activation_points: decimal
  trailing_lock_percentage: decimal
  individual_leg_stop_loss_percentage: decimal
  rebalance_sensitivity: decimal
  maximum_rebalances: int
  order_retry_count: int
  ce_hedge_instrument: string
  pe_hedge_instrument: string
  ce_hedge_quantity: int
  pe_hedge_quantity: int
```

For the current strategy:

```text
target_points = 50
trailing_activation_points = 50
trailing_lock_percentage = 80
rebalance_sensitivity = 40
```

The target is the trailing activation threshold, not an immediate exit target. A separate hard profit target is not enabled in the current design.

## 7. Premium imbalance model

Imbalance uses only the current active CE and PE trading legs. It does not use initial total premium or current combined premium.

```text
higher_premium = max(current_ce_premium, current_pe_premium)
lower_premium = min(current_ce_premium, current_pe_premium)

imbalance_percent =
    ((higher_premium - lower_premium) / higher_premium) * 100
```

Rebalancing triggers when:

```text
imbalance_percent >= rebalance_sensitivity
```

With CE 10 and PE 6:

```text
(10 - 6) / 10 = 40%
```

The system then searches for a valid replacement candidate. Initial premium and combined premium remain relevant to overall P&L and target calculations, but not to imbalance detection.

## 8. Trailing-stop model

Profit points are calculated from the initial combined premium and current combined premium:

```text
profit_points = initial_combined_premium - current_combined_premium
```

State fields:

```text
trailing_active
max_profit_points
trailing_floor_points
```

Before activation:

```text
trailing_active = false
trailing_floor_points = initial overall stop-loss boundary
```

When profit reaches 50 points:

```text
trailing_active = true
max_profit_points = 50
trailing_floor_points = 80% * 50 = 40
```

After activation:

```text
max_profit_points = max(previous_max_profit, current_profit)
new_floor = max_profit_points * 0.80
trailing_floor = max(previous_floor, new_floor)
```

If current profit falls to or below the trailing floor, the run exits with action reason `TRAILING_STOP`.

The high-water mark and trailing floor are persisted in P&L snapshots and run-risk state so a runner restart cannot reset the trailing stop.

## 9. Strategy interface

```mermaid
classDiagram
    class Strategy {
        <<interface>>
        +code() string
        +validate_configuration(parameters) ValidationResult
        +build_entry_plan(context) EntryPlan
        +evaluate(context) StrategyDecision
        +build_exit_plan(context, reason) ExitPlan
    }

    class PositionalStrangleStrategy {
        +code() string
        +validate_configuration(parameters) ValidationResult
        +build_entry_plan(context) EntryPlan
        +evaluate(context) StrategyDecision
        +build_exit_plan(context, reason) ExitPlan
    }

    class StrategyFactory {
        +get(strategy_code) Strategy
        +register(strategy_code, strategy)
    }

    class StrategyDecision {
        +DecisionType decision_type
        +ActionReason action_reason
        +JSON details
    }

    Strategy <|.. PositionalStrangleStrategy
    StrategyFactory --> Strategy
    Strategy --> StrategyDecision
```

## 10. Broker gateway interface

```mermaid
classDiagram
    class BrokerGateway {
        <<interface>>
        +get_login_url() string
        +exchange_request_token(request_token) BrokerSession
        +validate_connection() ConnectionStatus
        +place_order(request) BrokerOrderReference
        +get_order(order_reference) BrokerOrder
        +get_orders() list
        +get_positions() list
        +cancel_order(order_reference)
    }

    class ZerodhaBrokerGateway {
        +get_login_url() string
        +exchange_request_token(request_token) BrokerSession
        +validate_connection() ConnectionStatus
        +place_order(request) BrokerOrderReference
        +get_order(order_reference) BrokerOrder
        +get_orders() list
        +get_positions() list
        +cancel_order(order_reference)
    }

    class PaperBrokerGateway {
        +place_order(request) BrokerOrderReference
        +get_order(order_reference) BrokerOrder
        +get_positions() list
        +cancel_order(order_reference)
    }

    class BrokerGatewayFactory {
        +get(broker_code, mode, connection) BrokerGateway
        +register(broker_code, gateway)
    }

    BrokerGateway <|.. ZerodhaBrokerGateway
    BrokerGateway <|.. PaperBrokerGateway
    BrokerGatewayFactory --> BrokerGateway
```

## 11. Market-data classes

```mermaid
classDiagram
    class MarketDataGateway {
        <<interface>>
        +connect(connection)
        +subscribe(instrument_tokens)
        +unsubscribe(instrument_tokens)
        +disconnect()
    }

    class ZerodhaMarketDataGateway {
        +connect(connection)
        +subscribe(instrument_tokens)
        +unsubscribe(instrument_tokens)
        +disconnect()
    }

    class QuoteStore {
        +update(quotes)
        +get(instrument_token) Quote
        +get_many(instrument_tokens) list
    }

    class InstrumentSubscriptionManager {
        +required_tokens_for_active_runs() set
        +synchronize_subscriptions()
    }

    class Quote {
        +string instrument_token
        +decimal last_price
        +decimal average_price
        +decimal open_interest
        +datetime exchange_timestamp
        +datetime received_at
        +bool is_fresh()
    }

    MarketDataGateway <|.. ZerodhaMarketDataGateway
    ZerodhaMarketDataGateway --> QuoteStore
    InstrumentSubscriptionManager --> MarketDataGateway
    QuoteStore --> Quote
```

## 12. Service relationships

```mermaid
classDiagram
    class StrategyRunService {
        +create_draft(user_id, template_id) StrategyRun
        +start(run_id)
        +request_exit(run_id, reason)
        +complete(run_id, reason)
    }

    class StrategyExecutionService {
        +execute_entry(run_id)
        +execute_rebalance(run_id, decision)
        +execute_exit(run_id, reason)
        +reconcile_order_group(group_id)
    }

    class RiskService {
        +evaluate_critical_risk(run_id, market_state) RiskDecision
        +evaluate_rebalance(run_id, market_state) RebalanceDecision
        +update_trailing_state(run_id, profit_points)
    }

    class PositionService {
        +reconcile(run_id)
        +get_current_legs(run_id)
        +calculate_exposure(run_id)
    }

    class PnlService {
        +calculate(run_id, market_state) PnlResult
        +capture_snapshot(run_id)
    }

    class StrategyFactory
    class BrokerGatewayFactory
    class OrderGroupRepository
    class StrategyRunRepository

    StrategyRunService --> StrategyFactory
    StrategyRunService --> StrategyExecutionService
    StrategyExecutionService --> BrokerGatewayFactory
    StrategyExecutionService --> OrderGroupRepository
    StrategyExecutionService --> PositionService
    RiskService --> StrategyFactory
    RiskService --> PositionService
    PnlService --> PositionService
    PnlService --> StrategyRunRepository
```

## 13. Entry sequence

```mermaid
sequenceDiagram
    participant Browser
    participant RunController
    participant RunService
    participant StrategyFactory
    participant ExecutionService
    participant Gateway
    participant Repository

    Browser->>RunController: POST /api/strategy-runs/{id}/start
    RunController->>RunService: start(run_id)
    RunService->>Repository: load draft run and frozen snapshot
    RunService->>StrategyFactory: get(strategy_code)
    StrategyFactory-->>RunService: strategy implementation
    RunService->>RunService: validate entry time and configuration
    RunService->>ExecutionService: execute_entry(run_id)
    ExecutionService->>Gateway: create/submit controlled orders
    Gateway-->>ExecutionService: order references/statuses
    ExecutionService->>Repository: save orders and reconcile results
    ExecutionService->>Repository: save fills, legs, and events
    ExecutionService-->>RunService: entry result
    RunService->>Repository: set ACTIVE only if entry succeeded
    RunController-->>Browser: run status
```

## 14. Tick evaluation sequence

```mermaid
sequenceDiagram
    participant WebSocket
    participant MarketDataService
    participant QuoteStore
    participant TickProcessor
    participant RiskService
    participant ExecutionService
    participant PnlService

    WebSocket->>MarketDataService: on_ticks(tick_batch)
    MarketDataService->>QuoteStore: update latest quotes
    MarketDataService->>TickProcessor: publish changed tokens
    TickProcessor->>RiskService: critical risk check for affected runs
    RiskService-->>TickProcessor: no action or exit decision
    TickProcessor->>RiskService: rebalance check if one-second cooldown expired
    RiskService-->>TickProcessor: no action or rebalance decision
    TickProcessor->>ExecutionService: execute action when required
    TickProcessor->>PnlService: capture snapshot every five seconds
```

## 15. Rebalance candidate selection sequence

```mermaid
sequenceDiagram
    participant TickProcessor
    participant RiskService
    participant QuoteStore
    participant InstrumentRepository
    participant Strategy
    participant ExecutionService

    TickProcessor->>RiskService: evaluate_rebalance(run_id)
    RiskService->>QuoteStore: read current CE and PE quotes
    RiskService->>RiskService: calculate current-leg imbalance
    alt imbalance below sensitivity
        RiskService-->>TickProcessor: no action
    else imbalance at or above sensitivity
        RiskService->>InstrumentRepository: load candidate contracts for expiry and strike window
        RiskService->>QuoteStore: load candidate quotes
        RiskService->>RiskService: filter straddle, OI, average-price, freshness, hedge rules
        RiskService->>Strategy: choose best valid candidate by premium-match error
        Strategy-->>RiskService: rebalance decision
        RiskService->>ExecutionService: create controlled rebalance group
    end
```

Candidate selection uses approximately 40 strikes on each side of the current ATM as a configurable search window. It subscribes to both CE and PE contracts and uses the current LTP, average traded price, OI, and timestamps. Hard safety rules filter candidates before premium matching is scored.

## 16. Trailing-stop sequence

```mermaid
sequenceDiagram
    participant TickProcessor
    participant PnlService
    participant RiskService
    participant RunRepository
    participant ExecutionService

    TickProcessor->>PnlService: calculate current profit points
    PnlService-->>RiskService: profit_points
    RiskService->>RunRepository: load trailing state
    RiskService->>RiskService: update maximum profit
    alt maximum profit below 50
        RiskService->>RunRepository: persist inactive trailing state
    else maximum profit reaches 50
        RiskService->>RiskService: activate trailing
        RiskService->>RiskService: floor = max_profit * 80 percent
        RiskService->>RunRepository: persist high-water mark and floor
    end
    alt current profit at or below floor
        RiskService->>ExecutionService: execute full exit
    end
```

## 17. Exit sequence

```mermaid
sequenceDiagram
    participant UserOrRisk
    participant RunService
    participant ExecutionService
    participant Gateway
    participant Repository

    UserOrRisk->>RunService: request exit(reason)
    RunService->>ExecutionService: execute_exit(run_id, reason)
    ExecutionService->>Repository: create EXIT order group
    ExecutionService->>Gateway: close short and hedge exposure
    Gateway-->>ExecutionService: order statuses and fills
    ExecutionService->>Repository: reconcile all positions
    alt all intended exposure closed
        RunService->>Repository: set EXITED or COMPLETED
    else unresolved exposure
        RunService->>Repository: record operational failure
    end
```

## 18. Database relationship diagram

```mermaid
erDiagram
    USERS ||--o{ BROKER_CONNECTIONS : owns
    USERS ||--o{ STRATEGY_CONFIGURATION_TEMPLATES : creates
    USERS ||--o{ STRATEGY_RUNS : starts
    STRATEGIES ||--o{ STRATEGY_CONFIGURATION_TEMPLATES : defines
    STRATEGIES ||--o{ STRATEGY_RUNS : identifies
    STRATEGY_RUNS ||--|| RUN_CONFIGURATION_SNAPSHOTS : freezes
    STRATEGY_RUNS ||--o{ STRATEGY_LEGS : contains
    STRATEGY_RUNS ||--o{ ORDER_GROUPS : creates
    STRATEGY_RUNS ||--o{ REBALANCE_ACTIONS : records
    STRATEGY_RUNS ||--o{ STRATEGY_EVENTS : emits
    STRATEGY_RUNS ||--o{ PNL_SNAPSHOTS : stores
    ORDER_GROUPS ||--o{ ORDERS : contains
    STRATEGY_LEGS ||--o{ ORDERS : relates
    ORDERS ||--o{ FILLS : produces

    USERS {
        uuid id PK
        string email UK
        string status
        datetime created_at
        datetime updated_at
    }

    BROKER_CONNECTIONS {
        uuid id PK
        uuid user_id FK
        string broker_code
        string broker_user_id
        string token_status
        datetime token_expires_at
        string broker_status
    }

    STRATEGY_RUNS {
        uuid id PK
        uuid user_id FK
        uuid broker_connection_id FK
        string strategy_code FK
        string mode
        string status
        datetime started_at
        datetime ended_at
    }

    ORDER_GROUPS {
        uuid id PK
        uuid strategy_run_id FK
        string group_type
        string status
        int retry_count
        string failure_reason
    }

    ORDERS {
        uuid id PK
        uuid order_group_id FK
        uuid strategy_leg_id FK
        string broker_order_id
        string operation
        string status
        int requested_quantity
        int filled_quantity
    }

    FILLS {
        uuid id PK
        uuid order_id FK
        string broker_trade_id
        string source
        int quantity
        decimal price
        datetime filled_at
    }
```

## 19. Low-level implementation boundaries

The following boundaries must remain intact:

```text
HTTP controller → application service
application service → repository/gateway/factory
strategy → strategy-neutral context and market state
broker gateway → broker-neutral order/position/quote models
runner → database-backed active runs
paper gateway → simulated fills at latest LTP
live gateway → Zerodha order submission and reconciliation
```

## 20. Review checklist before coding

- Confirm exact SQLAlchemy/SQLite model mapping.
- Confirm the concrete Pydantic parameter model.
- Confirm candidate-window size and quote freshness threshold.
- Confirm the controlled order sequence for entry, rebalance, and exit.
- Confirm how the runner discovers newly created runs.
- Confirm paper order behavior when no fresh LTP exists.
- Confirm the final terminal condition for `COMPLETED`.
- Confirm repository method names and transaction boundaries.
