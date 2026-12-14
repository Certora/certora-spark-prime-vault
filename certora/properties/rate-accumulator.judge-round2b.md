Verdict: REJECT

Unit: rate-accumulator (suite certora/properties/rate-accumulator.property-suite.json), campaign round 2, second judged round (2b).

What I checked:
- All 8 spec files, the 5 confs, custom_summaries.spec, SparkPrimeVault_base_summaries.spec and the files it imports (OZ_SafeERC20.spec, UUPSUpgradeable.spec), lib/oz SafeERC20.sol, src/SparkPrimeVault.sol, design.md, threat_model.md, the commentary (Round 2 and Round 2b), property_rules.json and the previous verdict (judge-round2.md).
- Verdicts re-read with `prover-cli --verdicts` for the five final jobs (e8dd4632, a1bbaeb3, 5ec9f48c, 0495005d, 8dc08092). Every job SUCCEEDED and every rule is VERIFIED, with no SANITY_FAILED leaf. exitsOpenAfterFullImpairment has 6 leaves and exitsNeverReadChi has 4.
- `validate-properties`: rc 0, no error or warning. A script check found every rule in property_rules carries a matching `/// @property` tag, and no rule has a tag without a property_rules entry.

## Previous required changes (judge-round2.md)
1. Frames. Satisfied as listed: the six configuration getters, accountStatusOf[x], nonces[x], savings()/asset() and `.owner` of entry i in all three queues are asserted in impairChangesOnlyChi, setVSRChangesOnlyRateState and setVSRBoundsChangesOnlyBounds (rate_specific.spec:261-318, 334-385, 424-483). New gaps in the same frames are under criterion 8 below.
2. Claim, option (b). Satisfied. claim is in `isExit` (relational.spec:51-57). The SafeERC20 summaries are exact-contract, env-free CVL functions (common.spec:50-67), and the rule is a real two-run check. claimNeverReadsRateState is gone.
3. Exit set. Satisfied:
   - requestRedeem was added.
   - processPendingRedeems is recorded as narrower in clause 5. The citations check out: design.md:433 Q-3, ISparkPrimeVault.sol NatSpec 530-532, threat_model.md:93 TS-11, and P-30 at threat_model.md:173.
4. Model justifications. Partly satisfied:
   - rpow_model.spec:27-41 now gives the correct regime. I re-derived it: 2^256/r lies in (RAY, 2·RAY], and RAY^2/2^127 is about 5.9e15. The file also names the rules that lose those success paths.
   - The A5 bit argument at rpow_model.spec:17-23 is correct. I checked it against the routine: z starts at x when bit 0 is set and at RAY otherwise, mul(RAY, y) == y, and c_k <= x_{2^k} by induction.
   - The real_rpow.spec header is fixed.
   - The ERC20 ledger now gives per-rule reasons for the blocklist.
   - NOT done: the Model ledger itself (commentary.md:63) still contains the false sentence "each of which overflows `_rpow(..) * chi` for chi >= 2 anyway" and the generic A5 justification that the previous judge rejected. Only a section-level "supersedes" note points away from it. See criterion 5.
5. `A16()` and `requireA16Accrual` are deleted. Satisfied: grep finds nothing.

## 1. Code smells
- rate_specific.spec:274 and :287 read `_depositRequests[i].owner` twice (do0 and fdo0), and both are asserted (:300 and :315). Remove one of them.
- The base summaries still import OZ_SafeERC20.spec. Its wildcard `_.safeTransfer` / `_.safeTransferFrom` entries are now shadowed by the exact `SafeERC20.*` entries in common.spec:50-55. The file is shared with the campaign, so no change is required. The run confirms that the exact entries win: the requestDeposit leaves are no longer SANITY_FAILED.
- No tautological asserts.

## 2. Guideline compliance
No issue. Every `require` has a reason string. `lastReverted` is captured immediately after each call. The persistent ghosts are instrumentation only.

## 3. Precondition validity
No issue. `block.timestamp >= rho` rests on rhoMonotoneNotInFuture. `requireInitialized` is the threat-model assumption. vsrAndBoundsSane and totalSupplyIsSumOfBalances are VERIFIED in p1 and p4.

## 4. Overconstrained inputs
No issue.
- In exitsOpenAfterFullImpairment, the role requires are construction steps.
- pause() has no whenNotPaused guard (SparkPrimeVault.sol:473-476), so the p0 == true branch is not pruned.
- Paths where impair(totalAssets()) reverts (totalAssets() == 0) are states where no full write-down is possible, so the property does not apply there.

## 5. Trivializing or unfaithful models
I checked the SafeERC20 summaries (common.spec:42-67) against lib/oz SafeERC20.sol:34-47 and 188-254:
- The spender is the vault (executingContract), as in the real code.
- A false return reverts, and a revert in the token reverts, as in the real code.
- Tokens that return nothing are not separately modelled. They are equivalent to the summary on success.
- One real failure condition is missing: the real `_safeTransfer` / `_safeTransferFrom` also fail when the token has no code and returns no data (SafeERC20.sol:208, 251). A standard OZ ERC20 also reverts on a transfer to address(0).

Neither omission hides a revert a rule depends on:
- No liveness rule moves tokens (impairRemainsPossible, setVSRRemainsPossible).
- In the two-run rules (exitsOpenAfterFullImpairment for claim; earlierDripDoesNotChangeFill and setVSRCommutesWithProcessing for requestDeposit), both runs see the same token address, token ghost state, receiver and amount. pause, impair, unpause, drip and setVSR move no tokens (impairChangesOnlyChi, setVSRChangesOnlyRateState). Each condition therefore fails in both runs or in neither.

The models are sound for this unit, but the ledger must list these conditions.

Findings:
- (a) commentary.md:63 (Model ledger, `_rpow` entry) still says the excluded real successes "each ... overflows `_rpow(..) * chi` for chi >= 2 anyway". It still gives the generic "each step rounds ... half-up" sentence as the justification for A2 and A4–A6, and its list of the rules resting on A4–A6 is the old one.
  - These are the statements judge-round2.md change 4 asked to correct "at rpow_model.spec:21-22 and the ledger".
  - The report draws on the ledger, so a known-false sentence must not stay there behind a pointer. Correct the entry in place, to match rpow_model.spec:17-41 and Round 2b change 4.
- (b) The ledger's ERC20/SafeERC20 entry (commentary.md:64, 67 and the Round 2b "Model ledger corrections") lists the kept failure conditions (balance, allowance) and the blocklist, but not the two conditions above. List them as not modelled, with the same two-run / no-liveness argument.
- (c) custom_summaries.spec:12-14 ("Reach: ... SafeERC20.safeTransfer / safeTransferFrom / forceApprove (transfer, transferFrom, approve)") is stale after Round 2b.
  - safeTransfer and safeTransferFrom are now summarized at the library level in common.spec, so they never reach the wildcard `transfer` / `transferFrom`.
  - forceApprove is summarized in savings_model.spec, which relational.spec and impair_math.spec import.
  - Only this unit imports the file, so fix the header.

## 6. Manifest errors
No issue.

## 7. Meaningful contract interaction
No issue. Every rule asserts on contract outputs or storage, or on the ghost token state that the contract's calls move.

## 8. Property coverage
Findings:
- (a) ap_initialization_yields_zero_rate, clause 4 ("setVSRBounds ... changes nothing but the bounds"): `setVSRBoundsChangesOnlyBounds` (rate_specific.spec:334-385) checks `_depositRequests[i].shares` but not `_depositCancellationRequests[i].shares` or `_redeemRequests[i].shares`. The two sibling frames do check them (rate_specific.spec:302-304 and 466-469). The queue entries of two of the three queues are therefore not framed.
- (b) Request.timestamp. ISparkPrimeVault.sol:52-56 defines Request as {owner, timestamp, shares}, and the getters at SparkPrimeVault.sol:745-859 expose the timestamp. None of the three frames asserts `.timestamp` of entry i. This leaves part of:
  - "queues ... unchanged" (ap_impair_changes_only_chi clause 1);
  - "changes only chi, rho and vsr" (ap_rate_change_gated_and_not_retroactive clause 3);
  - "changes nothing but the bounds" (ap_initialization_yields_zero_rate clause 4).
  
  This is the same class as judge-round2.md finding 8(a), the entry owner. Request.timestamp is a field of every queue entry, so this is a fact about the code and not a matter of judgment.
- Not required: name/symbol/decimals. They are ERC20 metadata set only in initialize, not configuration in design.md's sense.
- Everything else is covered clause by clause:
  - Clause 4 of ap_full_impairment_zeroes_value_keeps_exits_open has exitsNeverReadChi over all four methods.
  - Clause 5 is a two-run check over 6 exits, with processPendingRedeems narrower and sourced.
  - The ceil tolerance comes from the property text.
  - The rpow axioms A2 and A4–A6 are recorded assumptions with written arguments.

## Required changes
1. In `setVSRBoundsChangesOnlyBounds`, also assert `currentContract._depositCancellationRequests[i].shares` and `currentContract._redeemRequests[i].shares` unchanged.
2. In all three frames (`impairChangesOnlyChi`, `setVSRChangesOnlyRateState`, `setVSRBoundsChangesOnlyBounds`), also assert `.timestamp` of entry i unchanged for all three queues.
3. Remove the duplicate `_depositRequests[i].owner` read and assert in `setVSRChangesOnlyRateState` (do0 / fdo0).
4. Correct the Model ledger `_rpow` entry (commentary.md:63) in place:
   - the excluded regime as in rpow_model.spec:32-41;
   - the A5 bit argument instead of the generic rounding sentence;
   - the current list of rules resting on A5 and on A4/A6.
   Also mark the Round 2 "Runs this round" entry "Run 2 (final full run, current text)" as superseded by Run 4.
5. In the ledger's SafeERC20/ERC20 entry, list as not modelled:
   - the SafeERC20 failure for a codeless token with empty return data (lib/oz SafeERC20.sol:208, 251);
   - the standard-token revert on a transfer to address(0).
   For each, give why it is harmless: no liveness rule moves tokens, and the two-run rules see the same token, state, receiver and amount in both runs.
6. Update the custom_summaries.spec:12-14 "Reach" header: safeTransfer and safeTransferFrom are summarized in common.spec, and forceApprove is summarized in savings_model.spec where that file is imported.
7. Re-run every part whose spec text changes (at least p2), and record the run in property_rules and the commentary.
