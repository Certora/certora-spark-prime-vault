# Deposits and queue properties

- Round-1 notes superseded; the current formalization is described in the Round 2 and Round 3 sections below. P-16, P-17 and P-31 read all three request arrays and head counters directly (unchanged since round 1).

The [final results](../report/verification-results.json) record the selected cloud verdict for each rule and its independent prerequisites.

## Round 2

Spec `certora/specs/deposits.spec` (now imports `accounting-domain.spec`; the former `queue-accounting-review.spec` and its conf are folded in and deleted). Parts: p1 = P-16, P-17, P-31, P-39, P-27 gated companion, P-23, P-29; p2/p3/p4 = P-27 relational rule for deposits / cancellations / redeems; p5 (slow) = P-21, P-37. All parts: loop_iter 3 (optimistic), hashing_length_bound 224, solc_optimize 200, global_timeout 1800.

### Counterexample classification of the round-1 violations
- P-23 and P-29 (and the first P-21, P-27 runs): unreachable pre-states, not code issues. (a) `block.timestamp >= 2^64`: `drip` stores `uint64(block.timestamp)`, so `rho` is truncated and the next `nowChi()` in the same block re-accrues over ~2^64 s; (b) vault `vsr < RAY` (killed by `requireInvariant rate_state_is_sane`); (c) sleeve `vsr < RAY` / `chi < RAY` giving a zero savings price and a division by zero in `savings.convertToShares`; (d) undeclared `AccountStatus` values (3, 255) whose load panics; (e) sleeve `totalSupply * price` overflowing inside `savings.redeem`'s drip. Fixes: chain-time premise (`rho <= now <= max_uint64`), `rate_state_is_sane`, a healthy-sleeve premise, a declared-status premise (requested invariant), and A-13/A-2 sleeve no-overflow.
- P-29 now lets the two operators act in different blocks (step 2 at the same or a later block than step 1); `drip()` non-revert and A-16 are evaluated on the state step 2 starts from.

### What each rule proves
- P-21 `split_deposit_fill_never_mints_more`: same state and env; single call fills x of the head entry, split calls fill x1 then x2, `x1 + x2 == x` required. The mint compared is the mint attributable to fills of the head entry (ghost `trackedMint`: an `Sload` hook on `_depositRequests[i].owner` sets the cursor, an `Sstore` hook on `totalSupply` adds increases while the cursor is the head). Mints for later entries (possibly of the same owner, filled with different leftover budgets) are not part of "the fill". Premises added: `rate_state_is_sane`, chain time, healthy sleeve. Result: TIMEOUT (nonlinear floor composition). Closed as expected-to-fail, prover limitation, after 2 principled fixes; Timeout Resolver unavailable (Runs API 401, budget.md).
- P-23: VERIFIED with every listed premise; the forall premise covers the first n pending entries. Extra, justified premises: chain time, healthy sleeve (A-1/A-5/A-13), capacity <= uint128 (A-16 text).
- P-27: four rules. `role_free_caller_cannot_run_gated_entry_points` proves that every non-view entry point outside the role-free list reverts for a caller holding no role (initialized proxy assumed, threat_model §6), so such a call leaves the state, and every processor outcome, unchanged. Three relational rules (one per processor) range over the role-free list (transfer, transferFrom, approve, both permits, claim, drip, requestRegistration, requestDeposit, requestDepositCancellation, requestRedeem, renounceRole). "Holds no role" is `forall role. !_roles[role].hasRole[user]`. Excluded callers: the vault itself (no external self-call in the code) and the asset/savings contracts (A-14).
- P-29: VERIFIED. Premises beyond the property text, all on the state step 2 starts from: chain time (rho <= now <= max_uint64), healthy savings vault (chi >= RAY, vsr in [RAY, MAX_VSR], rho <= now, nowChi does not revert, totalSupply*price fits; A-1/A-5/A-13), A-16 (asset and savings supply <= 2^128, maxCapacity <= 2^128, nowChi <= 2^128), msg.value == 0, linked scene (A-1), rate_state_is_sane; steps ordered (step 2 at the same or a later block).
- P-37: good direction, all steps in one block; E's value = `assetsOf(E)`; "capacity is free" = the capacity limit in savings shares is >= the budget at each fill. Tolerance = ceil(nowChi_fillA / RAY) (T-2, integer form of "< nowChi/RAY + 1") + ceil(totalSupply_at_impairA / RAY) (T-5, integer form; the code's bound per impairWriteDownBoundedCeil). Both taken at the larger of the two runs.

### Narrower parts
- P-21: compares head-fill-attributed mints, not the owner's total balance (see above); bounded to 3 loop iterations per call.
- P-27: the sleeve/asset premises (healthy sleeve, A-9 ledgers, A-16) and the pending declared-status invariant restrict the start state; all P-27 relational results are bounded to 3 processor iterations.

### Model ledger
- SavingsVaultHarness (spark-vaults-v2 v1.0.1 SparkVault, copied functions: drip, convert*, maxRedeem, maxWithdraw, deposit, redeem; source header of the harness). Real code is executed; assumptions added: chi >= RAY, vsr in [RAY, MAX_VSR], rho <= now (v1.0.1 constructor and setVsr), nowChi does not revert and totalSupply*price fits uint256 (A-13, A-2). Not modelled: deposit cap/taker edge cases beyond the harness; callbacks (none, A-14).
- AssetHarness (USDC model, exact transfers, one blocked receiver, vault and savings never blocked = A-10). Assumption added: balances <= totalSupply (A-9), totalSupply <= 2^128 (A-16).
- `_rpow` summarized by `compoundAtRay` (scene.spec, threat_model §6 `_rpow`); its reverts are covered by the "drip() does not revert" premise in P-23/P-29; P-27/P-21/P-37 call drip without that premise, so an `_rpow` overflow revert is not modelled there.
- Domain separator summarized (`accounting-domain.spec`), read-only signature result (`scene-accounting.spec`).

### Final full run (round 2 iter 3)
p1 https://prover.certora.com/output/7508195/cb40b228361748ec83a20217d8b14872 · p2 https://prover.certora.com/output/7508195/57a48684d69042ebb7cce3776325aa94 · p3 https://prover.certora.com/output/7508195/ac7abcfd6df24cda88ef700e9bb3f4a9 · p4 https://prover.certora.com/output/7508195/6e18b63a92df495ca4a462f1ee5677f9 · p5 https://prover.certora.com/output/7508195/149cd684a7f6424eacc6f61502320879
- VERIFIED: P-16, P-17, P-31 (31 methods each), P-23, P-29, P-27 gated companion (19 methods).
- P-39: violated on all 3 request functions (closed rule, unchanged; the cancellation leaf uses `minDepositCancellation == 0`, which the setters forbid).
- P-37: VIOLATED, expected-to-fail (finding, KNOWN-VIOLATION, L-17/Q-8). CEX: E (REGISTERED, head entry) is filled by the operator at the pre-impair price; pauser pauses; loss manager impairs L; E's new shares absorb a pro-rata part of L. Run B (impair first, then fill) gives E ≈ the asset value of her savings shares. Final job 149cd684: valueA = 0, valueB = 6, tolerance = 2 (T-2) + 2 (T-5) = 4; E's 6-asset fill is wiped out by impair(L ≈ totalAssets) in run A, while in run B she is filled after the write-down. Who acts: OPERATOR_ROLE, PAUSER_ROLE, LOSS_MANAGER_ROLE, UNPAUSER_ROLE (all honest, in their documented order); E is passive; the savings vault and asset only answer views.
- P-21: TIMEOUT, expected-to-fail (prover limitation).
- P-27 deposits: VIOLATED on requestDepositCancellation and requestRedeem, 10 verified. Finding (traced in run 2, job 806862ea…): head 260 (owner 0x406, REGISTERED, 3 shares) next to entry 261 owned by a NONE account. The operator's processPendingDeposits(2, 2) fills 2 of 3 and stops at the partial head. After 0x406 fully cancels its own request, the same call skips the cancelled head, visits 261 and reverts AccountNotRegistered. requestRedeem does the same through its fee burn: lower totalSupply frees capacity, the head fills completely, and the loop moves on (final-run trace truncated after the burn). Severity: griefing/liveness. The blocking entry already exists (D-4), and the operator recovers by cancelling it or using smaller arguments.
- P-27 cancellations: no verdict (global timeout on all 12 instances). P-27 redeems: 10 timeouts, 2 artifacts (see property_rules). Not proven.

## Round 3 (judge round-2 feedback)

Parts: p1 = P-16, P-17, P-31, P-39, P-27 gated companion, P-23, P-29, P-21, P-37 (slow part); p2 = P-27 deposit rules (literal and D-4-excluded); p3 = P-27 cancellations; p4 = P-27 redeems. global_timeout 1800 everywhere.

- The round-2 classification of the P-27 deposit violation as an unprivileged griefing finding is withdrawn. Its final-run blockers (owner 0x0 and the vault) were unreachable.
- P-27 literal deposit rule: new premise `requireValidDepositOwners`. Every live deposit entry from the head onward has an owner other than 0 and the vault. Source: SparkPrimeVault.sol:501 (`requestDeposit` needs a REGISTERED caller), together with the proven `reserved_accounts_stay_unregistered`.
  - Current-text counterexample (filtered job c0e354b9, `requestDepositCancellation` leaf): the head owner 0x8000 fully cancels its own head. The operator's identical `processPendingDeposits(7, 10)` then skips the cancelled head and reaches entry head+1, owned by 0xe080 with status NONE. That raises an AccountNotRegistered revert. Before the cancellation, the loop stopped at the head with remaining = 0.
  - Classification: documented behaviour D-4 (design.md:409). A visited non-REGISTERED, non-cancelled entry blocks processing until the operator cancels it. Not a finding.
  - The `requestRedeem` leaf's trace stops at the fee `_burn`. The mechanism is inferred, not shown: the fee burn frees capacity, the head fills completely, and the loop reaches a D-4 blocker. The D-4-excluded variant verifies the `requestRedeem` leaf, which supports this inference.
- New rule `unprivileged_call_cannot_block_deposit_processing_without_d4`. It is narrower, recorded as such: the start state carries P-23's D-4 condition, so every non-cancelled entry among the first maxRequests pending entries has a REGISTERED owner. threat_model.md:99 and :170 scope D-4 out of P-27. It was VERIFIED on all 12 role-free calls in filtered job c0e354b9. This is the TS-13 griefing scenario.
- P-27 cancellation and redeem rules, principled fixes tried:
  1. A-13 and A-16 re-asserted on the post-call savings state (`requireExternalStateAfterAction`).
  2. `balanceOf[a] <= totalSupply` for all a, a consequence of the proven sum invariant.
  3. Per-job size cut to the 4 state-changing role-free calls: filtered jobs 67e9140a (cancellations) and 9f584d87 (redeems).
  Every instance still ended TIMEOUT or ERROR, so per-instance time exceeds 30 min. Both rules are closed as expected-to-fail (prover limitation). The Timeout Resolver is unavailable (Runs API 401).
- `upgradeToAndCall`: this is a P-27 gap. The setup's `UUPSUpgradeable.spec` summarizes it as HAVOC_ALL DELETE, which removes it from the scene, so no parametric rule can instantiate it. A role-free caller is stopped by `_authorizeUpgrade` (`onlyRole(DEFAULT_ADMIN_ROLE)`, SparkPrimeVault.sol:209), but that check is not proven here.
- `account_status_is_declared` is still a bare require, as a requested invariant. No P-27 relational rule is claimed VERIFIED as a property result without that condition.
- P-21's narrower note: the literal owner-total reading also counts later entries that are filled with the different, freely chosen leftover budgets. It would be violated for reasons unrelated to splitting.

### Round 3 final full run
p1 https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3 · p2 https://prover.certora.com/output/7508195/3eff808322874473ae0b94bc57d61ce9 · p3 https://prover.certora.com/output/7508195/3c13d20596ef46558498d07d5ed68d79 · p4 https://prover.certora.com/output/7508195/f3156678c9e54b62901d7bfcc92c4922 (HALTED)
- VERIFIED: P-16, P-17, P-31, P-23, P-29, and the P-27 gated companion.
- P-21: TIMEOUT, expected-to-fail (prover limitation).
- P-37: VIOLATED, expected-to-fail (finding, KNOWN-VIOLATION). In the counterexample, valueA ≈ 2.22e48 falls short of valueB by ≈ 7.9e36 against a tolerance of ≈ 3.4e11. E absorbs a pro-rata share of L.
- P-39: VIOLATED (closed rule, unchanged).
- P-27 literal deposit rule: 9 verified, 2 violated, 1 ERROR. The final-run `requestDepositCancellation` blocker (entry 5) is owned by the savings-vault address. A-14 excludes that, because the savings vault never calls `requestDeposit`. `requestValidDepositOwners` does not yet exclude it; this is a remaining gap. The same spec text produced a reachable D-4 blocker (0xe080, NONE) in job c0e354b9. Classification: D-4 in both cases.
- P-27 D-4-excluded variant: 9 verified and 3 ERROR at the job time limit in this run. The same text verified 12/12 in job c0e354b9.
- P-27 cancellation and redeem rules: no verdict. Expected-to-fail (prover limitation).
- Account-status premise. The P-27 `account_status_is_declared` forall is the same fact that the proven helper rule `account_status_stays_readable` establishes (deposit-cancellations.spec, VERIFIED, job 5f146f43). That helper is per-account and inductive from NONE storage, with `upgradeToAndCall` excluded and the two permits writing only nonces and allowance. The spec text was not switched to the getter-readability form, because the final full run had already ended and the remaining allowance does not cover another full run. Do the switch in the next round.

## Round 4 (judge round-3 feedback)

### P-39 moved to its own spec
P-39 now lives in `certora/specs/deposits-requests.spec`, part conf `deposits-p5.conf`. `deposits.spec` is unchanged; its old P-39 rule stays tagged but is superseded and not counted.

The new rule `new_requests_have_nonzero_shares_initialized` adds two premises:
- All three minimums are nonzero. The setters reject zero (SparkPrimeVault.sol:953/:959/:965), and `initialize` calls all three (:201-203).
- The caller is not the vault (it makes no external self-call) and not the savings vault or the asset (A-14).

Run of record f57dd58a:
- `requestDepositCancellation`: VERIFIED. This matches the threat model's expectation.
- `requestDeposit`: VIOLATED, finding C10 / TS-10. A REGISTERED caller deposits 1 asset (= minDeposit). The savings vault's price is RAY + 1, so `deposit` mints 0 shares, and the new entry records 0.
- `requestRedeem`: VIOLATED, finding C10 / TS-10. The caller redeems 1 share (= minRedeem) with `redeemFeeRate` 19265 > 0. The fee rounds up to 1, so the queued shares are 0.

### Runs of record, one per part
| Part | Spec | Job | Result |
|---|---|---|---|
| p1 | deposits.spec | a75b3a67 | as reported in round 3 |
| p2 | deposits.spec | c0e354b9 (same text and rule list as p2) | literal rule: 10 verified, 2 violated (D-4); D-4 variant: 12 verified |
| p3 | deposits.spec | 3c13d205 | no verdict |
| p4 | deposits.spec | f3156678 | no verdict |
| p5 | deposits-requests.spec | f57dd58a | as above |

### Why P-16, P-17 and P-31 are "partial"
`upgradeToAndCall` is excluded from these checks, and execution is bounded to 3 loop iterations.
