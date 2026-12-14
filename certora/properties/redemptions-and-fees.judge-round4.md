Verdict: REJECT

Unit: redemptions-and-fees (suite certora/properties/redemptions-and-fees.property-suite.json), round 4 (final, at the round cap). Only P-36 was open.

## What I checked
- Run 10 (21488b82) verdicts: P-36 VIOLATED, envfreeFuncsStaticCheck VERIFIED. I read the full counterexample: start storage, ghost sums, and every call in runs A and B.
- Run 10 sources (`--download-sources`): `redemptions-and-fees.spec`, `redemptions-and-fees-p36.spec`, invariants.spec, share-supply.spec and both harnesses are byte-identical to the local files. The main spec is therefore unchanged since round 3, which checked it against runs 6/7b/9. Confs p1-p3 were not edited after round 3 (mtimes).
- `validate-properties`: rc 0, no errors or warnings.
- Source: src/SparkPrimeVault.sol 215-245, 286-294, 413-458, 464-466, 495-590, 716-729, 926-930. SavingsVaultHarness.maxWithdraw (84-88). invariants.spec 100-160. threat_model.md P-36 (179), §6 note 4 (214), TS-2/TS-4/TS-7, §7 (263, 269, L-01, L-02). design.md T-5.

## Round-3 required changes
1. **Written but ineffective.** The three quantified `require forall id. … => *SharesById[id] == 0` are in p36.spec:25-30, but the solver does not link them to the `usum` ghost. Run 10 again starts with a phantom pending cancellation (criterion 3).
2. Met. p36.spec:34-36 bounds the sum of the three asset balances.
3. Re-run done (run 10). The records were rewritten, but from an unreachable trace (criteria 3 and 6).
4. Met. The false sentence is gone.
5. Applies now: no run is left (see required change 1).

## 1. Code smells
No issue.

## 2. Guideline compliance
No issue.

## 3. Precondition validity
**Finding (P-36, blocking).** The run-10 start state contradicts two VERIFIED invariants, and that value is load-bearing.
- The trace has:
  - `_depositCancellationRequests.length == 0`
  - `processedDepositCancellationCount == 0`
  - `pendingCancelledDepositSavingsShares == 1`
  - ghost `usum cancellationSharesById == 1`
- `cancellation_units_only_in_pending_range` (invariants.spec:144) makes every id ≥ length (here every id) hold 0. `pending_cancellation_total_matches_queue` (invariants.spec:131) then forces the pending total to be 0, not 1.
- The forall `require` at p36.spec:27-28 evaluates to true in the trace, yet the sum is 1. The prover does not derive "all entries 0 ⇒ usum 0" from a quantified `require`, so this is exactly the round-3 defect again.
- Why it is load-bearing:
  - With the real total of 0, the premise "free backing ≤ 0" forces `savings.balanceOf(vault) == 0` before M's deposit. In the trace that balance is 1 share (5 assets).
  - After M's `requestDeposit(7)`, the vault then owns 1 savings share. `maxWithdraw = min(9, 5) = 5` and `convertToShares(5) = 2` (not 4).
  - The fill is 2 shares. `convertToAssets(2) = 4`, and savings `convertToShares(4) = 0`.
  - Run B ends with supply 4 and totalAssets 9. `impair(6)` gives chi 0.75·RAY, so H's value is 1, against 2 in run A.
  - `(2−1)·RAY < 6 + RAY` holds, so the assertion holds. Corrected for the unreachable value, this trace does not violate P-36.
- The generator's statement that the start state satisfies every proven invariant is false.

(a) **`rho > block.timestamp`: coincidental, does not matter.**
- In the prime vault, `rho` is read only in `drip` (src:718-723) and `nowChi` (src:928-929). Both branch on `timestamp <= rho` / `timestamp > rho`. At timestamp 0 both branches are the same for rho = 1 and rho = 0: no accrual, chi returned unchanged, `rho` never written. The trace confirms this; every drip returns early.
- Every step is in timestamp 0 (sameBlock). The rule never reads `rho`. `rho` and `chi` share a slot, but `chi` is stored independently.
- The same state with `rho := 0 == now` therefore executes identically. rhoMonotoneNotInFuture is respected up to an irrelevant value.

(b) **Other start values.**
- Reachable:
  - `redeemFeeRate` 4 > `maxRedeemFeeRate` 0. `setMaxRedeemFeeRate` does not clamp the fee (src:215-218, L-02/D-2).
  - prime `vsr` > `maxVSR`. `setVSRBounds` leaves `vsr` out of bounds (L-01/D-1), and `vsr` is unused without accrual.
  - 0x106 not REGISTERED while owning the head redeem entry: a warden status change after the request (src:286-294).
  - `processedRedeemCount` 1 with length 2.
  - M = `blockedReceiver`: M is never paid in the trace.
  - asset `totalSupply` 2^128−1.
  - The savings vault holds 2 liquid assets against a 5-asset liability: a taker withdrawal.
- **Unreachable:** `pendingCancelledDepositSavingsShares = 1` with an empty cancellation queue (criterion 3 above).

## 4. Overconstrained inputs
No issue. The new requires (p36.spec:25-51) are consequences of proven facts or of the setters, and none of them excludes the property's scenario.

## 5. Trivializing or unfaithful models
No issue. One stale word: commentary:65 says "the run-9 counterexample does not accrue". Run 10 does not accrue either (part (a)), so the reasoning still holds.

## 6. Manifest errors
**Finding.** The records say what the trace does not support:
- property_rules P-36 `final_status` and `prior_runs` ("reachable start state per proven invariants").
- commentary "Expected-to-fail" for P-36 ("Shown in run 10", "Premises in force … pending-range facts", and "That share backs the pending cancellation").

Those records present SPK-01 as demonstrated from a reachable state. It is not.

The mechanism text is otherwise faithful to the trace:
- M's entry is fee-only.
- 0x106's entry is filled for 3 shares, and 0x106 is credited 5 assets as a claim.
- `maxWithdraw` rises from 2 to 9.
- H goes from 2 to 0.

## 7. Meaningful contract interaction
No issue.

## 8. Property coverage
- The encoding matches threat_model P-36. The T-5 tolerance is sourced (design.md T-5) and correctly encoded as `(valueA−valueB)·RAY < supplyA + RAY`, which I accepted in rounds 2 and 3.
- (c) Would the trace violate P-36 as stated, if it were reachable? Yes. P-36 does not require that M's own entry be filled, so a fill of an earlier queued entry (0x106's), paid from liquidity that M's deposit created, falls within the property.
- But this is not SPK-01 as §7 states it ("a holder funds **her own** redeem").
  - M's exit is fee-only. M receives nothing.
  - The beneficiary is 0x106, which exits at the pre-loss chi into a claim that `impair` cannot reach.
  - M's deposit backing and pooled backing pay for that exit. This is TS-2 (D-6, M-01) plus TS-4, using TS-7's lever.
  - Filing it under SPK-01 is acceptable only as "SPK-01 / M-01 mechanism, exiting party a third-party queued redeemer". The commentary already says so.
- None of this can be recorded as demonstrated, because the start state is unreachable.

## Required changes
1. Record P-36 as **"VIOLATED only from a start state that contradicts a proven fact; SPK-01 argued, not demonstrated."**
   - Rewrite property_rules P-36 `final_status` and the run-10 `prior_runs` line, and the commentary Expected-to-fail P-36 bullets.
   - Name the fact. Run 10 has `pendingCancelledDepositSavingsShares` = usum = 1 with an empty cancellation queue, which contradicts `cancellation_units_only_in_pending_range` + `pending_cancellation_total_matches_queue` (both VERIFIED). The quantified requires in p36.spec:25-30 do not constrain the `usum` ghost.
   - State that the value is load-bearing: with it corrected, the fill is 2 shares for 0 savings shares and H loses 1, within T-5.
   - Keep the `rule_status` out of "expected-to-fail (finding SPK-01)". Mark it as an open coverage gap.
   - The orchestrator closes the unit CLOSED_AT_CAP.
2. Remove "reachable start state per proven invariants" and "Shown in run 10" wherever they appear. Change commentary:65 "run-9" to "run-10".
