Verdict: REJECT

# Deposits review, round 3

## What I read and checked

- Inputs read:
  - The suite, `deposits.spec` (497 lines), the r3f1/r3f2/r3f3 confs and `deposits-p2.conf`.
  - `property_rules.json`, the commentary "Round 3" section and the round-1/round-2 verdicts.
  - `src/SparkPrimeVault.sol`, design.md §7 and §9, threat_model.md TS-10, TS-13 and the P-table.
  - `deposit-cancellations.spec:account_status_stays_readable`.
- Verdicts and counterexamples were re-read with prover-cli for these jobs: a75b3a67, 3eff8083, 3c13d205, f3156678, c0e354b9, 67e9140a, 9f584d87 and 5f146f43.
- `validate-properties` reports no error and no warning. The tags match `property_rules`.

## Same text for c0e354b9

- `logs/deposits-r3f1.conf` is byte-identical to `confs/deposits-p2.conf` except for `msg`. It has the same two rules and no method filter.
- `deposits.spec` was last modified Dec 11 19:33:55. The r3f1 submission log is from 19:34, and the final logs are from Dec 12 08:54.
- Every import and harness predates both submissions.
- c0e354b9 is therefore a complete run of part p2 from the current spec text. {a75b3a67, c0e354b9, 3c13d205, f3156678} is a full run of every part from the same spec, which meets SKILL completion (b).
- Mixing per-rule verdicts from 3eff8083 and c0e354b9 is not acceptable. One run must be recorded as p2's run of record (R2).

## Round-2 required changes

1. P-27 deposit rule:
   - (a) The D-4-excluded variant is present (deposits.spec:359-380) and recorded as narrower. It is VERIFIED 12/12 in c0e354b9. **Satisfied.**
   - (b) `requireValidDepositOwners` (:328) excludes owners 0 and the vault.
     - The final-run p2 blocker is the savings-vault address (3eff8083, entry 5), which is unreachable under A-14.
     - The same text produced a reachable counterexample in c0e354b9:
       - head owner 0x8000 (REGISTERED) fully cancels its own request;
       - `processPendingDeposits(7, 10)` first stops at the head with `remaining_ = 0` after the status check (SparkPrimeVault.sol:347-350);
       - after the cancellation, it skips the head (:341) and reaches entry head+1, owned by 0xe080, which is not REGISTERED, and reverts at :347.
     - **Satisfied in substance.** The remaining gap (savings and asset addresses not excluded) is non-blocking because a reachable current-text trace exists. Close it if the spec is rerun anyway.
   - (c) The violation is classified as D-4, quoting design.md:409: "A visited non-`REGISTERED`, non-cancelled deposit entry makes `processPendingDeposits` revert until the operator cancels it". The trace matches the quote word for word. **Satisfied.**
   - (d) The `requestRedeem` leaf is described as inferred (commentary:49). Its trace stops at `_burn` in both runs. **Satisfied.**
2. P-27 cancellation and redeem rules:
   - Both sourced fixes were applied (:314-323, :310).
   - The 4-method jobs show per-instance TIMEOUT: 67e9140a has 3 TIMEOUT and 1 ERROR; 9f584d87 has 1 TIMEOUT and 3 ERROR. So one method per job at 1800 s would not help.
   - A raised global timeout was not tried. The allowance is recorded as the reason.
   - Both rules are marked expected-to-fail (prover limitation) with the fixes listed. **Satisfied.**
3. The `upgradeToAndCall` gap is recorded (commentary:56 and `property_rules` "gaps"). **Satisfied.**
4. **Satisfied:**
   - The stale lines are corrected.
   - The P-37 numbers are correct; I recomputed them below.
   - P-29's premises are listed (commentary:19).
   - P-21's note is present.

## 1. Code smells
No blocking issue. As in round 2, P-37 calls run without `@withrevert`. This is harmless for a "both runs succeed" property.

## 2. Guideline compliance
No issue. The relational P-27 rules use one saved storage and the same processor env and arguments.

## 3. Precondition validity

**P-39 `new_requests_have_nonzero_shares` (deposits.spec:482-497): every counterexample in the current run (a75b3a67) starts from an unreachable state. No precondition excludes these states.**

- **`requestDepositCancellation` leaf:**
  - It reads `minDepositCancellation = 0` and appends an entry with 0 shares.
  - `_setMinDepositCancellation` reverts on 0 (SparkPrimeVault.sol:959), and `initialize` calls it (:202).
- **`requestRedeem` leaf:**
  - It reads `minRedeem = 0` with `shares_ = 0` and `redeemFeeRate = 0`.
  - `_setMinRedeem` reverts on 0 (:965), and `initialize` calls it (:203).
- **`requestDeposit` leaf:**
  - It reads `minDeposit = 0` (:953 and :201 forbid this).
  - The new entry's owner is `SparkPrimeVault` itself, which means `msg.sender` is the vault. The vault makes no external self-call.
- Consequence:
  - None of the three counterexamples shows C10/TS-10. TS-10 describes "a deposit of at least `minDeposit`" that receives zero savings shares, and a one-share redeem whose whole amount goes to the fee.
  - The threat model says P-39 is "Expected to hold for cancellations". That clause has no valid verdict: its leaf fails only on a state the setters forbid.
  - In `property_rules`, P-39 shows "violated" with no expected-to-fail marking and no counterexample that matches C10.
  - Neither round 1 nor round 2 raised this. The a75b3a67 traces are hard evidence for raising it now.

**Account-status premise (non-blocking):**
- The forall over declared enum values (:302) is backed by `account_status_stays_readable`: VERIFIED on 29 methods in 5f146f43, parametric over an arbitrary account, starting from NONE (zero) storage.
- It excludes the two permits (justified by reading the code at src 661-714) and `upgradeToAndCall` (the global gap).
- I accept this as discharging the round-2 condition. The D-4 variant may claim VERIFIED.

Every other `requireInvariant` names a proven invariant.

## 4. Overconstrained inputs
- No new issue.
- `requireValidDepositOwners` is sourced from :501 together with the proven `reserved_accounts_stay_unregistered`.
- The D-4 condition in the variant follows threat_model.md:99 and :170 ("does not cover a status change by the warden (D-4)"). It is recorded as narrower. It is the faithful reading of TS-13.

## 5. Trivializing or unfaithful models
No issue. The ledger is unchanged and complete.

## 6. Manifest errors

**P-37 (non-blocking): the violation is real and shows L-17.**
- a75b3a67 (current text):
  - E's run-A fill is worth about 2.48e37 assets, and L/totalAssets ≈ 0.378.
  - valueB − valueA ≈ 7.94e36, about 37.8% of the fill, minus the smaller dilution benefit to E's prior shares.
  - The tolerance is ceil(nowChi_A/RAY) + ceil(supply_A/RAY) = 342,645,458,881.
- 149cd684 (round-2 text): valueA = 0, valueB = 6, tolerance 4. E's 6-asset fill is wiped out by L ≈ totalAssets.
- Both counterexamples show E absorbing a pro-rata share of a loss that predates her fill, which is L-17.

**Tolerance:**
- T-2's integer form ceil(q/RAY) equals "< q/RAY + 1" for an integer shortfall (design.md T-2).
- T-5 (design.md T-5) is taken at run A, which is the larger of the two runs:
  - the price before impairment is at least the price after it;
  - supply_A includes the fill mint.
- The tolerance is sourced and correct. The 7.9e36 gap exceeds it by 25 orders of magnitude.

## 7. Meaningful contract interaction
No issue.

## 8. Property coverage

**P-39:**
- The cancellation clause is unformalized in effect: it is expected to hold and fails only spuriously.
- The deposit and redeem clauses are not shown as the KNOWN-VIOLATION C10 they are filed as. See criterion 3.

**P-27:**
- Coverage is complete: the companion (19 methods), the role-free list (12 methods) and the recorded `upgradeToAndCall` gap together cover all 32 non-view methods.
- The literal rule is D-4 (documented).
- The D-4 variant is VERIFIED (narrower, faithful to TS-13).
- The cancellation and redeem rules are expected-to-fail with prover limitations.

**Other properties:**
- P-16, P-17, P-31: VERIFIED on 31 methods.
- P-23, P-29: VERIFIED.
- P-21: TIMEOUT, expected-to-fail, narrower. Accepted in round 2.

**Minor:** P-16, P-17 and P-31 have `final_status: "partial"` with no reason. Name the `upgradeToAndCall` exclusion as the reason.

## Required changes

1. P-39:
   - Add sourced premises: `minDeposit != 0 && minDepositCancellation != 0 && minRedeem != 0` (setters :953/:959/:965, called by `initialize` :201-203; initialized proxy, threat_model §6) and `e.msg.sender != currentContract`.
   - Re-run, then classify each leaf from the new trace:
     - the cancellation leaf is expected VERIFIED;
     - the deposit and redeem leaves must show C10 as TS-10 describes it (assets ≥ minDeposit receiving 0 savings shares, or a fee equal to the shares);
     - otherwise do not mark them KNOWN-VIOLATION.
   - Mark the failing leaves explicitly expected-to-fail (finding, C10) in `property_rules`.
   - If the rerun budget is the constraint, P-39 may move to a separate spec file in this unit, so that `deposits.spec` and its runs (including c0e354b9) stay current.
2. Record one run of record per part in `property_rules` and the commentary.
   - For p2, use c0e354b9 (the same text and conf as p2):
     - literal rule: 10 VERIFIED, 2 VIOLATED;
     - D-4 variant: 12 VERIFIED.
   - Do not mix per-rule verdicts from 3eff8083. If `deposits.spec` changes, every part needs a new full run.
