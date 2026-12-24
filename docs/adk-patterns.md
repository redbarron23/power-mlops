# Price assistant: goal and agent design

Status: proposal. Nothing here is built yet. Input for the ADK spike (#53), the MCP server (#35) and the analyst assistant (#36).

For how prices are set, see [market-background.md](market-background.md).

## Goal

Answer one question every day from SMARD data: **when is power cheapest to use, and when is it most valuable to sell?**

| User asks | Answer needs | Model or lookup |
|---|---|---|
| When are the cheapest 3 hours tomorrow? | Tomorrow's 24 prices | Forecast before the auction, published prices after it |
| Will prices go negative tomorrow? | Probability per hour | Classifier (#22) |
| Why was yesterday expensive? | Prices, load, wind, solar | Lookup, then an explanation |
| How good was the forecast? | Forecast against actual prices | Lookup |

**The clock matters.** The day-ahead market closes at 12:00, and prices are published within about an hour of that. Until then the answer is a forecast. Afterwards it is a fact, and the assistant should use the published prices. Every answer says which of the two it used.

These are wholesale prices for Germany/Luxembourg. They exclude grid fees, taxes and supplier margin, so they are not what a household pays.

## Who does what

- **Plain Python** calculates: cheapest window, averages, spreads, and the check on the numbers.
- **The model** picks the tool and explains the result. It never calculates or supplies a price itself.
- **The training pipeline** stays outside the agent. It must run the same way every day.

## ADK patterns

Purple boxes are agents (they use a model). Gray boxes are plain code.

### 1. Handoff (`sub_agents`)

The coordinator passes the conversation to a specialist, which takes over.

```mermaid
flowchart TD
    U([Question]) --> C[Coordinator]
    C -->|hands over| P[Price agent]
    C -->|hands over| L[Load agent]
    classDef agent fill:#EEEDFE,stroke:#534AB7,color:#26215C
    class C,P,L agent
```

### 2. Agent as a tool (`AgentTool`)

The analyst asks a specialist, gets the result back and stays in charge.

```mermaid
flowchart TD
    U([Question]) --> A[Analyst]
    A <-->|asks, gets result| M[Market data agent]
    A <-->|asks, gets result| K[Checker agent]
    classDef agent fill:#EEEDFE,stroke:#534AB7,color:#26215C
    class A,M,K agent
```

### 3. Workflow (`Workflow`)

Code fixes the order. Only the explanation depends on a model.

```mermaid
flowchart TD
    U([Question]) --> F[Fetch prices and forecast]
    F --> B[Find best hours]
    B --> A[Analyst explains]
    A --> K{Every number in the data?}
    K -->|yes| R([Answer with source])
    K -->|no, retry once| A
    K -->|still no| T([Numbers only, no explanation])
    classDef agent fill:#EEEDFE,stroke:#534AB7,color:#26215C
    classDef code fill:#EFEFEF,stroke:#5E5E5E,color:#2C2C2C
    class A agent
    class F,B,K code
```

In ADK 2.17.1, `SequentialAgent`, `ParallelAgent` and `LoopAgent` are deprecated in favour of `Workflow`.

## Recommendation

1. Start with **one analyst agent** and three read-only tools: `get_prices`, `get_forecast`, `best_hours`.
2. Run the 10 test questions from #53 on the small and large models.
3. Move to **pattern 3** if answers contain wrong numbers or skip steps.
4. Add more agents only if one agent keeps choosing the wrong tool.

## Suggestions, in order

| # | Suggestion | Why |
|---|---|---|
| 1 | Fix #1 (DST leak) and #2 (incomplete weeks) | Every later result depends on clean data |
| 2 | Run the forecast features on real data (#52) | Shows whether the model beats `naive_24h` |
| 3 | `best_hours(date, hours)` as a plain function with tests | Useful without any model, and the core of the assistant |
| 4 | Score the forecast in euros as well as MAE | A user cares whether the chosen hours were cheap. Compare their cost with the true cheapest hours and with yesterday's cheapest hours |
| 5 | Negative-price alert (#22) | A clear, useful daily message |
| 6 | Weather forecasts issued before 11:00, for example DWD open data | The wind and solar forecasts for tomorrow come too late for our cutoff |
| 7 | Quarter-hour prices | The market has traded in 15-minute steps since October 2025, and hourly averages hide the cheapest quarter-hours |
| 8 | Gas and CO2 prices | Likely price drivers. Check availability and licence first |

## Limits

- Forecasts can be wrong. Show a range (#23), not a single number.
- The assistant reads and explains. It does not trade or switch devices.
- Credit the source: Bundesnetzagentur | SMARD.de.
