
# NIFTY Positional Dynamic Short Strangle — Strategy Specification

## 1. Strategy Objective

The strategy is a **positional short strangle strategy on NIFTY weekly options**, entered on Wednesday morning and held through the following Tuesday expiry unless the position reaches its profit target, stop-loss, trailing stop, or another defined risk-off condition.

The core objective is to:

1. Collect option premium through time decay.
2. Start with sufficiently OTM CE and PE strikes.
3. Allow the position to move closer to the underlying as the week progresses and premium decays.
4. Continuously monitor the relative premium of the CE and PE legs.
5. Rebalance when one leg becomes materially more expensive than the other.
6. Prevent rebalancing from forcing either leg into predefined structurally unsafe zones.
7. Use individual-leg risk management to prevent one option from continuously increasing in value.
8. Use an overall combined-premium stop-loss to cap the loss of the complete strangle.
9. Use a predefined profit target and trailing stop to protect accumulated profits.
10. Hedge every short option position to cap tail risk.

This is **not an intraday strategy**. The current strategy is specifically for positional trading.

---

# 2. Instrument and Expiry

- Underlying: NIFTY.
- Option type: Weekly CE and PE.
- Entry day: Wednesday.
- Entry time: 09:30 AM.
- Expiry selected: **the following Tuesday's NIFTY weekly expiry**, not the immediately upcoming expiry.
- The strategy therefore begins with several trading sessions remaining before expiry.
- The position may remain open through Thursday, Friday, Monday and Tuesday until:
  - profit target is achieved,
  - stop-loss is achieved,
  - trailing stop is achieved,
  - expiry occurs,
  - or an explicitly defined risk-off condition requires closure.

All short option positions must have corresponding protective hedge positions.

---

# 3. Initial Position Structure

The initial position consists of:

- 1 short OTM CE
- 1 short OTM PE

The exact strikes are not selected merely by fixed delta or fixed distance from ATM.

Strike selection must satisfy the strategy's three-layer selection process:

### Layer 1 — Combined Straddle Premium Boundary

The selected CE and PE strikes must remain outside the range defined by the combined premium of the ATM straddle.

If:

- Spot = S
- ATM CE premium = CE_ATM
- ATM PE premium = PE_ATM

then:

**ATM straddle premium = CE_ATM + PE_ATM**

The initial short CE must be outside the upper boundary implied by this combined premium.

The initial short PE must be outside the lower boundary implied by this combined premium.

The exact strike rounding must respect the available NIFTY option strikes.

The strategy must never deliberately select a short strike inside the defined combined-straddle-premium range.

---

# 4. Point of Conjunction / Maximum Combined OI

The second strike-selection constraint is the **point of conjunction**.

For the current option chain, calculate:

**Combined OI at strike = CE OI + PE OI**

The strike with the highest current combined OI is considered the current point of conjunction.

Important:

- Use **current OI**, not change in OI.
- OI is used as a structural safety boundary.
- OI is NOT treated as a directional prediction signal.
- The strategy does not assume that high OI guarantees support or resistance.
- The purpose of this condition is primarily to prevent the short strikes from being brought into an undesirable high-OI region.

The selected short CE and PE must remain outside the relevant point-of-conjunction boundary.

The point of conjunction must be recalculated from current option-chain data as required by the strategy's operating cycle.

---

# 5. Technical Analysis Constraint

The third component of initial strike selection is technical analysis.

The strategy may use predefined technical levels such as:

- important support levels,
- important resistance levels,
- swing highs/lows,
- other objectively defined technical levels.

Technical analysis is the only part of the initial strike selection where controlled discretion is allowed.

The trader may select a short CE and PE strike based on important technical levels, but the selected strikes must still satisfy the hard mathematical/structural constraints:

1. Outside the combined ATM-straddle premium range.
2. Outside the point-of-conjunction restricted range.
3. Appropriate relative to the identified technical support/resistance levels.

Technical analysis should therefore influence **which valid strike is selected**, but it must not override the hard risk constraints.

---

# 6. Initial Premium and Profit Objective

Let:

**Initial combined premium collected = CE entry premium + PE entry premium**

The absolute premium collected at entry does not determine the profit target.

The strategy has a predefined **premium-decay target of 50 points**.

Example:

- CE sold at ₹60
- PE sold at ₹40
- Combined premium collected = ₹100

The strategy's target is still:

**50 points of premium decay**

Therefore:

- Initial combined premium = ₹100
- Target combined premium = ₹50
- Target profit = ₹50 × position lot size

The target is independent of whether the initial combined premium is ₹80, ₹100, ₹120, etc.

The strategy is therefore targeting a fixed 50-point reduction in combined premium rather than a fixed percentage reduction from entry premium.

---

# 7. Overall Combined-Premium Stop-Loss

The initial maximum loss threshold is **25 points of adverse combined-premium movement**.

For example:

- Initial combined premium = ₹100
- Initial risk threshold = +₹25
- Overall SL level = ₹125

If the combined premium rises to the defined SL level, the entire strategy position must be exited.

The risk is:

**25 points × position lot size**

The intended reward is:

**50 points × position lot size**

Therefore the intended reward-to-risk ratio is:

**50 : 25 = 2 : 1**

This relationship is based on premium movement, not on the absolute premium initially collected.

---

# 8. Individual-Leg Stop-Loss

Each short option leg must also have its own stop-loss.

The initial individual-leg stop-loss is based on a **50% increase from the option's relevant reference premium at the time the leg is established**.

Example:

- Short CE reference premium = ₹10
- Individual CE SL = ₹15

Similarly:

- Short PE reference premium = ₹10
- Individual PE SL = ₹15

The purpose of the individual-leg stop-loss is to prevent one option from increasing continuously while the strategy relies solely on the overall combined-premium stop-loss.

The individual-leg stop-loss must be monitored independently of the combined strategy stop-loss.

If a leg reaches its defined individual risk condition, the strategy must enter its defined leg risk-off/rebalancing process rather than allowing that leg to continue bleeding indefinitely.

---

# 9. Premium Imbalance

The two short legs are continuously compared based on their current market premiums.

The strategy considers the position **imbalanced when the premium difference reaches approximately 40%**.

The intended operating range is approximately:

**35%–40% imbalance**

with **40% as the current default threshold**.

Example:

- CE = ₹10
- PE = ₹6

Premium difference = ₹4.

Using the higher-premium leg as the reference:

**(10 - 6) / 10 = 40%**

Therefore the position is considered imbalanced.

The exact imbalance calculation must be consistently applied throughout the strategy and must not change between entry and adjustment logic.

The 40% threshold is a strategy parameter and should be configurable so that it can later be evaluated empirically.

---

# 10. Purpose of Rebalancing

The purpose of rebalancing is **not to predict market direction**.

The purpose is to maintain a reasonably balanced premium structure while allowing the strategy to continue harvesting option decay.

When one leg becomes substantially cheaper than the other, the strategy attempts to bring the cheaper/winning leg closer to the underlying so that its premium becomes closer to the expensive/losing leg.

Conceptually:

> Let the winning/cheaper leg decay, then use its accumulated distance from the underlying to move that leg closer and continue collecting premium, while preventing the losing leg from becoming dangerously expensive.

The strategy therefore dynamically changes the strikes instead of maintaining a completely static strangle.

---

# 11. Rebalancing Trigger

Whenever:

**Premium imbalance >= configured imbalance threshold**

the strategy enters the rebalancing process.

Default threshold:

**40%**

Example:

- CE = ₹10
- PE = ₹6
- Imbalance = 40%

→ Rebalancing is triggered.

The rebalancing process must not blindly move the winning leg closer.

Every proposed adjustment must first pass all safety conditions.

---

# 12. Default Rebalancing Direction

When the position becomes imbalanced:

- Identify the higher-premium / losing leg.
- Identify the lower-premium / winning leg.
- Attempt to bring the winning leg closer to the underlying.
- The objective is to increase the winning leg's premium and bring it closer to the premium of the losing leg.

For example:

Current:

- CE = ₹10
- PE = ₹6

The PE is the cheaper/winning leg.

The default adjustment direction is therefore to bring the PE strike closer to the underlying.

The adjustment should continue only while all strategy constraints remain satisfied.

---

# 13. Rebalancing Safety Constraint #1 — Straddle Premium Range

A proposed adjustment must never intentionally bring a short strike inside the prohibited combined-straddle-premium range.

Before executing an adjustment:

1. Determine the current straddle premium boundary.
2. Determine the proposed new CE/PE strikes.
3. Check whether either proposed short strike enters the prohibited straddle range.

If moving the winning leg closer would cause either short leg to violate the straddle-range condition:

- Do not execute that adjustment as-is.
- Move the affected leg outside the prohibited range.
- If required, move one or both legs by at least one available strike beyond the restricted boundary.

The safety boundary has priority over premium matching.

---

# 14. Rebalancing Safety Constraint #2 — Point of Conjunction

A proposed adjustment must also respect the current point-of-conjunction boundary.

The strategy must not bring a short strike into the prohibited region around the current maximum-combined-OI strike.

If premium matching would cause a short strike to enter this restricted region:

- Do not force the premium match.
- Keep the affected strike outside the restricted zone.
- Move it to at least the next valid strike outside the restricted region according to the strategy rules.

Again:

**Structural safety takes priority over perfect premium matching.**

The objective is to obtain the closest reasonably balanced strangle that remains structurally valid.

---

# 15. Rebalancing Safety Constraint #3 — Current Market Average Price

The strategy uses the **current day's market average price of the option**, not the trader's original entry/sell average price.

This distinction is critical.

The condition is used to determine whether the currently losing leg is becoming dangerous.

If the current market price of the losing leg has moved above its relevant current-day average price, the strategy should not blindly bring the losing leg closer to the underlying.

Instead, the strategy must prioritize **risk reduction**.

When the losing leg is showing this adverse condition:

- Do not move the losing leg closer merely to achieve premium symmetry.
- If necessary, move the losing leg farther OTM.
- The adjustment objective changes from premium matching to risk reduction.
- The winning leg can then be positioned relative to the new lower premium of the losing leg while respecting all structural boundaries.

The current-day average price condition therefore acts as an additional risk filter on top of premium imbalance.

---

# 16. Rebalancing Priority Hierarchy

When several rules conflict, the strategy must follow this priority:

### Priority 1 — Risk protection

Do not allow an adjustment that materially increases exposure to an already deteriorating losing leg.

### Priority 2 — Combined straddle premium boundary

Never violate the defined straddle-premium safety range.

### Priority 3 — Point-of-conjunction boundary

Never intentionally move the short strikes into the prohibited conjunction/OI region.

### Priority 4 — Individual-leg risk condition

Prevent a losing option from being allowed to expand indefinitely.

### Priority 5 — Premium balancing

Only after the above conditions are satisfied should the system attempt to match the two option premiums.

Perfect premium matching is therefore **not mandatory**.

A structurally safer but slightly imbalanced strangle is preferable to a perfectly balanced but dangerously positioned strangle.

---

# 17. When Premium Matching Is Not Possible

It is acceptable for the final position to remain imbalanced.

The strategy must not force symmetry.

For example:

If:

- CE = ₹15
- PE = ₹8

and moving PE closer would place it inside the prohibited straddle range,

then the system should **not** sell the closer PE simply to make it ₹15.

Instead, the system should keep PE outside the prohibited zone and accept the remaining imbalance.

Similarly, if moving the losing leg closer violates its risk condition, the system should move it farther away and prioritize survival rather than symmetry.

---

# 18. Adjustment Is Dynamic, Not One-Time

Rebalancing is an ongoing process.

After every adjustment, the system must recalculate:

- current CE premium,
- current PE premium,
- premium imbalance,
- current spot,
- current straddle premium,
- current point-of-conjunction,
- technical/structural levels,
- current-day average price condition,
- individual-leg risk,
- combined strategy premium,
- overall stop-loss,
- profit target,
- trailing stop.

The new position becomes the basis for subsequent monitoring.

The strategy does not assume that one adjustment permanently restores balance.

---

# 19. Profit Target

The primary profit objective is:

**50 points of combined premium decay from the relevant strategy reference point.**

Example:

Initial combined premium:

₹100

Target:

₹50

If the combined premium reaches ₹50, the strategy has achieved its 50-point target.

The strategy may close the position at the target.

Alternatively, if the implementation permits profit harvesting/continued holding, the position may remain open under the trailing-stop mechanism, provided the resulting state still satisfies all risk rules.

The decision to continue after achieving the target must never remove the existing risk controls.

---

# 20. Trailing Stop

The strategy uses an **80% profit-locking rule** relative to the 50-point target.

The target is:

**50 points**

80% of target:

**40 points**

Therefore, once sufficient profit has been achieved, the strategy's stop-loss is moved upward to protect accumulated profit.

Example:

Initial risk:

**-25 points**

Target:

**+50 points**

Once the trade reaches the 80%-of-target level:

**+40 points**

the trailing mechanism becomes active.

The trailing stop must then protect the achieved profit and trail according to the predefined strategy rule.

The critical principle is:

> As the trade moves further in the profitable direction, the protected profit level should never move backward.

The trailing mechanism must therefore be monotonic in terms of protected profit.

---

# 21. Trade Lifecycle

The overall strategy lifecycle is:

### Entry

Wednesday 09:30 AM:

1. Identify next Tuesday expiry.
2. Calculate ATM straddle premium.
3. Calculate current combined OI by strike.
4. Identify point of conjunction.
5. Determine relevant technical levels.
6. Select valid OTM CE.
7. Select valid OTM PE.
8. Verify all strike-selection constraints.
9. Sell CE and PE.
10. Establish protective hedges.
11. Record initial premium references and risk parameters.

### Monitoring

Continuously monitor:

- CE premium
- PE premium
- combined premium
- premium imbalance
- individual-leg SL
- overall SL
- profit target
- trailing stop
- straddle range
- point of conjunction
- current-day average price
- technical constraints

### Rebalancing

When premium imbalance reaches the configured threshold:

1. Identify winning/cheaper leg.
2. Identify losing/more-expensive leg.
3. Attempt to bring the winning leg closer.
4. Validate straddle boundary.
5. Validate conjunction boundary.
6. Validate losing-leg average-price/risk condition.
7. If valid, execute the adjustment.
8. If not valid, move the affected leg away as required.
9. Recalculate all strategy metrics.
10. Continue monitoring.

### Exit

Exit the strategy when:

- overall stop-loss is reached,
- profit target is reached and the strategy chooses to close,
- trailing stop is reached,
- expiry/expiry-management rule requires closure,
- or a higher-priority risk-off condition requires closure.

---

# 22. Fundamental Principle of the Strategy

The strategy should be understood as:

> **A dynamically managed short strangle designed to harvest theta while controlling directional premium imbalance.**

It does not attempt to predict whether NIFTY will go up or down.

Instead, it attempts to maintain a position in which:

- both sides remain sufficiently OTM,
- premium decay is continuously harvested,
- the cheaper side can be brought closer as the market moves,
- the expensive side is not allowed to bleed indefinitely,
- structural OI and straddle-premium boundaries prevent excessive proximity to the underlying,
- individual-leg risk limits prevent uncontrolled loss,
- combined-premium risk limits cap portfolio-level damage,
- and trailing profit protection converts successful premium decay into realized/protected profit.

The strategy's central philosophy is:

> **Balance the premium when possible; prioritize risk when balancing becomes dangerous.**

Premium symmetry is therefore a **goal**, not an absolute requirement.

Risk control always has priority over symmetry.

---

# 23. Important Non-Goals

The strategy must NOT:

- blindly maintain equal CE and PE premiums,
- blindly move the losing leg closer,
- assume high OI guarantees support/resistance,
- ignore the combined-straddle boundary,
- allow an individual option to bleed indefinitely,
- keep adjusting solely because the premiums are unequal,
- override structural restrictions merely to achieve premium matching,
- treat technical levels as permission to violate hard risk constraints,
- increase risk simply because the previous adjustment was profitable.

The strategy is intended to **adapt to the market**, not continuously chase it.

---

# 24. Example of Intended Behaviour

Suppose:

NIFTY = 25,000

Initial position:

- Sell 25,300 CE @ ₹10
- Sell 24,700 PE @ ₹10

Later:

- CE = ₹10
- PE = ₹6

The position is approximately 40% imbalanced.

PE is the winning/cheaper leg.

The strategy attempts to move PE closer to the underlying.

Suppose:

- 24,750 PE = ₹7
- 24,800 PE = ₹8
- 24,850 PE = ₹9

The strategy prefers the closest valid strike that improves the balance.

However, if 24,850 lies inside the prohibited straddle-premium range or conjunction/OI restricted zone, it must not be selected.

The system instead selects the closest strike that satisfies all hard constraints.

If the losing CE is simultaneously showing an adverse current-average-price condition, the strategy must not bring CE closer merely for symmetry. It should prioritize moving CE farther away if necessary and then rebalance the PE relative to the safer CE position.

---

# 25. Core Design Philosophy

The strategy should always follow this decision sequence:

**Premium imbalance detected**

↓

**Can the winning leg be brought closer?**

↓

**Does proposed strike remain outside straddle-premium boundary?**

- If NO → reject/modify adjustment.

↓

**Does proposed strike remain outside conjunction/OI restricted zone?**

- If NO → reject/modify adjustment.

↓

**Is the losing leg showing an adverse current-average-price/risk condition?**

- If YES → prioritize moving losing leg away rather than forcing symmetry.

↓

**Execute the safest valid adjustment**

↓

**Recalculate complete position**

↓

**Continue monitoring**

The system should always prefer:

> **Safe imbalance**

over:

> **Unsafe balance**

This principle is fundamental to the strategy.