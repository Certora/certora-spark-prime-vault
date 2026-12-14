Verdict: REJECT

# Deposits review, round 2

Inputs read: suite, `deposits.spec`, scene/accounting imports, confs p1–p5, `property_rules.json`, commentary, `src/SparkPrimeVault.sol`, design.md, threat_model.md, round-1 verdict. Final-run verdicts and counterexamples re-read with prover-cli (p1 cb40b228, p2 57a48684, p3 ac7abcfd, p4 6e18b63a, p5 149cd684). `validate-properties` reports no error: the tags match `property_rules`.

## Round-1 feedback
- P-21: both aggregate equalities removed. The head-entry comparison is recorded as narrower. Addressed.
- P-29: second operator env added. Addressed.
- P-37: has a rule and a final-run verdict. Addressed.
- Explicit model and loop-bound caveats: in the ledger. Addressed.
- Stale text remains (criterion 8, R4).

## 1. Code smells
- No blocking issue.
- Minor: P-37 calls `processPendingDeposits`, `pause`, `impair` and `unpause` without `@withrevert`. The `e.msg.value == 0` from `requireDepositsDomain(operator)` (deposits.spec:89, used at :383) only removes reverts those calls already exclude.

## 2. Guideline compliance
- No issue.
- Relational P-27 rules compare the same processor env and arguments from one saved storage.
- P-23 and P-29 run the `drip()` preflight on the same storage, then restart.
- Tags match `property_rules`.

## 3. Precondition validity
Every `requireInvariant` is VERIFIED earlier.

Problem: in the final runs, the "finding" and "artifact" counterexamples of P-27 start from states that these invariants do not exclude, and that cannot be reached:
- p2, `requestDepositCancellation` leaf: the blocking entry 2 is owned by `0x0`.
- p2, `requestRedeem` leaf: the blocking entry 2 is owned by the vault itself.
- Neither owner can create a deposit request. `requestDeposit` requires `accountStatusOf[msg.sender] == REGISTERED` (SparkPrimeVault.sol:501). `reserved_accounts_stay_unregistered` (invariants.spec:240) keeps both addresses at NONE.
- p4, `claim` leaf: starts with `balanceOf[vault] = 5 > totalSupply = 1`. `total_supply_equals_sum_of_balances` is required, but its ghost hook constrains a balance only when it is loaded. `_burn` reads `totalSupply` and underflows first.
- Consequence: the current text's only counterexamples for the P-27 deposit "finding" use unreachable blockers. The reachable instance (owner 0x406, NONE) comes from job 806862ea, which ran an earlier text.

## 4. Overconstrained inputs
These premises are justified design assumptions, not narrowings, and are recorded:
- `msg.value == 0`: threat_model.md:203.
- Linked savings vault and asset: A-1.
- Asset and savings supply ≤ 2^128, `maxCapacity` ≤ 2^128, `nowChi` ≤ 2^128: A-16 (design.md:68).
- Chain time: rho is a past timestamp; the header timestamp is a uint64.
- Healthy sleeve: A-1, A-5, A-13 and SparkVault v1.0.1 setters.
- Balance ≤ supply on the asset and the savings shares: A-9 and v1.0.1 mint/burn.
- Caller is not the vault, the asset or the savings vault: no self-call, A-14.

Gaps:
- P-29 uses the same premises (deposits.spec:241-242), but the commentary lists them only for P-23 (line 21). Record them for P-29.
- The bare `account_status_is_declared` require (deposits.spec:302) is unproven. It is recorded as a requested invariant. That is acceptable only while no P-27 rule is claimed VERIFIED.
- P-27 deposit rule: the threat model scopes D-4 out of this property (threat_model.md:99 "A non-REGISTERED head needs a warden action and is D-4, not this scenario"; :170 "does not cover a status change by the warden (D-4)"). The literal rule keeps D-4 start states, so the `requestDepositCancellation` and `requestRedeem` leaves are VIOLATED only through D-4. Nothing checks whether those two user calls can block deposit processing for a non-D-4 reason, which is the TS-13 scenario. See R1.

## 5. Trivializing or unfaithful models
- Ledger is complete: SavingsVaultHarness, AssetHarness, total `_rpow` summary with its reverts not modelled outside P-23/P-29, domain separator, read-only signature.
- Omitting `_rpow` reverts cannot hide a P-27 violation in one block: after the user's call, the operator's `drip` does not accrue.
- P-27 redeem artifact classification is justified by the traces:
  - `requestDeposit`: savings `totalSupply·chi` ≈ 2^255.99999 at the start, above 2^256 after the deposit's mint. `SavingsVaultHarness.convertToAssets` in `maxWithdraw` overflows, against A-13 (design.md:65).
  - `claim`: `_burn(3)` underflows from `totalSupply = 1` with `balanceOf[vault] = 5`, unreachable under the proven sum invariant.
- Both have sourced fixes that were not tried (R2).

## 6. Manifest errors
- No issue.
- P-37 VIOLATED in the final run is the KNOWN-VIOLATION L-17 (threat_model.md:180, :289): E absorbs a loss that predates her fill.

## 7. Meaningful contract interaction
- No issue. Every assertion reads vault storage, vault views or revert outcomes.

## 8. Property coverage
- **P-21**: head-entry mint comparison, recorded as narrower, TIMEOUT, `not_proven`. That is the round-1 option "mark the narrower claim and leave the general claim open". Accepted. The literal owner-total reading also counts later entries filled with different, free leftover budgets, so it would be violated for reasons unrelated to splitting. The narrower note may say so.
- **P-23**: VERIFIED. Each premise of the property is present. The forall is faithful to "first n pending entries". Bounded at 3 iterations, recorded.
- **P-29**: VERIFIED. Two operators; step 2 in the same or a later block; `drip` and A-16 taken on step 2's start state. Faithful.
- **P-37**: tolerance sourced. T-2 = ceil(nowChi/RAY) is the integer form of "< nowChi()/RAY + 1" (design.md:350). T-5 = ceil(totalSupply/RAY) (design.md:353). The property names both (threat_model.md:190). Both are taken at run A, the larger run.
  - Note (non-blocking): T-2 is counted once. If E owns several entries filled in one call, the assertion is stricter than the property. The final counterexample has one fill, so the verdict stands.
  - The commentary misreports the final counterexample (line 40: "valueA ≈ 1.1e28 vs valueB ≈ 3.25e38; tolerance ≈ 1.3e11"). Job 149cd684 shows valueA = 0, valueB = 6, tolerance 2 + 2 = 4: E's 6-asset fill is wiped out by impair(≈ totalAssets) in run A.
- **P-27**:
  - (a) Deposit rule: see criteria 3 and 4. The `requestRedeem` leaf's final trace stops at the fee `_burn` ("Call trace build stopped"). That leaf may be described as "same mechanism, inferred from the trace prefix", not as shown.
  - (b) Cancellation rule: 12 of 12 ERROR. Redeem rule: 10 ERROR. These are job-level `global_timeout: 1800` stops that the conf imposes, not per-rule verdicts. Neither rule has an explicit expected-to-fail marking (property_rules.json:145-146 say only "not proven"), and no principled fix was tried, such as one part per role-free method or a larger global timeout.
  - (c) `upgradeToAndCall` is in neither the relational rules nor the companion (deposits.spec:361). A role-free `upgradeToAndCall` is not shown to revert (`_authorizeUpgrade` is `onlyRole(DEFAULT_ADMIN_ROLE)`, SparkPrimeVault.sol:209), and the gap is not recorded for P-27.
- **Commentary lines 3-7** are stale and contradict Round 2:
  - P-21 "observes the owner's total mint".
  - P-37 "untested and has no rule or verdict".
  - P-29 "in the same block".
  - "A proof verdict requires a completed cloud run".

## Required changes
1. P-27 deposit rule:
   - (a) Add a variant tagged `unprivileged_call_cannot_block_processing` with P-23's D-4 condition on the start state: every non-cancelled entry among the first `maxRequests` pending entries has a REGISTERED owner. Record it as narrower (D-4 excluded, per threat_model.md:99, :170). This gives all 12 leaves a verdict on the TS-13 scenario.
   - (b) For the literal rule, exclude unreachable blocker owners: a proven invariant, or a require sourced from SparkPrimeVault.sol:501 plus `reserved_accounts_stay_unregistered`, so that the current text's counterexample is reachable. Otherwise stop citing the earlier-text trace as the evidence.
   - (c) Classify the violation as D-4 (design.md:409, documented), not as an unprivileged griefing finding.
   - (d) Describe the `requestRedeem` leaf as inferred unless a current-text trace shows the revert.
2. P-27 cancellation and redeem rules:
   - Apply the sourced fixes for the two redeem artifacts: A-13 on the post-action savings state, and vault `balanceOf[a] ≤ totalSupply` as a consequence of the proven sum invariant.
   - Rerun with one part per role-free method, or a raised global timeout.
   - If a rule still has no verdict, mark it explicitly expected-to-fail (prover limitation) in `property_rules`, listing the fixes tried.
3. Record `upgradeToAndCall` as a P-27 gap, or add it to `role_free_caller_cannot_run_gated_entry_points`.
4. Commentary and `property_rules`:
   - Delete or correct stale lines 3-7.
   - Replace the P-37 counterexample numbers with those of job 149cd684.
   - List P-29's extra premises.
   - Keep P-21's narrower note, optionally with the free-arguments justification.
