Verdict: ACCEPT

# Deposits review, round 4 (final round under the cap)

## What I checked

- Read: `deposits-requests.spec`, `deposits-p5.conf`, `property_rules.json`, commentary "Round 4", round-3 verdict, src :190-210 / :491-584 / :949-968, `SavingsVaultHarness.sol`, threat_model.md TS-10 (:92) and P-39 row (:182), design.md C10 (:294), A-14.
- p5 job f57dd58a: `--download-sources` and a compare against disk.
  - Spec, conf, scene, harness and summary files are byte-identical.
  - `SparkPrimeVault.sol`, OZ `Math.sol` and `Arrays.sol` differ only in non-ASCII comment bytes (mojibake). Every ASCII line is equal, and the line counts are equal.
  - So the run of record is the current text.
- p5 verdicts and both counterexamples re-read with prover-cli: requestDepositCancellation VERIFIED (no sanity failure under `rule_sanity: basic`); requestDeposit and requestRedeem VIOLATED.
- `validate-properties`: no error, no warning. The P-39 tags (`deposits-requests.spec:new_requests_have_nonzero_shares_initialized`, `deposits.spec:new_requests_have_nonzero_shares`) match `property_rules`.
- deposits.spec (Dec 11 19:33) and confs p1-p4 (Dec 12 08:53) are unchanged since round 3, so the p1-p4 runs of record accepted in round 3 stay current.

## Round-3 required changes

1. **P-39 premises and rerun: satisfied.**
   - Minimums: `minDeposit`, `minDepositCancellation` and `minRedeem` are nonzero. The only writers are the setters at :955/:961/:967, which revert on 0 at :953/:959/:965, and `initialize` calls all three (:201-203). This is a sound premise and not a narrowing: with minimums of 1 the deposit and redeem violations remain.
   - Callers: the caller is not the vault (no `this.` call in src) and not the savings vault or the asset (A-14, threat_model.md:43). These callers never reach these entry points, so no case is hidden.
   - Each leaf is classified from the new trace:
     - Cancellation: VERIFIED, as threat_model.md:182 expects. The full cancel copies a nonzero amount (:532), and a partial cancel needs at least `minDepositCancellation`, which is at least 1 (:550).
     - Deposit: `requestDeposit(1)` with `minDeposit` = 1 and a REGISTERED caller. Savings `deposit` computes `1*RAY/(RAY+1)` = 0 (harness :91, a copy of v1.0.1), so the entry stores 0. This is TS-10 "a deposit of at least minDeposit can receive zero savings shares" [CODE 508-510].
     - Redeem: `requestRedeem(1)` with `minRedeem` = 1 and fee rate 19265. `_divUp` gives 1, so `queuedShares_` = 0. This is TS-10 "a one-share redeem can lose everything to the fee" [CODE 575-581].
   - Expected-to-fail (finding C10) is explicit in `property_rules`.
2. **One run of record per part: satisfied.** p1 a75b3a67, p2 c0e354b9, p3 3c13d205, p4 f3156678, p5 f57dd58a. The commentary table and `_runs_of_record` agree, and nothing mixes in results from 3eff8083.
3. **Minor item: satisfied.** The P-16/P-17/P-31 `partial_reason` names the `upgradeToAndCall` exclusion and the 3-iteration bound.

## Old P-39 rule in deposits.spec: acceptable, keep the tag

- SKILL.md:383 requires every rule that formalizes a property to be tagged. Removing the tag while keeping the rule would break that rule.
- Removing the rule would change deposits.spec and invalidate the four p1-p4 runs of record. Round 3 explicitly allowed moving P-39 to a separate file for this reason.
- `property_rules` records it as superseded and not counted, with the reason: unreachable pre-states, meaning a zero minimum or the vault as caller.
- The report must list its a75b3a67 VIOLATED verdict neither as a finding nor as a verdict for P-39.

## Criteria

1. **Code smells:** no issue. The new spec is 41 lines, with one parametric rule filtered to the three request functions.
2. **Guideline compliance:** no issue. Each `require` has a reason string, and the queue selection is total over the filter.
3. **Precondition validity:** no issue. The premises are discussed above. The rule assumes no invariants and no healthy-sleeve premise. This weakens the assumptions, so the VERIFIED cancellation leaf is the stronger result.
   - Non-blocking: both counterexample start states contain unreachable values that the violation does not depend on:
     - deposit: savings `vsr` = 0, the vault's `chi` = 0, and asset/savings balances above supply;
     - redeem: vault `totalSupply` = 1 while the vault holds 22114 shares, and `chi` = 0.
   - A reachable witness for each:
     - deposit: v1.0.1 with `chi` = RAY and `vsr` in (RAY, MAX_VSR]. After 1 s the price is above RAY, so 1 asset mints 0 shares;
     - redeem: any holder of 1 share, with `0 < redeemFeeRate <= maxRedeemFeeRate` (:465).
   - The commentary could state this witness. That is not required.
4. **Overconstrained inputs:** no issue. `calldataarg` is unconstrained, and `id` is free over the appended range.
5. **Trivializing or unfaithful models:** no issue. The savings harness `deposit` rounds down without a zero-share guard. This is the v1.0.1 behaviour that the threat model's "if the savings model can mint zero" refers to. The ledger is unchanged.
6. **Manifest errors:** no issue. The `property_rules` P-39 counterexample text matches both traces (assets 1, price RAY+1, rate 19265, fee 1).
7. **Meaningful contract interaction:** no issue. Each leaf runs the real request function end to end, including the real savings `deposit` and the real fee burn.
8. **Property coverage:** no issue. All three request functions are covered:
   - cancellations VERIFIED;
   - deposits and redeems VIOLATED, as the KNOWN-VIOLATION that P-39 is filed as (TS-10 / C10).

   The rest of the unit is unchanged from round 3 and stays accepted, with these closing statuses:
   - findings: P-37 (L-17) and P-39 deposit/redeem (C10);
   - documented behaviour: the P-27 literal deposit rule (D-4);
   - prover limitations: P-21, P-27 cancellations, P-27 redeems;
   - gaps: `upgradeToAndCall` for P-27, P-16, P-17 and P-31.

## Required changes

(none)
