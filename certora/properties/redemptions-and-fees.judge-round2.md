Verdict: REJECT

Unit: redemptions-and-fees (suite certora/properties/redemptions-and-fees.property-suite.json), campaign round 2.

What I checked:
- certora/specs/redemptions-and-fees.spec (all 408 lines), scene.spec (`compoundAtRay` summary), the two harnesses, confs p1-p3, property_rules.json, commentary.md, the suite, and user_properties.json. The user wording of all 6 properties matches the suite exactly.
- Source: src/SparkPrimeVault.sol 252-265 (impair), 413-458 (processPendingRedeems), 473-488, 495-518 (requestDeposit), 561-590 (requestRedeem), 716-731 (drip), 910-931 (views), 974-998 (_redeemSavings). design.md §4 (free backing), A-1..A-16, T-5, T-11. threat_model.md P-36 row and §6 notes 1-5.
- Verdicts, re-read with `prover-cli --verdicts`:
  - run 6 p1 1e6a90a1: P-19 VERIFIED, and its rule_not_vacuous VERIFIED. P-36 VIOLATED. P-20 and P-24 ×4 ERROR ("did not run: BlockingCoroutine was cancelled").
  - run 6 p2 4b33f727: P-12 ×2 TIMEOUT. run 6 p3 bb9f8897: P-22 ×2 TIMEOUT.
  - run 7a 060bf125 (SUCCEEDED): P-24 general rule ERROR ("timed-out"), and its rule_not_vacuous was still RUNNING. The 3 case rules ended TIMEOUT.
  - run 7b 9215c265 (HALTED, 1881 s): P-20 VERIFIED, but **queued_redeemer_bears_impairment_like_holder-rule_not_vacuous was still RUNNING** when the job halted.
  - run 4 00ebe303: P-20 VERIFIED with rule_not_vacuous VERIFIED.
- I downloaded the sources of jobs 1e6a90a1, 4b33f727, bb9f8897, 060bf125, 9215c265 and 00ebe303 and compared them with the local files:
  - In runs 6/7, redemptions-and-fees.spec, invariants.spec, share-supply.spec, scene.spec, scene-accounting.spec and the harnesses are byte-identical to the local files. src differs only in the mojibake of the ASCII-art banner.
  - The run-7 confs are the p1 conf with a narrower `rule` list and a new `msg`, nothing else.
  - Run 4's spec differs only in the P-12 and P-24 text. P-20 and every helper it calls are identical.
- `validate-properties`: rc 0, no errors or warnings. The tags match property_rules.

Answers to the orchestrator's questions:
1. Run 6 is a full run of every part from one spec, but 5 rules in it ended ERROR without a result. Run 7 re-ran exactly those 5 from byte-identical spec, imports, harnesses and conf settings, so I count its verdicts as verdicts of the final text. Two caveats:
   - P-20's vacuity check never finished in 7b. Its non-vacuity evidence is run 4, on identical rule text.
   - P-24 has no result except ERROR/TIMEOUT on the final text.
2. `requireDrippedThisBlock` is sound (criterion 4). It does not narrow P-20, because the property puts every step in one block.
3. P-36 follows the threat model. The T-5 arithmetic is correct. The final counterexample shows the D-6 / SPK-01 pooled-backing mechanism, but it starts from an unreachable token state, and the commentary misdescribes it (criteria 3 and 6).
4. Each P-12 and P-22 case split is `require P` / `require !P` on one predicate, so each pair together covers every state.
5. The P-24 dependence on account_status_stays_readable is acceptable (criterion 3).

## 1. Code smells
No issue.
- In `requireRealisticMagnitudes`, the per-address `balanceOf <= totalSupply` require (spec:118) is a token-model fact. It is not a type bound.
- The supply-decrease requires in `splitPaysNoMore` (spec:244, 248, 250) are the property's own premise ("burns x").
- The P-36 assert compares two contract outputs. It is not a tautology.

## 2. Guideline compliance
No issue.
- `lastReverted` is read immediately after each `@withrevert` call (spec:217-226, 307-312).
- The case-split helpers return bool, and each rule ends in an `assert`.
- The return value of `requestRedeem@withrevert` (spec:223) is used only when every call before it succeeded.

## 3. Precondition validity
Finding, P-36: the final counterexample starts from an unreachable state. The run 6 p1 trace shows:
- AssetHarness `balanceOf[M] ≈ 2^255 + 2^165` and `balanceOf[SparkPrimeVault] = 2^255`. These two balances sum to more than 2^256, so no asset totalSupply can back them.
- Prime `chi ≈ 2^164` (0x1ef2…792), above A-16's `nowChi() ≤ 2^128`, at `block.timestamp = 2^63-1`.
- Queue heads near 2^255 and `totalClaimable ≈ 2^255`.
- M deposits `a ≈ 2^165` assets. A-16 caps the asset supply at 2^128.

What the trace shows (spec:363-408):
- The operator fills a queued entry of owner 0xbfff…, which sits ahead of M, out of the liquidity that M's deposit created. That owner is credited a claim.
- The fill burns half the supply at the pre-loss `chi`. `impair` then sets `chi = 3` in run B, and H (14 shares) goes from about 3.2e20 assets to 0.
- This is the TS-2 / SPK-01 mechanism, and it does not depend on the magnitudes. Example: supply 2e6, H 1e6, a queued 1e6, chi = RAY, L = 1e6 gives H 5e5 in run A and 0 in run B.
- A finding is still not closed on reasoning alone, and the rule omits the token-consistency fact the spec already has for P-24 (`requireRealisticMagnitudes`, spec:116-121).

Everything else:
- requireStructure uses only invariants proven in invariants.spec and share-supply.spec. The mirror equalities restate the Sload hooks.
- `requireDeclaredStatus` (spec:84-89) rests on deposit-cancellations.spec:19 `account_status_stays_readable`. That rule is VERIFIED in 5f146f43. It is an inductive step over all non-view methods, with the base case being zero storage = NONE.
  - Its exclusions are upgradeToAndCall (excluded unit-wide) and the two permits. The deposit-cancellations round-2 judge already accepted that the permits write only nonces and allowance.
  - Using it for head..head+4 only constrains the getter on real addresses, so it adds no narrowing.

## 4. Overconstrained inputs
No issue.
- `requireDrippedThisBlock` (spec:99-102), used in P-12, P-20 and P-22, is a sound reduction. I checked it against the source:
  - Each sequence's first prime call reaches `drip()` before it reads `chi`. requestDeposit (504) and requestRedeem (570) only check status, min and paused first. pause (473) touches only `paused`. impair drips at 256. processPendingRedeems drips at 421.
  - Every later read goes through `nowChi()`, which equals the post-drip `chi`. The savings harness behaves the same way: `deposit`/`redeem` call `drip()` first, and the views use `nowChi()`.
  - Mapping a state with `rho < now` to its post-drip state preserves every premise (status, queue ownership, claimable, paused, fee, balances) and every measured quantity (asset balances, claimable).
  - The paths it removes (drip event-arithmetic reverts, savings price ≥ 2^192) are the same in both branches of P-20 and P-22. In P-20, A's plain calls already exclude them.
  - P-20's comparison is across orderings, not across time: the property fixes one block, so no accrual separates the fill from the holder's position.
- P-22 restricts to `maxRequests = 1` and `maxShares = x`. Neither drops a scenario:
  - With one visit, payout depends only on `shares_ = min(head, m, liquidShares)` (src:432-448). Any call that burns x of the head behaves like the call with m = x.
  - More visits would burn shares of other requests, which is outside "burns x shares of the head request".
- P-20 encodes "enough liquidity" as "run A settles R's request". Savings state is identical in both runs at the fill, so this is symmetric. The assert then demands that run B succeeds and settles the same id.
- P-24: every require maps to a listed premise, A-16, threat_model §6 note 1, or A-2. The savings drip dry run is implied by A-2, because the processing always reaches `savings.redeem` when fillable ≥ 1.

## 5. Trivializing or unfaithful models
Finding: the ledger (commentary "Model ledger") describes `compoundAtRay` as "deterministic and monotone". It does not say that the summary drops the revert branches of the real `_rpow`.
- P-20 asserts that run B does not revert, which is a success claim. Its soundness rests on `_rpow` never being evaluated in P-20: after normalization, `block.timestamp == rho` for both vaults, so `nowChi()` and `drip()` take the no-accrual branch (src:720, 927-930; SavingsVaultHarness.sol:46-58).
- Record that per rule, as the deposit-cancellations round-2 judge required for the same summary. Without it, Phase 7 reads the verified success claim as resting on an unjustified model.

The other models are fine:
- AssetHarness: P-20's run B performs the same transfers as run A.
- SavingsVaultHarness keeps the real deposit/redeem failure conditions.

## 6. Manifest errors
No error in the rule text. The P-36 VIOLATED verdict is the intended KNOWN-VIOLATION.

Finding, commentary:
- "Expected-to-fail" says "The asset and savings vault behave as their honest implementations". The final counterexample contradicts this (criterion 3). Phase 7 classifies the finding from this text.
- "Expected-to-fail" also says the fill burns "M's escrow (and other queued shares)". The run-6 counterexample fills only the 0xbfff… entry ahead of M.
- The round-1 preamble (commentary lines 3-9) is stale. It says "No executable rule covers P-36", and its P-24 description no longer matches the rule.

## 7. Meaningful contract interaction
No issue. Every assert reads contract storage or contract view outputs after real calls.

## 8. Property coverage
All 6 properties are formalized, and every clause is mapped.
- P-12 and P-22: the case pairs cover every state.
- P-24: the general rule plus one rule for each "this holds when" case.
- P-36: matches threat_model.md P-36 and §6 note 4.
  - Runs A and B are as specified. The same L is used in both, and `impair` is a plain call in both. The fee is not forced to zero. Free backing ≤ 0 is encoded exactly as design.md §4.
  - M is REGISTERED and holds none of the 8 roles. H is distinct, holds shares and never calls. The three callers are distinct. All steps are in one block.
- T-5 is sourced (design.md:353). `(valueA − valueB)·RAY < supplyA + RAY` ⇔ shortfall < totalSupply/RAY + 1.
  - It uses run A's supply, which is the larger one, so the tolerance is the more lenient one. That only strengthens a violation.

Status markings:
- P-12 and P-22 are expected-to-fail (prover limitation) after 2 principled fixes, and the run 6 TIMEOUT on the final text shows it. P-36's violation is shown in run 6. P-19 is VERIFIED in run 6.
- Finding: P-24 is marked "not proven" with rule_status "timeout". The gate needs an explicit expected-to-fail marking. In addition:
  - The general rule ended ERROR "timed-out", not TIMEOUT.
  - No timeout-reduction step (`prover-loop.md` "Keep each run under about 30 minutes") was tried, because every earlier failure was a counterexample. The marking must say this.
- Finding: P-20's final_status cites run 7b as its evidence. 7b never finished the vacuity check.

## Required changes
1. P-36 (spec:363-388): add `requireRealisticMagnitudes(m)`, which brings in A-16 and the token-balance ≤ totalSupply fact that every reachable asset state satisfies. Re-run the rule alone from the otherwise unchanged spec, so the KNOWN-VIOLATION is shown from a reachable start state. Then rewrite the "Expected-to-fail" and "Round 2 final runs" P-36 bullets from the new counterexample: who calls each step, whose request is filled (M's own or one queued ahead), and the amounts. Drop "honest implementations" unless the new trace supports it.
2. commentary.md lines 1-9: delete or rewrite the stale round-1 preamble ("No executable rule covers P-36", and the old P-24 description).
3. property_rules.json, P-20: the final_status must cite run 4 00ebe303 (identical rule text and imports, rule_not_vacuous VERIFIED) as the non-vacuity evidence, and state that the run 7b sanity check was still RUNNING when the job halted.
4. property_rules.json, P-24: mark the 4 rules explicitly expected-to-fail: prover limitation. Record that the general rule ended ERROR "timed-out" in 060bf125, the others TIMEOUT. Also record that no timeout-reduction fix was applied (all earlier fixes addressed unreachable-state counterexamples) and that the Timeout Resolver was unavailable. Set rule_status accordingly.
5. commentary.md model ledger: state per rule how the `compoundAtRay` summary's dropped `_rpow` reverts are harmless. For P-20 (verified, asserts that run B does not revert), the reason is that under `requireDrippedThisBlock` neither vault evaluates `_rpow`. For P-24, the reason is that the drip dry runs use the same arguments.
