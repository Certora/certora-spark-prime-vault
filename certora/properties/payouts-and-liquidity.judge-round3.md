Verdict: ACCEPT

# Payouts and liquidity review, round 3

## What I checked

- Round-2 verdict (`payouts-and-liquidity.judge-round2.md`, REJECT, five documentation-only changes) against `property_rules.json` and the commentary section "Round 2 judge fixes".
- **Runs are on the current text.** I downloaded the sources of all five jobs of the run of record (p1 b19b4b97, p2 2a216a34, p3 83540a06, p4 7276d85b, p5 044ed3e6) and compared them with the files on disk:
  - `payouts-and-liquidity.spec`, `payouts-claims.spec` (p3) and `payouts-process.spec` (p4, p5) are byte-identical.
  - So are `invariants.spec`, `share-supply.spec`, `scene*.spec`, `accounting-domain.spec`, the summary specs, `AssetHarness.sol`, `SavingsVaultHarness.sol`, `SignatureWalletHarness.sol` and the p1/p3/p5 confs.
  - `src/SparkPrimeVault.sol` differs only in lines 50-69. Those lines are the ASCII-art banner comment, re-encoded by the download. The code is identical.
- **Verdicts.** I re-read p3 and p5 with `prover-cli --verdicts`. Both jobs SUCCEEDED.
  - p3: every rule VERIFIED.
  - p5: `net_backing_margin_processors` TIMEOUT 2. P-26 ERROR 2, `owner_status…` ERROR 2, additivity ERROR 4.
  - These match the claimed status.
- **Validator.** `validate-properties` returns rc 0, and every property's tagged rules equal its `property_rules` mapping.
- **Outcome counts match `property_rules`** (21 properties):
  - 6 verified: U-04, U-06, U-12, U-13, U-14, U-16.
  - 7 verified (bounded loop): P-11, P-14, U-02, U-08, U-09, U-10, U-15.
  - 5 partial: P-10, U-05, U-07, U-11, U-17.
  - 3 not proven: P-26, U-01, U-03.

## Round-2 required changes

1. **Bounded-loop labels: satisfied.** Every instance that round 2 listed now carries `verified (bounded loop)` and a `bounded_loop` note citing threat_model.md:221:
   - P-14 and U-08;
   - the processor instances of U-09, U-10 and P-10 (`processPendingDepositCancellations`);
   - P-11 (`processPendingDeposits` and `processPendingDepositCancellations`);
   - the U-15 preservation steps, the whole-call clause 4 of U-07, and the `after_credits` rule of U-05;
   - U-02 clause 3.

   The commentary repeats the list.
2. **zero_asset narrower note: satisfied.** `property_rules` U-17 `narrower` and the commentary now state:
   - the implicit `nowChi() > 0` and no-overflow premise (A-16) of the non-`@withrevert` calls at payouts-process.spec:306-310;
   - the excluded reachable `chi == 0` state (D-8, TS-11, with the src:427/919 revert);
   - the D-8 reason for not attributing that revert to the fill.
3. **owner_status narrower: satisfied.** U-01 has a `narrower` entry. It matches payouts-process.spec:385-390: the entry is taken in the queue that `f` processes.
4. **Savings-price premise: satisfied in substance.**
   - The model ledger and the round-2 analysis now say that `nowChi <= max_uint192` is implied (< 2^167) and is not an assumption.
   - The comment at payouts-and-liquidity.spec:43-46, and the reason string at :49, still say "truncation" and "century at MAX_VSR". The commentary says explicitly that this comment is wrong and why it was left unedited: editing it would break byte-identity with the run of record of all five parts, which all import the file.
   - The conjunct changes nothing that the prover checks. I accept this trade-off and do not ask for a re-run of five parts to fix a comment.
5. **U-02 clause mapping: satisfied.**
   - Clause 3 ("or process call … finds nothing") maps to `claimable_never_decreases_outside_claim` and `vault_asset_balance_lowered_only_by_claim`, with a composition note.
   - Clause 4 ("total receipt … never exceeds that credit") maps to `claim_pays_exact_balance_to_owner_once` and the settled-at-transfer rule, with a composition note.
   - The commentary writes out the argument.
   - It is sound. Both processor rules are parametric from any state that satisfies the invariants, and the mid-claim state (claimable zeroed, total lowered, asset not yet moved) satisfies the claim-sum and claim-backing invariants. A-14 (no callbacks) makes re-entry moot for the real models anyway.

## The 8 criteria

1. **Code smells.** No new issue. Two cosmetic points, no change required:
   - U-02 clause 4 is labelled `verified` although its composition relies on clause 3, which is bounded. The property's `final_status` is already `verified (bounded loop)`, so the report is not affected.
   - The spec comment from point 4 above.
2. **Guideline compliance.** No issue. Rule text is unchanged since round 2.
3. **Precondition validity.** No issue. Unchanged; every required invariant is VERIFIED in the run of record or in its owning unit.
4. **Overconstrained inputs.** No issue. Both unrecorded narrowings from round 2 (U-17 and U-01) are now recorded.
5. **Trivializing or unfaithful models.** No issue. The ledger is corrected for the savings-price bound. The harnesses are byte-identical to those the runs used.
6. **Manifest errors.** No issue. The validator is clean and `property_rules` is total (21 of 21).
7. **Meaningful contract interaction.** No issue. Unchanged.
8. **Property coverage.** No issue.
   - The narrower and bounded markings are complete, and the 17 user properties are faithful (held from round 2).
   - **Closing the four timed-out rules as expected-to-fail (prover limitation) is correct.**
     - Each shows its limitation in the run of record (p5: TIMEOUT or ERROR at the global timeout). None has a counterexample on the current text.
     - Each had at least two principled fixes:
       - `net_backing_margin_processors`: split out of the parametric rule, then the slow part raised to 3600 s.
       - P-26: the quantifier removed, a ledger bound in place of the `forall`, then 1800 s and 3600 s. That makes four timeouts over two rounds.
       - `owner_status`: the status-range fix, then 1800 s and 3600 s.
       - Additivity: a shared part at 3600 s, alone at 1800 s, then an isolated spec with only its `totalClaimable` hook (d3811d01, ERROR). d3811d01 and 4307e767 are cited only as extra evidence; 4307e767 is correctly not used as the run of record.
     - SKILL.md "No single property drains the budget" allows closing a rule as a prover limitation when the Timeout Resolver "was not available (say why)". The resolver was unavailable because the Runs API refused the key (401 invalid_api_key), and certora/logs/budget.md:14 records that.
     - The unit's notes give "prover limitation" as the reason, so the report lists these four rules as coverage gaps, not as findings.
   - **Optional record keeping.** When you write `unit_status`, you may spell the four rule statuses as other units do: `timeout (expected-to-fail: prover limitation)`, and cite budget.md:14 for the resolver. That is a wording alignment, not a defect.

## Required changes
(none)
