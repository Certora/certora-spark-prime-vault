Verdict: REJECT

Unit: deposit-cancellations (suite certora/properties/deposit-cancellations.property-suite.json), campaign round 2.

What I checked:
- certora/specs/deposit-cancellations.spec, scene.spec, scene-accounting.spec, the invariants.spec filters, both harnesses, both confs, property_rules.json, commentary.md (with the Round 2 ledger), the suite, and the user wording in certora/analysis/user_properties.json.
- Source: src/SparkPrimeVault.sol 286-294, 374-411, 520-559, 661-714, 716-733, 974-998, 1099-1121. Also design.md A-1..A-16 and threat_model.md 195-207.
- Verdicts, re-read with `prover-cli --verdicts`:
  - p2 5f146f43: account_status_stays_readable VERIFIED 29; cancellation_inherits_original_owner, eligible_registered_owner_can_cancel and one_cancellation_after_sleeve_accrual VERIFIED.
  - p1 462b98f2: eligible_cancellation_processing_advances TIMEOUT.
  - r2-1 01fcada4: both permit overloads VIOLATED only by the assertion "Trying to hash a non-constant length array whose length may exceed the bound" at src:697.
- `validate-properties`: rc 0, no errors or warnings. The tags match property_rules.

The spec is sound. Every required change below is in the commentary or property_rules. No rule text changes, so no prover re-run is needed.

## 1. Code smells
- deposit-cancellations.spec:142 `livePrice <= max_uint192` is a pointless bound, because it is always true.
  - `cancelSleeve.nowChi(e)` (:141) is called without @withrevert. The harness computes it with checked arithmetic: `_rpow(..) * chi / RAY` (SavingsVaultHarness.sol:50). The returned value is therefore at most (2^256-1)/10^27 < 2^167. SparkVault v1.0.1 does the same.
  - The conjunct is harmless, but property_rules lists it as a narrowing (see criterion 4).
- Nothing else. The assert at :145 checks harness behaviour; it is not a tautology.

## 2. Guideline compliance
No issue. Every `require` has a reason. `lastReverted` is read immediately after each call. The tags are correct, and the helper rule has none.

## 3. Precondition validity
No issue.
- The rules require these invariants: pending_cancellation_total_matches_queue, total_claimable_equals_sum_of_claimable, claimable_assets_are_backed and pending_deposit_total_matches_queue. They cover every checked subtraction and addition on the path:
  - src:391-393: the subtractions.
  - src:994-995: the claimable additions.
  - src:550: the subtraction in P-28.
- requireReadableStatus rests on account_status_stays_readable (VERIFIED 29). The exclusions in that rule are justified:
  - permit / permit(bytes) write only `nonces[owner_]` and `allowance[owner_][spender_]` (src:676, 694). r2-1 shows that their only failure was the hashing-length bound.
  - upgradeToAndCall is excluded in the same way across invariants.spec.
  - The base case (zero storage = NONE) holds by the storage layout. setAccountStatus is the only writer, and the ABI decoder range-checks its enum argument.

## 4. Overconstrained inputs
Every `require` maps to a property premise, threat_model.md:203 (no ether; drip at the same timestamp; A-16 for converting functions), A-1/A-5/A-9/A-10/A-13/A-16, the sleeve's real initialization and setter bounds, or the proven lemma.

On the two premises the brief asked about:
- "Sleeve dripped at the processing timestamp before the call" (:144) is NOT a premise of P-25. It removes states where the sleeve's rho < block.timestamp. property_rules correctly records it as narrower, and P-25 is correctly marked `partial`.
- "Live price <= 2^192" (:142) does not narrow anything, because every non-reverting nowChi satisfies it (criterion 1).
  - property_rules.json `narrower[2]` and the commentary ("live price <= 2^192"; "narrower ... in three ways") report it as a narrowing. That is wrong, even though it errs on the conservative side, and the report will copy it.
- `block.timestamp <= 2^64` is a deployment fact. Recording it as narrower is acceptable.

## 5. Trivializing or unfaithful models
The compoundAtRay summary (scene.spec:19-41) drops the revert branches of the real `_rpow` (src:1105-1117 and SavingsVaultHarness.sol:155-164). I checked whether this makes the VERIFIED n == 1 rule unsound for the "does not revert" clause. It does not:
- Each dropped revert is a revert at some argument pair. In every `_rpow` evaluation that `processPendingDepositCancellations` makes, a premise of P-25 already requires the real routine to succeed on the same arguments.
  - Prime drip (src:380 → 723). The rule tests `drip@withrevert(e)` at the same storage (`ready`, :166-169) and with the same env, so the arguments are identical. A real revert there falsifies the premise "drip() does not revert".
  - Sleeve, one_cancellation_after_sleeve_accrual. The sleeve is dripped at e.block.timestamp before the call (:144-145), so rho == block.timestamp inside the processor. maxRedeem → nowChi (SavingsVaultHarness.sol:50) and every redeem → drip (:55) take the branch without accrual. The sleeve's `_rpow` is never evaluated in the processor.
  - Sleeve, eligible_cancellation_processing_advances. The single accrual in the call (the first redeem) uses (vsr, t - rho). Those are the arguments of the rule's own `nowChi(e)` / `maxRedeem(e, vault)` reads (:75, :92), which A-13 says do not revert. Later redeems see rho == t.
- On the value side, the ghost leaves the result free within axioms that the real routine satisfies on non-reverting arguments. These axioms were already checked in the rate-accumulator review. The rule therefore quantifies over a superset that contains the real value.
- Conclusion: the n == 1 result is sound for the non-revert clause. Report it as VERIFIED against the SavingsVaultHarness + compoundAtRay model, within the recorded narrowing.

Finding: commentary.md (Round 2, Model ledger, first bullet) says "That gap is unjustified for a success claim, and it is noted." The ledger gives no justification, and the skill treats an assumption without one as a finding (prover-loop.md "Write the justification at the model").
- Phase 7 will read this ledger and report P-25's verified part as resting on an unjustified assumption. That is not the case.
- Replace the sentence with the argument above, per rule, and name the premise that covers each `_rpow` call.

The other models are fine:
- AssetHarness: blockedReceiver stays symbolic, and the custody exemption is A-10.
- The harness's real redeem keeps the failure conditions of the fallback redemption: balance, liquidity and transfer (threat_model.md:207 item 5).

## 6. Manifest errors
No issue.

## 7. Meaningful contract interaction
No issue. Every assert reads contract storage after the call: the queue length and owner, the head and the head's shares, and lastReverted of the vault call.

## 8. Property coverage
- P-15 (cancellation_inherits_original_owner): no issue. The caller and roles are symbolic. The assert checks the new ID, the length and the copied owner (src:542).
- P-28 (eligible_registered_owner_can_cancel): no issue. Every premise matches the property's wording. paused and chi are unconstrained. The invariant supplies the subtraction at src:550.
- P-25:
  - eligible_cancellation_processing_advances is a faithful formalization within the three-iteration optimistic bound and t <= 2^64. Its verdict on the current text is TIMEOUT, and it was closed as a prover limitation after two fixes.
  - one_cancellation_after_sleeve_accrual proves n == 1 under the recorded narrowing.
  - `final_status: partial` is correct.
  - Note: the TIMEOUT row of prover-loop.md also names the Timeout Resolver, which was not tried. SKILL.md "Completion (per unit)" (b) keeps a unit open while a rule ends TIMEOUT. This is not a spec defect; the orchestrator should account for it when closing the unit.
- Stale commentary that the report would copy:
  - The pre-Round-2 bullets say "the rule bounds every underlying balance by issued supply". The broad rule dropped that bound (spec:64-66).
  - They also say "No trace-based cause ... has been established". Round 2 established and fixed the causes.

## Required changes
1. commentary.md, Round 2 Model ledger: replace "That gap is unjustified for a success claim, and it is noted" with the per-rule justification from criterion 5:
   - prime `_rpow` in the processor has the same arguments as the premise drip at `ready`/`start`;
   - in the n == 1 rule, no sleeve `_rpow` is evaluated inside the processor, because the sleeve was pre-dripped;
   - in the broad rule, the sleeve `_rpow` has the same arguments as the rule's nowChi/maxRedeem reads (A-13);
   - the axioms hold for the real routine on non-reverting arguments.
   State that P-25's verified part is reported as verified against the SavingsVaultHarness + compoundAtRay model.
2. property_rules.json `cancellation_processing_makes_progress`:
   - remove "and its live price is <= 2^192" from `narrower[2]` and from `rule_status`/commentary ("three ways" → two plus the timestamp bound);
   - say that spec:142's `<= max_uint192` is implied by the checked nowChi arithmetic. Deleting that conjunct is optional; if you delete it, re-run p2.
3. commentary.md, pre-Round-2 section: mark as superseded, or correct, the sentences "the rule bounds every underlying balance by issued supply" and "No trace-based cause or source-level liveness defect has been established".
