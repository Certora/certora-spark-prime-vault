Verdict: REJECT

Unit: redemptions-and-fees (suite certora/properties/redemptions-and-fees.property-suite.json), round 3.

## What I checked
- Round-2 required changes 1-5, one by one (below).
- Job sources, downloaded with `prover-cli --download-sources`:
  - run 6 p1 (1e6a90a1), run 7b (9215c265) and run 9 (117f2da8).
  - Local `redemptions-and-fees.spec` vs run 6/7b: `diff` shows only r6 lines 354-407 deleted. That is the P-36 comment and rule; the closing `}` at local line 354 is the former line 408. Every other line is byte-identical. Run 7b's copy is identical to run 6's.
  - Run 9's `redemptions-and-fees.spec`, `redemptions-and-fees-p36.spec` and `redemptions-and-fees-p4.conf` are byte-identical to the local files.
  - invariants.spec, share-supply.spec, scene.spec, scene-accounting.spec and both harnesses are identical in runs 6 and 9. `src` differs only in banner mojibake.
- Run 9 verdicts: P-36 VIOLATED, envfreeFuncsStaticCheck VERIFIED. I read the full counterexample (start storage, both runs).
- `validate-properties`: rc 0, no errors or warnings. Tags match property_rules.
- Source: src/SparkPrimeVault.sol 252-265, 413-458, 495-518, 561-590, 910-912, 974-998. invariants.spec 130-155. threat_model.md lines 71, 82, 179, 214 and 263. design.md D-6 and Q-8.

## Round-2 required changes
1. **NOT MET.** P-36 must be shown from a reachable start state, and run 9 still starts from an unreachable one (criterion 3).
2. Met. The preamble (commentary lines 1-9) was rewritten.
3. Met. P-20's final_status cites run 4 00ebe303 for non-vacuity and says run 7b's sanity check was still RUNNING when it halted.
4. Met. All 4 P-24 rules are marked "expected-to-fail (prover limitation)". The status records the ERROR "timed-out" vs TIMEOUT split, says no timeout-reduction fix was applied, and says the resolver was unavailable (401).
5. Met. The ledger (commentary 60-65) gives a per-rule reason why the `compoundAtRay` revert drop is harmless. The P-20 reason (no `_rpow` evaluation under `requireDrippedThisBlock`) is correct against src 720 and 927-930.

## 1. Code smells
No issue.

## 2. Guideline compliance
No issue.

## 3. Precondition validity
**Finding (P-36, blocking).** The run-9 start state contradicts two proven invariants.

The trace has:
- `_depositCancellationRequests.length == 0`
- `processedDepositCancellationCount == 0`
- `pendingCancelledDepositSavingsShares == 2^256-1`
- ghost `usum cancellationSharesById == 2^256-1`

Two VERIFIED invariants in invariants.spec rule this out:
- `cancellation_units_only_in_pending_range(id)` (invariants.spec:144) forces `cancellationSharesById[id] == 0` for every `id >= length`. With an empty queue, that is every id.
- `pending_cancellation_total_matches_queue` (invariants.spec:131) then forces `pendingCancelledDepositSavingsShares == 0`.

What the rule includes:
- requireStructure includes `pending_cancellation_total_matches_queue`.
- It does not include the parametric `*_units_only_in_pending_range` invariants. The prover therefore placed the ghost mass on ids outside the queue.

Consequences:
- The commentary (line 97) and property_rules P-36 final_status say "no proven invariant bounds the pending totals". That is false.
- This value is load-bearing. With the real pending total of 0, "free backing ≤ 0" forces the vault's savings balance to 0, not 3. That removes the pre-existing liquidity that paid the fill.

**Finding (P-36, secondary).** The asset ledger is still inconsistent.
- `AssetHarness.balanceOf`: vault 1, M 3, savings vault 4. That is 8 in total, against `totalSupply == 4`.
- `requireRealisticMagnitudes` (spec:118) bounds each balance by the supply separately, not their sum.
- AssetHarness conserves the sum of balances = totalSupply. Bound the sum over the distinct scene accounts the rule touches: vault, savings vault and M.

## 4. Overconstrained inputs
No issue.
- The new P-36 requires are sound:
  - M ≠ savings vault/asset.
  - `minRedeem`, `minDeposit` > 0, because `_setMin*` rejects 0 (src 952-968).
  - Vault-owned entries head..head+4 are impossible: the only writer is `push(Request(msg.sender, …))` at src:581, behind the REGISTERED check at src:567, and `reserved_accounts_stay_unregistered` is proven.
- None of them excludes the property's scenario.

## 5. Trivializing or unfaithful models
No issue. The ledger change is accepted. P-36's ledger reason is also correct: run 9 has `rho` ≥ now, so there is no `_rpow` call.

## 6. Manifest errors
Finding: the P-36 Expected-to-fail section and the property_rules final_status call run 9 a demonstration of SPK-01. Its start state is unreachable (criterion 3). The text must not record the finding as shown until a reachable counterexample exists.

The mechanism text (commentary 91-94) is otherwise accurate. It says the fill was already payable before M's deposit, and I confirmed this:
- `convertToShares(3) = 3·RAY / (3·RAY − 2) = 1`, which equals the whole 1-share fill.
- So the trace shows TS-2 (a fill paid from other claims' pooled backing, D-6) together with a pre-loss exit. It does not show TS-7 (a self-funded exit).

## 7. Meaningful contract interaction
No issue.

## 8. Property coverage
No issue with the encoding. The rule matches the user text of P-36:
- free backing ≤ 0 as in design.md §4.
- same L in both runs.
- fee not forced.
- three distinct callers.
- one block.
- the T-5 tolerance is sourced.

On the orchestrator's question (b):
- "Free backing ≤ 0" is `savings.balanceOf(vault) ≤ pendingDeposit + pendingCancelled`.
- `availableLiquidAssets()` is `savings.maxWithdraw(vault)` (src 910-912). It does not subtract the pending totals (D-6).
- So whenever pending totals are positive and the vault still holds those shares, pooled backing can fund a redeem fill under the premise.
- threat_model §6 note 4 ("then only M's own deposit can fund her redeem") does not follow from the premise. It is an informal gloss, not part of the property text.
- A reachable TS-2 path therefore violates P-36 as stated. Both TS-2 (threat_model:71) and TS-7 (:82) are listed under SPK-01, so the SPK-01 attribution is acceptable once the trace is reachable, provided the report keeps saying the deposit was not needed.
- Requiring that the vault's savings balance come only from M's deposit would narrow the property. Do not add it.

On question (c): closing P-36 as expected-to-fail (finding SPK-01) on run 9 is not justified.
- SKILL.md "Completion" (b) requires the violation to be shown in a run, and "a finding is never closed on reading the code alone".
- The claim that the mechanism needs only a pending total ≥ 3 is reasoning, not a run.
- If no run remains, report P-36 as "VIOLATED only from a start state that contradicts proven invariants. The SPK-01/TS-2 mechanism is argued but not demonstrated." That is an open coverage gap (CLOSED_AT_CAP), not a confirmed finding.

## Required changes
1. In redemptions-and-fees-p36.spec, constrain the pending ranges with the proven parametric invariants, either as `requireInvariant` per id or as a quantified `require` citing them:
   - `require forall uint256 id. (id < processedDepositCancellationCount || id >= _depositCancellationRequests.length) => cancellationSharesById[id] == 0`, citing `cancellation_units_only_in_pending_range`.
   - The same for deposits (`deposit_units_only_in_pending_range`) and redeems (`redeem_units_only_in_pending_range`).
2. Replace or extend `requireRealisticMagnitudes` in the P-36 rule so that the sum of the asset balances of the vault, the savings vault and M (all distinct) is ≤ `redeemAsset.totalSupply`. AssetHarness conserves the sum.
3. Re-run P-36 alone. If it is VIOLATED, rewrite the Expected-to-fail bullets and the property_rules final_status from the new trace:
   - who funds the fill: M's deposit or pooled pending backing (TS-2 vs TS-7).
   - whose entry is filled.
   - the amounts.
4. Delete the false claim "no proven invariant bounds the pending totals" (commentary:97 and property_rules P-36 final_status).
5. If no run is left: do not record P-36 as a demonstrated finding. Record it as in criterion 8 (c), and close the unit CLOSED_AT_CAP.
