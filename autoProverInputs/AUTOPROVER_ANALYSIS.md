# Certora AutoProver run on spPRIME: critical analysis

**Target:** `sparkdotfi/spark-prime-vault` @ `v1.0.0-beta.2` (`a8f3d62`), `src/SparkPrimeVault.sol:SparkPrimeVault`
**Run:** `spark-prime-vault/certora/`, certora-autoprover skill **0.12.0** (AutoProver ref `7aaf8251`), certora-cli **8.21.0**, 2026-12-09
**Assessor:** individual assessment (one agent, fresh context), followed by a quorum review of three independent judges who did not see the individual grade (see "Quorum review" at the end). Corrections that the quorum's count disputes forced are marked **[Q-corr]** inline.
**Status:** analysis only. No prover job was launched. No other file was edited.

---

## 0. Verdict in one screen

| Question | Answer |
|---|---|
| Did the run work? | **Yes, mechanically very well.** All 9 units closed `ACCEPTED`. 88 properties and 148 property rules, plus 85 helper rules. **0 TIMEOUT, 0 ERROR, 0 sanity failures, 0 skipped, 0 dropped.** It used 108 cloud jobs and 608 prover-minutes, about 12% of the 5000-minute budget, in about 4h20m of wall clock. |
| Outcome counts (properties) | **79 verified, 7 violated, 2 partial**, 0 skipped, 0 timeout, 0 not run (88 in total). |
| Outcome counts (rules) | 148 property rules: 141 verified, 7 violated. The 85 helper rules were all verified. |
| New findings? | **None at Low or higher.** All 7 violations are Informational: 6 restate threat-model leads that already existed (S-1, Q-1, C-1, Q-6b, R-1, R-2), and 1 is new but dust-sized (F06, `impair` double floor, later DROP). |
| Did it contribute to the only surviving Low (PLB-01)? | **Indirectly.** F01 (`redemptionsCannotConsumePendingDepositBacking`) is the substrate that Plamen-B chained into PLB-01 (`explore/plamen-b/CHAIN.md` S1). F01's own recommendation is essentially the PLB-01 fix. But the run graded F01 Informational and explicitly "did not model" the loss case, so it stopped one sequence step short of the finding. |
| Were the properties independent of us? | **No.** Phase 4 was drafted in the orchestrator's context "against the skill's property classes **and the threat model**" (transcript l.325). `THREAT_MODEL.md` rev 1 (14:21Z) predates the run (14:24Z), and the generator brief lists it as context. The hosted property generator never ran (legacy key, 401). The "6 of 7 violations were threat-model leads" overlap is therefore partly **circular**: the tool confirmed our hypotheses rather than discovering them. |
| **Final grade (quorum)** | **B- (6.9 / 10)**: the median of the individual 7.2 and judges 6.8, 7.0 and 6.5. The spread is 0.7 and every score maps to B- on one scale. Of the 8 skip/not-attempted decisions that all four reviewers voted on, the quorum disagrees with the tool on 5: 4 unanimously, and the permit partial by 3 votes plus 1 "partly". It also disagrees with 2 of the 3 model bounds that the judges raised, so 7 of 11 decisions are rejected in total. The individual and the quorum diverge on 3 items, all of them about disclosure of model bounds. See "Quorum review". |
| Spec grade (individual) | **B- (7.2 / 10).** It is sound, strong and very reusable for the mechanical core: ledgers, queues, compliance gating, per-fill value bounds. It is weak on what matters most for spPRIME: loss allocation across claimant classes, multi-step economic sequences, liveness lower bounds, role liveness and the integration surface. |
| Useful as audit guide / threat-model input? | **Yes, clearly.** 15 of the 22 `FINDINGS.md` candidates cite an AutoProver output (F01–F07 or E1–E12). `PROPERTY_LEADS.md` V1–V20 and E1–E12 were generated from it. `INVARIANTS_V2.md` (51 invariants) states that it "builds on" them. All 88 properties are aliased into 84 of the 169 campaign `P-*` rows. **[Q-corr]** That is 83 rows by suite-property id; the 84th is aliased only by a rule name. Only 7 of the campaign's 35 expected-break monitors have a Certora property. Its `SavingsVaultHarness.sol` was reused by the symbolic track. |

---

## 1. Run overview

### 1.1 How I counted (method and reconciliation)

| Number | Source and method |
|---|---|
| 88 properties | Sum of `properties[]` across the 9 `certora/properties/*.property-suite.json` (14+12+12+10+9+9+9+7+6). It matches `verification-results.json` `properties` (88 entries) and `report.md` §1. |
| Property statuses | `verification-results.json` `properties[].status`: `Counter` gives verified 79, violated 7, partial 2. |
| 148 property rules | Unique `(spec, rule)` pairs across `properties[].rules[]`. There are **151 rule entries but 148 unique rules**, because 3 rules are tagged with two properties each: `blockedOwnerCreditedCancellations`, `blockedOwnerCreditedRedeems` and `impair_never_increases_chi`. The 148 split into 141 verified and 7 violated. |
| 85 helper rules | I regex-counted `rule`/`invariant` declarations in `certora/specs/*.spec`: 233, excluding the autosetup sanity spec. 233 − 148 = 85. **[Q-corr, clarification]** There are 235 declarations under `specs/` in total: 234 in `specs/*.spec` and 1 in `specs/setup/sanity-scene.spec`. Both sanity specs hold 1 rule each, and 233 excludes both. This matches report.md §1 ("A further 85 helper rules"). |
| Rule kinds | Of the 148 property rules: 99 plain rules, 30 parametric rules (`method f`) and 19 CVL invariants. Across all specs there are 23 invariant declarations (20 in `invariants.spec`, 3 in `payouts-…spec`), and 76 rules contain `satisfy` (reachability witnesses). |
| Jobs and minutes | `certora/logs/budget.md`, final line: 108 jobs / 608 min of 500 / 5000. Identical in report.md §11 and THREAT_MODEL App. B. |
| Wall clock | The user's request is at 14:24Z (transcript). Autosetup ran 16:28–16:48 local (UTC+2). Round 2 finished at 20:32 and `report.md` was written at 20:46 local. That is **about 4h20m** in total. |

**Discrepancies found and reconciled:**
1. **85 vs 88 properties.** At Phase 4 the transcript says "All 9 suites (85 properties) pass validate-properties". The invariants unit was reopened in round 2 to add **3 requested invariants**, which gives 88 (`budget.md`; `invariants.property-suite.json` mtime 19:29). Not an error.
2. **Faithfulness labels.** `verification-results.json` marks 86 properties `exact` and 2 `partial`. Yet `property_rules.json` records **5 more properties proven only in a narrower form**: `parameter_setters_are_role_gated`, `minimums_stay_nonzero` and `initialize_only_once` (upgrade excluded), `operator_can_always_fully_cancel` (counter-overflow states excluded), and `cancellation_payout_equals_savings_value` (savings-vault-as-owner excluded). The skill says `faithfulness` must be `partial` for those. The narrowings are benign, since the excluded states are unreachable or trusted, but the label is inconsistent. report.md §7 does disclose them. **[Q-corr]** This understated the problem. report.md §7 also lists **36 properties** that hold only for calls with at most 3 fills. All of them are labelled `exact`, and the pruning comes from `optimistic_loop`. So at most **74** verified properties (79 − 5) are unqualified `exact`, and fewer once the loop bound is counted. Separately, an undisclosed elapsed-time bound applies; see the `_rpow` correction in §1.3.
3. **Stale `property_rules.json` status fields.** Several still read "OPEN … awaiting judge" or "GENERATED_ROUND_2" (rate, payouts, invariants, redemption, cancellation, admin) although every judge file ends in ACCEPT. The skill requires the closing status to be written into `property_rules.json`. This is bookkeeping only.
4. **Design-check misquotes.** report.md cites README l.115 (F04) and l.117 (F05) as "contradicted as written". Both lines sit in the README's *parameter table* and describe the **setter input check**, which holds. I verified this against the README. THREAT_MODEL B.4 already corrected it. Only README l.35 genuinely contradicts the code (F04).
5. **One final job compiled a stale model text.** The account-status unit's final job predates the addition of `approve`/`transferFrom` to `SavingsVaultHarness`. report.md §7 discloses this and argues it is harmless: those methods are never called and the rules range over vault methods only. I agree.

### 1.2 Phases reached (against the skill's Phases 0–7)

| Phase | Skill intent | What happened | Assessment |
|---|---|---|---|
| 0 Preflight | Tools, key, budget, Java | `uv` was installed through pipx and the plugin plus the `ai-composer[certora-cli]` toolchain at the pinned ref; budget 500 jobs / 5000 min | OK |
| 1 Design doc + hosted generator | Use the design doc; launch the hosted property generator | README used as the design doc. **Hosted generator not run**: the `CERTORAKEY` is a legacy prover key that the Runs API rejects (401). `property_generator_run_id = null`. | **Lost component.** The only independent property source never ran. |
| 2 Component model | `application.json` | 8 components plus a structural-invariants unit | OK |
| 3 Scene + autosetup | Closure, compilers, `--skip-llm` autosetup | solc 0.8.34 (osaka). Autosetup's DISPATCHER would have routed the spUSDC conversions back into the vault, so the orchestrator wrote `SavingsVaultHarness.sol` (155 lines, copied function by function from spark-vaults-v2 v1.0.1 `0a686ba2`) and linked it. USDC is `DummyERC20Impl`. ERC-7201: no source edits needed. | **Good judgment.** The harness is the single most valuable artifact of the run. |
| 4 Property formulation | **Up to 3 rounds per component**; work `property-classes.md`; record a per-class note | **One pass**, written by one script (`mk_suites.py`) in the orchestrator's context **while autosetup was still running**, informed by `THREAT_MODEL.md`. **No per-class notes were recorded.** report.md §5 admits this and reconstructs the reasons at Phase 7. | **Largest process deviation.** It removed independence and the "what did I miss?" rounds. |
| 5 Method difficulty | Rank hard methods, sound summaries plus a soundness unit | Sanity run: no method above 10 s (`processPendingRedeems` was the slowest at 10 s), so no difficulty summaries and no `summary-soundness` unit | OK as specified. But the in-spec `_rpow` and conversion summaries added later have **no soundness rule**; they are argued at the declaration (§6). |
| 6 Generate ↔ judge loop | Parallel generator and judge sub-agents, ≤ 3 rounds, barrier patches | **Parallel mode.** Round 1: 9 generators; judges ACCEPTED 3 (invariants, account-status, cancellation) and REJECTED 6 (erc20, deposit-queue, rate, redemption, payouts, admin). Barrier 1 applied 3 shared patches. Round 2: all open units ACCEPTED, so no round 3. 16 generator files and 16 judge files. | **Strong.** The judges were genuinely adversarial (a 6/9 first-round reject rate), with reasons such as unreachable antecedents, post-state-only FIFO, narrowed premises and unsourced tolerances. |
| 7 Report | report.md/json, verification-results.json, results-check | All produced, with findings trust-classed and design-checked | Good, apart from the misquotes and labels above |

### 1.3 Configuration, harness and summarization choices

- **Base conf** (`confs/SparkPrimeVault.conf`): `loop_iter 3`, `optimistic_loop true`, `optimistic_hashing true`, `hashing_length_bound 33`, `-destructiveOptimizations twostage`, `rule_sanity basic` in every unit conf, `global_timeout 1800`.
- **25 confs**: 1 base, 1 setup-sanity, and 23 unit parts. Each spec has 2–3 parts.
- **Scene:** `SparkPrimeVault` + `SavingsVaultHarness` (linked as `savings`) + `DummyERC20Impl` (linked as `asset`, and as the harness's asset).
- **Shared barrier patches:** `OZ_SafeERC20.spec` (`msg.value == 0`; a single `forceApprove` summary) and `scene.spec` (`savings.balanceOf(vault) <= savings.totalSupply()`).
- **Summaries and models:**
  - `_rpow` is an uninterpreted function, monotone above RAY. **[Q-corr]** This applies **only in the rate and payouts units**, because the summary sits in those two specs and not in `setup/scene.spec`. In the other 7 units (invariants, deposit-queue, cancellation, redemption, account-status, admin, erc20), the real assembly square-and-multiply loop runs under `loop_iter 3` + `optimistic_loop`. The rate spec's own comment (l.7-8) says this "would silently restrict `block.timestamp - rho` to < 16 seconds". Only deposit-queue's header (l.15-16) mentions it. report.md §7 does not.
  - `convertToShares`/`convertToAssets` are uninterpreted inside the payout and claim rules.
  - `ecrecover` is uninterpreted, with an ECDSA binding axiom for the replay rules.
  - The ERC-1271 staticcall is left unresolved.
  - `upgradeToAndCall` is `HAVOC_ALL DELETE`. Its authorization gate is proven through `SparkPrimeVaultUpgradeHarness`.
- **Trust model:** the skill default, under which every role and both external contracts are fully trusted. No user trust statement was given. ChainSecurity rc.1 treats OPERATOR, PAUSER, UNPAUSER and REDEEM_FEE_SETTER as **partially trusted** (found later). That difference matters: see §5 and §7.
- **Iterations:** at most 2 gen↔judge rounds. One round-1 TIMEOUT (`redeemPayoutBoundedByMaxWithdrawSharesBind`) was resolved by hand with proven floor-arithmetic lemmas (`lemmaFloorMulSuperadditive`, `lemmaFloorMulMonotone`). The Timeout Resolver was unavailable (same key issue).
- **Budget per unit (jobs / min):**

  | Unit | Jobs | Min |
  |---|---|---|
  | redemption | 16 | 205 |
  | payouts | 13 | 111 |
  | rate | 13 | 56 |
  | invariants | 12 | 54 |
  | admin | 9 | 53 |
  | account-status | 8 | 37 |
  | deposit-queue | 12 | 32 |
  | cancellation | 10 | 25 |
  | erc20 | 6 | 18 |
  | setup | 9 | 17 |

  100 `*.report.json` result snapshots are saved under `logs/`.

---

## 2. Properties found

### 2.1 By unit and outcome

| Unit | Props | Verified | Violated | Partial | Property rules | Helper rules |
|---|---|---|---|---|---|---|
| invariants (structural) | 14 | 14 | 0 | 0 | 18 | 6 |
| rate-accumulator-and-loss-realization | 12 | 10 | 2 (F04, F06) | 0 | 17 | 14 |
| deposit-queue | 12 | 10 | 1 (F03) | 1 | 16 | 12 |
| redemption-queue | 10 | 7 | 3 (F01, F05, F07) | 0 | 16 | 11 |
| deposit-cancellation-queue | 9 | 9 | 0 | 0 | 11 | 0 |
| payouts-claims-and-liquidity | 9 | 9 | 0 | 0 | 13 | 12 |
| account-status-and-compliance | 9 | 8 | 1 (F02) | 0 | 16 | 1 |
| erc20-and-permit | 7 | 6 | 0 | 1 | 20 | 10 |
| administration-and-pausing | 6 | 6 | 0 | 0 | 21 (incl. upgrade spec) | 19 (incl. upgrade spec) |
| **Total** | **88** | **79** | **7** | **2** | **148** | **85** |

### 2.2 By sort and by source

- **Sort (suite field):** 69 `safety_property`, 15 `invariant` (14 structural plus `claimable_assets_are_backed`) and 4 `attack_vector`. The 4 attack vectors are `donations_cannot_move_share_price`, `unregistered_head_cannot_block_other_deposits`, `redemptions_cannot_consume_pending_deposit_backing` and `shares_cannot_reach_unregistered_accounts`. **3 of the 4 attack vectors were violated.** Every one of those 3 maps to a threat-model hypothesis (S-1, Q-1, C-1).
- **Formal kind (rules):** 19 inductive invariants, 30 parametric rules and 99 single-method or sequence rules.
- **Source:** all 88 are `"source": "added"`. None came from the hosted generator and none are user-specified.

### 2.3 By audit category (my classification, each property in exactly one bucket)

| Category | # | Verified | Violated | Partial | Contents (representative) |
|---|---|---|---|---|---|
| Accounting / conservation / value | 22 | 21 | 1 (F01) | 0 | Σbalances = supply, vault balance = redeem escrow, claimable ledger and backing, per-fill no-overpay and bounded-underpay (deposit, redeem, cancellation), payout ≤ `maxWithdraw`, only take/queues move spUSDC, fee burn exact, capacity |
| Queue integrity | 16 | 16 | 0 | 0 | pending totals = queue sums, counters ≤ lengths, processed entries empty, valid owners, FIFO within a call (3 queues), partial fill at head, cancellation conservation and min, request gating |
| Compliance (AccountStatus) | 13 | 12 | 1 (F02) | 0 | only WARDEN sets status, FROZEN immobile, mints and direct payouts only to REGISTERED, claim blocked for FROZEN, status of 0/vault is NONE |
| Access control / admin config | 10 | 8 | 2 (F04, F05) | 0 | setters role-gated, minimums nonzero, VSR and fee bounds, pause blocks deposit/redeem paths, cancellation authorization |
| Rate / chi / pricing | 10 | 9 | 1 (F06) | 0 | chi moves only by accrual/impair, drip touches only chi/rho, impair preconditions and isolation, round trip, monotonicity, donation immunity, `rate_state_sane` |
| Liveness | 8 | 5 | 2 (F03, F07) | 1 | operator can always fully cancel, cancellation and claims work while paused, failed direct payout does not block the queue, tombstones skipped at zero capacity (partial) |
| ERC-20 / permit | 7 | 6 | 0 | 1 | transfer/allowance semantics, supply changes only in queue functions, permit (partial) |
| Upgrade / initialization | 2 | 2 | 0 | 0 | only admin passes `_authorizeUpgrade`; initialize once |
| **Total** | **88** | **79** | **7** | **2** | |

Observation: the run spent **45 of 88 properties** (queue integrity 16, accounting 22 and ERC-20 7) on bookkeeping that is cheap to prove and rarely where async-vault bugs live. It spent **8 on liveness and 0 on cross-claimant loss allocation**, which is exactly where PLB-01, M-02 and ECA-02 live.

---

## 3. Outcomes: every violation explained

| # | Property / rule | Finding | Tool grade | Our triage | Classification | Do I agree with the tool? |
|---|---|---|---|---|---|---|
| F01 | `redemptions_cannot_consume_pending_deposit_backing` / `redemptionsCannotConsumePendingDepositBacking` (attack_vector) | Redeem fills size by `maxWithdraw(vault)`, which includes the spUSDC backing pending deposits and cancellations (src l.431, 910-912) | Info, unprivileged, `documented` | M-01 KNOWN Info (CS SC5) **plus PLB-01 Low** (a new angle built on top of it) | **Real behavior, documented design (S-1 / I-S1).** It is the substrate of the only surviving Low. | **Partly.** The counterexample is right, the recommendation (cap by free backing) matches the PLB-01 fix, and the documented-design check is fair. But the severity reasoning ("No value is lost while the taken capital comes back in full … the run did not model that case") stopped before the one question that mattered: **what happens if a loss is realized after this fill?** A loss → pause → impair sequence rule would have exposed PLB-01. The skill's own rule says "formalize a sequence as a sequence … with the event as an explicit step." |
| F02 | `shares_cannot_reach_unregistered_accounts` (attack_vector) | REGISTERED holders can transfer to NONE accounts | Info, unprivileged, documented | M-03 KNOWN Info (PR #101) | **Expected design (C-1).** The property tested a stronger intent than the README states (l.89/135: NONE can send/receive). | Agree. It was a useful negative-space confirmation. |
| F03 | `unregistered_head_cannot_block_other_deposits` (attack_vector) | A non-REGISTERED head reverts `processPendingDeposits` until the operator cancels it | Info, trusted_party, documented | L-05 KNOWN Info | **Expected design (Q-1)**, README l.45/89 | Agree. The paired `operator_can_always_fully_cancel` proof is the real value here: it shows the operator can always clear the head. |
| F04 | `vsr_stays_within_bounds` | `setVSRBounds` does not re-check the live `vsr` | Info, trusted_party, documented | L-01 KNOWN Info (doc nit, README l.35) | **Expected design per NatSpec (R-1)**; a real README mismatch | Agree on the grade. **Disagree** on the cited README l.115, which is a setter input check, not a contradiction. |
| F05 | `redeem_fee_rate_stays_within_max` | `setMaxRedeemFeeRate` does not re-check the live fee | Info, trusted_party, documented | L-02 KNOWN Info (no doc contradiction) | **Expected design (R-2).** The property's premise rests on a misread README l.117, which is a setter input check. | **Partly a spec-intent bug**: the claimed invariant is not promised anywhere. It is still harmless and informative: the 1% hard cap is proven by `redeem_fee_rates_within_max_constant`. |
| F06 | `impair_reduces_total_assets_by_exactly_the_amount` | The double floor writes off up to `totalSupply/RAY + 1` extra. A companion rule bounds the excess and verifies. | Info, trusted_party, `contradicts_documentation` (README l.36) | L-03 DROP (≤ 1 wei at realistic supply) | **The only finding new to us. It is real but dust**, and it seeded E5. | Agree on Info. Note that E5's follow-on claim ("deposits revert at chi = 0") turned out to be wrong: deposit processing breaks and mints nothing (FINDINGS L-03; SPEC §5 X-list). |
| F07 | `registered_holder_can_always_request_full_exit` | A balance below `minRedeem` cannot `requestRedeem` | Info, self_harm, documented | L-06 DROP | **Expected design (Q-6b)**; the strict property was stronger than the design | Agree. The verified narrower rule (balance ≥ `minRedeem`, no pending drip) is the useful part. |

**Summary:**
- **0** violations are spec bugs that produced a false alarm.
- **1** violation rests on a mis-sourced intent (F05). It is still a correct counterexample.
- **5** are documented or expected design (F02, F03, F04, F05, F07).
- **1** is a real dust rounding issue (F06).
- **1** is a real economic surface (F01). F01 is the only one that mattered, and the tool under-explored it.

---

## 4. Every skip, partial, timeout and not-attempted item

The run reports **0 skipped, 0 dropped, 0 timeout, 0 not run**. That is true for the 88 suite properties. Below is everything that is **not fully verified**, including items the tool never attempted.

### 4.1 Partially verified properties (2)

| Property | Stated reason (tool) | My category | Agree? | Rationale |
|---|---|---|---|---|
| `permit_requires_valid_unexpired_signature` | "ecrecover of the EIP-712 digest equals owner" is not formalized because the digest is a 66-byte `abi.encodePacked` value that CVL `keccak256` cannot build. Also not formalized: binding of spender, value, deadline and chainid, and the ERC-1271 magic value `0x1626ba7e`. | Tool / language limit **plus a harness gap** | **Partly.** | The limit on building the packed hash in CVL is real. But the gap was closable without it: (a) a relational rule saying "two successful EOA permits with the same (v, r, s) from one state agree on spender, value, deadline and chainid" (the judge proposed exactly this); (b) a wildcard `isValidSignature` summary with a ghost return to assert the magic value; (c) a Solidity harness exposing the digest. It was later closed by Foundry (L-12 PoC: the digest binds every field). It was low risk either way, and the tool's disclosure was honest. |
| `cancelled_deposits_are_skipped_without_capacity` | The zero-capacity guarantee is proven only where `drip()` succeeds. Success at nonzero capacity is not claimed because `convertToAssets(availableCapacity())` overflows for chi above about 2^128. | Overflow horizon / nonlinear arithmetic (real behavior, not a prover limit) | **Yes.** | The excluded part is genuine contract behavior at absurd chi. L-18 puts the `drip` horizon at about 76.6 years at 100% APY. The tool correctly declined to claim it. |

### 4.2 Properties verified only in a narrower form (5, labelled `exact` in the JSON; see §1.1 item 2)

| Property | Narrowing | Agree? |
|---|---|---|
| `parameter_setters_are_role_gated`, `minimums_stay_nonzero`, `initialize_only_once` | `upgradeToAndCall` is removed from the parametric rules; covered by composition with `only_admin_authorizes_upgrade` | **Yes.** This is standard practice, and an admin upgrade is trusted. Storage-layout safety (M-04) is outside CVL anyway. |
| `operator_can_always_fully_cancel` | Excludes cancellation-queue length 2^256−1 and pending-sum overflow | **Yes.** Those states need more than 2^256 asset units. |
| `cancellation_payout_equals_savings_value` | Excludes the savings vault as owner, observed within a window of 4 entries | **Yes.** spark-vaults-v2 never calls `requestDeposit`. |

### 4.3 Global bounds (apply to 36 properties per report.md §7)

| Bound | Stated reason | Category | Agree? |
|---|---|---|---|
| `loop_iter 3` + `optimistic_loop`: at most 3 fills (4 visited entries) per `processPending*` call | Prover loop unrolling | Loop bound / tool limit | **Agree as a tool limit, disagree as the final word.** This was the largest proof edge (E4). The skill has no loop-invariant or inductive-iteration step. Campaigns closed it by testing: Forefy (~40 entries per call), invariants-v2 and the campaign's 200-split metamorphic tests. |
| `upgradeToAndCall` deleted | Havoc-all | Out of scope | Agree |
| `_rpow` uninterpreted (rate and payouts units) | Nonlinear / assembly | Nonlinear arithmetic | **Agree, with a reservation.** It has no soundness rule. The symbolic track later proved accrual monotone with the real `_rpow` for dt < 256 s, 1 day and 1 year, and for adjacent seconds at MAX_VSR. |
| **[Q-corr]** `_rpow` **not** summarized in the other 7 units | Not stated in report.md §7 | Undisclosed input-domain restriction | **Disagree (quorum, J1).** Under `optimistic_loop`, every execution that calls `drip()` with more than about 16 s of unaccrued time is pruned in those units. Safety verdicts are probably unaffected, because chi is arbitrary in the pre-state. Revert and liveness characterisations that depend on drip are narrowed without disclosure. The fix was a one-line import of the summary into `scene.spec`. I missed this in the individual pass. |
| USDC as a plain ERC-20 (no pause, no sender blacklist, no EIP-3009) | Model scope | Harness gap | **Agree for the vault's own invariants.** The judges' argument that none of these can debit the vault was argued, not proven. The fork track confirmed it (P-BAK-12) and found the X11 USDC-pause liveness caveat. |

### 4.4 Timeouts

Only one: `redeemPayoutBoundedByMaxWithdrawSharesBind`, which timed out in round 1. It was **resolved** with proven floor lemmas and is VERIFIED in the final run. I agree with the resolution: the lemmas are proven, not assumed.

### 4.5 Not attempted: property classes that produced no property

report.md §5 reconstructed these at Phase 7. Phase 4 recorded nothing, contrary to the skill.

| Class (`property-classes.md`) | Tool's stated reason | My category | Agree? |
|---|---|---|---|
| Two inputs share a key (hash collisions) | No hash-derived keys | Out of scope | **Agree** |
| How stale an external value may be | All external reads happen in the same transaction; the vault's price is the administered chi | Spec too narrow | **Disagree.** The dangerous staleness here is *economic*, not cross-contract: chi stays at its pre-loss value between the loss and `impair`. That is ChainSecurity SC7, and PLB-01 exploits it. The class was read too literally. |
| Re-entering actor | Only trusted callees | Out of scope (trust) | **Agree.** L-11 was a DROP. It becomes live only if the asset or savings vault changes. |
| Two roles, one address | Only `from ≠ to` examined | Spec gap | **Disagree, mildly.** A spPRIME TAKER that is also the spUSDC TAKER (FFY-01 / CS SC1), and a REGISTERED operator self-cancelling, are cheap parametric checks. |
| Privilege transitions (role left with no holder) | "No property asks …" | Spec gap | **Disagree.** M-02, the most important liveness concern, rests on it: every exit is OPERATOR-gated, and admin renounce strands everything. The campaign's P-LIV-04 monitor fires as expected. A parametric rule over `grantRole`/`revokeRole`/`renounceRole` was trivial to write. |
| What going first is worth (ordering around pause/impair) | "A trusted-operator matter" | Trust-model blind spot | **Disagree.** The default all-trusted model hid the user-side lever. PLB-01 is an *unprivileged* user front-loading her own exit inside the operator's routine processing. |

### 4.6 Tool components not attempted

| Component | Reason | Agree? |
|---|---|---|
| Hosted property generator | `CERTORAKEY` is a legacy prover key (Runs API 401) | **This was the biggest loss of independence.** It was not avoidable without a new key, but the run should then have done the full 3-round local Phase 4 *blind* to the threat model first. |
| Timeout Resolver | Same key | Agree it was not needed |
| Phase 5 difficulty summaries and `summary-soundness` | No hard methods | Agree |
| Round 3 | All units ACCEPTED in round 2 | Agree |

---

## 5. Spec quality grade

**Rubric.** Each dimension is scored out of 10 and weighted.

| Dimension | Weight | Score | Evidence |
|---|---|---|---|
| **Soundness** (setup fidelity, assumptions, vacuity) | 25% | **8.0** | Strengths: the harness was copied from the real spark-vaults-v2 v1.0.1 and checked against its source; `rule_sanity basic` everywhere; 76 `satisfy` witness rules; every bare `require` is justified; and the judges caught unreachable antecedents and post-state-only FIFO. Deductions: `loop_iter 3` optimistic; `_rpow` and conversion summaries without soundness rules; USDC simplified; one final job on a stale model; 5 narrower proofs labelled `exact`. |
| **Coverage of the threat model** | 25% | **6.0** | It hit every TM high-priority hypothesis it was fed (S-1, Q-1, C-1, Q-6b, R-1, R-2, and I-L1 "remainder lock fixed"). It missed loss allocation and seniority across claimant classes (PLB-01), role liveness (M-02), cross-call and cross-queue fairness, cumulative multi-fill rounding (I-V5), the pause-window pricing signal (ECB-01), progress lower bounds, Transfer-log integrity (C4(b)), fee-on-transfer (PSH-01) and every integration property. Of the campaign's 169 P-* rows, 85 have no Certora counterpart. **[Q-corr]** The count is 85 or 86, depending on whether a rule-name-only alias counts. 28 of the 35 expected-break monitors have no Certora property; only the 7 F01–F07 rows map. |
| **Strength** (non-tautological, non-vacuous, strict) | 20% | **7.5** | Strengths: strict rules with tolerances split into separate sourced rules (F06 plus its bound); two-state relational pause rules; exact per-fill value bounds (`minted·chi ≤ consumed·chi_s`); donation immunity over 5 paths. Weaknesses: FIFO and value bounds hold only per call and per fill (≤ 3); "only X changes Y" parametric rules are numerous but low-yield; no hyperproperty over actors. |
| **Spark-specific adequacy** | 15% | **6.0** | It understands the spPRIME specifics: chi/vsr, spUSDC-denominated pending backing, `take`, AccountStatus and pause semantics. It does not touch the Spark/Sky deployment reality: ALM `take` units, the shared spUSDC idle buffer, Morpho oracle consumers, the planner hot wallet collapsing roles, and the CS partial-trust model for OPERATOR, PAUSER and REDEEM_FEE_SETTER. |
| **Reusability** | 15% | **8.5** | V1–V20 became fuzz oracles. The harness was reused by the symbolic track. All 88 IDs are aliased in `campaign/spec/MATRIX.csv`. The suites are machine-readable and re-runnable on the next tag. The specs are cleanly partitioned per unit. |
| **Weighted total** | | **7.2 / 10 → B-** | |

**Process fidelity** is not in the grade but matters for how much to trust the "no findings" signal. I score it 6.5/10:
- Phase 4 was run in one pass, not the specified ≤ 3 rounds.
- No per-class record was kept.
- The properties were drafted with our threat model in context, so they are not independent.
- The hosted generator was absent.
- The design check misquoted the README.
- Status and faithfulness labels are stale or inconsistent.

**Is it adequate for the Spark Vault?** **It is adequate as a mechanical-correctness certificate. It is not adequate as an economic or integration certificate.**
- For the code paths it proved, within 3 fills per call against the honest-spUSDC model, the vault does what the README says: ledgers balance, queues are FIFO within a call, fills neither over- nor under-pay beyond the stated floors, compliance gates hold, and pause blocks exactly what it should.
- It says nothing about who bears a loss, whether exits can always progress, or how spPRIME behaves inside Spark's actual plumbing. That is where every residual risk in `FINDINGS.md` and `THREAT_MODEL.md` App. D sits.

---

## 6. Usefulness as an audit guide and threat-model input

**Verdict: high usefulness, low discovery.** The run converted hypotheses into machine-checked facts and proof edges, and those drove most of the later work.

| What it seeded | Trace |
|---|---|
| **`PROPERTY_LEADS.md`** | It was written straight from the run (18:55Z, right after the report): **V1–V20** (proven invariants as oracles) and **E1–E12** (proof edges, ranked H/M/L). |
| **`FINDINGS.md` candidates** | **15 of 22** cite an AutoProver output: M-01 (F01, E1), M-02 (E2), M-03 (F02, E12), M-04 (E10), L-01 (F04), L-02 (F05), L-03 (F06, E5), L-05 (F03), L-06 (F07), L-09 (E3), L-10 (E7), L-12 (E8), L-14 (E9), L-17 (E11), L-18 (E6). The 7 without one are L-04, L-07, L-08, L-11, L-13, L-15 and L-16. |
| **THREAT_MODEL.md** | App. B (B.1 confirmed, B.2 refuted or proven safe, B.3 gaps), plus `PROVEN` status tags across §0. Proven safe: donation and inflation (5 paths), payout routing on every status transition, and I-L1 (operator can always fully cancel, the rc.1 "remainder lock" fix). |
| **PLB-01 (the only Low)** | `explore/plamen-b/CHAIN.md` takes "F01–F07" as inputs. Step S1 = "M-01 / F01: I-S1 broken". PLB-01 is S1 combined with SC7 ordering. Its proposed missing invariant, I-V6 "loss pro-rata", is precisely what the run lacked. |
| **Invariant round 2** | `INVARIANTS_V2.md` l.3: "Builds on `PROPERTY_LEADS.md` §1 (V1–V20) … the proof edges (App. B.3, E1–E12)". INV-T1..T3 extend V5/V9 and V6/V10. INV-D2 is a fidelity differential of *the run's* `SavingsVaultHarness`. |
| **Testing campaign** | All 88 properties are aliased into 84 of 169 `P-*` rows (**[Q-corr]** 83 by property id). E4 (>3 fills), E3 (real USDC) and I-V5 were the campaign's explicit gap-closing targets. The symbolic track reused `certora/harnesses/SavingsVaultHarness.sol` as `savings`. |
| **Dead ends it caused** | E5 overstated the chi = 0 effect (corrected in SPEC §5 X-list and L-03). E3(a) overstated the USDC blacklist DoS (L-09: stuck only until unblacklisted). F04 and F05 misquoted the README. Cost: a few triage-agent hours. |

**Negative-space value**, which a manual audit cannot give as cheaply, is the main return on 608 prover-minutes. The run *proved* that these are not where bugs are:
- donation and first-depositor inflation;
- fill over-payment;
- claimable insolvency;
- FROZEN leakage of balances or claimables;
- third-party spUSDC/USDC pull;
- pause leaking into claims, transfers or cancellations.

That let the later rounds concentrate on economics and integration, where PLB-01 and the D.3 caveats were found.

---

## 7. What was missing (properties it should have generated)

Ranked by audit value for spPRIME.

| # | Missing property (sketch) | Would have caught | Why the tool missed it |
|---|---|---|---|
| 1 | **Free-backing solvency per fill:** `savings.balanceOf(vault) − pendingDeposit − pendingCancelled ≥ 0` is preserved by `processPendingRedeems` (it had this as F01). **Plus loss allocation:** for any sequence `requestRedeem; requestDeposit; processPendingRedeems; pause; impair(L)`, no holder's share of `L` exceeds their pro-rata share at loss time (I-V6). | **PLB-01** (Low) | No property class for *seniority between claimant classes*; the skill's sequence rule was not applied across `impair`; F01 was graded "no value lost" without modeling the loss case |
| 2 | **Role liveness:** for each of `OPERATOR_ROLE`, `DEFAULT_ADMIN_ROLE`, `UNPAUSER_ROLE`, no `revokeRole`/`renounceRole` leaves the role with 0 members (`getRoleMemberCount`) | M-02 surface, `AccessControlDefaultAdminRules` recommendation | Class "privilege transitions" explicitly not asked |
| 3 | **Progress / lower-bound liveness:** a `process*` call with budget ≥ 1 and a non-empty queue advances the head or strictly reduces the head's shares (INV-L4). The cancellation queue drains when `maxRedeem` covers it (P-CAN-09). | Liveness under honest budgets; ECA-02 zero-fill behavior | Only "if it succeeds, the effects are correct" and upper bounds were stated. The skill warns about this, but Phase 4 skipped the class. |
| 4 | **FIFO across calls and queues:** heads are monotone across calls (P-QUE-06); no request with a later id is ever paid before an earlier one across calls; a cross-queue fairness note (CS OPERATOR assumption) | Operator ordering abuse (L-17 / SC7) | FIFO was proven only inside one call |
| 5 | **Multi-fill rounding bounds:** splitting one fill into k fills never pays more, and loses ≤ k·(⌈chi_s/RAY⌉+1) (I-V5, P-MET-01/02) | Cumulative dust griefing (L-07) | Per-fill bounds only; `loop_iter 3` |
| 6 | **Impair loss-allocation bounds beyond rounding:** `impair` leaves queued depositors' and cancellers' claim value unchanged while holders absorb exactly `assets_` ± bound (INV-T9) | The "who bears the loss" ledger (M-01 waterfall) | `impair_touches_no_queue_or_claimable` checked storage untouched, not *value* per class |
| 7 | **Transfer-event integrity:** `transferFrom(victim, X, 0)` without allowance emits no forged `Transfer` (P-TOK-16) | **C4(b) / PLA-01**, NEW Low/Info | The skill excludes event emission by rule. That is reasonable in general, but here events feed the compliance sweep. |
| 8 | **Pause-window pricing:** while paused, `convertToAssets` is non-increasing, or at least documented as accruing (P-ADM-10) | ECB-01 Morpho bad-debt signal (integration High) | Single-contract scene; no consumer model |
| 9 | **Asset-model variants:** fee-on-transfer asset (PSH-01); USDC pause and blacklist of the vault or spUSDC (L-09, X11) | PSH-01, X11 | Asset assumed honest USDC; one mock |
| 10 | **Integration properties:** `take` unit consistency with the ALM `takeFromSparkVault` (FFY-01); shared spUSDC buffer drainable by third parties (ECA-02); `spUSDC.hasRole(TAKER, spPRIME.TAKER) == false` deployment check | FFY-01/ECA-03, ECA-02 | Out of the skill's scope (main contract plus closure only) |
| 11 | **Frozen capacity ledger:** FROZEN balances consume `maxCapacity` and accrue forever (P-CMP-12) | L-14 policy note | Capacity not related to status |
| 12 | **Upgrade safety:** storage-layout compatibility with the previous tag | M-04 | Not expressible in CVL; needs a layout diff step |

---

## 8. Room for improvement: the tool (skill) and how we drive it

Ranked by expected gain in better specs and verified findings.

1. **Add an "economic sequence / claimant seniority" property class to `property-classes.md`.**
   - Concrete prompts:
     - "For every external event that changes value (loss, impair, price move), which claimant classes hold claims denominated in *different units*, and can one class move into a more senior class before the event is realized?"
     - "Write the rule as `pre-actions; event; realize`, and assert pro-rata loss."
   - This single class would have turned F01 into PLB-01 inside the prover.
2. **Enforce Phase 4 as written, and make it blind first.**
   - Round 1 from code plus README only; round 2 with the user's threat model; round 3 asking "what did I miss?".
   - Record per-class notes at Phase 4, not reconstructed at Phase 7.
   - Today the skill allows the orchestrator to draft in one pass. A validator check (`validate-properties` refusing a suite with no per-class record) would enforce it.
3. **Make a missing Runs-API scope a blocking prompt, not a silent fallback.** The hosted generator was the only independent property source. The skill should require an explicit "proceed without the generator" from the user, and say what independence is lost.
4. **Ask for, or infer, a partial-trust statement.** The default "every role trusted" suppressed ordering and operator properties. The skill should ask the user, or scan prior audits (here ChainSecurity's "partially trusted" table), and should then generate rules where a partially trusted role acts adversarially within its documented powers.
5. **Liveness-first templates.** For every `onlyRole` processing function, auto-generate:
   - a progress rule (head advances or shrinks under budget);
   - a role-liveness parametric rule (role member count > 0);
   - a "can any holder exit without role X?" satisfy rule.

   The skill mentions "what must not be blocked" but nothing forces it.
6. **Unbounded-loop strategy.** When `loop_iter` is binding for many properties (36 here), prescribe:
   - per-iteration inductive lemmas (state the loop body as a single-step rule over an arbitrary index and compose);
   - or a harness that exposes one iteration;
   - or a higher `loop_iter` for the 3–5 highest-ranked properties.

   At minimum, emit Foundry or Medusa handlers for the bounded properties automatically.
7. **Cross-call and multi-actor hyperproperties.** Add templates for:
   - monotone heads across calls;
   - "no actor gains value over any 2-step sequence";
   - k-split metamorphic rules (split vs single fill).
8. **Summary soundness for every summary, not only Phase 5 ones.** The `_rpow` and conversion summaries were added mid-loop without soundness rules. Require a soundness rule or a bounded concrete cross-check; the symbolic track did this later for `_rpow`.
9. **Optional event-integrity mode.** Allow event properties behind a flag when off-chain systems consume logs (compliance sweeps, indexers). C4(b) was a cheap miss.
10. **Integration scene option.** Let the user name the downstream consumers and upstream controllers (ALM controller, Morpho oracle, a second spUSDC holder). Generate interface-level properties: unit consistency, monotone-price assumptions and buffer sharing.
11. **Report hygiene checks in `certora-results-check`:**
    - (a) verify that each design-check quote *contradicts* rather than describes a setter input check;
    - (b) cross-check `faithfulness` against `property_rules.narrower`;
    - (c) require the closing status in `property_rules.json`;
    - (d) flag a final job compiled against a stale shared file.
12. **Counterexample → PoC bridge.** Emit a Foundry replay test per violated rule. Triage had to rebuild all 7 by hand; the 41 PoCs in `test/triage/` duplicate effort the tool could have seeded.
13. **Storage-layout step for UUPS targets.** Add a `forge inspect` layout diff against the previous release tag as a Phase 3 check (M-04, XRY-02).

**What we should do differently next time we drive it (operator side):**
- Get a Runs-API-scoped key first.
- Do not hand the generators our threat model in round 1.
- Pass the ChainSecurity trust table as the trust statement.
- Seed user-specified properties for the economic questions (I-V6 loss pro-rata, role liveness, progress) in targeted mode alongside the full sweep.

---

## Quorum review

Three judges worked independently, each with a fresh context. None of them saw the individual grade or this file.
- **J1, formal-verification engineer.** Covered soundness, vacuity, harness fidelity (function-by-function diff against spark-vaults-v2 `0a686ba2`), summaries and loop bounds.
- **J2, lead auditor.** Covered threat-model and known-finding coverage, and fit to spPRIME.
- **J3, AutoProver tool builder.** Covered the pipeline phases, the generator/judge loop, budget, and a comparison with the campaign MATRIX and SCOREBOARD.

The individual analyst (**I**) counts as the fourth vote.

### Q.1 Grade

| Reviewer | Score /10 | Letter as given | Letter on the common scale |
|---|---|---|---|
| I (individual, §5) | 7.2 | B- | B- |
| J1 (FV engineer) | 6.8 | B- | B- |
| J2 (lead auditor) | 7.0 | B | B- |
| J3 (tool builder) | 6.5 | B- | B- |
| **Final (median of 4)** | **6.9** | | **B-** |

- **Common scale:** B+ 8.0–8.4, B 7.5–7.9, B- 6.5–7.4, C+ 6.0–6.4. It is anchored on the individual rubric, which mapped 7.2 to B-. On this scale J2's "B" at 7.0 is a B-.
- **Spread:** 0.7 points (6.5–7.2), all inside one letter band, so the grade is stable.
- **Why the order:** the tool builder (J3) graded lowest because of process fidelity: no per-class ledger, 88% of the budget unused, a non-independent generator, and stale labels. The individual graded highest because reusability carried 15% of the weight in its rubric.

### Q.2 Skip, partial and not-attempted decisions

**How to read the table:**
- "Agree" means the reviewer accepts the tool's decision to skip, narrow or leave the item partial. "Disagree" means the reviewer says it should have been formalised or disclosed.
- A quorum outcome is a majority of the 4 votes.
- Items 9–11 were raised explicitly only by J1. For J2 and J3 I give an *implicit* vote only where their adequacy or missing sections state the same objection.

| # | Item | Tool decision | I | J1 | J2 | J3 | Quorum outcome | I vs quorum |
|---|---|---|---|---|---|---|---|---|
| 1 | `permit_requires_valid_unexpired_signature` (partial) | CVL cannot hash the 66-byte digest; binding and ERC-1271 not formalised | Partly (the limit is real, but the gap was closable) | Disagree | Disagree | Disagree | **DISAGREE (3 + 1 partly).** The binding rule and the ERC-1271 ghost were cheap; the report lists both as its own recommendations. Low impact (L-12 DROP). | Aligned in substance; I's label was softer |
| 2 | `cancelled_deposits_are_skipped_without_capacity` (partial) | Overflow for chi > ~2^128 | Agree | Agree | Agree | Agree | **AGREE (4/4).** Optional improvement (J1, J3): restate under `chi ≤ 2^128` and prove it fully. | Aligned |
| 3 | Class: privilege transitions (role left with no holder) | No property | Disagree | Disagree | Disagree | Disagree | **DISAGREE (4/4).** M-02 / P-LIV-04 rests on this. A `getRoleMemberCount` parametric rule is a few lines. | Aligned |
| 4 | Class: what going first is worth (ordering around pause/impair) | "Trusted-operator matter" | Disagree | Disagree | Disagree | Disagree | **DISAGREE (4/4); the most costly skip.** PLB-01's lever is unprivileged. F01 already had the mechanism. A bounded two-trace rule fits within `loop_iter 3`, and symbolic found PLB-01 at depth 3. | Aligned |
| 5 | Class: staleness | "All external reads are same-transaction" | Disagree | Disagree | Disagree | Disagree | **DISAGREE (4/4).** This is a category error: the stale value is the administered chi between a loss and impair (CS SC7, PLB-01, L-16). | Aligned |
| 6 | Class: two roles, one address | Only `from ≠ to` examined | Disagree (mildly) | Disagree (mildly) | Disagree (mildly) | Disagree (strongly: actor collapse is PLB-01's self-funding route) | **DISAGREE (4/4)** | Aligned |
| 7 | Class: re-entrancy | Trusted callees only | Agree | Agree | Agree | Agree | **AGREE (4/4).** J1 and J3 add that "no hook-bearing asset" should be a named trust assumption (L-10, PSH-01). | Aligned |
| 8 | Class: hash-key collision | No hash-derived keys | Agree | Agree | Agree | Agree | **AGREE (4/4)** | Aligned |
| 9 | `loop_iter 3` + `optimistic_loop` on 36 properties, labelled `exact` | Disclosed in §7, labelled `exact` in the JSON | Partly (agree as a tool limit, disagree as the final word; flagged only 5 mislabels) | Disagree | Disagree (implicit: "real batches are longer") | Disagree (implicit: improvements #9 and #12) | **DISAGREE (3 + 1 partly).** Using the bound is fine. Labelling the results `exact` without an inductive per-iteration lemma is not. | **Diverged on labelling.** I under-counted it; corrected in §1.1. |
| 10 | `_rpow` unsummarized in 7 of 9 units | Not disclosed in report §7 | No vote (missed it) | Disagree | No vote | No vote | **Not quorate on the vote.** The fact is **confirmed by file check**: the summary exists only in the rate and payouts specs, and the rate spec's own l.7-8 states the < 16 s restriction. Treated as an accepted disclosure defect. | **Diverged.** I missed it; corrected in §1.3 and §4.3. |
| 11 | USDC mock without token pause or vault/spUSDC blacklist | "Only adds reverts" | Agree (for the vault's own invariants) | Disagree for liveness | Disagree (implicit: L-09; `failed_direct_payout_does_not_block_queue` assumes the fallback redeem succeeds) | Disagree (implicit: improvement #10) | **Split.** AGREE for safety rules (4/4). DISAGREE for liveness (3/4). | **Diverged.** I scoped agreement to safety and did not object on liveness |
| 12 | Hosted generator not run (legacy key 401) | Silent fallback to in-session drafting with the TM in context | Disagree (biggest loss of independence) | Disagree | Disagree | Disagree | **DISAGREE (4/4)** with the silent fallback. A blind first pass should have run. | Aligned |

**Tally:**
- **Items 1–8** are the tool's own partials and excluded classes, voted by all four reviewers. The quorum disagrees with **5 of 8** (#1, #3, #4, #5, #6) and agrees with 3 (#2, #7, #8).
- **Items 9–11** are bounds raised by the judges. The quorum disagrees with 2 of 3 (#9 fully; #11 for liveness), and #10 has no quorate vote but is confirmed by file check.
- **Item 12** is a process decision (the hosted generator fallback), not a skip of a property, so it is not counted above. The quorum disagrees 4/4.
- **Overall: 7 of 11 skip/bound decisions are rejected by majority.**
- **Individual vs quorum divergence: #9, #10 and #11.** All three concern disclosure of model bounds, where the individual was too lenient. There is no divergence on any core class verdict.

### Q.3 Count disputes and resolution

I checked each against the files myself.

| # | Raised by | Dispute | Check | Resolution |
|---|---|---|---|---|
| D1 | J1, J2, J3 | 233 declarations vs 234/235 | `grep` of `^\s*(rule\|invariant)\s`: 234 in `specs/*.spec` (incl. `sanity-SparkPrimeVault.spec`, 1) plus 1 in `specs/setup/sanity-scene.spec` = 235 | **No error.** 233 excludes both 1-rule sanity specs, and 233 − 148 = 85 helpers holds. Wording clarified in §1.1. |
| D2 | J1, J3 | 86 `exact` hides narrowing (5 narrower, plus 36 loop-bounded) | `verification-results.json`: 86 exact / 2 partial. report.md §7 l.551 lists 36 unique loop-bounded properties | **Dispute upheld.** §1.1 item 2 now says at most 74 verified properties are unqualified-exact. |
| D3 | J1 | `_rpow` summarized only in 2 of 9 units; elapsed-time bound undisclosed | `_rpow` summaries appear only in `rate-accumulator-…spec` l.13 and `payouts-…spec` l.27. `scene.spec` has none. Rate spec l.7-8 states "< 16 seconds". deposit-queue l.15-16 mentions it. report.md §7 does not. | **Dispute upheld.** Corrected in §1.3 and §4.3 (new row). |
| D4 | J1 | THREAT_MODEL App. B.2 says the spUSDC-outflow result is "proven across all methods of the vault, spUSDC and USDC" | THREAT_MODEL.md l.595 says exactly that. `payouts-…-p2.conf` `parametric_contracts` = SparkPrimeVault, SavingsVaultHarness, DummyERC20Impl. The harness has no `take`, `withdraw`, `mint` or `permit`. | **Dispute upheld.** The claim covers harness and mock methods only; the real spUSDC entry points are argued through the zero-allowance invariant, not proven. J2's adequacy text repeats the overclaim. This file did not make it. **THREAT_MODEL.md l.595 should be corrected by its owner** (outside this task's write scope). |
| D5 | J1, J2, J3 | The "what going first" skip implies PLB-01 was outside the run | report.md l.51: "the run did not model that case"; F01 recommends the free-backing cap | **Already reflected** in §0, §3 and §4.5 (F01 is the substrate; the miss was severity and loss modelling, not detection). No change. |
| D6 | J1, J3 | README l.115/l.117 are setter-input rows, not contradictions | Already verified in §1.1 item 4 | **Consistent.** Only l.35 contradicts (F04). Nothing contradicts F05. No change. |
| D7 | J3 | 83, not 84, of 169 campaign rows map to Certora | `MATRIX.csv` aliases: 83 rows hit a suite-property id; 84 when a rule-name-only alias counts | **Both correct under their own matching.** §0, §5 and §6 annotated. |
| D8 | J3 | 28 of 35 expected-break monitors have no Certora property | `MATRIX.csv` non-HOLD rows: only P-DEP-08, P-RED-07, P-BAK-04, P-CMP-09, P-RAT-04, P-RAT-08 and P-ADM-08 (the F01–F07 rows) alias a property. P-BAK-13 aliases only V15, a PROPERTY_LEADS id. | **Confirmed: 28.** Added to §0 and §5. |
| D9 | J2 (not verified) | 99 plain / 30 parametric / 19 invariant | Classified the 148 unique rules against their spec declarations | **Confirmed** (0 unmatched). |
| D10 | J2 | `operator_can_always_fully_cancel` and `requests_have_nonzero_owner` are restricted to nonzero-share requests | Suite descriptions: "For any pending deposit request with nonzero shares…" and "Every request … with nonzero shares has a nonzero owner…" | **Confirmed.** This is a precondition carve-out that excluded INV-01 by construction. Not a count error; added to Q.4 missing items. |
| — | J2 vs I | "7 of 22 candidates come from violated rules" vs §6 "15 of 22 cite an AutoProver output" | Different measures (F01–F07 only, vs F01–F07 plus E1–E12) | **No conflict.** |

The headline counts are unchanged and confirmed by all three judges: 88 properties; 79 verified / 7 violated / 2 partial; 0 timeout / 0 skipped; 151 rule entries / 148 unique (141 GOOD / 7 BAD); 108 jobs / 608 min.

### Q.4 Consensus and dissent

**Adequacy for the Spark Prime Vault**
- **Consensus (4/4):** adequate as a bookkeeping, queue, compliance and access-control certificate for one transaction. Inadequate as an economic, temporal, liveness or integration spec. Specifically, it has:
  - no loss allocation across pause/impair;
  - no NAV/value conservation;
  - no role liveness;
  - USDC DoS hidden by the mock;
  - no upgrade continuity;
  - no ecosystem scene.
- **Consensus (4/4):** the harness is faithful to spark-vaults-v2 v1.0.1 (J1 checked it function by function). The barrier patches are sound for this scene.
- **Dissent and nuance:**
  - J1 notes that some verified properties are near-trivial and inflate the count: `donations_cannot_move_share_price` (the price never reads balances), `registration_request_changes_no_state`, and duplicated pause/role clauses. The individual counted donation immunity as a strength.
  - J2 and J3 found that zero/dust outcomes were excluded by construction: nonzero-share preconditions, and "loses at most rounding" bounds that admit 0. That is how INV-01, P-DEP-10, P-RED-09 and P-RED-10 were missed. The individual did not raise this.
  - J3 adds that the suite encodes code rather than documented intent: `cancellation_authorization` cannot fail, while README l.82 "unfrozen depositors can always exit" had no property (P-LIV-05).
  - All three judges and the individual agree that report §5's "Covered: who absorbs a change in value over time" overclaims. J3 adds that "rounding: Covered" overclaims too.

**Usefulness as audit guide and threat model**
- **Consensus (4/4):** high as a map and as a negative-space eliminator; medium as a threat model; low as a discovery tool.
  - F01 seeded M-01 and PLB-01, and its recommendation is the PLB-01 fix.
  - Report §7 became TM App. B.3 and shaped the campaign (> 3 fills, real USDC on fork, real `_rpow` in symbolic).
  - V1–V20 became campaign oracles, and the harness was reused.
- **Consensus (4/4):** the properties were not independent. All 88 are `source: added` and were drafted with THREAT_MODEL.md in context. The run mostly re-checked our own hypotheses.
- **Dissent:** none on direction; the judges differ only in emphasis.
  - J2 and J3 warn that a reader who trusted the severity table (F01 = Info) or the §5 coverage line would have deprioritised exactly where PLB-01 sat.
  - J3 notes that 3 of the 7 violations (F02, F03, F07) test properties that contradict explicit README text, so as guidance they mainly confirmed the TM.

**What was missing**

The merged list, ranked by audit value. Tags show who raised each item.

1. A two-trace loss-allocation / ordering rule around pause+impair, including a user-created queued deposit as liquidity (PLB-01, CS SC7, L-17). [I, J1, J2, J3]
2. A free-backing bound as a value property, plus the shortfall follow-up, re-proved against the PLB-01 fix. [I, J1, J2, J3]
3. Role-holder liveness: OPERATOR, DEFAULT_ADMIN, UNPAUSER, WARDEN (M-02, P-LIV-04). [I, J1, J2, J3]
4. Lifting the loop bound with a generic-iteration inductive lemma. [I, J1, J2, J3]
5. USDC fidelity for liveness: token pause, vault/spUSDC blacklist (L-09, X11). [I, J1, J2, J3]
6. Integration scene: ALM take units (FFY-01/ECA-03), shared spUSDC buffer (ECA-02), pause-window pricing for Morpho (ECB-01/ECB-03). [I, J1, J2, J3]
7. Upgrade and storage-layout continuity against rc.1/rc.0 and the live proxies (M-04). [I, J1, J2, J3]
8. Permit binding and the ERC-1271 magic value. [I, J1, J2, J3]
9. Post-impair liveness at chi = 0, a drip-revert horizon, and the doc-vs-code mismatch at chi = 0 (L-03, L-18, P-RAT-11/12). [J1, J2, J3; I partly, under E5]
10. Transfer-log integrity, including zero-amount `transferFrom` (C4(b), P-TOK-16). [I, J2, J3]
11. Zero/dust outcomes: zero-share deposit request (INV-01), zero-mint fill, burn > 0 paying 0, zero-share redeem entry, and the dust left by full cancellations (L-07). [J2, J3]
12. Two-roles collapse: the vault holding the spUSDC TAKER role bricks deposits (S-9/FFY-01), operator as owner, and depositor = redeemer = canceller. [I, J1, J2, J3]
13. A NAV / value-conservation invariant tying spUSDC + USDC to totalAssets + pending + claimable. [J1; I partly, under #6 impair value per class]
14. Conditional solvency / VSR carry (L-16). [J1, J2]
15. Intent-level exit liveness from README l.82, for NONE owners (P-LIV-05). [J3]
16. Progress lower bounds, and FIFO across calls and queues. [I]
17. Multi-fill rounding bounds (k-split metamorphic). [I]
18. FROZEN capacity ledger (L-14), and the minRedeem/minDeposit unit mismatch (L-06 config). [I, J1, J2]
19. Machine-checked soundness of the `_rpow` UF axiom; a spec-strength measure via `certoraMutate` (mutant-kill rate). [I, J3]
20. Disclosure in report §7 of the `_rpow` elapsed-time bound in 7 units. [J1]

**Improvements (merged, ranked by expected gain in better specs and verified findings)**

1. **Economic / relational property templates.** Two-trace storage-snapshot rules around pause/impair/take, a per-actor value ledger, a NAV conservation invariant, and an "absence of a profitable sequence" rule bounded by the loop bound. Required whenever the price is administered. [I, J1, J2, J3]
2. **Counterexample amplification before a finding is closed as Info or documented.** Compose the violation with every value-moving action and with actor collapse, and ask who bears the shortfall. Here that would have turned F01 into PLB-01. [J1, J2, J3; I implicitly]
3. **Property-class ledger as a hard judge gate.** Record per-class notes at Phase 4. Reject "Covered" unless a property spans the class's shape. Reject "same-transaction reads" as a staleness answer when the price is administered. [I, J1, J3; J2 on honest coverage lines]
4. **Generator independence.** Check the API scope in preflight. Run a blind code-plus-README pass first, diff it against the TM-informed set, and report the source of each property. [I, J1, J2, J3]
5. **Trust-model ingestion and a sweep.** Ask for a trust statement, or parse prior audits (CS rc.1 partial trust). Rerun with each role and dependency adversarial within its powers. [I, J1, J2, J3]
6. **Honest faithfulness labels by construction.** Derive `bounded`/`narrower` mechanically from `optimistic_loop`, uninterpreted summaries, dt restrictions and `property_rules.narrower`. Report "verified for ≤ 3 fills" next to the headline counts. Also handle result hygiene: stale statuses, stale compiled models, design-check quotes. [I, J1, J2, J3]
7. **Lift loop bounds and UF axioms with proof obligations.** Per-iteration inductive harnesses. Auto-flag pure assembly loops under `optimistic_loop` (`_rpow`) and summarize them once in the shared scene. Add a side rule that proves each summary axiom. [I, J1, J2, J3]
8. **Richer token and ecosystem models behind flags.** FiatTokenV2_2 pause and blacklist, fee-on-transfer, a shared spUSDC with third-party depositors and an ALM TAKER. Run liveness rules against them. [I, J1, J2, J3]
9. **Liveness-first and cheap generic classes.** Role-member-count rules, progress rules, liveness after every state-reducing admin action, zero/dust templates, and event-integrity hooks. [I, J2, J3]
10. **Precondition and vacuity audit.** Flag preconditions that exclude reachable states, such as nonzero shares (INV-01). [J2]
11. **Intent ledger from README/NatSpec normative sentences.** Map each to a property, and detect code-derived tautologies. [J3]
12. **Spend unused budget.** An adversarial second round plus `certoraMutate` kill-rate scoring (88% of the budget went unused). [J3]
13. **Upgrade-safety module.** Storage-layout diff against prior tags and deployed implementations, plus an ERC-7201 namespace check. [I, J1, J2, J3]
14. **Counterexample-to-Foundry replay bridge.** [I]

### Q.5 Bottom line

1. **Final grade: B- (6.9/10)**, the median of 7.2, 6.8, 7.0 and 6.5; the spread is 0.7 and all four fall in the B- band. It is a sound and faithful bookkeeping certificate, not an economic, liveness or integration spec for spPRIME.
2. The quorum rejects 7 of 11 skip/bound decisions. Ordering, staleness, privilege transitions, two-roles and the permit partial were cheap to formalise. Ordering is the costly one: F01 held PLB-01's mechanism, and the run stopped at "did not model that case".
3. Count disputes D2, D3 and D4 were upheld after file checks: 36 loop-bounded properties labelled `exact`; `_rpow` unsummarized in 7 units, giving an undisclosed dt < 16 s; TM App. B.2 overclaims the parametric scope. The headline counts (88; 79/7/2; 148 rules; 108 jobs / 608 min) stand.
4. As an audit guide it was high-value: negative space, F01 as the seed of PLB-01, and §7 as the campaign's gap map. Its properties were not independent of our threat model, and its §5 coverage line overclaims.
5. Highest-yield fixes: relational economic templates, counterexample amplification before an Info close, a hard class-ledger gate, a blind generator pass, and mechanically honest faithfulness labels.
