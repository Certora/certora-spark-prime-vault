Verdict: ACCEPT

Unit: rate-accumulator (suite certora/properties/rate-accumulator.property-suite.json). This is the third and final judged round.

What I checked:
- All 8 spec files, the 5 confs, custom_summaries.spec and SparkPrimeVault_base_summaries.spec, src/SparkPrimeVault.sol (storage layout, drip call sites, `_rpow`, drip, impair, the conversion views), the property suite, property_rules.json, the commentary (Round 2, 2b and 3), judge-round2.md and judge-round2b.md.
- Verdicts re-read with `prover-cli --verdicts` for the five Run 5 jobs (da33a537, 6c4e7929, e0a3bade, 7086996c, e58eec26):
  - every job SUCCEEDED;
  - every rule is VERIFIED, with no SANITY_FAILED leaf;
  - the rule counts are p1 19, p2 17, p3 9, p4 16, p5 3, total 64.
  - The confs (modified 18:55:17, msg "iter 5") are newer than every spec edit (latest 18:54:51), so the run is of the current text.
- `validate-properties`: rc 0, no error or warning.
- A script check found that:
  - every `/// @property` tag matches property_rules.json in both directions;
  - every rule's status is "verified";
  - every property's latest iteration (5) covers all of its rules;
  - only ap_full_impairment_zeroes_value_keeps_exits_open is "partial", with clause 5 narrower.

## Previous required changes

judge-round2.md (changes 1–5): the 2b judge confirmed these as satisfied. The one exception was the ledger part of change 4, which 2b carried forward as its own change 4 below.

judge-round2b.md:
1. `setVSRBoundsChangesOnlyBounds` asserts `_depositCancellationRequests[i].shares` and `_redeemRequests[i].shares`. Satisfied (rate_specific.spec, "queues unchanged" assert).
2. `.timestamp` of entry i is now asserted for all three queues in `impairChangesOnlyChi`, `setVSRChangesOnlyRateState` and `setVSRBoundsChangesOnlyBounds`. Satisfied. The frames now cover every storage field of SparkPrimeVault.sol:108-145 except name/symbol/decimals, which judge-round2b.md ruled out of scope.
3. The duplicate `do0` read and assert are removed; only `fdo0` remains. Satisfied.
4. The `_rpow` ledger entry is corrected in place (commentary.md, Model ledger). Satisfied:
   - the excluded regime is right. I re-derived 2^255/RAY ≈ 5.79e22 as a factor, which is about 75.5 years at MAX_VSR, and 2^128·RAY/r ≈ 5.9e15;
   - the A5 bit argument is given;
   - the rule lists are current.
   Run 2 and Run 4 are marked superseded.
5. The ERC20/SafeERC20 ledger lists as not modelled the codeless-token failure (SafeERC20.sol:208, 251) and the transfer to address(0), with the no-liveness / same-inputs-in-both-runs argument. Satisfied.
6. The custom_summaries.spec "Reach" header is updated. Satisfied.
7. All five parts were re-run (Run 5), and the run is recorded as iteration 5 in property_rules and in the Round 3 commentary. Satisfied.

## 1. Code smells
No blocking issue. Cosmetic only, no change required:
- custom_summaries.spec:16 has the stray punctuation "(cvlForceApprove),;".
- commentary.md:3 still says "All 65 rules kept here", the count from the source AutoProver run; the unit now has 64.
- The Round 2 ledger line "Codeless token and transfer to address(0): see Round 3" points at text that sits in the Round 2b "Model ledger corrections" block, where it is marked "(added in Round 3)".
- No tautological asserts.

## 2. Guideline compliance
No issue.
- Every `require` has a reason string.
- `lastReverted` is captured right after each call.
- The persistent ghosts are instrumentation only.
- Quantified axioms contain no contract calls.

## 3. Precondition validity
No issue.
- `block.timestamp >= rho` rests on rhoMonotoneNotInFuture.
- `requireInitialized` is the threat-model assumption.
- vsrAndBoundsSane and totalSupplyIsSumOfBalances are VERIFIED in Run 5 (p1, p4).

## 4. Overconstrained inputs
No issue. Every bare `require` is one of:
- a premise of the property text;
- a construction step (the role holders in exitsOpenAfterFullImpairment; `e.block.timestamp == rho` in nowChiMonotoneInRate);
- an instrumentation reset;
- `nowChi > 0` for conversions, justified by zeroChiViews.

## 5. Trivializing or unfaithful models
No issue.
- I re-checked the `_rpow` revert model against SparkPrimeVault.sol:1099-1120. Every real overflow comes from a square or a product that is later multiplied into z, because the loop only squares while a higher bit remains. So for base >= RAY a real revert implies a result >= 2^256/RAY/2, and the summary reverts in every such case.
- The success paths that the summary loses are recorded, together with the rules affected (rpow_model.spec:32-41 and the ledger). The liveness rules impairRemainsPossible and setVSRRemainsPossible take "drip does not revert" as a premise, so the regime is excluded there consistently.
- The ERC20, SafeERC20 and savings models and their exclusions are justified at the model and in the ledger.

## 6. Manifest errors
No issue.

## 7. Meaningful contract interaction
No issue. Every rule asserts on contract outputs, contract storage, or ghost token state that the contract's calls move.

## 8. Property coverage
No issue.
- Every clause of all 15 properties maps to a verified rule.
- The drip sites I listed from the source (SparkPrimeVault.sol:256, 310, 323, 381, 421, 504, 570, plus drip itself) equal `dripsInternally`.
- Every non-view function that prices through convertTo*/nowChi is in `isQueuePricing`.
- Clause 5 of ap_full_impairment_zeroes_value_keeps_exits_open is narrower for processPendingRedeems, and its sources are correct: the convertToShares division by nowChi at SparkPrimeVault.sol:431, design.md Q-3 and TS-11.
- The ceil tolerance comes from the property text.
- The upgradeToAndCall deletion is the campaign-wide carve-out.

## Required changes
(none)
