Verdict: REJECT

# Payouts and liquidity review, round 2

## What I checked

**Inputs read**
- The suite (21 properties) and `certora/analysis/user_properties.json`. The 17 user descriptions match `original_wording` word for word.
- The three spec files, `scene.spec`, the `invariants.spec` hooks and invariants, `AssetHarness.sol` and `SavingsVaultHarness.sol`, and confs p1–p5.
- `property_rules.json`, the commentary (Round 2 and model ledger), and `judge-round1.md`.
- `src/SparkPrimeVault.sol`: 252-294, 374-458, 594-641, 716-735, 906-930, 974-1031.
- `design.md` A-1..A-16, and `threat_model.md` 195-247 (liveness, loop-bound, model and per-property notes).

**Prover verdicts**, re-read with `prover-cli --verdicts`. Every job SUCCEEDED, and every verdict matches the generator's status:
- p1 b19b4b97, p2 2a216a34, p3 83540a06 and p4 7276d85b: every rule VERIFIED.
- p5 044ed3e6:
  - `net_backing_margin_processors`: TIMEOUT 2.
  - P-26, `owner_status…` and the additivity rule: ERROR.
- bd8727c9: the additivity rule ERROR 4.

**Runs are on the current text.** Each job zip's copy of the unit specs and `invariants.spec` is byte-identical to the file on disk.

**Validator.** `validate-properties` returns rc 0, and the tags match `property_rules`.

## Round-1 feedback
- **P-26 baseline receiver: addressed.** Run 1 now allows any initially blocked receiver other than X (payouts-process.spec:357). Run 2 only switches the receiver. This is the model that threat_model.md:206 prescribes ("the two runs differ only in it").
- **P-26 preconditions: addressed** (:358-360). They are the claim-sum invariant, the claim-backing invariant and the USDC ledger bound.
- **`_rpow` reverts: addressed.** They are now in the ledger.
- **"Qualify verdicts for the optimistic unroll bound": not addressed.** No property in `property_rules` is labelled as loop-bounded. threat_model.md:221 requires that label: "Where a result holds only up to the loop bound, label it as bounded, not exact". Other units use "verified (bounded loop)". See R1.

## 1. Code smells
- **The savings-price bound is always true** (payouts-and-liquidity.spec:49, `payoutSavings.nowChi(e) <= max_uint192`).
  - `nowChi` is computed as `_rpow(..) * chi / RAY` with checked multiplication (SavingsVaultHarness.sol:50), so a non-reverting call returns at most (2^256-1)/10^27 < 2^167.
  - The conjunct is harmless. The deposit-cancellations round-2 judge found the same thing.
  - The problem is the documentation. The commentary records the bound as a justified assumption ("a century at MAX_VSR", commentary.md:40), and the comment at payouts-and-liquidity.spec:43-46 says the price can truncate on store. Both are wrong. See R4.
- **Cosmetic, no change required:**
  - payouts-and-liquidity.spec:205-209 repeats two comment lines.
  - `property_rules` labels `total_supply_equals_sum_of_balances` as `invariants.spec:`; it lives in `share-supply.spec`.
  - The `required_invariants` of P-10 list `no_supply_before_initialization` for the two rules that do not use it.
- No tautological assert.
  - `claims_unaffected_by_price_changes` reads the contract's getters at two prices. It is weak but meaningful.
  - The second assert of `fallback_credit_equals_vault_asset_inflow` is close to the invariant, but it is still asserted against the contract's writes.

## 2. Guideline compliance
No issue.
- Every bare `require` that encodes an assumption has a reason string.
- `lastReverted` is captured immediately after each call.
- The two-run rules restart from one saved storage, with the same operator, arguments and block.
- The transfer probes are made from the vault's address (`payoutAsset.transfer@withrevert(vaultEnv, …)`) on the same storage as the claim. They encode the premise "the asset transfer to X succeeds / reverts" literally.
  - Their order is correct: `storage` is saved before each probe, and the claim restarts `at` that storage.
  - In `failed_claim_keeps_credit`, the lifted state is saved after `setBlockedReceiver` and before the second probe.

## 3. Precondition validity
No issue.
- Every `requireInvariant` refers to an invariant that is VERIFIED in its own unit (invariants.spec and share-supply.spec), or to a helper invariant VERIFIED in p1 (b19b4b97).
- `requireQueueOwnersOrdinary` covers the four loop bodies that the optimistic unrolling admits.
- Rules that only assert after success, with no ledger invariant (P-14 and the per-fill rules), can fail spuriously, but cannot pass spuriously.

## 4. Overconstrained inputs

**Accepted, with a source for each:**
- `timestamp <= 2^64`: `rho` is uint64.
- `balanceOf[vault] <= totalSupply` on spUSDC: the ERC20 ledger of SparkVault v1.0.1, which mints with a checked add (A-1).
- `requireAssetLedger`: the USDC sum-of-balances, A-9.
- The savings vault never owns or creates a request: A-1 and A-14 (no call-backs into the vault).
- `savings_ == payoutSavings` and code length > 0 for `initialize`: A-1, and the deployed proxy has code.
- The direct-route encoding of "the transfer to the owner does not revert" (`owner != 0`, `owner != blockedReceiver`, receiver no overflow). This is exactly the set of revert conditions of `AssetHarness._transfer` once `savings.redeem` has checked the balance.
- The zero-asset premises outside the fill: operator, no ether, not paused, and both drips succeed. These follow threat_model.md:203 (Liveness 1).

**Unrecorded narrowings:**
- **zero_asset_redeem_fill** (payouts-process.spec:306-310). The spec itself calls `convertToShares(e, availableLiquidAssets(e))` and `convertToAssets(e, …)` without `@withrevert`. That silently excludes every state in which those calls revert, in particular `nowChi() == 0`.
  - When `chi == 0` (reachable: `impair` to zero, then `unpause`; design.md D-8 and TS-11), every redeem fill pays zero assets.
  - `processPendingRedeems` then reverts at src:427 (`convertToShares` divides by `nowChi()`, src:919).
  - That state is inside the property's scenario. The narrower note (property_rules.json:887) lists the other non-fill premises but not this one. See R2.
- **owner_status_never_blocks_or_changes_payout** (payouts-process.spec:382-390). The rule requires O's entry to be in the queue that `f` processes.
  - The property covers O owning a pending cancellation entry *or* a pending redeem entry, under either call.
  - The rule is not proven, but the narrowing is not recorded. See R3.

## 5. Trivializing or unfaithful models
No blocking issue.
- **AssetHarness** follows the design's A-8..A-10 and threat_model.md:206:
  - one blocked receiver; the vault and the savings vault are never blocked;
  - exact transfers, which revert on a zero address, on underflow and on overflow;
  - no callbacks (A-14).
- **SavingsVaultHarness** is copied from v1.0.1. Its redeem keeps the balance and liquidity checks, and its views agree with A-12 and A-13.
- **Hook attribution is sound and not vacuous.**
  - In both loops, the pending-total decrease (src:391 and src:436) comes before the only `request_.owner` load of the same iteration (src:396 and src:446). The code between them loads no other owner.
  - `fillOpen` is consumed by that load. A zero-share fill opens nothing and, through `_redeemSavings(0, …)`, credits nothing.
  - The burned-shares hook records every positive decrease, and asserts `burnFills <= 4`.
  - The credit hook relies on src:990-991 (claimable before total).
  - The claim hook snapshots the ledger at `AssetHarness._transfer`'s first write. Before the transfer, claim writes no asset balance.
  - Ghosts roll back on revert. Every rule passes `rule_sanity basic`.
- **The ledger records USDC as "not read in this unit".** The design assumptions cover the model, so that is acceptable.

## 6. Manifest errors
No issue.

## 7. Meaningful contract interaction
No issue. Every assertion reads contract or model storage written by the call under test.

## 8. Property coverage
- **17 user properties: fidelity checked, wording unchanged.**

**Recording of the narrower rules.** The one-entry rules are recorded as narrower: `each_fill` (property_rules.json:506), `direct_route` (:672) and `zero_asset` (:887).
- The design endorses "maxRequests = 1 is a valid instance" (threat_model.md:220).
- I checked the k-th-fill argument, and it holds for the remaining budget of the cancellation queue. The step `remaining_k <= maxRedeem(intermediate state)` follows from floor rounding: `convertToShares(a - Σfloor(s_j·chi/R)) >= convertToShares(a) - Σs_j`.
- `freeze_and_unfreeze` "credits in between" is modelled as one processor call and recorded as narrower (:394).
- The `zero_asset` note is incomplete (R2).

**Timed-out rules.**
- P-26, `owner_status` and additivity are correctly `not_proven`. P-10 is correctly `partial`.
- The earlier VERIFIED verdict of additivity (7ad18388) was on a different hook text, so it cannot be cited. `final_status` does not cite it, and the note says so.
- As in the deposit-cancellations round-2 verdict, these timeouts are not spec defects, but they keep the unit open (SKILL.md Completion (b)).
- Note for the orchestrator: the additivity rule needs only the `totalClaimable` hook. Running it in a spec without the fill-owner and burned-shares hooks (the regression's stated cause) is an untried principled fix. So is the Timeout Resolver.

**Gaps:**
- **Loop-bound labelling (R1).** These results hold only for calls within the optimistic unroll (≤ 4 loop bodies):
  - P-14 and `fallback_credit_equals_vault_asset_inflow`;
  - the processor instances of `vault_asset_balance_lowered_only_by_claim`, `claimable_decreases_only_by_own_claim_to_zero`, P-10 (`processPendingDepositCancellations`) and P-11;
  - the `no_claimable_for_vault_or_zero_address` processor preserves;
  - the whole-call clause of `each_fill`;
  - `unfrozen_account_claim_pays_full_after_credits`.

  None of them is labelled as bounded.
- **`claim_state_settled_before_asset_transfer` (R5).** Clause 2 maps only `claim_with_nothing_recorded_reverts`.
  - The parts "or process call … finds nothing to claim" and "the owner's total receipt from one credit never exceeds that credit" are not mapped. They follow from:
    - `claimable_never_decreases_outside_claim` and `vault_asset_balance_lowered_only_by_claim`: processors never pay from claimable;
    - `claim_pays_exact_balance_to_owner_once`.
  - Without the mapping and the argument, those parts count as unformalized.

## Required changes
All five changes are in `property_rules.json` and the commentary. No rule text changes, so no prover re-run is needed.

1. Label every result that holds only within the optimistic unroll bound (loop_iter 3, ≤ 4 bodies) as bounded, for example `"verified (bounded loop)"`, in `property_rules` and the commentary. That covers the properties and rule instances listed under criterion 8. This was round-1 criterion 5 and 8.
2. In the `zero_asset_fill_neither_reverts_nor_credits` narrower note (property_rules.json:887) and the commentary:
   - Add the implicit premise that the redeem rule's non-`@withrevert` conversion calls (payouts-process.spec:306-310) impose: `nowChi() > 0` and no conversion overflow (A-16).
   - State that it excludes the reachable `chi == 0` state (D-8, TS-11). There every redeem fill pays zero and `processPendingRedeems` reverts at src:427/919.
   - Cite D-8 as the reason that revert is not attributed to the fill.
3. Record as narrower in `owner_status_never_blocks_or_changes_payout`: O's pending entry is taken in the queue that the call processes (payouts-process.spec:385-390). Alternatively, let `entry` range over either queue.
4. Correct the savings-price premise in the commentary (commentary.md:40) and in the comment at payouts-and-liquidity.spec:43-46. `nowChi <= max_uint192` is implied by the checked computation (< 2^167). It is neither an assumption nor a narrowing.
5. In `claim_state_settled_before_asset_transfer` clause 2, map:
   - "process call … finds nothing to claim" to `claimable_never_decreases_outside_claim` and `vault_asset_balance_lowered_only_by_claim`;
   - "total receipt from one credit never exceeds that credit" to `claim_pays_exact_balance_to_owner_once` with `claim_state_settled_before_asset_transfer`;

   and write the composition argument in the commentary.
