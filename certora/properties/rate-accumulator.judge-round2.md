Verdict: REJECT

Unit: rate-accumulator (suite certora/properties/rate-accumulator.property-suite.json), campaign round 2.
Checked: all 8 spec files, 5 confs, custom_summaries / base summaries / OZ_SafeERC20.spec, src/SparkPrimeVault.sol, design.md, threat_model.md, commentary + model ledger, property_rules.json.
Prover status re-read with `prover-cli --verdicts` for the five final jobs (3273a49d, 5360e291, 1cd1e4cc, d880f30c, 4b75ab55): every rule VERIFIED, as the generator reported.
`validate-properties`: no error or warning, and the tags match property_rules.json for all 15 properties (checked by script).

## 1. Code smells
- Dead code: common.spec:45 `A16()` and rpow_model.spec:59-66 `requireA16Accrual` are used by no rule, because `dripAndNowChiLiveness` was removed. Delete them.
- common.spec:27-32: `maxCapacity`, `minDeposit`, `minDepositCancellation`, `minRedeem`, `redeemFeeRate` and `maxRedeemFeeRate` are declared envfree but no rule reads them. Change 1 gives them a use.
- relational.spec:55-56: `isExit` lists `claim`, but the only rule that uses `isExit` filters `claim` out again. Harmless.
- No tautological asserts. `accrualIsFunctionOfChiVsrElapsed` compares the contract's output with an independent expression, so it is not a tautology.

## 2. Guideline compliance
No issue found.
- `@withrevert` results are used only under `!lastReverted`.
- `lastReverted` is always captured before the next call.
- Quantified axioms contain no contract calls.
- The persistent ghosts record events only (gChiWrittenP, gRhoWritten, gChiRead, ...), and the state mirror `balMirror` is not persistent.
- Every `require` has a reason string.

## 3. Precondition validity
No issue found.
- `block.timestamp >= rho` is the inductive step that `rhoMonotoneNotInFuture` proves, together with non-decreasing block timestamps.
- `requireInitialized` is the threat-model assumption, and `vsrAndBoundsSane` (guarded by `_initialized == 1`) is VERIFIED.
- `totalSupplyIsSumOfBalances` is VERIFIED in p4.

## 4. Overconstrained inputs
No issue found. Every bare `require` is one of: a premise of the property, a construction step (role holders in `exitsOpenAfterFullImpairment`; `e.block.timestamp == rho` in `nowChiMonotoneInRate`, which still covers every (chi, rho, v0 <= v, t)), or instrumentation.
- The rules that need `nowChi > 0` (round trips, `convertToSharesRoundsDown`) are justified by `zeroChiViews`.
- `savings() != asset()` in `donate` holds for any real ERC-4626.

## 5. Trivializing or unfaithful models
Findings:
- (a) rpow_model.spec:21-22 and the ledger's "Revert model" line are factually wrong. They say the excluded real successes, with a result r in [2^255/RAY, 2^256/RAY), "overflow `_rpow(..) * chi` for every chi >= 2". In fact r * chi >= 2^256 needs chi >= 2^256 / r, which is between RAY and 2·RAY. Real code therefore succeeds for chi < 2·RAY (an accumulator below 2.0, e.g. after any impairment) while the summary reverts.
  - The excluded regime is real but far-fetched: more than about 75 years at MAX_VSR without a drip. Under A-16 (nowChi <= 2^128) it also needs chi below about 5.9e15.
  - State this correctly, cite A-16 (design.md:68) as the reason it is harmless, and name the rules that lose those success paths.
- (b) The A5 justification (monotone in the exponent) is the generic sentence "each step rounds half-up from values >= RAY". That sentence supports A4 and A6 (a composition of monotone steps), but not A5, where n and n+1 multiply different sets of powers.
  - A5 does hold. If n ends in k one-bits, the rounded chain x1·x2·…·x_{2^(k-1)} is at most x_{2^k}, by induction using mul(c, x_{2^(k-1)}) <= mul(x_{2^(k-1)}, x_{2^(k-1)}). The higher bits are multiplied in the same order in both runs, and mul(RAY, y) == y.
  - Write this argument at the axiom. A5 underpins nowChiMonotoneInTime and holderValueNeverFallsOverTime.
- (c) The real_rpow.spec:9-11 header still says the file cross-checks "A2, A4, A5 for exponents < 16; A6 for exponents < 8". Those rules were removed, so this misleads a reader of the model. Fix it as was done in rpow_model.spec.
- (d) Ledger, ERC20 model: it excludes blocklists and justifies the exclusion with the label "USDC-like". design.md A-10 says asset transfers to a specific receiver can revert (the USDC blacklist).
  - Replace the label with the per-rule reason it is harmless. The rules that touch the asset either only read state (claim) or compare two deterministic runs (requestDeposit).
  - Also record DummyERC20Impl. It is in every conf's `files`, but custom_summaries.spec:8 says "the only provided contract is SparkPrimeVault". Say whether `asset` or `savings` may alias it and why that is harmless.
- The ghost ERC20, the deterministic savings model (A-12/A-13/A-14) and AUTO for one-run rules (HAVOC_ECF plus A-14 no callbacks) are otherwise justified and recorded.

## 6. Manifest errors
No issue found. No rule contradicts the code. The dropped floor-form T-5 rules and `chiGetterEqualsNowChi` are documented as removed, with reasons.

## 7. Meaningful contract interaction
No issue found. Every rule asserts on contract outputs or contract storage.

## 8. Property coverage
Findings:
- (a) ap_impair_changes_only_chi, clause 1, is only partly formalized. The property lists "configuration" among the unchanged items, but `impairChangesOnlyChi` (rate_specific.spec:388-429) checks only vsr, minVSR, maxVSR and paused.
  - It does not check maxCapacity, minDeposit, minDepositCancellation, minRedeem, redeemFeeRate, maxRedeemFeeRate, accountStatusOf, savings or asset.
  - Under "queues" it checks length and shares but not the owner of the entry.
- (b) The same frame gap affects `setVSRChangesOnlyRateState` (ap_rate_change_gated_and_not_retroactive, clause 3: "changes only chi, rho and vsr") and `setVSRBoundsChangesOnlyBounds` (ap_initialization_yields_zero_rate, clause 4: "changes nothing but the bounds"). Neither checks the six configuration values, accountStatusOf, nonces, savings/asset, or the queue-entry owners (only one owner is checked in setVSR).
- (c) ap_full_impairment_zeroes_value_keeps_exits_open, clause 5, the claim part. It is argued by composition: `claimNeverReadsRateState` plus "the write-down changes only chi and rho (impairChangesOnlyChi) and restores the pause flag". The composition is not closed:
  - claim reads accountStatusOf[msg.sender], accountStatusOf[owner] and `asset`, and `impairChangesOnlyChi` checks none of them.
  - No rule in this unit (or in any VERIFIED rule elsewhere) shows that `pause()` and `unpause()` leave claim's read set unchanged.
  - payouts-claims.spec:claim_liveness_independent_of_pause_and_chi exists, but it has no recorded verified status in payouts-and-liquidity's property_rules, so it cannot be cited.
- (d) Clause 5, "every exit that succeeds before a full write-down still succeeds after it": `isExit` contains claim, transfer, transferFrom, requestDepositCancellation and processPendingDepositCancellations, i.e. P-30's list. Listing the exits from the source also gives requestRedeem and processPendingRedeems.
  - requestRedeem: design.md §8 says it is still accepted at chi == 0 when not paused, and it is not checked.
  - processPendingRedeems: it reverts at chi == 0 (division by nowChi() in convertToShares). design.md Q-3 / NatSpec 530-532 document this.
  - Neither property_rules nor the commentary names the exit set or why these two are left out.
- Everything else is covered clause by clause. The ceil tolerance in `impairWriteDownBoundedCeil` / `splitImpairmentBoundedCeil` is sourced from the property text itself. The unproven rpow axioms A2 and A4-A6 are recorded in the ledger. The `upgradeToAndCall` deletion is recorded and is campaign-wide (P-18 carve-out).

## Required changes
1. Complete the three frame rules (`impairChangesOnlyChi`, `setVSRChangesOnlyRateState`, `setVSRBoundsChangesOnlyBounds`). Add:
   - maxCapacity, minDeposit, minDepositCancellation, minRedeem, redeemFeeRate and maxRedeemFeeRate (the getters are already envfree in common.spec);
   - `currentContract.accountStatusOf[x]` and `currentContract.nonces[x]`;
   - savings() and asset();
   - `.owner` of entry i in all three queues.
2. Close claim's part of clause 5. Do one of the following:
   - (a) Add a frame rule for `pause()` and `unpause()` (they change only `paused`, at least claimableAssetsOf, totalClaimable, accountStatusOf, asset and token balances), use the impair frame from change 1, and write the composed argument into clause 5 of property_rules.json.
   - (b) Make the two-run check possible for claim: in relational.spec, put an exact-contract summary of `SafeERC20.safeTransfer` that calls `transferCVL(token, executingContract, to, value)` without a fresh env, and add claim to `exitsOpenAfterFullImpairment`.
3. Exit set for clause 5:
   - Add requestRedeem to `exitsOpenAfterFullImpairment`.
   - For processPendingRedeems, either include it and close it as expected-to-fail. This needs a run of the current text that shows the violation, and the reason must cite design.md Q-3.
   - Or record clause 5 as narrower for redeem processing in property_rules and the commentary, citing P-30, TS-11 and Q-3.
4. Fix the model justifications:
   - rpow_model.spec:21-22 and the ledger: give the correct excluded regime (chi < 2·RAY; more than about 75 years at MAX_VSR without a drip; under A-16 also chi below about 5.9e15) and the rules affected.
   - Write the A5 argument at the axiom.
   - Correct the stale real_rpow.spec:9-11 header.
   - In the ERC20 ledger entry, replace "USDC-like" with the per-rule reason the A-10 blocklist exclusion is harmless, and record DummyERC20Impl's role in the scene.
5. Remove the dead `A16()` and `requireA16Accrual`.
