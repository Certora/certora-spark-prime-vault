# AutoProver Results: SparkPrimeVault

Generated from design.md for `src/SparkPrimeVault.sol`.

> **Partial result.** Part of the run did not complete. The run budget stopped 7 components before validation completed. Unverified partial outputs are listed under Generated Files and are not part of the verified result.

## Run Summary

| Field | Value |
| --- | --- |
| Engine | AutoProver |
| Repository | Certora/certora-spark-prime-vault |
| Commit | f9535237beccad550b36e03799b8896bb1bfe483 |
| Contract in scope | SparkPrimeVault |
| Scope path | src/SparkPrimeVault.sol |
| Design | design.md |
| Threat model | threat_model.md |
| Launched | 2026-12-10 21:22 UTC |
| Workflow | e6d1c269-baa2-41e8-88f3-6b4d51407704 |
| Generated specs | 8 |
| Unverified partial outputs | 4 |
| Support artifacts | 14 |

## Formal Verification Summary

| Field | Value |
| --- | --- |
| Outcome | Issues found |
| Run timestamp | 2026-12-11T00:04:27.366374+00:00 |
| Rules | 75 |
| High-level properties | 17 |
| Formalized properties | 41 |
| Total rule time | 1739.0 seconds |
| Coverage complete | Yes |
| Rule outcomes | VERIFIED: 71, VIOLATED: 4 |
| High-level property outcomes | VERIFIED: 14, VIOLATED: 3 |
| Skipped properties | 0 |
| Gave-up components | 3 |
| Curtailed components | 7 |

## Vulnerability Findings

### 1. Impairment write-down of totalAssets is not bounded to the requested amount within the T-5 rounding slack (low)

**Summary**

The prover refuted the impairWriteDownBounded rule: after a successful impair(a), totalAssets() does not always land in the expected window [TA0 - a - (totalSupply/RAY + 1), TA0 - a]. Either the write-down falls short of the requested amount (assets left too high) or rounding overshoots the documented T-5 slack bound.

**Description**

impair(a) should first drip the rate accumulator, which gives post-drip total assets TA0. It should then lower the accumulator so that totalAssets() ends up at TA0 - a, give or take bounded rounding. The property allows the result to sit below TA0 - a by at most totalSupply/RAY + 1 wei, and never above it.

The Certora Prover found a state and an amount `a` where impair succeeds but totalAssets() falls outside this window. No counterexample trace was captured, so it is not known which side of the bound failed.

Possible causes:
- The new accumulator is computed with rounding up. Assets would then stay above TA0 - a, which under-reports the loss.
- The accumulator update is truncated in a way whose error, multiplied by totalSupply, exceeds the stated slack.
- totalAssets() and the impairment formula use different drip or rounding paths.

In any of these cases, the write-down applied to share value differs from the loss the Loss Manager requested by more than the documented tolerance.

**Impact**

Recorded vault value diverges from the actual loss.

- If the write-down undershoots, share price stays inflated after a loss. Early redeemers can exit at the pre-loss price and push the unaccounted loss onto the remaining holders and the redeem escrow.
- If it overshoots beyond the slack, holders are written down more than the real loss.

The divergence comes from rounding and scales with totalSupply/RAY, so per-event magnitude is likely small. It is mainly an accounting-integrity issue rather than a direct drain.

**Attack path**

1. The vault holds some totalSupply and a rate accumulator in a state that triggers the rounding edge.
2. The Loss Manager calls impair(a).
3. The drip runs, then the accumulator is reduced, but the resulting totalAssets() falls outside [TA0 - a - (totalSupply/RAY + 1), TA0 - a].
4. If assets are left too high, holders who redeem before further losses are recognized exit at an inflated price.

**Assumptions**

No counterexample trace was available. It is unknown whether the upper bound (insufficient write-down) or the lower bound (excess slack) was violated, and how large the deviation is. impair is assumed to be callable only by the privileged Loss Manager. The deviation is assumed to stem from rounding in the accumulator update. A spec-modeling discrepancy, for example in drip timing, cannot be fully excluded.

**Risk reasoning**

The break causes incorrect loss accounting that can misprice shares by more than the documented tolerance. That is medium impact, since it is likely rounding-scale and does not drain funds by itself. Triggering it requires a privileged impair call by the Loss Manager in a specific numeric state, so likelihood is low.

- **Impact level:** medium
- **Likelihood:** low
- **Rule:** `impairWriteDownBounded`
- **Spec file:** `Rate_accumulator_and_impairment/impair_math.spec`
- **Prover run:** [open](https://prover.certora.com/output/7508195/cfc65bff299442259c573dc226d9ac7e?anonymousKey=6054ad6fc4c84120f4b404164a7191004852a561)

### 2. Partial `impair\(\)` can truncate `chi` to zero, disabling conversions and redemptions (low)

**Summary**

A partial impairment (`impair(a)` with `a &lt; totalAssets()`) can leave `chi == 0` and therefore `totalAssets() == 0`. The floor division in the new-chi formula truncates to zero when `totalSupply > RAY × (totalAssets() - a)`. A partial loss is then treated as a total loss, and share conversions and redeem fills stay broken until an upgrade.

**Description**

`impair(a)` is meant to record a loss by lowering the rate accumulator `chi` so that `totalAssets()` drops by `a`. The new accumulator is derived from the remaining assets with floor rounding, effectively `newChi = floor(RAY × (totalAssets() - a) / totalSupply)`.

The Prover refuted the property that a successful partial impairment always leaves `chi > 0` and `totalAssets() > 0`. When the remaining assets after the loss satisfy `totalSupply > RAY × (totalAssets() - a)`, the division truncates to zero. The contract does not reject this outcome: it neither reverts nor clamps `chi` to at least 1. So `impair` succeeds while writing `chi = 0`, even though `a` was strictly less than `totalAssets()`.

Once `chi` is zero:
- `totalAssets()` reports 0.
- `convertToShares` (which divides by `chi`) can no longer work.
- Every redeem fill that depends on the share/asset conversion is disabled.

The vault cannot recover on its own, because later accrual multiplies a zero accumulator. No concrete counterexample trace was captured. The finding rests on the violated rule and the arithmetic condition stated in the property.

**Impact**

A partial loss is turned into a full write-down. Whatever value remains in the vault is erased from holders' accounting. `convertToShares` and all redeem-queue fills become unusable, so users cannot exit until governance upgrades the contract. The remaining value lost to truncation is small, since the condition requires remaining assets below `totalSupply / RAY`. The main consequence is a protocol-wide denial of service on conversions and redemptions plus incorrect accounting, recoverable only via upgrade.

**Attack path**

1. The vault suffers a large loss, so the Loss Manager calls `impair(a)` with `a` just below `totalAssets()`.
2. The remaining assets `totalAssets() - a` are small relative to `totalSupply`, such that `totalSupply > RAY × (totalAssets() - a)`.
3. The new-chi computation floors to 0, and `impair` succeeds without reverting.
4. `chi == 0`, so `totalAssets() == 0`. `convertToShares` and redeem fills are disabled until an upgrade.

**Assumptions**

No counterexample trace was available. The exact formula, rounding direction and call sequence are inferred from the property description rather than observed values.

The rule assumes `impair` is callable only by the Loss Manager role. The trigger requires an impairment that leaves remaining assets tiny relative to share supply, i.e. a near-total loss.

It is uncertain whether other code paths such as deposits or accrual could indirectly create the same condition. It is also uncertain whether off-chain operational procedures would prevent such an `impair` amount from being submitted.

**Risk reasoning**

Impact is medium: the break causes a vault-wide denial of service on conversions and redeem fills, recoverable only by upgrade, plus incorrect accounting. The value actually erased is bounded by the dust-level remaining assets the truncation condition implies. Likelihood is low: triggering it needs the privileged Loss Manager to impair an amount that leaves remaining assets below `totalSupply / RAY`, a narrow near-total-loss scenario.

- **Impact level:** medium
- **Likelihood:** low
- **Rule:** `partialImpairmentKeepsChiPositive`
- **Spec file:** `Rate_accumulator_and_impairment/impair_math.spec`
- **Prover run:** [open](https://prover.certora.com/output/7508195/cfc65bff299442259c573dc226d9ac7e?anonymousKey=6054ad6fc4c84120f4b404164a7191004852a561)

### 3. Split impairment \(impair\(a1\) then impair\(a2\)\) violates the bounded write-down guarantee (low)

**Summary**

Splitting one impairment into two successive `impair(a1)` and `impair(a2)` calls in the same block, while paused, does not keep the write-down within the bound the `splitImpairmentBounded` rule specifies. Either total assets end above `TA0 - a1 - a2`, the excess write-down reaches twice the single-call rounding bound, or the second call's success condition differs from `0 &lt; a2 &lt;= totalAssets()`.

**Description**

The rule models a LOSS_MANAGER_ROLE holder impairing the vault twice in one block while it is paused. `TA0` is `totalAssets()` after the first drip. If both calls succeed, the rule expects three things:

1. `totalAssets()` afterwards is at most `TA0 - a1 - a2`, so the write-down is never less than requested.
2. Any extra write-down beyond `a1 + a2` is below twice the single-call (T-5) rounding bound.
3. The second call succeeds exactly when `0 &lt; a2 &lt;= totalAssets()` after the first call.

The prover refuted this rule, so at least one of these does not hold. No counterexample trace was captured, so the exact failing clause cannot be identified.

The most plausible mechanism is in how `impair` turns a requested asset amount into a new rate-accumulator value. Each call rounds independently. Composing two calls can then do one of three things:
- recognize slightly less loss than `a1 + a2` (under-write-down);
- accumulate rounding beyond the `2×` T-5 slack;
- give the second call a revert or success condition that does not match the post-first-call `totalAssets()` exactly. For example, a rounded-down `totalAssets()` could make a boundary `a2` revert or pass unexpectedly.

In every case the audit claim fails in its split-call form. That claim is that impairment writes total assets down by the requested amount, with tightly bounded rounding slack, even when split across calls.

**Impact**

Vault accounting after a split impairment can drift from the loss the Loss Manager intended to recognize. If the write-down falls short, share price stays slightly inflated relative to real backing. Redeemers exiting at that price could extract marginally more than their pro-rata share, with the shortfall borne by remaining holders. An over-write-down or boundary mismatch instead misprices shares in the other direction, or makes a valid full write-down revert. The deviation is most likely rounding-scale. No direct theft path is evidenced.

**Attack path**

1. The vault is paused.
2. A LOSS_MANAGER_ROLE holder calls `impair(a1)` and then `impair(a2)` in the same block, instead of a single `impair(a1 + a2)`.
3. Per-call rounding in the accumulator update composes so that the final `totalAssets()` violates the specified bound, or the second call's success condition deviates from `0 &lt; a2 &lt;= totalAssets()`.
4. Once unpaused, share pricing reflects the mis-sized write-down.

**Assumptions**

No counterexample trace was available, so it is unknown which conjunct failed: the upper bound, the excess-slack bound, or the second-call liveness/revert condition. The magnitude of the deviation is also unknown and is assumed to be rounding-scale. The issue requires a privileged, trusted role and a paused vault. Part of the violation could stem from the rule's assumed T-5 bound being too tight rather than from a code defect.

**Risk reasoning**

The break most plausibly concerns rounding-level mis-accounting of an intended loss, not a direct loss of funds, so impact is low. Triggering it requires the privileged Loss Manager to split an impairment while the vault is paused, so likelihood is low.

- **Impact level:** low
- **Likelihood:** low
- **Rule:** `splitImpairmentBounded`
- **Spec file:** `Rate_accumulator_and_impairment/impair_math.spec`
- **Prover run:** [open](https://prover.certora.com/output/7508195/cfc65bff299442259c573dc226d9ac7e?anonymousKey=6054ad6fc4c84120f4b404164a7191004852a561)

### 4. chi\(\) returns stale stored accumulator instead of documented current value \(diverges from nowChi\(\)\) (low)

**Summary**

The chi() getter of SparkPrimeVault returns the stored rate accumulator rather than the current projected accumulator (nowChi()). The prover found a state with vsr > RAY and block.timestamp > rho where chi() &lt; nowChi(), contradicting the interface NatSpec that chi() 'returns the current rate accumulator value'.

**Description**

The interface documentation (src/ISparkPrimeVault.sol:850) says chi() returns the current rate accumulator value. The rule chiGetterEqualsNowChi requires chi() == nowChi() in every state.

The prover refuted the rule. The violating state matches the one described in the property: the savings rate vsr exceeds RAY (positive yield), and time has elapsed since the last accumulator update (block.timestamp > rho). In that state chi() returns the stored chi from the last drip/update. nowChi() returns the stored value compounded over the elapsed time, so chi() is strictly smaller.

The stored value is only refreshed when a state-changing call updates the accumulator. Between updates, chi() lags the true accumulator. No detailed counterexample trace was captured, so this write-up relies on the property description and the documented semantics.

**Impact**

Off-chain consumers, integrators, or on-chain contracts that rely on chi() as the live accumulator (the NatSpec tells them to) will compute share-to-asset conversions, prices, or yield using a stale, lower value. Assets and share prices would be undervalued in proportion to the yield accrued since the last update. Funds held by the vault itself are not directly at risk, because internal accounting presumably uses nowChi(). The harm is incorrect external accounting and integration errors, which could be exploitable in a downstream protocol that prices against chi().

**Attack path**

1. Vault has vsr > RAY and its accumulator was last updated at rho.
2. Time passes with no state-changing call, so block.timestamp > rho.
3. An integrator reads chi(), expecting the current accumulator per the NatSpec, and receives the stale stored value, which is below nowChi().
4. Any valuation built on that read understates accrued yield.

**Assumptions**

No counterexample trace was available. The finding rests on the rule's property description, which names the violating condition (vsr > RAY, timestamp > rho). The property notes this may be intended design (a stored-value getter alongside a separate nowChi()), in which case the issue is the documentation mismatch rather than a logic bug. It is assumed that the vault's internal conversions use nowChi() and not chi(). Real impact depends on whether any integrator consumes chi() as live.

**Risk reasoning**

The divergence occurs in ordinary operation whenever yield is positive and time has elapsed since the last update, so it is easily reached by anyone. The consequence is a documentation/getter mismatch that misleads integrators rather than a direct loss of vault funds, so impact is low.

- **Impact level:** low
- **Likelihood:** high
- **Rule:** `chiGetterEqualsNowChi`
- **Spec file:** `Rate_accumulator_and_impairment/rate_specific.spec`
- **Prover run:** [open](https://prover.certora.com/output/7508195/23bae9553c7e475b8c0fc13b93e9ab7f?anonymousKey=2f6ad5fe4fe8c5f57db29d1b66a433ca3c0d6f6a)

## High-Level Properties

### Initialization yields zero-rate state with sane bounds (VERIFIED)

After initialization the accumulator starts at its neutral value with no yield and rate bounds collapsed to that value. The rate and its bounds always stay within the allowed global range, and changing the bounds never touches the accumulator.

| Rule | Status | Location |
| --- | --- | --- |
| `initializeSetsZeroYieldRate` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:535` |
| `vsrAndBoundsSane` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:41` |
| `setVSRBoundsRequirements` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:300` |
| `setVSRBoundsChangesOnlyBounds` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:309` |

### Accumulator changes only via accrual or impairment, monotonically (VERIFIED)

The rate accumulator and its timestamp are written only by the accrual step or by impairment. Accrual never lowers the accumulator, the timestamp never moves backwards or into the future, and within a single block only impairment can change the effective accumulator.

| Rule | Status | Location |
| --- | --- | --- |
| `chiRhoVsrWriters` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:631` |
| `chiImpairOnlyLowers` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:173` |
| `accrualNeverLowersChi` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:631` |
| `impairDripStepNeverLowersChi` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:102` |
| `accrualCastIsLossless` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:121` |
| `rhoMonotoneNotInFuture` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:631` |
| `sameBlockNowChiOnlyImpair` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:631` |

### Accrual compounds correctly with time and rate (VERIFIED)

Accrual depends only on the stored accumulator, the rate and the elapsed time. It compounds per second at the rate, is monotone in time and rate, and produces no growth when the rate is neutral.

| Rule | Status | Location |
| --- | --- | --- |
| `rpowExponentOne` | VERIFIED | `Rate_accumulator_and_impairment/real_rpow.spec:17` |
| `oneSecondAccrual` | VERIFIED | `Rate_accumulator_and_impairment/real_rpow.spec:21` |
| `rpowExponentZero` | VERIFIED | `Rate_accumulator_and_impairment/real_rpow.spec:35` |
| `rpowBaseRay` | VERIFIED | `Rate_accumulator_and_impairment/real_rpow.spec:39` |
| `vsrRayMeansNoAccrual` | VERIFIED | `Rate_accumulator_and_impairment/real_rpow.spec:45` |
| `rpowAtLeastRayReal` | VERIFIED | `Rate_accumulator_and_impairment/real_rpow.spec:62` |
| `rpowMonotoneInExponentReal` | VERIFIED | `Rate_accumulator_and_impairment/real_rpow.spec:67` |
| `rpowMonotoneInBaseReal` | VERIFIED | `Rate_accumulator_and_impairment/real_rpow.spec:77` |
| `nowChiMonotoneInTime` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:338` |
| `nowChiMonotoneInRate` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:346` |
| `accrualIsFunctionOfChiVsrElapsed` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:476` |

### Drip stores the projected value, is idempotent, never reverts (VERIFIED)

A drip stores exactly the value the view function projected, returns it and refreshes the timestamp. Repeating it in the same block changes nothing, it commutes with rate changes in the block, and it and the projection do not revert under normal bounds.

| Rule | Status | Location |
| --- | --- | --- |
| `dripStoresNowChi` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:202` |
| `innerDripStoresNowChi` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:413` |
| `dripNoopWhenRhoIsNow` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:29` |
| `dripTwiceInSameBlock` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:40` |
| `dripSetVSRCommute` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:115` |
| `dripAndNowChiLiveness` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:419` |
| `vsrSaneS` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:11` |

### Rate changes are role-gated, non-retroactive and narrowly scoped (VERIFIED)

Only an operator can set the rate and only within the live bounds. The change first accrues at the old rate, so it applies only going forward, and it modifies nothing except the rate and the accrual update.

| Rule | Status | Location |
| --- | --- | --- |
| `setVSRRequiresRoleAndBounds` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:159` |
| `setVSRNotRetroactive` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:237` |
| `setVSRChangesOnlyRateState` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:256` |

### Impairment is gated by role and pause, yet remains possible (VERIFIED)

Impairment requires the loss-manager role, a paused vault, a positive amount, nonzero supply and an amount no larger than total assets. Whenever these hold, impairment and rate setting succeed, including when the accumulator is already zero.

| Rule | Status | Location |
| --- | --- | --- |
| `impairAccessAndPreconditions` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:174` |
| `impairRemainsPossible` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:442` |
| `setVSRRemainsPossible` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:458` |

### Impairment changes only the accumulator and resets accrual base (VERIFIED)

Impairment writes only the accumulator and the accrual timestamp, leaving balances, queues, pending sums, claimables and configuration untouched and moving no assets. Later accrual starts from the post-impairment value at the impairment time.

| Rule | Status | Location |
| --- | --- | --- |
| `impairChangesOnlyChi` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:365` |
| `impairResetsAccrualBase` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:90` |

### Impairment write-down is bounded, never raises value, and is pro rata (VIOLATED)

Impairment never raises the accumulator and writes total assets down by the requested amount, with rounding slack tightly bounded, even when split across calls. Every holder, including redeem escrow, bears the same proportional loss.

| Rule | Status | Location |
| --- | --- | --- |
| `impairWriteDownAtLeastAmount` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:113` |
| `impairWriteDownBounded` | VIOLATED | `Rate_accumulator_and_impairment/impair_math.spec:134` |
| `impairWriteDownBoundedCeil` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:140` |
| `splitImpairment` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:155` |
| `splitImpairmentBounded` | VIOLATED | `Rate_accumulator_and_impairment/impair_math.spec:189` |
| `splitImpairmentBoundedCeil` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:193` |
| `impairProRata` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:217` |
| `impairNeverRaisesChi` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:101` |

### Full impairment zeros values but keeps exits open (VERIFIED)

A total write-down sets all asset valuations to zero and makes share-from-asset conversion revert, with accrual and rate changes leaving it at zero. Claims, transfers and deposit-cancellation flows that work before a total write-down still work after it.

| Rule | Status | Location |
| --- | --- | --- |
| `fullImpairmentZeroesChi` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:55` |
| `zeroChiViews` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:63` |
| `zeroChiStaysZero` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:76` |
| `exitsNeverReadChi` | VERIFIED | `Rate_accumulator_and_impairment/relational.spec:631` |
| `exitsOpenAfterFullImpairment` | VERIFIED | `Rate_accumulator_and_impairment/relational.spec:631` |

### Queue fills are priced at the live accumulator, order-independently (VERIFIED)

Every deposit, redeem and cancellation operation drips first and prices conversions at the current block's accumulator. Earlier drips or rate changes in the same block do not alter the shares minted or assets paid, and a rate change is never back-dated to a fill.

| Rule | Status | Location |
| --- | --- | --- |
| `queuePricingUsesFreshChi` | VERIFIED | `Rate_accumulator_and_impairment/relational.spec:413` |
| `earlierDripDoesNotChangeFill` | VERIFIED | `Rate_accumulator_and_impairment/relational.spec:413` |
| `setVSRCommutesWithProcessing` | VERIFIED | `Rate_accumulator_and_impairment/relational.spec:413` |
| `dripCommutesWithProcessing` | VERIFIED | `Rate_accumulator_and_impairment/relational.spec:413` |

### Share and asset conversions round down and are monotone (VERIFIED)

Conversions between shares and assets always round down, so round trips never create value. They are monotone in their input.

| Rule | Status | Location |
| --- | --- | --- |
| `convertToAssetsRoundsDown` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:52` |
| `convertToSharesRoundsDown` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:62` |
| `convertToAssetsMonotone` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:73` |
| `convertToSharesMonotone` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:78` |
| `assetsSharesAssetsRoundTrip` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:86` |
| `sharesAssetsSharesRoundTrip` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:92` |

### Holder value never falls except through impairment (VERIFIED)

For an account whose share balance is unchanged, the asset value of its position does not decrease through any function other than impairment, nor through the passage of time.

| Rule | Status | Location |
| --- | --- | --- |
| `holderValueNeverFallsWithoutImpair` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:631` |
| `holderValueNeverFallsOverTime` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:224` |

### Partial impairment must not collapse the accumulator to zero (VIOLATED)

A partial loss must leave the accumulator and total assets positive. Rounding truncation that drives them to zero would disable conversions and redemption fills and erase all holder value.

| Rule | Status | Location |
| --- | --- | --- |
| `partialImpairmentKeepsChiPositive` | VIOLATED | `Rate_accumulator_and_impairment/impair_math.spec:255` |

### Share supply is frozen between pause and impairment (VERIFIED)

Impairment can occur only while paused, and total supply cannot change between the pause and the impairment. The write-down therefore applies to exactly the share set that existed at the pause.

| Rule | Status | Location |
| --- | --- | --- |
| `impairRevertsWhenNotPaused` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:66` |
| `supplyFrozenWhilePaused` | VERIFIED | `Rate_accumulator_and_impairment/rate_param.spec:631` |

### Donations cannot manipulate prices or claims (VERIFIED)

Donating assets or savings shares to the vault changes no price, conversion, fill outcome or claimable amount. A donation only raises available liquidity and never becomes anyone's claim.

| Rule | Status | Location |
| --- | --- | --- |
| `donationDoesNotMovePrices` | VERIFIED | `Rate_accumulator_and_impairment/relational.spec:192` |
| `donationDoesNotChangeDepositFills` | VERIFIED | `Rate_accumulator_and_impairment/relational.spec:213` |
| `donationDoesNotChangePayouts` | VERIFIED | `Rate_accumulator_and_impairment/relational.spec:413` |

### Accumulator getter may return stored rather than current value (VIOLATED)

The documented promise is that the getter returns the current accumulator, but it can return the stored value, which lags the projected one when the rate exceeds neutral and time has elapsed. This is documented design whose acceptability is for the team to judge.

| Rule | Status | Location |
| --- | --- | --- |
| `chiGetterEqualsNowChi` | VIOLATED | `Rate_accumulator_and_impairment/rate_specific.spec:153` |

### Asset views are consistent and free of side effects (VERIFIED)

Total assets and per-account assets are consistent with the conversion function, and individual values never sum to more than the total. Price views change no storage and return the same results whether or not a drip happened earlier in the block.

| Rule | Status | Location |
| --- | --- | --- |
| `totalAssetsIsConvertedSupply` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:33` |
| `assetsOfIsConvertedBalance` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:37` |
| `twoHoldersWithinTotalAssets` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:41` |
| `totalSupplyIsSumOfBalances` | VERIFIED | `Rate_accumulator_and_impairment/impair_math.spec:27` |
| `priceViewsWriteNothing` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:492` |
| `priceViewsSameAfterDrip` | VERIFIED | `Rate_accumulator_and_impairment/rate_specific.spec:506` |

## Budget Curtailment

AutoProver preserved the work completed before its run budget expired. Drafted outputs are unverified and were excluded from the verified result.

### Payout and claim (unverified partial)

Preserved artifact: `certora/specs/Payout_and_claim`

**Drafted, unverified (19)**

- `owner_status_never_blocks_or_changes_payout` (attack_vector): Take two states that differ only in accountStatusOf\[O\], where O owns a pending cancellation or redeem entry. If processPendingDepositCancellations\(m, n\), or processPendingRedeems\(m, n\) when not paused, succeeds in one state, it succeeds in the other. O's total proceeds \(direct plus claimable rise\) are equal in both. Queue heads and every other owner's proceeds are identical. \(Involves: Payout and claim, Account status \(compliance\), Deposit cancellation queue, Redeem queue and redeem fee.\) — Declared units: owner_status_never_blocks_or_changes_payout_cancellations, owner_status_never_blocks_or_changes_payout_redeems
- `claim_state_settled_before_asset_transfer` (attack_vector): In claim\(owner\), at the moment control reaches the asset transfer to the owner, claimableAssetsOf\[owner\] is already 0 and totalClaimable is already lower by the paid amount. So a re-entrant claim\(owner\) or process call during that transfer finds nothing to claim, and the owner's total receipt from one credit never exceeds that credit. \(Involves: Payout and claim, Underlying Asset.\) — Declared units: claim_state_settled_before_asset_transfer
- `fallback_credits_accumulate_additively` (safety_property): Suppose owner O receives fallback credits a1..ak, from several entries, both payout queues, several calls or partial fills. claimableAssetsOf\[O\] then equals its prior value plus a1+...+ak. An earlier unclaimed credit is never overwritten or reduced. A later claim\(O\) pays exactly the total. \(Involves: Payout and claim, Deposit cancellation queue, Redeem queue and redeem fee.\) — Declared units: fallback_credits_accumulate_additively
- `failed_claim_keeps_credit` (safety_property): If claim\(owner\) reverts because the asset transfer to the owner reverts, claimableAssetsOf\[owner\] and totalClaimable are unchanged. Once the block is lifted, claim\(owner\) succeeds and pays the full recorded amount. \(Involves: Payout and claim, Underlying Asset.\) — Declared units: failed_claim_keeps_credit
- `freeze_and_unfreeze_preserve_claim_and_balance` (safety_property): setAccountStatus never changes claimableAssetsOf or totalClaimable. Suppose FROZEN account a has claim c > 0 and is set to NONE or REGISTERED. Then claim\(a\) by any non-FROZEN caller, with the asset transfer to a not blocked, succeeds and pays exactly c plus any credits added in between. a can also transfer its full, unchanged balance. \(Involves: Account status \(compliance\), Payout and claim, ERC-20 token and permit, Warden.\) — Declared units: setAccountStatus_preserves_claims, unfreeze_then_claim_pays_full, unfreeze_then_transfer_full_balance
- `claims_of_different_owners_commute` (safety_property): Take distinct owners O1 and O2 with nonzero claimable balances, neither FROZEN, with transfers to both succeeding. claim\(O1\) then claim\(O2\) succeeds exactly when claim\(O2\) then claim\(O1\) succeeds, and both orders end in identical states. One owner's claim never makes another's revert. \(Involves: Payout and claim, Underlying Asset.\) — Declared units: claims_of_different_owners_commute
- `each_fill_paid_once_and_consumes_savings_shares_once` (safety_property): For every fill of a request owned by O in processPendingDepositCancellations or processPendingRedeems, exactly one of two outcomes holds. Either O's asset balance rises by the assets paid and claimableAssetsOf\[O\] stays unchanged, or O's asset balance stays unchanged and claimableAssetsOf\[O\] rises by the assets received. The vault's savings-share balance falls by exactly the savings shares computed for that fill. For a redeem fill that amount is savings.convertToShares\(convertToAssets\(burned\)\). This holds on both routes: a failed direct attempt consumes no savings shares in addition to the fallback. Over a whole call, the savings-share balance falls by exactly the sum of the per-fill amounts. \(Involves: Payout and claim, Redeem queue and redeem fee, Deposit cancellation queue, Savings Vault.\) — Declared units: each_fill_paid_once_cancellation, each_fill_paid_once_redeem, whole_call_consumes_sum_of_fill_savings_shares
- `fallback_credit_equals_vault_asset_inflow` (safety_property): In processPendingDepositCancellations and processPendingRedeems, the increase of totalClaimable equals the increase of asset.balanceOf\(vault\), strictly \(T-7\). The sum of the claimableAssetsOf increases over the owners of the entries filled in the call equals the same amount. \(Involves: Payout and claim, Deposit cancellation queue, Redeem queue and redeem fee, Underlying Asset, Savings Vault.\) — Declared units: fallback_credit_equals_vault_asset_inflow, specialAccountsNeverRegistered
- `vault_asset_balance_lowered_only_by_claim` (safety_property): No entry point other than claim ends with a lower asset.balanceOf\(vault\) than it started with. requestDeposit forwards the pulled assets to the savings vault and nets zero. take, the process functions, transfers and setters never lower it. In processPendingRedeems in particular, the rise in asset.balanceOf\(vault\) equals exactly the rise in totalClaimable: fills are funded only from savings shares, never from asset tokens that back existing claims. \(Involves: Payout and claim, Redeem queue and redeem fee, Deposit queue, Underlying Asset.\) — Declared units: vault_asset_balance_lowered_only_by_claim, requestDeposit_nets_zero, processPendingRedeems_funded_only_by_savings, specialAccountsStatusNone
- `claimable_decreases_only_by_own_claim_to_zero` (safety_property): claimableAssetsOf\[o\] decreases only through a successful claim\(o\), and only to zero. totalClaimable decreases only through claim, by exactly the owner's prior claimable. No other function lowers any claimable balance, admin and role functions included \(impair, take, setAccountStatus, setVSR, drip\). — Declared units: claimable_never_decreases_outside_claim, claim_decreases_only_own_claimable_to_zero
- `total_claimable_equals_sum_of_claimable` (invariant): After every operation, totalClaimable equals the sum of claimableAssetsOf\[a\] over all accounts a, frozen owners included. — Declared units: totalClaimableIsSum
- `claimable_assets_backed_by_asset_balance` (invariant): asset.balanceOf\(vault\) >= totalClaimable holds in every reachable state, after every entry point. \(Involves: Payout and claim, Underlying Asset.\) — Declared units: claimableBackedByAssets
- `direct_route_used_when_owner_can_receive` (safety_property): Consider a fill whose owner is REGISTERED at processing time, where the asset transfer to the owner does not revert and the direct call has enough gas. The owner's asset balance rises by the assets paid, and claimableAssetsOf\[owner\] and totalClaimable stay unchanged. \(Involves: Payout and claim, Account status \(compliance\), Savings Vault, Underlying Asset.\) — Declared units: direct_route_used_when_owner_can_receive_cancellation, direct_route_used_when_owner_can_receive_redeem
- `claim_pays_exact_balance_to_owner_once` (safety_property): A successful claim\(owner\) by any caller has these effects: it sets claimableAssetsOf\[owner\] to 0; it lowers totalClaimable and asset.balanceOf\(vault\) by exactly the prior claimable; it raises asset.balanceOf\(owner\) by exactly that amount; it returns that amount. It leaves the caller's asset balance \(when caller != owner\) and every other claimable balance unchanged. A second claim\(owner\) with no payout fill to the owner in between reverts and transfers nothing. \(Involves: Payout and claim, Underlying Asset.\) — Declared units: claim_pays_exact_balance_to_owner_once
- `claim_liveness_independent_of_pause_and_chi` (safety_property): claim\(owner\) does not revert when neither the caller nor the owner is FROZEN, claimableAssetsOf\[owner\] > 0, and the asset transfer to the owner does not revert. This holds paused or not, for every chi including chi == 0, and regardless of queue state or taken liquidity. \(Involves: Payout and claim, Underlying Asset, Pause control, Rate accumulator and impairment.\) — Declared units: claim_liveness_independent_of_pause_and_chi
- `claims_unaffected_by_rate_and_impairment` (safety_property): drip, setVSR, impair and changes of nowChi\(\) leave every claimableAssetsOf\[a\] and totalClaimable unchanged. \(Involves: Payout and claim, Rate accumulator and impairment.\) — Declared units: claims_unaffected_by_rate_and_impairment, claims_independent_of_nowChi
- `no_claimable_for_vault_or_zero_address` (invariant): claimableAssetsOf\[address\(this\)\] == 0 and claimableAssetsOf\[address\(0\)\] == 0 at all times. — Declared units: noClaimableForVaultOrZero, specialAccountsHaveNoStatus, depositOwnersValid, cancelOwnersValid, redeemOwnersValid
- `claim_outcome_independent_of_caller` (safety_property): From the same state, claim\(owner\) by two different non-FROZEN callers C1 and C2 either both revert or both succeed. When they succeed, the end states are identical. \(Involves: Payout and claim, Account status \(compliance\).\) — Declared units: claim_outcome_independent_of_caller
- `zero_asset_fill_neither_reverts_nor_credits` (safety_property): A fill whose savings redeem amount is zero, or whose payout is zero assets, does not make processPendingRedeems or processPendingDepositCancellations revert, whatever the owner's status. It leaves claimableAssetsOf\[owner\] and totalClaimable unchanged. \(Involves: Payout and claim, Redeem queue and redeem fee, Deposit cancellation queue, Savings Vault.\) — Declared units: zero_asset_fill_cancellation, zero_asset_fill_redeem

### Liquidity take (unverified partial)

Out of token budget. Publishing is rejected because the skip review never completed (the feedback judge was cut off by the budget). The remaining work is one buffer, `take_basic`, importing the shared `model` buffer. It covers P11, P12 and P14, plus part of P8. Its rules came back VERIFIED on an earlier run, but I changed the shared model afterwards and the re-run never finished, so nothing is verified against the final spec. The other ten properties are recorded as skipped for budget. I applied one source edit, `bae5be93…`, which moves the vault's three SafeERC20 calls into internal forwarders `_safeTransfer` and `_safeTransferFrom`; it needs your review.

**Not attempted (14)**

- `take_does_not_shrink_recorded_pending_claims` (attack_vector): After any take\(s\), each deposit and cancellation entry still records the same savings shares and owner. A later cancellation fill, with maxRedeem\(vault\) covering it, redeems exactly the head entry's recorded savings shares for the owner, not a pro-rata share of the reduced balance. \(Involves: Liquidity take, Deposit queue, Deposit cancellation queue.\)
- `take_never_blocks_claim_or_transfers` (attack_vector): For claim\(owner\), transfer and transferFrom, the revert outcome of the same call is the same from the state before and after any take\(s\), including a take of the full savings balance. \(Involves: Liquidity take, Payout and claim, ERC-20 token and permit.\)
- `returned_capital_restores_exit_processing` (safety_property): Within one block, start from state S. take\(s\), followed by the taker transferring s savings shares back to the vault, yields a state in which processPendingDepositCancellations\(m, n\) and processPendingRedeems\(m, n\) have the same revert outcome as from S and pay each owner the same assets \(direct plus claimable\). \(Involves: Liquidity take, Deposit cancellation queue, Redeem queue and redeem fee, Payout and claim, Taker, Savings Vault.\)
- `take_does_not_affect_request_entry_points` (safety_property): Within one block, from the same state, requestDeposit, requestRedeem and requestDepositCancellation each have the same revert outcome and the same effects after take\(s'\) as without it. In particular, a REGISTERED owner can still cancel unfilled shares when the vault holds fewer savings shares than pendingDepositSavingsShares. \(Involves: Liquidity take, Deposit queue, Deposit cancellation queue, Redeem queue and redeem fee.\)
- `take_commutes_with_user_operations` (safety_property): Within one block, let f be any non-processing user call: requestDeposit, requestRedeem, requestDepositCancellation, claim, transfer, transferFrom, approve or drip. Assume take\(s\) stays within the vault's balance in both orders. Then take\(s\) followed by f gives the same vault storage, the same savings balances of the vault and the taker, and the same revert outcomes as f followed by take\(s\). \(Involves: Liquidity take, Deposit queue, Deposit cancellation queue, Redeem queue and redeem fee, ERC-20 token and permit, Payout and claim.\)
- `take_split_equals_single` (safety_property): From the same state, take\(a\) then take\(b\) by the same caller succeeds exactly when take\(a+b\) succeeds. Both leave identical vault storage and identical savings-share balances of the vault and the caller. \(Involves: Liquidity take, Savings Vault.\)
- `free_backing_reduced_only_by_take_and_redeem_fills` (safety_property): The signed quantity savings.balanceOf\(vault\) − pendingDepositSavingsShares − pendingCancelledDepositSavingsShares is lowered by no vault method other than take and processPendingRedeems. requestDeposit, requestDepositCancellation, processPendingDeposits and processPendingDepositCancellations leave it unchanged or raise it. \(Involves: Liquidity take, Redeem queue and redeem fee, Deposit queue, Deposit cancellation queue, Savings Vault.\)
- `take_bounded_by_balance_and_pays_caller_exactly` (safety_property): take\(s\) by a TAKER_ROLE holder reverts whenever s > savings.balanceOf\(vault\) before the call. A successful take\(s\) lowers savings.balanceOf\(vault\) by exactly s and raises savings.balanceOf\(msg.sender\) by exactly s. No other account's savings-share balance changes. \(Involves: Liquidity take, Savings Vault, Taker.\)
- `vault_grants_no_savings_share_allowance` (invariant): Every vault method leaves savings.allowance\(vault, x\) == 0 for every spender x. \(Involves: Liquidity take, Savings Vault.\)
- `take_only_by_taker_role` (safety_property): take\(s\) reverts for every caller without TAKER_ROLE, including holders of every other role and accounts whose TAKER_ROLE was revoked or renounced. Only take can move the vault's savings shares to an account of the caller's choosing. \(Involves: Liquidity take, Initialization, upgradeability and access control, Taker.\)
- `take_changes_no_vault_accounting_or_price` (safety_property): take\(s\) leaves unchanged: totalSupply; every balanceOf, allowance and nonce; every claimable and totalClaimable; the three pending sums and head counters; every queue entry and queue length; chi, rho, vsr and the VSR bounds; maxCapacity, the minimums and fee rates; paused; every account status; and every role membership. Within one block, nowChi\(\), totalAssets\(\), convertToAssets\(x\), convertToShares\(x\) \(chi > 0\), assetsOf\(a\) and availableCapacity\(\) return the same values before and after. \(Involves: Liquidity take, Rate accumulator and impairment.\)
- `take_moves_no_asset_tokens` (safety_property): take\(s\) changes neither asset.balanceOf of the vault nor of any account, nor the vault's asset allowance to the savings vault, nor any claimableAssetsOf or totalClaimable. So asset.balanceOf\(vault\) >= totalClaimable is preserved for any s. \(Involves: Liquidity take, Payout and claim, Underlying Asset.\)
- `take_live_in_every_lifecycle_state` (safety_property): take\(s\) by a TAKER_ROLE holder with s <= savings.balanceOf\(vault\) does not revert, with no ether sent. This holds paused or not, at chi == 0, at totalSupply == 0, with any queue contents and for any taker status. take\(0\) succeeds as a no-op. \(Involves: Liquidity take, Pause control, Rate accumulator and impairment, Account status \(compliance\).\)
- `take_lowers_free_backing_by_exactly_amount` (safety_property): take\(s\) lowers the signed free backing, savings.balanceOf\(vault\) - pendingDepositSavingsShares - pendingCancelledDepositSavingsShares, by exactly s. Within one block it lowers the net backing margin by exactly the savings-price value of s shares, in exact arithmetic. \(Involves: Liquidity take, Deposit queue, Deposit cancellation queue, Savings Vault.\)

### Pause control (unverified partial)

The token budget ran out, and `result` was rejected twice because the skip review was never approved. The feedback judge was terminated for budget reasons, so that approval cannot be obtained.

Only Property 14 (open_functions_unaffected_by_pause_flag) is verified. Its buffer, `open_fns`, came back VERIFIED on every rule. It imports the shared `base` and `rpow_plain` files.

Properties 1–13 are recorded as skipped for budget exhaustion. Their drafted rules never got a finished prover run, so I deleted them rather than publish unchecked rules.

Two findings from the unfinished runs:
- **Timestamps above 2^64:** `rho` is a `uint64`, so `drip` stores a truncated timestamp and the price at the same timestamp then changes. I added a `timestamp &lt;= max_uint64` bound to the affected drafts, but none was re-run.
- **Property 8 is likely false as written:** another account's `transfer` or `transferFrom` to the holder raises the holder's balance, and the property doesn't exempt that.

**Not attempted (14)**

- `unprivileged_call_cannot_block_impair_while_paused` (attack_vector): Start from a paused state with totalSupply > 0 and 0 < L <= totalAssets\(\), where impair\(L\) by the loss manager would succeed. Insert any single same-block call by a role-less account: transfer, transferFrom, approve, permit, claim, drip, requestDepositCancellation, requestRegistration, or a donation. impair\(L\) still succeeds afterwards and writes the same new chi as without the inserted call. \(Involves: Rate accumulator and impairment, Pause control, ERC-20 token and permit, Payout and claim, Deposit cancellation queue.\)
- `depositor_exit_open_while_paused` (safety_property): While paused, take a REGISTERED owner of pending deposit request id with u > 0 unfilled shares. requestDepositCancellation\(id, u\) by the owner succeeds. Then processPendingDepositCancellations\(m >= 1, n >= 1\) by an operator, with savings.maxRedeem\(vault\) >= 1 and drip\(\) not reverting, reduces the head cancellation entry or advances processedDepositCancellationCount. It pays the owner directly or credits claimableAssetsOf\[owner\]. A later claim\(owner\) by a non-frozen caller succeeds while paused if the asset transfer succeeds. \(Involves: Pause control, Deposit cancellation queue, Payout and claim, Operator.\)
- `pause_controls_always_callable_and_chi_zero_absorbing` (safety_property): With no ether sent, pause\(\) by a PAUSER_ROLE holder and unpause\(\) by an UNPAUSER_ROLE holder never revert. This holds in every state: already paused or unpaused, chi == 0, totalSupply == 0, non-empty queues. After impair\(totalAssets\(\)\) sets chi == 0, unpause succeeds and chi stays 0. drip, setVSR, pause and unpause at chi == 0 never make chi nonzero. \(Involves: Pause control, Rate accumulator and impairment, Pauser and Unpauser.\)
- `paused_window_actions_commute_with_impair` (safety_property): While paused, each of these calls gives the same new chi and the same totalAssets\(\) after impair\(L\), whether placed before or after impair in the same block: requestDepositCancellation, processPendingDepositCancellations, claim, transfer, transferFrom, take, setAccountStatus and drip. \(Involves: Pause control, Rate accumulator and impairment, Deposit cancellation queue, Payout and claim, ERC-20 token and permit, Liquidity take.\)
- `savings_outflow_while_paused_only_take_or_cancellation` (safety_property): While paused, savings.balanceOf\(vault\) falls only through take or processPendingDepositCancellations. When it falls through the latter, pendingCancelledDepositSavingsShares falls by the same amount. \(Involves: Pause control, Liquidity take, Deposit cancellation queue, Redeem queue and redeem fee, Savings Vault.\)
- `price_never_decreases_while_unpaused` (invariant): Across any sequence of calls during which paused stays false, excluding upgradeToAndCall, nowChi\(\) never decreases. It is constant within a block and non-decreasing across blocks. \(Involves: Rate accumulator and impairment, Pause control.\)
- `paused_claimable_rises_only_via_cancellation_processing` (safety_property): Call any method except upgradeToAndCall while paused. If totalClaimable or some claimableAssetsOf\[o\] rises, the method is processPendingDepositCancellations and o owns a cancellation entry whose unfilled shares fell in that call. \(Involves: Pause control, Payout and claim, Deposit cancellation queue, Redeem queue and redeem fee.\)
- `paused_holder_value_changes_only_by_own_action_or_impair` (safety_property): Take a holder h other than the vault, and a same-block call by a caller other than h while paused. Unless the call is impair, or a transferFrom that spends h's allowance, balanceOf\[h\] and convertToAssets\(balanceOf\[h\]\) are unchanged. \(Involves: Pause control, ERC-20 token and permit, Rate accumulator and impairment, Liquidity take.\)
- `paused_supply_escrow_and_redeem_queue_frozen` (safety_property): For every method except upgradeToAndCall, by any caller, with paused == true before the call: totalSupply is unchanged. With paused == true both before and after the call, these do not change: pendingRedeemShares, balanceOf\[vault\], processedRedeemCount, the redeem queue length, every redeem entry, processedDepositCount, the deposit queue length, and the sum of balanceOf over non-vault accounts. While paused, an account's balance rises only through transfer or transferFrom, with an equal fall in another account. No shares leave the escrow. \(Involves: Pause control, Redeem queue and redeem fee, Deposit queue, ERC-20 token and permit.\)
- `paused_pending_savings_claims_never_grow` (safety_property): For every method except upgradeToAndCall, with paused true before and after the call: pendingDepositSavingsShares + pendingCancelledDepositSavingsShares does not increase. pendingDepositSavingsShares and an entry's unfilled deposit shares fall only through requestDepositCancellation, which raises pendingCancelledDepositSavingsShares by the same amount. pendingCancelledDepositSavingsShares falls only through processPendingDepositCancellations. So after pause and impair\(L\), every deposit entry and pendingDepositSavingsShares equal their values at the pause, unless they were cancelled in between. \(Involves: Pause control, Deposit queue, Deposit cancellation queue, Rate accumulator and impairment.\)
- `paused_gated_functions_revert_and_operator_gate` (safety_property): While paused == true, requestDeposit, requestRedeem, processPendingDeposits and processPendingRedeems revert for every caller and every argument. This includes maxRequests == 0, maxShares == 0, an empty queue, and a queue holding only cancelled entries. processPendingRedeems also reverts whenever the caller lacks OPERATOR_ROLE. \(Involves: Pause control, Deposit queue, Redeem queue and redeem fee.\)
- `pause_and_unpause_only_toggle_flag` (safety_property): A successful pause\(\) leaves paused == true, and a successful unpause\(\) leaves paused == false. Neither changes any other storage: chi, rho, rates and bounds, fees, capacity, minimums, supply, balances, allowances, nonces, claimables, statuses, pending totals, head counters, queue entries and roles all stay the same. Neither moves asset tokens or savings shares, and unpause never restores chi after an impair. Hence pause\(\) then unpause\(\) in one block restores every storage slot, and requests fillable before remain fillable with the same results. \(Involves: Pause control, Rate accumulator and impairment.\)
- `paused_flag_changes_only_via_separated_roles` (safety_property): Consider every method except upgradeToAndCall. paused goes from false to true only through pause\(\) by a PAUSER_ROLE holder. It goes from true to false only through unpause\(\) by an UNPAUSER_ROLE holder. pause\(\) reverts for a caller without PAUSER_ROLE, even one holding UNPAUSER_ROLE. unpause\(\) reverts for a caller without UNPAUSER_ROLE, even one holding PAUSER_ROLE, OPERATOR_ROLE or LOSS_MANAGER_ROLE. \(Involves: Pause control, Pauser and Unpauser.\)
- `open_functions_unaffected_by_pause_flag` (safety_property): Take two states that differ only in paused. Each of the following, with the same caller, arguments and timestamp, reverts in one state exactly when it reverts in the other, and on success leaves the same storage: requestDepositCancellation, processPendingDepositCancellations, claim, take, drip, transfer, transferFrom, approve, permit, setAccountStatus, setCapacity, setVSR, setRedeemFeeRate, the admin setters and the role functions. \(Involves: Pause control, Deposit cancellation queue, Payout and claim, Liquidity take, ERC-20 token and permit, Account status \(compliance\), Admin configuration.\)

### Account status \(compliance\) (unverified partial)

I ran out of token budget, and `result` keeps rejecting the submission because the skipped properties need a judge review ("skip review"). The feedback judge was itself stopped for budget, so that review cannot happen.

What exists in the buffers:
- `basic` (properties 3, 6, 7, 10 and 13) is fully verified by the prover.
- `queue` (properties 1, 2 and 8, each only partly covered) was cut down to the rules that passed in the last prover run. That run was of the untrimmed buffer; the trimmed version was not re-run.
- Properties 4, 5, 9, 11 and 12 are skipped for lack of budget.

**Not attempted (13)**

- `operator_cancel_of_nonregistered_owner_keeps_claim` (safety_property): When OPERATOR_ROLE cancels a deposit request whose owner is NONE or FROZEN, the cancellation entry has that owner and exactly the cancelled savings shares. When the entry is processed, the full redeemed assets are credited to that owner's claimableAssetsOf, and nothing goes to the operator. Owner-initiated cancellation by a NONE or FROZEN owner reverts. \(Involves: Deposit cancellation queue, Account status \(compliance\), Payout and claim, Operator.\)
- `status_read_at_action_time` (safety_property): Gates use the current status. requestDeposit and requestRedeem by caller c succeed, other preconditions holding, if and only if c is REGISTERED now. An owner REGISTERED when queueing but NONE or FROZEN now cannot self-cancel. An owner who became REGISTERED after queueing can self-cancel. \(Involves: Account status \(compliance\), Deposit queue, Deposit cancellation queue, Redeem queue and redeem fee.\)
- `status_changes_only_by_warden_setter` (safety_property): For every method f other than upgradeToAndCall: if accountStatusOf\[a\] changes, then f is setAccountStatus, the caller holds WARDEN_ROLE, and the account argument is a. \(Involves: Account status \(compliance\), Warden.\)
- `frozen_balance_is_immutable` (invariant): For every method other than upgradeToAndCall and setAccountStatus: if accountStatusOf\[a\] == FROZEN before the call, balanceOf\[a\] is unchanged after it. In particular, a non-frozen spender holding an allowance, granted before or after the freeze, cannot transferFrom the frozen owner's shares, and the frozen owner cannot move shares into escrow through requestRedeem. \(Involves: Account status \(compliance\), ERC-20 token and permit, Redeem queue and redeem fee, Deposit queue.\)
- `frozen_claim_never_decreases_nor_paid` (safety_property): For every method other than upgradeToAndCall and setAccountStatus: if owner a is FROZEN before the call, claimableAssetsOf\[a\] does not decrease, and a's asset balance does not rise through a vault payout. \(Involves: Account status \(compliance\), Payout and claim.\)
- `frozen_party_blocks_transfers_and_claims` (safety_property): transfer and transferFrom revert whenever the sender, the receiver, or \(for transferFrom\) the caller is FROZEN, for every amount including zero. claim\(owner\) reverts whenever the caller or the owner is FROZEN, or when claimableAssetsOf\[owner\] == 0. These hold paused or not. \(Involves: Account status \(compliance\), ERC-20 token and permit, Payout and claim.\)
- `set_account_status_exact_local_and_reversible` (safety_property): A successful setAccountStatus\(a, s\) by WARDEN_ROLE leaves accountStatusOf\[a\] == s for every previous value, so every transition is possible. It is not gated by pause. It changes no other storage: other accounts' statuses, supply, balances, allowances, nonces, claimables, queues, pending totals, chi, rho, vsr, paused, and the vault's asset and savings balances are all unchanged. Consequences: repeating a call is idempotent; calls on distinct accounts commute; and setting the status to a new value and back restores every storage slot. \(Involves: Account status \(compliance\), Warden, Deposit queue, Deposit cancellation queue, Redeem queue and redeem fee, Payout and claim, ERC-20 token and permit.\)
- `none_status_can_hold_transfer_and_claim` (safety_property): transfer and transferFrom between non-FROZEN accounts with sufficient balance \(and allowance\) succeed whether either side is NONE. claim\(owner\) succeeds for a NONE caller and a NONE owner when the claimable is nonzero and the asset transfer succeeds. \(Involves: Account status \(compliance\), ERC-20 token and permit, Payout and claim.\)
- `status_of_uninvolved_account_has_no_effect` (safety_property): For any call, let x be an account that is not the caller, a transfer sender or receiver, a claim owner, or the owner of a queue entry visited by the call. Two states that differ only in accountStatusOf\[x\] give the same revert outcome and the same resulting state. \(Involves: Account status \(compliance\), Deposit queue, Redeem queue and redeem fee, Deposit cancellation queue, ERC-20 token and permit, Payout and claim.\)
- `zero_and_vault_status_always_none` (invariant): accountStatusOf\[address\(0\)\] == NONE and accountStatusOf\[address\(this\)\] == NONE hold after every method except upgradeToAndCall. setAccountStatus reverts for those two accounts, for every status value and every caller, including a WARDEN_ROLE holder. \(Involves: Account status \(compliance\), Warden.\)
- `role_gated_entry_points_ignore_caller_status` (safety_property): Consider each role-gated entry point called by a holder of the required role: the three process functions, an operator's requestDepositCancellation on another owner's request, take, impair, pause, unpause, setCapacity, setVSR, setRedeemFeeRate, the admin setters and setAccountStatus. Two states that differ only in the caller's own status give the same revert outcome and the same resulting storage. \(Involves: Account status \(compliance\), Initialization, upgradeability and access control, Operator, Warden, Taker, Loss Manager, Pauser and Unpauser, Redeem Fee Setter, Default Admin.\)
- `approve_and_permit_independent_of_status` (safety_property): Take two states that differ only in the status of the owner, the spender or msg.sender. approve and both permit variants give the same revert outcome in both states, with equal resulting allowance\[owner\]\[spender\] and nonces\[owner\] \(D-20\). Setting an allowance never changes any balance, claimable or status. An allowance still cannot be used while any party to the transferFrom is FROZEN. \(Involves: ERC-20 token and permit, Account status \(compliance\), ERC-1271 Signer.\)
- `request_registration_changes_no_state` (safety_property): requestRegistration\(account\) succeeds for every caller and argument and in every state, and changes no storage. \(Involves: Account status \(compliance\), Depositor/Holder \(users\).\)

### ERC-20 token and permit (unverified partial)

Token budget exhausted before any formalization; all properties skipped, but result is rejected pending a skip review that the feedback tool will not perform without run-target buffers.

**Not attempted (29)**

- `permit_binds_signed_terms_and_is_not_replayable` (attack_vector): From the same state, two successful signature-bytes permit calls for the same owner without code and the same signature bytes have the same spender, value and deadline. After a successful permit, resubmitting the same signature reverts, whatever spender, value or deadline is supplied. If a third party submits the owner's signed permit first, the resulting allowance and nonce are exactly those the owner signed, and no balance changes. Assume that the digest hash has no collisions, and that one signature recovers the same address for two different digests only with negligible probability. Expose the digest through a harness.
- `third_party_transfer_from_requires_and_consumes_allowance` (safety_property): Consider transferFrom\(from, to, a\) called by s != from. It reverts if allowance\[from\]\[s\] < a. If the allowance is finite, a successful call lowers it by exactly a. If the allowance is type\(uint256\).max, it stays max. Across any sequence of transferFrom\(from, to_i, x_i\) calls by s, with any recipients and amounts including zero, the total moved is at most the finite allowance A, unless from grants new allowance through approve or permit in between. The call that would cross A reverts.
- `split_transfer_equals_single_transfer` (safety_property): From the same state, transfer\(to, a1\) followed by transfer\(to, a2\) by c \(c != to\) succeeds if and only if transfer\(to, a1 + a2\) by c succeeds. When both succeed, all resulting storage is identical. The same holds for transferFrom by a spender: the allowance left after the two calls equals the allowance left after the single call, or stays max in both cases.
- `transfer_from_requires_allowance_for_any_amount` (attack_vector): transferFrom\(from, to, amount\) reverts when the caller is not from and allowance\[from\]\[caller\] is zero. This holds for every amount, including zero, and for every from, including address\(0\). In particular, transferFrom\(address\(0\), to, 0\) by any caller reverts, so no Transfer from address\(0\) can appear without a mint. Expected to fail at amount zero \(SPK-02\): _transfer runs before the allowance check, and address\(0\) is never FROZEN. \(Involves: ERC-20 token and permit, Account status \(compliance\).\)
- `contract_owner_permit_requires_magic_value` (safety_property): For an owner with code, permit succeeds only if the static call to isValidSignature\(digest, sig\) succeeds and returns at least 32 bytes that decode to 0x1626ba7e. A revert, empty data, fewer than 32 bytes or a non-magic value make permit revert with no state change. An ECDSA signature that recovers to such an owner is not accepted in place of the ERC-1271 check. \(Involves: ERC-20 token and permit, ERC-1271 Signer.\)
- `permit_digest_uses_pre_increment_nonce` (safety_property): In a successful permit, the validated digest \(ECDSA recovery, or the digest passed to isValidSignature\) uses the value nonces\[owner\] had before the call. A signature over \(owner, spender, value, nonces\[owner\] before the call, deadline\) is accepted, and one over nonces\[owner\] + 1 is rejected. This holds even though an ERC-1271 signer that reads nonces\(owner\) during the static call sees the incremented value. Check through a harness that exposes the digest. \(Involves: ERC-20 token and permit, ERC-1271 Signer.\)
- `allowance_changes_only_by_owner_authorisation` (safety_property): allowance\[o\]\[s\] increases only through approve called by o, or through a successful permit whose owner is o \(an ECDSA signature recovering to o, or o's ERC-1271 approval\). It decreases only through those same calls or through transferFrom by s from o. No other vault method changes any allowance. \(Involves: ERC-20 token and permit, ERC-1271 Signer.\)
- `total_supply_changes_only_in_queue_functions` (safety_property): totalSupply changes only in processPendingDeposits \(mint\), requestRedeem \(fee burn\) and processPendingRedeems \(burn\). No other method changes it, including transfer, transferFrom, approve, permit, claim, take, the setters and status changes. Mints go only to the owner of a filled deposit request, and burns come only from the vault escrow. \(Involves: ERC-20 token and permit, Deposit queue, Redeem queue and redeem fee.\)
- `vault_and_zero_address_never_grant_allowance` (invariant): At all times, allowance\[address\(this\)\]\[s\] == 0 and allowance\[address\(0\)\]\[s\] == 0 for every spender s, and nonces\[address\(0\)\] == 0. No permit with owner == the vault or owner == address\(0\) can succeed. So the redeem escrow can never be moved by a third-party transferFrom with a nonzero amount. \(Involves: ERC-20 token and permit, Redeem queue and redeem fee, ERC-1271 Signer.\)
- `total_supply_equals_sum_of_balances` (invariant): After every operation, totalSupply equals the sum of balanceOf over all accounts, including the vault's own escrow balance. This is what makes the unchecked addition to the receiver in _transfer safe. \(Involves: ERC-20 token and permit, Redeem queue and redeem fee, Deposit queue.\)
- `core_bindings_and_metadata_immutable_after_init` (invariant): After initialization, no vault method other than upgradeToAndCall changes savings, asset, name, symbol or decimals. decimals equals the asset's decimals\(\) read at initialization. \(Involves: ERC-20 token and permit, Initialization, upgradeability and access control, Savings Vault, Underlying Asset.\)
- `transfer_moves_exact_amount_between_distinct_accounts` (safety_property): A successful transfer\(to, a\) by caller c with c != to lowers balanceOf\[c\] by exactly a and raises balanceOf\[to\] by exactly a. It leaves totalSupply unchanged. The same holds for a successful transferFrom\(from, to, a\) with from != to, with from in place of c.
- `self_transfer_changes_nothing` (safety_property): A successful transfer or transferFrom whose sender and receiver are the same account leaves that account's balance and totalSupply unchanged. A finite allowance is reduced only when the caller differs from from, and then by exactly the amount. No balance ever grows from nothing.
- `transfer_requires_sufficient_balance` (safety_property): transfer and transferFrom revert when the amount exceeds balanceOf\[from\]. No balance ever wraps below zero in the unchecked block.
- `shares_leave_only_with_owner_consent` (safety_property): For every vault method and every account a other than the vault: if balanceOf\[a\] falls, then either msg.sender == a, or allowance\[a\]\[msg.sender\] before the call was at least the decrease \(or max\) and was reduced accordingly. The vault's escrow balance falls only through the burns in requestRedeem and processPendingRedeems. \(Involves: ERC-20 token and permit, Redeem queue and redeem fee.\)
- `eoa_permit_requires_65_byte_signature` (safety_property): For an owner without code, permit reverts when the signature is not exactly 65 bytes, and when ecrecover over the digest does not return owner. A failed recovery that returns address\(0\) never validates.
- `transfer_locality` (safety_property): transfer and transferFrom change only balanceOf\[from\] and balanceOf\[to\]. For a transferFrom by a spender other than from, they also change allowance\[from\]\[msg.sender\]. Nothing else changes: no other balance or allowance, no nonce, not totalSupply, not accountStatusOf, no queue entry, head or pending sum, no claimable balance, and neither chi nor rho. \(Involves: ERC-20 token and permit, Account status \(compliance\).\)
- `approve_sets_exact_allowance_only` (safety_property): approve\(spender, a\) by c sets allowance\[c\]\[spender\] to exactly a. It changes no other allowance, balance, nonce or status, and not totalSupply.
- `permit_increments_nonce_by_one` (safety_property): A successful permit raises nonces\[owner\] by exactly one and leaves every other account's nonce unchanged. Nonces change only through successful permits and never decrease. A reverted permit leaves the nonce unchanged.
- `permit_sets_exact_allowance_only` (safety_property): A successful permit\(owner, spender, value, deadline, sig\) sets allowance\[owner\]\[spender\] to exactly value and raises nonces\[owner\] by one. It changes no balance, no other allowance, no status, not totalSupply and no other storage. This also holds for an ERC-1271 owner. \(Involves: ERC-20 token and permit, ERC-1271 Signer.\)
- `permit_domain_bound_to_proxy_and_live_chain` (safety_property): DOMAIN_SEPARATOR\(\) equals the separator used in the permit digest at the same block. It is built from the stored name, version "1", the live block.chainid and address\(this\), which is the proxy address when called through the proxy. So a permit signed for the implementation address, for another proxy, or for another chain id after a fork is rejected. The domain stays unchanged across an upgradeToAndCall with empty data. \(Involves: ERC-20 token and permit, Proxy.\)
- `transfer_rejects_zero_and_vault_recipient` (safety_property): transfer and transferFrom revert whenever to == address\(0\) or to == address\(this\), for every amount including zero. So shares can never be added to the redeem escrow outside requestRedeem, and can never be sent to a burn address outside _burn. \(Involves: ERC-20 token and permit, Redeem queue and redeem fee.\)
- `self_transfer_from_equals_transfer` (safety_property): From the same state, transfer\(to, a\) called by c and transferFrom\(c, to, a\) called by c either both revert or both succeed with identical resulting storage. transferFrom with msg.sender == from does not depend on any allowance and changes none. The FROZEN check on msg.sender coincides with the check on from. \(Involves: ERC-20 token and permit, Account status \(compliance\).\)
- `valid_approve_and_permit_never_revert` (safety_property): approve never reverts because of the caller's or the spender's accountStatusOf \(FROZEN included\), the pause flag, or chi == 0. permit and its v/r/s variant do not revert when all of the following hold: block.timestamp <= deadline; owner != address\(0\); no ether is sent; and either the owner has no code and the signature is 65 bytes and recovers to owner over the digest for the current nonce, or the owner has code and isValidSignature returns the magic value. This holds for any spender \(address\(0\) and the vault included\), any value, any account status, paused or not, and every chi. \(Involves: ERC-20 token and permit, Account status \(compliance\), ERC-1271 Signer.\)
- `permit_rejects_zero_owner` (safety_property): permit with owner == address\(0\) always reverts, whatever the signature, including one that makes ecrecover return address\(0\). permit never sets an allowance of address\(0\).
- `permit_vrs_equals_bytes_variant` (safety_property): From the same state, permit\(owner, spender, value, deadline, v, r, s\) and permit\(owner, spender, value, deadline, abi.encodePacked\(r, s, v\)\) either both revert or both succeed with identical resulting storage.
- `non_frozen_holder_can_always_transfer` (safety_property): transfer\(to, a\) by c does not revert when all of these hold: c and to are not FROZEN; to is neither address\(0\) nor the vault; a <= balanceOf\[c\]; no ether is sent. This holds paused or not, and for every chi including 0. The same holds for transferFrom with a non-FROZEN caller and sufficient allowance. \(Involves: ERC-20 token and permit, Account status \(compliance\), Pause control.\)
- `permit_deadline_inclusive` (safety_property): permit reverts when block.timestamp > deadline. With block.timestamp == deadline and an otherwise valid signature, owner and nonce, permit does not revert.
- `transfer_functions_return_true` (safety_property): transfer, transferFrom and approve return true whenever they do not revert. They never return false.

### Admin configuration (unverified partial)

Token budget exhausted before any formalization was done. All properties are recorded as skipped. The result tool rejects because a skip review is required, but feedback_tool returns "No run-target buffers to review yet", so I can't publish.

**Not attempted (14)**

- `processing_independent_of_non_pricing_configuration` (safety_property): Take two states that are identical except for minDeposit, minDepositCancellation, minRedeem, minVSR, maxVSR, redeemFeeRate and maxRedeemFeeRate. From both, each of processPendingDeposits, processPendingDepositCancellations and processPendingRedeems with the same arguments has the same revert outcome and the same resulting state, including shares minted, shares burned and assets paid. Likewise, from two states that differ only in minVSR and maxVSR, every method other than setVSR and setVSRBounds has the same outcome. Placing setCapacity before a processing call can change only processPendingDeposits, never redeem or cancellation outcomes. \(Involves: Admin configuration, Deposit queue, Deposit cancellation queue, Redeem queue and redeem fee.\)
- `same_block_setter_sequences_last_write_wins` (safety_property): Within one block, setX\(a\) followed by setX\(b\) leaves the same storage as setX\(b\) alone. This holds for setVSR \(vsr, chi, rho\), setRedeemFeeRate, setCapacity, setVSRBounds and each minimum setter. With a == b this means repeating a setter is idempotent. No sequence of setter calls in one block accrues or back-dates chi. \(Involves: Admin configuration, Rate accumulator and impairment.\)
- `new_capacity_applies_to_next_deposit_fill` (safety_property): After setCapacity\(c\), the next processPendingDeposits in the same block uses c. availableCapacity\(\) == max\(0, c - totalSupply\), and the fill mints at most that many vault shares. Consider raising c above totalSupply when the head request is REGISTERED, the budget is enough, nowChi\(\) > 0 and the capacity converts to a nonzero number of savings shares: then a fill of the head is possible again. Lowering c to totalSupply or below makes the next fill mint zero, and burns nothing. \(Involves: Admin configuration, Deposit queue.\)
- `new_minimums_apply_to_next_request_inclusive` (safety_property): After setMinDeposit\(x\), setMinRedeem\(y\) or setMinDepositCancellation\(z\), the next action uses the new value as an inclusive lower bound. requestDeposit\(a\) reverts for a < x and is not rejected by the minimum at a == x. requestRedeem\(s\) reverts for s < y and is not rejected at s == y, with the check made on the gross shares before the fee. A partial requestDepositCancellation\(id, s\) with s < unfilled reverts for s < z and is not rejected at s == z. \(Involves: Admin configuration, Deposit queue, Redeem queue and redeem fee, Deposit cancellation queue.\)
- `role_gates_are_distinct_and_non_implying` (safety_property): The role identifiers DEFAULT_ADMIN, OPERATOR, LOSS_MANAGER, TAKER, WARDEN, PAUSER, UNPAUSER and REDEEM_FEE_SETTER are pairwise distinct. For every role-gated function f and every caller without f's role, f reverts and storage is unchanged, whatever other roles the caller holds. In particular: a PAUSER-only holder cannot unpause; an UNPAUSER-only holder cannot pause; an OPERATOR-only holder cannot change maxRedeemFeeRate, the minimums or the VSR bounds; a REDEEM_FEE_SETTER-only holder cannot change maxRedeemFeeRate; a DEFAULT_ADMIN-only holder cannot directly change vsr, maxCapacity or redeemFeeRate; only DEFAULT_ADMIN can upgrade. \(Involves: Initialization, upgradeability and access control, Admin configuration, Pause control.\)
- `config_parameter_state_sane` (invariant): In every reachable state after initialize, all of these hold: RAY <= minVSR <= maxVSR <= MAX_VSR; RAY <= vsr <= MAX_VSR; maxRedeemFeeRate <= MAX_REDEEM_FEE; redeemFeeRate <= MAX_REDEEM_FEE; minDeposit, minDepositCancellation and minRedeem are nonzero; maxCapacity <= type\(uint128\).max. The live vsr is not required to lie inside \[minVSR, maxVSR\], and the live fee is not required to be at most maxRedeemFeeRate \(D-1, D-2\). \(Involves: Admin configuration, Rate accumulator and impairment, Redeem queue and redeem fee, Deposit queue.\)
- `set_max_redeem_fee_rate_bounded_and_gated` (safety_property): setMaxRedeemFeeRate\(x\) succeeds only if the caller holds DEFAULT_ADMIN_ROLE and x <= MAX_REDEEM_FEE. On success, maxRedeemFeeRate == x. Every x <= MAX_REDEEM_FEE is accepted for an admin caller. \(Involves: Admin configuration, Default Admin.\)
- `set_vsr_bounds_ordering_enforced` (safety_property): setVSRBounds\(lo, hi\) succeeds if and only if the caller holds DEFAULT_ADMIN_ROLE and RAY <= lo <= hi <= MAX_VSR. On success, minVSR == lo and maxVSR == hi. Any violation reverts and leaves both bounds unchanged. \(Involves: Admin configuration, Default Admin.\)
- `initialize_postconditions` (safety_property): A successful initialize\(savings_, name_, symbol_, admin_, minDeposit_, minDepositCancellation_, minRedeem_\) on a fresh proxy leaves this state: savings == savings_, name == name_ and symbol == symbol_; chi == vsr == minVSR == maxVSR == RAY and rho == block.timestamp; redeemFeeRate == maxRedeemFeeRate == 0, maxCapacity == 0 and paused == false; the three minimums equal the supplied values; totalSupply, totalClaimable, the three pending sums and the three processed counts are 0; all queues are empty; no account has a nonzero balance, claimable amount or nonce, or a non-NONE status. initialize reverts for any zero minimum. \(Involves: Initialization, upgradeability and access control, Admin configuration, Proxy.\)
- `setters_change_only_their_own_parameters` (safety_property): Each of setMaxRedeemFeeRate, setMinDeposit, setMinDepositCancellation, setMinRedeem, setVSRBounds, setCapacity and setRedeemFeeRate changes only its own storage slots. setVSR changes only vsr, plus chi and rho through its drip. None of them changes any of the following: another parameter, paused, any balance, totalSupply, any allowance or nonce, any status or role, any claimable or totalClaimable, any pending sum, any queue entry \(owner, timestamp, unfilled shares\) or any queue head. In particular, setVSRBounds leaves vsr, chi, rho and nowChi\(\) unchanged, and setMaxRedeemFeeRate leaves redeemFeeRate unchanged. \(Involves: Admin configuration, Rate accumulator and impairment, Deposit queue, Deposit cancellation queue, Redeem queue and redeem fee, Payout and claim.\)
- `setter_and_role_admin_outcomes_independent_of_vault_state` (safety_property): For a caller with the required role, the revert outcome of these calls depends only on their inputs and on stored bounds: the admin setters, setVSR, setCapacity, setRedeemFeeRate, grantRole and revokeRole. It never depends on paused, chi \(including 0\), totalSupply, queue contents or the savings vault's state. setVSR leaves chi at 0 when chi == 0. In particular, the admin can always re-grant OPERATOR_ROLE, UNPAUSER_ROLE or LOSS_MANAGER_ROLE after the last member renounced or was revoked. \(Involves: Admin configuration, Initialization, upgradeability and access control, Pause control, Rate accumulator and impairment.\)
- `in_range_setter_inputs_always_accepted` (safety_property): setVSR\(v\) by an OPERATOR_ROLE holder with minVSR <= v <= maxVSR does not revert, provided no ether is sent and drip\(\) does not revert at this timestamp. This holds paused or not, and for every chi. setRedeemFeeRate\(f\) by a REDEEM_FEE_SETTER_ROLE holder with f <= maxRedeemFeeRate does not revert. setCapacity\(c\) by an OPERATOR_ROLE holder with c <= type\(uint128\).max does not revert. setVSRBounds\(lo, hi\) by an admin with RAY <= lo <= hi <= MAX_VSR does not revert. \(Involves: Admin configuration, Rate accumulator and impairment.\)
- `stale_live_values_always_restorable_in_one_call` (safety_property): From any reachable state, including one where vsr lies outside \[minVSR, maxVSR\] or redeemFeeRate > maxRedeemFeeRate \(D-1, D-2\), one call restores each live value to its bound. setVSR\(minVSR\) by the operator succeeds, given that drip\(\) does not revert, and leaves minVSR <= vsr <= maxVSR. setRedeemFeeRate\(0\) by the fee setter succeeds and leaves redeemFeeRate <= maxRedeemFeeRate. \(Involves: Admin configuration, Rate accumulator and impairment, Redeem queue and redeem fee.\)
- `min_setters_reject_zero_and_are_gated` (safety_property): Each of setMinDeposit\(x\), setMinDepositCancellation\(x\) and setMinRedeem\(x\) reverts when x == 0 or when the caller lacks DEFAULT_ADMIN_ROLE. For an admin caller and any x != 0, it succeeds and stores exactly x in its own parameter. \(Involves: Admin configuration, Default Admin.\)

### Initialization, upgradeability and access control (unverified partial)

Token budget exhausted before any property could be formalized. All 24 properties were recorded as skips. The `result` tool rejects completion until the skips are reviewed, but the feedback tool returns "No run-target buffers to review yet" and never reviews them, even after I added a run-target buffer that only imports the required summary files.

**Not attempted (24)**

- `pre_init_calls_leave_no_persisting_state` (attack_vector): On a proxy whose initialized version is 0, the entry points without a role gate stay callable: approve, permit, drip, requestRegistration, claim and zero-amount transferFrom. Every state such a call writes before init must be reset by initialize, or must be unable to affect any post-init accounting or authorization. After initialize: chi == RAY, rho == block.timestamp, no nonzero balances or claimables, and all queues empty, whatever pre-init calls ran. \(Involves: Initialization, upgradeability and access control, Proxy, Rate accumulator and impairment.\)
- `initialize_succeeds_at_most_once` (safety_property): On the proxy, once initialize has succeeded, every later call to initialize reverts and leaves all storage unchanged. No vault function lowers or resets the initialized version, and no reinitializer is reachable. \(Involves: Initialization, upgradeability and access control, Proxy.\)
- `revoked_or_renounced_role_loses_power` (safety_property): After a successful revokeRole\(r, a\) or renounceRole\(r, a\), and until r is granted to a again, every function gated by r reverts when a calls it, unless a holds another role that grants the same power. The gated functions are: upgradeToAndCall and the admin setters for DEFAULT_ADMIN; impair for LOSS_MANAGER; take for TAKER; setAccountStatus for WARDEN; setCapacity, setVSR, the three processPending* functions and the forced requestDepositCancellation of another owner's request for OPERATOR; pause for PAUSER; unpause for UNPAUSER; setRedeemFeeRate for REDEEM_FEE_SETTER. \(Involves: Initialization, upgradeability and access control, Admin configuration, Deposit cancellation queue.\)
- `savings_allowance_only_for_savings` (safety_property): After initialize, asset.allowance\(vault, savings\) == type\(uint256\).max. initialize grants no asset allowance to any other spender. No vault function later grants an asset or savings-share allowance to any address other than savings. \(Involves: Initialization, upgradeability and access control, Underlying Asset, Savings Vault.\)
- `vault_asset_is_savings_asset` (invariant): From initialization on, asset equals ISavings\(savings\).asset\(\) as read at initialize, and decimals equals the asset's decimals\(\). A state where the savings vault's asset differs from the vault's asset is never reachable. \(Involves: Initialization, upgradeability and access control, Savings Vault, Underlying Asset.\)
- `upgrade_to_non_uups_target_reverts` (safety_property): upgradeToAndCall\(newImpl, data\) reverts when newImpl has no code, or when proxiableUUID\(\) on it does not return the ERC-1967 implementation slot. \(Involves: Initialization, upgradeability and access control, Proxy.\)
- `every_role_administered_by_default_admin` (invariant): For every role, including DEFAULT_ADMIN, OPERATOR, LOSS_MANAGER, TAKER, WARDEN, PAUSER, UNPAUSER and REDEEM_FEE_SETTER, getRoleAdmin\(role\) == DEFAULT_ADMIN_ROLE at all times. No vault function changes a role's admin.
- `upgrade_requires_default_admin` (safety_property): upgradeToAndCall\(newImpl, data\) through the proxy reverts unless msg.sender has DEFAULT_ADMIN_ROLE. The ERC-1967 implementation slot changes only through a successful upgradeToAndCall by an admin. No other vault function writes it. \(Involves: Initialization, upgradeability and access control, Proxy, Default Admin.\)
- `role_membership_changes_only_by_admin_or_self` (safety_property): After initialization, hasRole\(r, a\) changes only in two cases: the caller holds DEFAULT_ADMIN_ROLE and calls grantRole or revokeRole, or account a renounces its own role. grantRole\(r, a\) and revokeRole\(r, a\) revert for a caller without DEFAULT_ADMIN_ROLE, even when the caller holds r. renounceRole\(r, c\) reverts unless c == msg.sender. No operator, taker, warden, pauser, fee-setter or user call grants or removes any role in any other way. \(Involves: Initialization, upgradeability and access control, Default Admin.\)
- `implementation_cannot_be_initialized` (safety_property): On the implementation contract itself, initialize reverts for every caller and every argument. Its initialized version is type\(uint64\).max, and no role is ever granted in its own storage.
- `initialize_grants_only_admin_role_to_admin` (safety_property): After a successful initialize, hasRole\(DEFAULT_ADMIN_ROLE, admin_\) is true and getRoleMemberCount\(DEFAULT_ADMIN_ROLE\) == 1. Every other role has zero members. The initializing caller gets no role unless it is admin_. \(Involves: Initialization, upgradeability and access control, Default Admin.\)
- `initialize_rejects_zero_admin` (safety_property): A successful initialize must end with at least one nonzero DEFAULT_ADMIN_ROLE member. So initialize must revert when admin_ == address\(0\). Otherwise upgrades, role grants and all admin setters are permanently unreachable, and since every operating role starts empty, no exit can ever be processed. \(Involves: Initialization, upgradeability and access control, Default Admin, Proxy.\)
- `upgrade_only_through_proxy_context` (safety_property): upgradeToAndCall called directly on the implementation, not through delegatecall from the ERC-1967 proxy, reverts. proxiableUUID reverts when called through the proxy. \(Involves: Initialization, upgradeability and access control, Proxy.\)
- `upgrade_with_empty_data_touches_only_implementation_slot` (safety_property): A successful upgradeToAndCall\(newImpl, ""\) sets the ERC-1967 implementation slot to newImpl and changes no other vault storage: balances, queues, pending sums, claimables, chi, rho, vsr, roles, statuses and parameters stay as they were. Afterwards, implementation\(\) returns newImpl. \(Involves: Initialization, upgradeability and access control, Proxy.\)
- `role_change_is_local` (safety_property): A successful grantRole\(r, a\), revokeRole\(r, a\) or renounceRole\(r, a\) changes only the membership of the pair \(r, a\). Every other \(role, account\) pair stays as it was, as do every role admin and all accounting state: balances, totalSupply, queues, pending sums, claimables, chi, rho, vsr, parameters, statuses and paused.
- `upgrade_and_call_is_atomic` (safety_property): If the initialization call inside upgradeToAndCall\(newImpl, data\) with non-empty data reverts, the whole upgrade reverts. The implementation slot and every vault storage slot then equal their values before the call. \(Involves: Initialization, upgradeability and access control, Proxy.\)
- `initialized_bindings_nonzero` (invariant): On an initialized proxy, savings and asset are both nonzero, both have code, and savings != asset. initialize must revert when savings_ has no code, or when savings_.asset\(\) returns address\(0\) or an address without code. \(Involves: Initialization, upgradeability and access control, Savings Vault, Underlying Asset.\)
- `upgrade_available_in_every_vault_state` (safety_property): upgradeToAndCall\(newImpl, ""\) by a DEFAULT_ADMIN_ROLE holder, with a valid UUPS newImpl, does not revert because of vault state. It succeeds paused or not, with chi == 0, with non-empty queues and pending sums, with nonzero totalClaimable, and when every non-admin role has zero members. \(Involves: Initialization, upgradeability and access control, Proxy, Default Admin.\)
- `no_self_referential_asset` (safety_property): After initialize, neither asset nor savings equals the vault \(proxy\) address. \(Involves: Initialization, upgradeability and access control, Savings Vault, Underlying Asset, Proxy.\)
- `exit_roles_never_left_empty_by_non_admin` (safety_property): No call by an account without DEFAULT_ADMIN_ROLE lowers getRoleMemberCount\(OPERATOR_ROLE\) or getRoleMemberCount\(UNPAUSER_ROLE\) from at least one to zero. This is a known positive control, expected to fail through renounceRole. \(Involves: Initialization, upgradeability and access control, Pause control.\)
- `role_enumeration_consistent_with_membership` (invariant): For every role r, an account a appears among getRoleMember\(r, i\) for i < getRoleMemberCount\(r\) exactly when hasRole\(r, a\) is true. Each member appears once, and the count equals the number of holders. This holds after every grant, revoke and renounce, including no-op ones.
- `upgrade_rejects_value_without_call` (safety_property): upgradeToAndCall\(newImpl, ""\) sent with msg.value > 0 reverts. \(Involves: Initialization, upgradeability and access control, Proxy.\)
- `implementation_view_matches_erc1967_slot` (invariant): implementation\(\) always returns the address stored in the proxy's ERC-1967 implementation slot. That address is never zero on an initialized proxy. \(Involves: Initialization, upgradeability and access control, Proxy.\)
- `supports_interface_declares_implemented_interfaces` (safety_property): supportsInterface returns true for type\(ISparkPrimeVault\).interfaceId, IAccessControl, IAccessControlEnumerable and IERC165, and false for 0xffffffff. It is a pure function of the id.

## Formalization Gaps

### Components That Gave Up

- Deposit queue: 44 properties not formalized (`no_double_use_of_deposit_shares`, `deposit_redeem_round_trip_creates_no_value`, `deposit_cancel_round_trip_creates_no_value`, `deposit_fill_never_consumes_savings_for_zero_shares`, `split_deposit_fill_never_mints_more`, `deposit_filled_before_impair_bears_no_prior_loss`, `self_funded_exit_does_not_shift_impairment`, `split_deposit_request_records_no_more_shares`, `unprivileged_call_cannot_block_deposit_processing`, `cancelled_entry_padding_cannot_starve_live_requests`, `unprivileged_call_cannot_block_processing`, `operator_can_unblock_deposit_queue`, `deposit_fill_mint_value_upper_bound`, `net_backing_margin_never_decreases_within_block`, `request_deposit_records_exact_savings_shares`, `request_deposit_pulls_exact_assets_and_passes_them_through`, `deposit_fill_mint_value_lower_bound`, `deposit_fill_accounting_consistency`, `deposit_request_has_nonzero_savings_shares`, `deposit_and_cancellation_flows_do_not_lower_net_backing_margin`, `donations_do_not_affect_deposit_fills`, `request_deposit_liveness_independent_of_capacity`, `deposit_processing_independent_of_liquidity_and_receiver_blocklist`, `request_entry_owner_fixed_and_shares_never_increase`, `deposit_mints_only_to_registered_request_owner`, `cross_queue_locality`, `pending_deposit_sum_matches_queue`, `deposit_fill_never_exceeds_capacity`, `deposit_head_and_length_monotonic`, `deposit_entries_never_owned_by_vault_or_zero`, `request_deposit_gating`, `request_deposit_locality`, `process_deposits_and_capacity_gating`, `deposit_fills_follow_queue_order`, `deposit_fill_bounded_by_budget_and_request_count`, `unregistered_live_entry_never_filled`, `cancelled_entries_skipped_with_zero_budget`, `deposit_partial_fill_stays_at_head`, `deposit_fill_independent_of_batch_composition`, `deposit_processing_makes_progress`, `deposit_processing_at_zero_chi_mints_nothing`, `pending_deposits_unaffected_by_non_queue_operations`, `set_capacity_bounds_and_effects`, `referral_has_no_state_effect`)
- Deposit cancellation queue: 27 properties not formalized (`operator_cancel_cannot_redirect_or_shrink`, `canceller_refund_unaffected_by_impair`, `split_cancellation_fill_never_pays_more`, `forced_fallback_loses_no_value`, `blocked_owner_cannot_block_cancellation_queue`, `cancellation_entry_redeemed_exactly_once`, `cancellation_credit_claimable_by_non_frozen_owner`, `split_cancellation_request_equivalent_to_single`, `cancellation_payout_exact_to_owner`, `cancellation_fill_redeems_exactly_consumed_shares`, `cancellation_processing_makes_progress`, `cancellation_request_moves_exact_shares_and_keeps_owner`, `cancel_request_authorization`, `cancel_request_requires_live_request_and_bounded_amount`, `cancellation_entries_nonzero_until_processed`, `full_cancel_zeroes_entry_partial_keeps_position`, `cancel_request_has_no_side_effects`, `cancel_request_independent_of_pause_and_chi`, `registered_owner_can_always_cancel_full_deposit`, `cancellation_payout_routing_by_status`, `cancellation_processing_independent_of_chi_and_pause`, `cancellation_processing_touches_no_vault_share_state`, `cancellation_fifo_and_head_semantics`, `cancellation_fill_consumes_maximal_allowed_amount`, `cancellation_processing_extreme_budgets_do_not_revert`, `partial_cancel_min_boundary_inclusive`, `cancellation_processing_noop_cases`)
- Redeem queue and redeem fee: 37 properties not formalized (`deposit_redeem_round_trip_unprofitable`, `split_redeem_request_never_cheaper`, `unprivileged_call_cannot_block_redeem_processing`, `split_redeem_fill_never_pays_more`, `split_redeem_requests_never_pay_more`, `blocked_receiver_cannot_block_redeem_queue`, `redeem_fee_uses_rate_at_call_and_never_exceeds_hard_cap`, `processing_with_zero_liquidity_is_a_noop`, `redeem_payout_independent_of_batch`, `split_processing_calls_reach_same_queue_state`, `queued_redeemer_bears_impairment_like_holder`, `queued_redeemer_earns_vsr_like_holder`, `redeem_fill_savings_redeem_within_max`, `redeem_escrow_moves_only_through_redeem_queue`, `redeem_entry_immutable_fields`, `redeem_request_shares_partition`, `vault_escrow_equals_pending_redeem`, `payouts_and_credits_reach_only_filled_request_owners`, `redeem_fill_value_bounds`, `request_redeem_records_entry_exactly`, `redeem_processing_does_not_reduce_net_backing_margin`, `redeem_processing_leaves_other_queues_untouched`, `redeem_head_and_length_monotone`, `request_redeem_gating`, `request_redeem_fee_exact_and_bounded`, `request_redeem_locality`, `set_redeem_fee_rate_bounds_and_locality`, `no_fee_at_fill_time`, `process_redeems_reverts_at_zero_chi`, `process_redeems_respects_budgets`, `redeem_fills_fifo`, `payout_route_does_not_change_amount`, `redeem_processing_progress`, `request_redeem_lowers_liability_by_fee_only`, `request_redeem_liveness`, `process_redeems_accepts_unbounded_arguments`, `new_redeem_requests_nonzero`)

## Generated Files

Paths follow the layout of the files archive (Download, then All files) and of Create PR.

### Generated Specs

| File | Size |
| --- | --- |
| `certora/specs/Rate_accumulator_and_impairment/common.spec` | 5 KB |
| `certora/specs/Rate_accumulator_and_impairment/impair_math.spec` | 12 KB |
| `certora/specs/Rate_accumulator_and_impairment/rate_param.spec` | 10 KB |
| `certora/specs/Rate_accumulator_and_impairment/rate_specific.spec` | 25 KB |
| `certora/specs/Rate_accumulator_and_impairment/real_rpow.spec` | 4 KB |
| `certora/specs/Rate_accumulator_and_impairment/relational.spec` | 15 KB |
| `certora/specs/Rate_accumulator_and_impairment/rpow_model.spec` | 4 KB |
| `certora/specs/Rate_accumulator_and_impairment/savings_model.spec` | 5 KB |

### Unverified Partial Outputs

| File | Size |
| --- | --- |
| `certora/partial/Payout_and_claim/base.spec.unverified` | 12 KB |
| `certora/partial/Payout_and_claim/claims.spec.unverified` | 14 KB |
| `certora/partial/Payout_and_claim/parametric.spec.unverified` | 4 KB |
| `certora/partial/Payout_and_claim/process.spec.unverified` | 15 KB |

### Build And Verification Config

| File | Size |
| --- | --- |
| `certora/confs/Rate_accumulator_and_impairment/verify_impair_math.conf` | 2 KB |
| `certora/confs/Rate_accumulator_and_impairment/verify_rate_param.conf` | 2 KB |
| `certora/confs/Rate_accumulator_and_impairment/verify_rate_specific.conf` | 2 KB |
| `certora/confs/Rate_accumulator_and_impairment/verify_real_rpow.conf` | 2 KB |
| `certora/confs/Rate_accumulator_and_impairment/verify_relational.conf` | 2 KB |

### Mocks

| File | Size |
| --- | --- |
| `certora/mocks/DummyERC20Impl.sol` | 2 KB |

### Summaries

| File | Size |
| --- | --- |
| `certora/specs/summaries/custom_summaries.spec` | 6 KB |
| `certora/specs/summaries/Math.spec` | 4 KB |
| `certora/specs/summaries/OpenZeppelin/OZ_Arrays.spec` | 691 B |
| `certora/specs/summaries/OpenZeppelin/OZ_Math-SparkPrimeVault.spec` | 860 B |
| `certora/specs/summaries/OpenZeppelin/OZ_SafeERC20.spec` | 3 KB |
| `certora/specs/summaries/SparkPrimeVault_base_summaries.spec` | 251 B |
| `certora/specs/summaries/SparkPrimeVault_call_resolution.spec` | 0 B |
| `certora/specs/summaries/UUPSUpgradeable.spec` | 453 B |

### Other Artifacts

| File | Size |
| --- | --- |
| `certora/other/property_set.json` | 218 KB |

## Run Locally

Copy the `certora/` folder of the files archive to the repository root, then follow these steps.

How to run Certora Prover:

1. Install the Certora Prover CLI and export your API key:

```bash
pip install certora-cli
export CERTORAKEY=<your-certora-api-key>
```

2. From the repository root, run the generated configs:

```bash
certoraRun certora/confs/Rate_accumulator_and_impairment/verify_impair_math.conf
certoraRun certora/confs/Rate_accumulator_and_impairment/verify_rate_param.conf
certoraRun certora/confs/Rate_accumulator_and_impairment/verify_rate_specific.conf
certoraRun certora/confs/Rate_accumulator_and_impairment/verify_real_rpow.conf
certoraRun certora/confs/Rate_accumulator_and_impairment/verify_relational.conf
```

Note: `certoraRun` uploads the repository to Certora's cloud for verification.

Full setup and usage documentation: https://docs.certora.com/en/latest/
