# Redemptions and fees

Specs:
- `certora/specs/redemptions-and-fees.spec`: P-12, P-19, P-20, P-22, P-24.
- `certora/specs/redemptions-and-fees-p36.spec`: P-36. It imports the main spec for its helpers; the main spec's rules are not run from it.

Confs: `certora/confs/redemptions-and-fees-p1..p4.conf`.

The round-1 notes are superseded by the Round 2 section below.

## Round 2

Spec `certora/specs/redemptions-and-fees.spec` replaces `redeem-accounting.spec` (deleted, as are `redeem-accounting-p1.conf` and `redeem-accounting.property_rules.json`, consolidated into `redemptions-and-fees.property_rules.json`). Parts: `redemptions-and-fees-p<N>.conf`; partition in the final run below.

### Counterexample classification of the round-1 failures
- P-12 (violated, round 1): unreachable pre-state. The "user" was the vault itself, marked REGISTERED. Killed by `reserved_accounts_stay_unregistered` (vault status NONE, so its requestDeposit reverts). Round 2 run 1 then timed out; the fix was drip-state normalization (below).
- P-20 (violated, round 1): unreachable pre-state. `vsr` < RAY (broke `rate_state_is_sane`), `processedRedeemCount` > queue length (broke `heads_within_queue_lengths`), and a timestamp above 2^64, so `uint64` truncated `rho` and a second drip in the same block accrued again. Killed by the structural invariants and `timestamp <= max_uint64`.
- P-24 (violated, round 1): unreachable pre-state. Timestamp above 2^64 (truncated `rho`), `vsr` < RAY, and the savings-model `vsr` < RAY. Round 2 runs 1 and 3 hit two more artifacts:
  - The `sharesByOwner[vault]` mirror was not tied to `balanceOf[vault]`. Fixed by restating the Sload-hook equality.
  - The head owner's account-status byte was undeclared, so the enum read panics. A CVL enum comparison does not constrain that raw slot. Fixed with the getter-readability helper, which rests on `deposit-cancellations.spec:account_status_stays_readable`. Requested as structural invariant `account_status_is_declared`.
- P-22 (timeout twice in round 1; twice more in round 2): prover limitation, see below.

### What each rule proves
- P-12 `deposit_redeem_round_trip_creates_no_value`: the four calls in one block, for an arbitrary user with no pending entry and no claim. Asserts asset balance plus claim ≤ starting balance. Strict.
- P-19 `redeem_fill_burns_exactly_filled_shares`: unchanged, verified.
- P-20 `queued_redeemer_bears_impairment_like_holder`: R holds exactly `s` (the property's "holder R with s shares"), fee 0, not paused, one block. "Enough liquidity" is encoded as: run A fully settles R's request. Run B must not revert, must settle the same request id and must pay exactly the same. Strict equality.
- P-22 `split_redeem_fill_never_pays_more_{direct,claimable}`: both branches start from the same state, with `maxRequests = 1`. Burns are measured as supply decrease (P-19), and x = x1 + x2. The two rules are a case split on the payout path (`payoutGoesDirect`) and together cover every head owner. Strict (T-11).
- P-24: clause 1 `redeem_processing_makes_progress`. The three "this holds when" cases each get a rule: `_blocked_owner` (REGISTERED head owner equal to the blocked receiver), `_fee_only_head` (head shares 0) and `_zero_savings_fill` (`savings.convertToShares(convertToAssets(fill)) == 0`).
  - Every listed condition is in the rule. A-16 covers asset/savings supply ≤ 2^128 and `nowChi() ≤ 2^128`.
  - "`drip()` does not revert" is checked by a dry run, and the call under test starts from the restored pre-drip state.
  - The savings `drip()` dry run is A-2: SparkVault v1.0.1 `redeem` starts with `drip()`.
  - Loop-bounded (`loop_iter` 3). Labelled bounded.
- P-36 `self_funded_exit_does_not_shift_impairment` (new, good direction): runs A and B exactly as in threat_model.md P-36 and §6 note 4. Same L, `impair` succeeds in both runs (plain calls), fee not forced to zero, free backing ≤ 0. M is REGISTERED with no role, H is a distinct holder taking no action, and the three callers are distinct.
  - Tolerance T-5 (design.md §7): shortfall < totalSupply/RAY + 1. For an integer shortfall this is the same as the code's ceil(totalSupply/RAY) bound. It uses run A's supply at its `impair`, the larger and so more lenient bound.
  - KNOWN-VIOLATION SPK-01.

### Assumptions (each justified at the require)
- `requireStructure`: the proven invariants listed in property_rules, plus the vault's share-mirror equality.
- `timestamp <= max_uint64`: both vaults store `rho` as uint64.
- Savings model state: `RAY <= vsr <= MAX_VSR`, `chi >= RAY`, `rho <= now`. SparkVault v1.0.1 initializes these and its setter enforces them (A-5).
- Hook mirror equalities (`requireShareMirror`, `requireRedeemMirror`): the share-supply / invariants Sload hooks impose them on every contract read. CVL reads bypass the hooks, so the rules restate them.
- Drip-state normalization (`requireDrippedThisBlock`, P-12, P-20, P-22 only):
  - Each sequence's first vault call drips first, and every savings read sees the `nowChi()` that the first savings `deposit`/`redeem` drip stores. So a state with `rho` < now behaves like the state with `chi := nowChi()`, `rho := now`, with `chi` arbitrary.
  - It removes only paths where a drip's event arithmetic reverts, and savings prices ≥ 2^192 (uint192 truncation at storage, unrealistic).
  - Recorded as a WLOG reduction, not a narrowing.
- Narrower parts: none intended. P-24's case rules restrict to their case by design (clauses 2-4).

### Prover limitation: P-22
- Round 1: two timeouts.
- Round 2 fix 1: drip-state normalization plus a case split on the payout path. Both rules TIMEOUT (run 1).
- Round 2 fix 2: the NIA solver strategy (`-backendStrategy singleRace -smt_useLIA false -smt_useNIA true -depth 0`, 10 z3 seeds). Both TIMEOUT (run 2).
- The core is superadditivity of three nested floor-divisions with two symbolic prices, i.e. nonlinear integer arithmetic.
- The Timeout Resolver was unavailable (the Runs API rejected the org key, 401).
- Closed expected-to-fail: prover limitation.

### Model ledger
- AssetHarness (6-dec USDC model): the rules see its code. It moves exact amounts and reverts for a zero address or the one `blockedReceiver` (never the vault or savings vault), per A-8/A-9/A-10. Underflow and overflow are checked. Omitted relative to real USDC: pause and blacklist of more than one address (L-09 token-wide pause, out of scope per threat_model).
- SavingsVaultHarness (spark-vaults-v2 v1.0.1 `SparkVault.sol` at 0a686ba): the rules see its code for `deposit`, `redeem`, `maxWithdraw`, `maxRedeem`, `convert*`, `drip`, `transfer`. The `_rpow` summary `compoundAtRay` (scene.spec) is deterministic and monotone in elapsed time for base ≥ RAY. State assumptions are listed above. No callbacks (A-14).
- SafeERC20 is linked to the token models via scene.spec CVL functions, which propagate reverts.
- `compoundAtRay` (the scene.spec summary of `_rpow` in both vaults) drops the real `_rpow`'s overflow reverts. Why that is harmless, per rule:
  - P-20 (verified; asserts that run B does not revert) and P-22: under `requireDrippedThisBlock`, `block.timestamp == rho` for both vaults. `nowChi()` and `drip()` then take the no-accrual branch (src 720, 927-930; SavingsVaultHarness.sol 46-58), so `_rpow` is never evaluated.
  - P-12: same normalization, so `_rpow` is never evaluated.
  - P-24: the prime and savings `drip()` dry runs use the same arguments (vsr, elapsed time) as the drips inside `processPendingRedeems`. `drip() does not revert` is a premise of the property, and A-2 covers the savings side. A dropped `_rpow` revert would only have removed paths that the premise already excludes.
  - P-19: needs no price. It only compares supply and pending deltas.
  - P-36: a violation search. A dropped revert adds behaviours only where the real code would revert, and the run-10 counterexample does not accrue (`rho` ≥ now), so `_rpow` is not called.

### Expected-to-fail
- P-36: open coverage gap. VIOLATED only from a start state that contradicts a proven fact; SPK-01 argued, not demonstrated. Run 10: https://prover.certora.com/output/7508195/21488b822b6d4623a88591ec31528111, spec `redemptions-and-fees-p36.spec`.
  - The contradicted fact:
    - Run 10 starts with `pendingCancelledDepositSavingsShares` = usum `cancellationSharesById` = 1 while the cancellation queue is empty.
    - That contradicts `cancellation_units_only_in_pending_range` together with `pending_cancellation_total_matches_queue` (both VERIFIED): with an empty queue every id is out of range, so the total must be 0.
    - The quantified pending-range requires in p36.spec (lines 25-30) constrain each ghost entry but not the `usum` ghost, so the prover could still choose usum = 1.
  - The value matters:
    - That spurious pending cancellation makes free backing ≤ 0 hold while the vault holds 1 savings share.
    - With the total corrected to 0, the fill is 2 shares for 0 savings shares, and H loses 1 asset, within the T-5 bound.
    - So no reachable violation has been shown.
  - What the trace shows, recorded as the judge described it:
    - M's `requestDeposit(7)` raises `maxWithdraw` from 2 to 9 assets.
    - The operator then fills 3 shares of the queued head entry of 0x106 at the pre-loss `chi`, crediting 0x106 a claim of 5 assets. M's own entry is fee-only.
    - `impair(6)` then lands on 3 shares instead of 6.
    - This is a third-party exit (0x106) through M's deposit and pooled backing: TS-2 / D-6 together with TS-4, using TS-7's lever. It is not M's own redeem.
  - History: runs 6, 8, 9 and 10 all started from states that contradict proven facts or the model.
    - run 6: asset balances about 2^255;
    - run 8: M was the savings vault, `minRedeem` was 0, and a head entry was owned by the vault;
    - run 9: the pending-cancellation ghost mass sat outside the queue range;
    - run 10: the pending total contradicts an empty queue (above).
  - The unit closes CLOSED_AT_CAP.
- P-22: prover limitation (above).

### Round 2 final runs
- Final full run (run 6), 3 parts. These rules and invariants are every declaration in the spec, each exactly once.
  - p1 1e6a90a1: P-19, P-24 ×4, P-36 (since moved to p4), P-20. Default solver.
  - p2 4b33f727: P-12 ×2. NIA strategy.
  - p3 bb9f8897: P-22 ×2. NIA strategy.
- p1 hit the 30-min job cap. P-20 and P-24 "did not run" (ERROR, BlockingCoroutine cancelled).
- Both full runs were used, so run 7 re-ran exactly those five rules from the unchanged spec text: job 060bf125 (P-24 ×4) and job 9215c265 (P-20). Run 7 results are in property_rules.
- P-12 fix 2: payout-path case split (`_direct` / `_claimable`) plus the NIA strategy. Both still TIMEOUT in run 6, after 2 principled fixes, so closed as a prover limitation.
- P-36 was moved to `certora/specs/redemptions-and-fees-p36.spec` (conf p4), at the judge's request, so that the main spec and its run of record stay unchanged. Removing it from `redemptions-and-fees.spec` deleted only the P-36 comment and rule at the end of the file; every other line is byte-identical. Current verdict: see Expected-to-fail.
- Run 7 (re-run of the rules cut in run 6, unchanged text):
  - P-20 VERIFIED (9215c265).
  - P-24's four rules TIMEOUT (060bf125). Its earlier counterexamples were all unreachable pre-states (rounds 1-2).
  - The allowance is exhausted (12 jobs / 280 min), so P-24 is closed as not proven (prover limitation), not as a finding.
