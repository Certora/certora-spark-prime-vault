# Rate accumulator and impairment (merged from AutoProver e6d1c269)

- Source: the "Rate accumulator and impairment" component of AutoProver run e6d1c269 (report kept at `certora/report/autoprover-e6d1c269-report.md`). All 65 rules kept here were VERIFIED in that run. They must be re-run in this campaign before the report cites them.
- Specs: `certora/specs/rate-accumulator/`. Confs: `certora/confs/rate-accumulator-*.conf`. All five typecheck locally.
- The unit keeps its own model and does not import `scene.spec`:
  - ERC20 ghosts for `asset` and `savings` (`summaries/custom_summaries.spec`);
  - a deterministic savings vault whose price is constant within a block (A-12, `savings_model.spec`);
  - `_rpow` replaced by axioms A1–A6 (`rpow_model.spec`), the same assumptions as `compoundAtRay` in `scene.spec`.
- Assumptions every kept rule shares:
  - the proxy is initialized (`requireInitialized`), the same assumption as the skills' `savings != 0`;
  - `rho <= block.timestamp < 2^64`, proved by `rhoMonotoneNotInFuture`;
  - `upgradeToAndCall` is deleted from the scene;
  - `loop_iter 3` with optimistic loops.

  No kept rule uses the A-16 magnitude bound.
- Ten rules were dropped. Each one leaves a comment in its spec:
  - `impairWriteDownBounded`, `splitImpairmentBounded`: violated because they encode the floor form of design.md T-5. The code guarantees a ceil bound, which `impairWriteDownBoundedCeil` and `splitImpairmentBoundedCeil` prove. design.md:353 should say `ceil(totalSupply / RAY)`.
  - `partialImpairmentKeepsChiPositive`: violated. The dust truncation is already documented in design.md Q-2.
  - `chiGetterEqualsNowChi`: violated. `chi()` returns the stored accumulator by design.
  - `dripAndNowChiLiveness`: holds only under the A-16 magnitude requires.
  - `rpowBaseRay`, `vsrRayMeansNoAccrual`, `rpowAtLeastRayReal`, `rpowMonotoneInExponentReal`, `rpowMonotoneInBaseReal`: run the real `_rpow`, so `loop_iter 3` limits them to elapsed times under 16 s (under 8 s for the base check).
- Overlaps with existing units, kept as helpers: `vsrAndBoundsSane`/`vsrSaneS` (a subset of `rate_state_is_sane`), `totalSupplyIsSumOfBalances` (P-01), and `sameBlockNowChiOnlyImpair`/`exitsOpenAfterFullImpairment` (P-18, P-30).

## Round 2 (campaign round 2, first judged round)

### What changed
- Parts. `rate_specific.spec` now imports `rate_param.spec` (`use rule` / `use invariant` lines), so the two form one spec of 36 rules split over two parts. The duplicate invariant `vsrSaneS` is gone; its users `requireInvariant vsrAndBoundsSane` (same statement). The two chi-write hooks are merged into `rate_param.spec`'s `gChiWrittenP` / `gFirstChiWriteP`. Old confs `rate-accumulator-{impair-math,rate-param,rate-specific,real-rpow,relational}.conf` deleted.
- Partition (65 rules, every rule exactly once; parametric per part <= 8; overlay: `global_timeout` 1800, `rule_sanity basic`, `wait_for_results none`, `loop_iter 3`, `optimistic_loop`):
  - p1 `rate_specific.spec` (19; parametric: vsrAndBoundsSane, rhoMonotoneNotInFuture, supplyFrozenWhilePaused, accrualNeverLowersChi)
  - p2 `rate_specific.spec` (17; parametric: chiRhoVsrWriters, sameBlockNowChiOnlyImpair, holderValueNeverFallsWithoutImpair, innerDripStoresNowChi)
  - p3 `relational.spec` (10; 7 parametric, filtered)
  - p4 `impair_math.spec` (16; 1 parametric)
  - p5 `real_rpow.spec` (3; no rpow summary)
- Every bare `require` now carries a reason string: premises of the property say `premise:`, constructions of two-run rules say `construction:`, ghost resets say `instrumentation:`. The shared timestamp assumptions are `block.timestamp >= rho` (inductively proved by `rhoMonotoneNotInFuture`; `initialize` sets `rho = block.timestamp`) and `block.timestamp < 2^64` (`rho` is a uint64).
- (Deleted in Round 2b) New rule `claimNeverReadsRateState`: claim reads neither chi nor rho. With `impairChangesOnlyChi` (the write-down changes only chi and rho) it gives claim's part of "every exit that succeeds before a full write-down still succeeds after it", which `exitsOpenAfterFullImpairment` cannot check for claim (the SafeERC20 summary draws a fresh env per call; see the note in `relational.spec`).
- `setVSRCommutesWithProcessing` now ranges over all five queue entry points (requestDeposit, requestRedeem, processPendingDeposits, processPendingDepositCancellations, processPendingRedeems), as `earlierDripDoesNotChangeFill` does, so "an earlier same-block setVSR" is checked for every fill and payout.
- `setVSRBoundsChangesOnlyBounds` frame widened: also totalClaimable, allowances, roles, queue heads and queue lengths.
- Stale comments fixed: the real-code checks of rpow axioms A2, A4, A5, A6 were removed in the merge (round 1), so `rpow_model.spec` now says only A1 and A3 are checked on real code.

### Call-resolution import: not added
`summaries/SparkPrimeVault_call_resolution.spec` declares `using AssetHarness` / `using SavingsVaultHarness` and links `savings` to the harness. This unit's scene has no harnesses (files: SparkPrimeVault only, since Round 2b). A typecheck with the import fails: "Tried to register assetHarness as AssetHarness but AssetHarness does not exist". Adding the harnesses would replace this unit's ghost ERC20 / deterministic savings model, so the unit keeps its own model and imports only the base summaries (through `common.spec`).

### Per property (all rules VERIFIED in the final full run; links in property_rules.json)
- ap_initialization_yields_zero_rate: `initializeSetsZeroYieldRate` (chi, vsr, both bounds == RAY, rho == now, nowChi == RAY later); `vsrAndBoundsSane` (invariant, for the initialized proxy); `setVSRBoundsRequirements` (success implies admin and RAY <= min <= max <= MAX_VSR, and the bounds are set); `setVSRBoundsChangesOnlyBounds` (frame).
- ap_accumulator_changes_only_by_accrual_or_impair: `chiRhoVsrWriters` (parametric minus impair; initialize is the base-case writer) + `chiImpairOnlyLowers`; `accrualNeverLowersChi` + `impairDripStepNeverLowersChi`; `rhoMonotoneNotInFuture`; `accrualCastIsLossless`; `sameBlockNowChiOnlyImpair`.
- ap_accrual_compounds_with_time_and_rate: `accrualIsFunctionOfChiVsrElapsed`, `oneSecondAccrual` (real `_rpow`), `rpowExponentOne`/`rpowExponentZero` (real `_rpow`), `nowChiMonotoneInTime`, `nowChiMonotoneInRate`. The monotonicity rules rest on rpow axioms A4–A6 (model ledger).
- ap_drip_stores_projection_and_is_idempotent: `dripStoresNowChi`, `innerDripStoresNowChi` (every accruing function), `dripTwiceInSameBlock`, `dripNoopWhenRhoIsNow`, `dripSetVSRCommute`.
- ap_rate_change_gated_and_not_retroactive: `setVSRRequiresRoleAndBounds`, `setVSRNotRetroactive`, `setVSRChangesOnlyRateState`.
- ap_impair_gated_yet_possible: `impairAccessAndPreconditions`, `impairRemainsPossible`, `setVSRRemainsPossible` (chi unconstrained, so chi == 0 is included; pause flag unconstrained).
- ap_impair_changes_only_chi: `impairChangesOnlyChi`, `impairResetsAccrualBase`.
- ap_impair_write_down_bounded_and_pro_rata: `impairNeverRaisesChi`, `impairWriteDownAtLeastAmount`, `impairWriteDownBoundedCeil` (bound source: the property itself says ceil(totalSupply / RAY); design.md T-5's floor form is wrong, see round 1), `splitImpairment`, `splitImpairmentBoundedCeil`, `impairProRata`.
- ap_full_impairment_zeroes_value_keeps_exits_open: `fullImpairmentZeroesChi`, `zeroChiViews`, `zeroChiStaysZero`, `exitsNeverReadChi`, `exitsOpenAfterFullImpairment` (since Round 2b: claim, transfer, transferFrom, requestDepositCancellation, processPendingDepositCancellations, requestRedeem; two-run). Narrower for processPendingRedeems (Round 2b, change 3).
- ap_queue_fills_priced_at_live_accumulator: `queuePricingUsesFreshChi`; `earlierDripDoesNotChangeFill`, `dripCommutesWithProcessing`, `setVSRCommutesWithProcessing`.
- ap_conversions_round_down_and_monotone: the six conversion rules. Rounding and round trips assume nowChi > 0: at nowChi == 0 convertToShares reverts (`zeroChiViews`), so there is no conversion to round.
- ap_holder_value_falls_only_by_impair: `holderValueNeverFallsWithoutImpair`, `holderValueNeverFallsOverTime`.
- ap_supply_frozen_between_pause_and_impair: `impairRevertsWhenNotPaused`, `supplyFrozenWhilePaused`.
- ap_donations_cannot_manipulate_prices_or_claims: `donationDoesNotMovePrices`, `donationDoesNotChangeDepositFills`, `donationDoesNotChangePayouts`.
- ap_asset_views_consistent_and_side_effect_free: `totalAssetsIsConvertedSupply`, `assetsOfIsConvertedBalance`, `twoHoldersWithinTotalAssets` (+ helper invariant `totalSupplyIsSumOfBalances`), `priceViewsWriteNothing`, `priceViewsSameAfterDrip`.

Narrower forms: none of the properties is excluded from its scenario by a bare `require`. Scope notes the judge should see: every rule assumes `block.timestamp >= rho` and `< 2^64` (justified above); rules that read `vsrAndBoundsSane` assume the initialized proxy (`requireInitialized`, threat-model assumption); `real_rpow` rules with exponent 0 or 1 run no loop iteration and are exact.

### Model ledger
- `_rpow` (src/SparkPrimeVault.sol:1099, read; corrected in Round 3): replaced in every spec except `real_rpow.spec` by the uninterpreted `rpowG` with axioms A1–A6 (`rpow_model.spec`). Checked on real code: A1 (`rpowExponentZero`), A3 (`rpowExponentOne`). Not checked (assumptions, argued from the source at the axioms; the real loop is cut at `loop_iter 3`): A2 base RAY gives RAY (mul(RAY, RAY) == RAY); A4 base >= RAY gives >= RAY (every factor and every mul of values >= RAY stays >= RAY); A5 monotone in the exponent, by the bit argument: if n ends in k one-bits, after bits 0..k the run for n holds c_k = mul(..mul(x_1, x_2).., x_{2^(k-1)}) and the run for n + 1 holds mul(RAY, x_{2^k}) = x_{2^k}; c_k <= x_{2^k} by induction (c_{j+1} = mul(c_j, x_{2^j}) <= mul(x_{2^j}, x_{2^j})); the higher bits multiply the same factors in the same order and mul is monotone; A6 monotone in the base (a composition of monotone mul steps). Revert model: the summary reverts when rpowG(x, n) >= 2^255/RAY and n >= 2, so it reverts whenever the real routine can. Excluded real successes: a factor r in [2^255/RAY, 2^256/RAY) (above ~5.8e22, more than ~75 years at MAX_VSR without a drip) with chi < 2^256 / r (a bound between RAY and 2 * RAY, e.g. any chi below 1.0 after an impairment), where the real nowChi()/drip complete and the summary reverts; under A-16 (design.md:68, nowChi() <= 2^128) such a success also needs chi below ~5.9e15. The rules that see a revert there instead of the real success are listed at the summary (rpow_model.spec). Rules resting on A5: nowChiMonotoneInTime, holderValueNeverFallsOverTime. On A4: accrualNeverLowersChi, impairDripStepNeverLowersChi, accrualCastIsLossless (its `chi() >= c0`). On A6: nowChiMonotoneInRate. On A2: initializeSetsZeroYieldRate (nowChi == RAY later).
- ERC20 `asset` and savings share token (`summaries/custom_summaries.spec`): ghost balances/allowances; transfer moves exactly the amount or fails on insufficient balance/allowance. Excluded (assumptions): fee-on-transfer, rebasing, blocklists, hooks, reentrancy. Why the A-10 blocklist exclusion is harmless: see Round 2b, "Model ledger corrections". Codeless token and transfer to address(0): see Round 3.
- Savings vault (ERC-4626, `savings_model.spec`, used by relational and impair_math): deterministic per-block conversions (A-12: savings price constant inside a block), deposit pulls the assets and credits shares, redeem reverts deterministically or when the holder lacks shares, maxRedeem/maxWithdraw monotone in the vault's holding. Excluded: price moves inside a transaction, fees, allowance checks for non-owner redeem, reentrancy. In rate_param/rate_specific the savings calls stay AUTO-havocked (no two-run comparisons there; the havoc is the wider, sound choice for one-run rules).
- `SafeERC20.forceApprove` (initialize): modelled as the ERC20 approve of the ghost model. `safeTransfer`/`safeTransferFrom`: deterministic ghost-ERC20 summaries in `common.spec` (Round 2b; they replace OZ_SafeERC20.spec).
- `upgradeToAndCall`: deleted from the scene (base summaries), so parametric rules do not cover it.

### Invariants relied on
- `rate_param.spec:vsrAndBoundsSane` (this unit; VERIFIED in the final run).
- `impair_math.spec:totalSupplyIsSumOfBalances` (this unit; VERIFIED in the final run).
- No invariant of `invariants.spec` / `share-supply.spec` is used.

### Runs this round
- Run 1 (full, before the claim rule and the setVSR filter widening): all 64 rules VERIFIED. p1 https://prover.certora.com/output/7508195/2c315aeadac94cb6a7c82a2bffdaca9c, p2 .../b97e99d87d754393a2808ebd0dbb4b4a, p3 .../0323aeca080143768522fb77fb7bfc33, p4 .../fedb1ed36b92417a83ca92c2f5b4ad31, p5 .../23b99144bd734c2a9ef9fbc68f692632.
- Run 2 (SUPERSEDED by Run 4 of Round 2b and Run 5 of Round 3; final run of the Round 2 text only): all 65 rules VERIFIED, no sanity failure, every part done in about 5 minutes. p1 https://prover.certora.com/output/7508195/3273a49da61d479189949a3129956db8, p2 .../5360e291cac349ab98fd5db9dfb7bc12, p3 .../1cd1e4cce50f4785ad95afb091e2e491, p4 .../d880f30cd616400ba37ed177c79dbc8e, p5 .../4b75ab557c494c7693df2710f286618a.
- Expected-to-fail: none. Skipped properties: none.

## Round 2b (answer to certora/properties/rate-accumulator.judge-round2.md)

This section supersedes the Round 2 text where they differ.

### Changes per required change
1. Frames. `impairChangesOnlyChi`, `setVSRChangesOnlyRateState` and `setVSRBoundsChangesOnlyBounds` now also assert maxCapacity, minDeposit, minDepositCancellation, minRedeem, redeemFeeRate, maxRedeemFeeRate, `accountStatusOf[x]`, `nonces[x]`, savings(), asset(), and the `.owner` of entry i in all three queues. All three are VERIFIED.
2. Claim, option (b). `exitsOpenAfterFullImpairment` now includes claim and is a real two-run check. `SafeERC20.safeTransfer` / `safeTransferFrom` get deterministic summaries in `common.spec` (ghost ERC20 `transferCVL` / `transferFromCVL`, spender = the vault, revert on false, no extra env). `claimNeverReadsRateState` and its rho-read hook are deleted; the two-run rule replaces them.
3. Exit set. `isExit` = P-30's five exits (claim, transfer, transferFrom, requestDepositCancellation, processPendingDepositCancellations) plus requestRedeem (design.md §8: accepted at chi == 0 when not paused). `exitsOpenAfterFullImpairment`: 6 leaves, all VERIFIED. processPendingRedeems is left out and clause 5 is recorded as narrower: redeem processing reverts at its first fill step at chi == 0 (convertToShares divides by nowChi), documented in design.md Q-3 (design.md:433), NatSpec 530-532, TS-11 (threat_model.md:93), and outside P-30's list (threat_model.md:173). It is documented behaviour, not a finding.
4. Model justifications:
   - rpow overflow regime corrected at the summary (`rpow_model.spec`). The summary reverts where the real code succeeds for a factor r in [2^255/RAY, 2^256/RAY), meaning more than about 75 years at MAX_VSR without a drip, and chi < 2^256 / r, a bound between RAY and 2·RAY. Under A-16 (design.md:68) this also needs chi below about 5.9e15. The rules that lose those success paths are named there.
   - A5 (rpow monotone in the exponent) now has its own argument at the axiom, the n → n+1 bit argument. A2, A4 and A6 also have one-line arguments there.
   - The `real_rpow.spec` header now says it checks only A1 and A3.
5. `A16()` and `requireA16Accrual` are deleted.
6. Confs. `certora/mocks/DummyERC20Impl.sol` is removed from every part's `files`. What it did: no spec names it and it is not linked, but the generic OZ_SafeERC20.spec summary performs a CVL-level `token.transfer(e, ..)` / `token.transferFrom(e, ..)` call, and the prover resolved that call against the scene contracts that implement the method, DummyERC20Impl among them. In earlier runs, requestDeposit's asset pull and claim's payout could therefore run DummyERC20Impl's code instead of the ghost ERC20.
   - Run 3 (DummyERC20Impl removed, generic summary still in place) showed it: every requestDeposit leaf was SANITY_FAILED, because the only remaining implementer is SparkPrimeVault itself.
   - The deterministic SafeERC20 summaries of change 2 remove this dependence. Every token movement is now the ghost ERC20 described in the ledger, and run 4 has no sanity failure.

### Model ledger corrections
- ERC20 `asset` / savings token: ghost balances and allowances (`custom_summaries.spec`) for direct calls, and the same ghosts for SafeERC20 (`common.spec`).
  - Failure conditions kept: insufficient balance; insufficient allowance for transferFrom.
  - Not modelled (added in Round 3): (i) the SafeERC20 failure for a token without code that returns empty data (lib/oz SafeERC20.sol:208, 251: `_safeTransfer` / `_safeTransferFrom` revert when the return data is empty and `token.code.length == 0`); (ii) the revert of a standard ERC20 on a transfer to address(0). Why harmless: no liveness rule of this unit moves tokens (impairRemainsPossible, setVSRRemainsPossible only drip and write rate state), so a missing revert cannot make a "succeeds" claim pass wrongly; one-run safety rules lose only revert paths, which change no storage; and the two-run rules (exitsOpenAfterFullImpairment with claim, earlierDripDoesNotChangeFill / setVSRCommutesWithProcessing with requestDeposit) see the same token, token state, receiver and amount in both runs, so either failure hits both runs or neither.
  - Not modelled: the A-10 blocklist (design.md A-10: a transfer to a specific receiver can revert, as with the USDC blacklist). For each kind of rule, here is why that is harmless:
    - One-run safety rules (frames, writers, monotonicity, parametric rules over claim / requestDeposit): a revert leaves storage unchanged, so every post-state assertion still holds on the excluded path. Removing revert paths cannot hide a violation of these rules.
    - Two-run rules on claim (`exitsOpenAfterFullImpairment`) and requestDeposit (`earlierDripDoesNotChangeFill`, `setVSRCommutesWithProcessing`): a blocklist revert depends only on the token's own state and the receiver. Both runs start from the same token state, and the operations between them (pause, impair, unpause, drip, setVSR) move no tokens (`impairChangesOnlyChi`, `setVSRChangesOnlyRateState`). So a blocklisted transfer reverts in both runs or in neither.
    - Donation rules: the donation moves tokens to the vault and changes no receiver's blocklist status.
- DummyERC20Impl: no longer in the scene (change 6). `asset` and `savings` are unlinked symbolic addresses, so nothing can alias a scene ERC20.
- `rpow`: see change 4. The rules that rest on A5 are nowChiMonotoneInTime and holderValueNeverFallsOverTime. The rules that rest on A4/A6 are nowChiMonotoneInRate, accrualNeverLowersChi and impairDripStepNeverLowersChi.

### Runs this round (2b)
| Run | Kind | Result |
|---|---|---|
| Run 3 | full | 64 rules. Frames and exits VERIFIED; requestDeposit leaves SANITY_FAILED in 6 parametric rules (cause in change 6). p1 https://prover.certora.com/output/7508195/a2791fd985b54a65aa65518b6907e4cc, p2 .../0ef685bb7c6143a3a3ae120d1005cb36, p3 .../c2c4417b503e4ef48a13161395833593, p4 .../e0f1f6c615cc42168b940e2fa6f67cf1, p5 .../c03cabff44e24e6c952bce7cf3e4f524 |
| Run 4 | final full run of the Round 2b text (SUPERSEDED by Run 5, Round 3) | all 64 rules VERIFIED, no SANITY_FAILED leaf. p1 https://prover.certora.com/output/7508195/e8dd46322109471981caf7acfacff701, p2 .../a1bbaeb30fb44880933eeb97b26a449d, p3 .../5ec9f48ca541441daeaa5e5e90259fb8, p4 .../0495005dd9454ab8a07be3b85c1df4e2, p5 .../8dc08092f1ca491cb4446d334748d805 |

- Partition: p1 19, p2 17, p3 9, p4 16, p5 3.
- Expected-to-fail: none. Skipped: none. Narrower: ap_full_impairment_zeroes_value_keeps_exits_open, clause 5, for processPendingRedeems (see change 3).
- Budget this round: 10 jobs, about 32 minutes. Allowance: 15 jobs, 300 minutes.


## Round 3 (answer to certora/properties/rate-accumulator.judge-round2b.md)

### Changes
1. `setVSRBoundsChangesOnlyBounds` also asserts `_depositCancellationRequests[i].shares` and `_redeemRequests[i].shares` unchanged.
2. All three frame rules (`impairChangesOnlyChi`, `setVSRChangesOnlyRateState`, `setVSRBoundsChangesOnlyBounds`) assert `.timestamp` of entry i unchanged in all three queues.
3. The duplicate `_depositRequests[i].owner` read and assert (`do0`) in `setVSRChangesOnlyRateState` is removed. `fdo0` remains.
4. The model ledger's `_rpow` entry (Round 2 section) is corrected in place:
   - the excluded regime;
   - the A5 bit argument;
   - the current rule lists: A5 → nowChiMonotoneInTime, holderValueNeverFallsOverTime; A4 → accrualNeverLowersChi, impairDripStepNeverLowersChi, accrualCastIsLossless; A6 → nowChiMonotoneInRate; A2 → initializeSetsZeroYieldRate.

   The Round 2 "Run 2" entry and the Round 2b "Run 4" entry are marked superseded.
5. The ERC20/SafeERC20 ledger entry (Round 2b section) now lists two behaviours as not modelled, with why each is harmless:
   - the SafeERC20 failure for a codeless token with empty return data (lib/oz SafeERC20.sol:208, 251);
   - the standard-token revert on a transfer to address(0).
6. The `summaries/custom_summaries.spec` "Reach" header is updated (comment only; only this unit imports that file):
   - safeTransfer and safeTransferFrom are summarized in `rate-accumulator/common.spec`;
   - forceApprove is summarized in `savings_model.spec` where that file is imported.
7. Every part is re-run, because `custom_summaries.spec` is imported by all of them through `common.spec`.

### Run 5 (final full run, current text)
- All 64 rules VERIFIED, with no SANITY_FAILED leaf.

| Part | Job | Rules |
|---|---|---|
| p1 | https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e | 19 |
| p2 | https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8 | 17 |
| p3 | https://prover.certora.com/output/7508195/e0a3bade065d4929b2bb10dee3cd38a1 | 9 |
| p4 | https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf | 16 |
| p5 | https://prover.certora.com/output/7508195/e58eec26b45d491f9cc3640709bc46a0 | 3 |

- Expected-to-fail: none. Skipped: none.
- Narrower: ap_full_impairment_zeroes_value_keeps_exits_open, clause 5, for processPendingRedeems (Round 2b, change 3).
- Budget this round: 5 jobs, about 16 minutes. Allowance: 8 jobs, 150 minutes.
