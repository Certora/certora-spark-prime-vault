# Spark Prime Vault: formal verification report

`src/SparkPrimeVault.sol:SparkPrimeVault` at commit `f9535237beccad550b36e03799b8896bb1bfe483` of [certora-spark-prime-vault](https://github.com/Certora/certora-spark-prime-vault).

## Outcome

- **No suspected bugs.** No result points to an unknown problem in the vault.
- **72 properties:** 35 verified, 23 partial, 9 not proven, 5 violated.
- **157 rules, each counted once:** 130 verified, 10 violated, 11 timed out, 6 ended without a verdict at the job time limit.
- **Four findings, all known and Informational.** Each one is an item of threat_model.md §7: SPK-02 (zero-amount `transferFrom`), C10 (zero-share requests), M-02 (a role can lose its last member) and L-17 (a deposit filled before `impair` absorbs part of the loss).
- **SPK-01 is not demonstrated.** P-36 fails only from start states that contradict proven invariants. It stays open. SPK-01 is argued from the code, not shown by the prover.
- **Bounded queue results.** Every verified result on `processPendingDeposits`, `processPendingDepositCancellations` and `processPendingRedeems` holds for calls that run at most four loop bodies (loop bound 3). Longer calls are not covered.
- **Models.** Each verified result holds against a model of the external contracts. The rate-accumulator properties (`ap_*`) use their own model. All other properties use the linked model of spUSDC, USDC and the compounding function. See [Models](#models-of-external-contracts).
- **No verdict on 11 claims or parts of claims.** The prover timed out. See [Gaps](#where-the-prover-gave-no-verdict).

## Scope

- This run checks the user's claims. It is not a sweep of the whole contract. Property classes outside these claims were not evaluated.
- The claims:
  - the 40 claims P-01 to P-40 in [threat_model.md](../../threat_model.md#L133);
  - 17 payout and claim statements that the user added from the drafts of AutoProver run e6d1c269;
  - 15 rate-accumulator properties (`ap_*`) that AutoProver run e6d1c269 verified. They were re-run here.
- Each of the 57 user claims is formalized word for word. In `certora/analysis/user_properties.json` the formal statement equals the original wording for every claim. The claim text is quoted with each result below.
- The hosted property generator did not run: the Runs API refused both keys (401 invalid_api_key). For the same reason the Timeout Resolver was unavailable.
- The verification setup was built with `certora-autosetup --skip-llm`, so its summaries are static only.
- Tooling: AutoProver skill 0.12.0 (commit 04ce819), engine 7aaf8251254dcdc2a9b216a3bdea6db36352b7ef, solc 0.8.34.
- Source edits: none under `src/` or `lib/` (`certora/analysis/source_edits.json`). The setup added these lines:
  - `.gitignore`: `# Certora directories`, `**/.certora_internal`, `**/.CertoraProverLiteReports`;
  - `.gitattributes` (new file): `*.spec linguist-language=Solidity`, `*.conf linguist-detectable`, `*.conf linguist-language=JSON5`.
- Prover budget: 114 jobs and 1373 minutes used, of 500 jobs and 5000 minutes.
- Results as data: [verification-results.json](verification-results.json) and [report.json](report.json).

## Findings

All four are known items of threat_model.md §7. They are graded Informational and reported under "Known / out of scope". None needs an attacker to steal value.

### Known / out of scope

#### Unprivileged

##### F01. A zero-amount transferFrom succeeds without any allowance

- **Known issue:** SPK-02. **Severity:** Informational. **Trust class:** unprivileged.
- **What happens:** transferFrom (src/SparkPrimeVault.sol:631-658) moves the balance first (line 640) and then checks allowance_ >= amount_ (line 646). With amount_ = 0 the check passes for a zero allowance, so any non-FROZEN caller can call transferFrom(from, to, 0) for any from, including address(0), and it returns true.
- **Impact:** No shares move. The call succeeds and emits a Transfer event for an account that gave no consent, which off-chain consumers of the token history can misread.
- **Counterexample:** allowance[from][caller] = 0, caller is not from, amount = 0. A caller that is not FROZEN calls transferFrom(from, to, 0); the call succeeds.
- **Reachability:** A zero allowance is the default for any pair of accounts, so the state exists from deployment.
- **Severity reasoning:** Listed known issue SPK-02 (threat_model.md:264), graded Informational there. No value moves; only the revert behaviour differs from a strict reading of ERC-20.
- **Design check: documented.** design.md Q-7 describes this exact behaviour and the condition (amount zero). It is the listed known issue SPK-02.
  - design.md:437: "A zero-amount `transferFrom` by any caller, from any non-`FROZEN` address including `address(0)`, succeeds with no allowance. No intent source states whether that is wanted."
  - threat_model.md:264: "| SPK-02 (C4(b)) | Zero-amount `transferFrom` succeeds with no allowance from any non-`FROZEN` address, including `address(0)` | finding (Info) | yes, revert behaviour only | P-38 |"
  - src/SparkPrimeVault.sol:646: "require(allowance_ >= amount_, "SparkPrimeVault/insufficient-allowance");"
- **Rule:** [delegated_transfer_requires_positive_allowance](https://prover.certora.com/output/7508195/a009b58ef0fb4dbb817c79d6d36d0aac) (violated) for P-38 `transfer_from_requires_allowance_for_any_amount`.

#### Findings that need a trusted party

##### F03. The last operator or unpauser can renounce its role and leave it empty

- **Known issue:** M-02. **Severity:** Informational. **Trust class:** needs a trusted party.
- **Trusted precondition:** OPERATOR_ROLE or UNPAUSER_ROLE holder: the last member of the role calls renounceRole for itself.
- **What happens:** renounceRole (lib/oz-upgradeable/contracts/access/AccessControlUpgradeable.sol:175) lets any member drop its own role. The vault adds no last-member check, so OPERATOR_ROLE or UNPAUSER_ROLE can reach zero members without DEFAULT_ADMIN_ROLE acting.
- **Impact:** Queue processing, or unpausing, stops until an admin grants the role again.
- **Counterexample:** The role has exactly one member, and that member does not hold DEFAULT_ADMIN_ROLE. The member calls renounceRole(role, itself); getRoleMemberCount(role) goes from 1 to 0.
- **Reachability:** Reachable from any deployment where the role has a single non-admin member. Only renounceRole violated; the other 103 method instances verified.
- **Severity reasoning:** Listed known issue M-02 (threat_model.md:270). A trusted role holder must act, and the admin can restore the role. Without that trust it would still be Low: the admin can re-grant the role at any time.
- **Design check: documented.** The design and the trust model allow self-renunciation. It is the listed known issue M-02.
  - design.md:32: "A member can renounce its own role."
  - threat_model.md:39: "It may `renounceRole`."
  - threat_model.md:40: "May `renounceRole`."
  - threat_model.md:270: "| M-02 | Exits operator-gated; a role can lose its last member | known (CS §4.1) | yes | P-32, P-40 |"
- **Rule:** [critical_role_remains_staffed](https://prover.certora.com/output/7508195/08cf5d6b94e9474e8b1fed1eee3cff8a) (violated) for P-40 `partially_trusted_roles_never_left_empty`.

##### F04. A deposit filled before pause and impair absorbs part of the loss

- **Known issue:** L-17. **Severity:** Informational. **Trust class:** needs a trusted party.
- **Trusted precondition:** OPERATOR_ROLE: processes the deposit queue after a loss has occurred off chain and before the pauser and loss manager run pause and impair.
- **What happens:** processPendingDeposits (src/SparkPrimeVault.sol:315) mints vault shares at the current nowChi(). If it runs before pause and impair(L) (src/SparkPrimeVault.sol:252), the new holder's shares are written down pro rata with everyone else's, although the loss predates her fill. Filled after the write-down, the same request keeps its full value.
- **Impact:** The queued depositor bears part of a loss that happened before she became a holder; existing holders bear less.
- **Counterexample:** Not paused. A non-cancelled deposit request of REGISTERED owner E is at the head, capacity is free, and the same impair amount L is admissible in both orders. Order A: operator calls processPendingDeposits; pauser calls pause; loss manager calls impair(L). Order B: pauser calls pause; loss manager calls impair(L); unpauser calls unpause; operator calls processPendingDeposits with the same arguments. E's value at the end of A is below her value at the end of B by more than the T-2 plus T-5 tolerance: valueA = 2219703998283343396840567898704221073974777671474, valueB = valueA + 7944307855399771906868595272221874597, tolerance = 342645458881. An earlier job on a previous rule text showed the same mechanism with small numbers: valueA = 0, valueB = 6, tolerance = 4.
- **Reachability:** Not established by the run: the counterexample starts from an arbitrary state that satisfies the proven queue and supply invariants.
- **Severity reasoning:** Listed known issue L-17 (threat_model.md:289), graded Informational. It needs the operator to process deposits between an off-chain loss and the pause; without trust in the operator's timing it would be Low.
- **Design check: documented.** threat_model.md TS-5 describes this outcome and its condition; design.md Q-8 leaves the allocation open. It is the listed known issue L-17.
  - threat_model.md:77: "Harmed: the queued depositor, who becomes a holder at the pre-loss `chi` and absorbs part of a loss that predates her fill."
  - design.md:438: "No source says who absorbs a loss that happened off chain before the pause, when processing ran between the loss and the pause."
  - threat_model.md:289: "| L-17 | Insider ordering around pause and `impair` | known (CS SC7) | yes | P-37 |"
- **Rule:** [deposit_filled_before_impair_bears_no_prior_loss](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (violated) for P-37 `deposit_filled_before_impair_bears_no_prior_loss`.

#### Self-harm

##### F02. A deposit or redeem request can be queued with zero shares

- **Known issue:** C10. **Severity:** Informational. **Trust class:** self-harm.
- **What happens:** requestDeposit (src/SparkPrimeVault.sol:495-518) queues whatever savings.deposit returns (line 508), which rounds down and can be 0 for a deposit of minDeposit. requestRedeem burns the fee rounded up (line 575) and queues shares_ - fee_, which is 0 for a one-share redeem with a nonzero fee rate. requestDepositCancellation never creates a zero-share entry (verified).
- **Impact:** The requester pays assets or shares and receives a queue entry worth nothing. No other account loses.
- **Counterexample:** Deposit case: minDeposit = 1, the savings vault price after its drip is RAY + 1. Redeem case: minRedeem = 1, redeemFeeRate = 19265. Both callers are REGISTERED and hold no role. Deposit case: the caller calls requestDeposit(1); savings.deposit mints 1 * RAY / (RAY + 1) = 0 savings shares; the new deposit entry records 0. Redeem case: the caller calls requestRedeem(1); fee = ceil(1 * 19265 / 1e18) = 1; the new redeem entry records 0 shares.
- **Reachability:** Not established by a rule. Both counterexample start states also contain values unrelated to the violation that the code cannot reach. A separate review of the code gave reachable witnesses: a savings vault one second after initialization with vsr above RAY prices above RAY, so 1 asset mints 0 shares; any holder of 1 share with 0 < redeemFeeRate <= maxRedeemFeeRate gets a zero-share entry.
- **Severity reasoning:** Listed known issue C10 (threat_model.md:294). Only the requester loses dust-sized amounts, and only with very small minimums.
- **Design check: documented.** design.md Q-10 and threat_model.md TS-10 describe both cases. It is the listed known issue C10.
  - design.md:440: "A deposit records whatever the savings vault mints, which can be zero. A redeem queues the shares minus the fee, which can be zero."
  - threat_model.md:92: "Lever: a deposit of at least `minDeposit` can receive zero savings shares [CODE 508-510]; a one-share redeem can lose everything to the fee [CODE 575-581]."
  - threat_model.md:294: "| C10 | Zero-share and dust deposit requests | known (CS #004) | yes | P-39 |"
  - src/ISparkPrimeVault.sol:720: "`shares_` must be at least `minRedeem`, checked before the fee is deducted."
- **Rule:** [new_requests_have_nonzero_shares_initialized](https://prover.certora.com/output/7508195/f57dd58aba884a73bc6dc9c33f05712c) (violated) for P-39 `new_requests_have_nonzero_shares`.

## Results that are not findings

- **P-27, deposit processing (documented behaviour D-4).** The literal rule fails in one case. A role-free owner fully cancels the head entry, or redeems. Processing then reaches the next entry, whose owner is not `REGISTERED`, and reverts. design.md:409 documents this: "A visited non-`REGISTERED`, non-cancelled deposit entry makes `processPendingDeposits` revert until the operator cancels it." threat_model.md:99 scopes it out of P-27. With that case excluded, all 12 role-free calls verified. [unprivileged_call_cannot_block_deposit_processing](https://prover.certora.com/output/7508195/c0e354b92ef34ef5b8b21f2e8fb8c631) (violated), [unprivileged_call_cannot_block_deposit_processing_without_d4](https://prover.certora.com/output/7508195/c0e354b92ef34ef5b8b21f2e8fb8c631) (verified).
- **P-34, nonce at its maximum (unreachable).** The rules that require `nonces[owner]` to rise by exactly one fail only at `nonces[owner] = 2^256 - 1`. There the unchecked increment (src/SparkPrimeVault.sol:676) wraps to 0. Both permit overloads are verified to set the nonce to its uint256 successor. Reaching that nonce needs 2^256 - 1 earlier permits by one owner, so it is not reachable. The earlier campaign recorded it the same way, without a finding. [signature_bytes_consume_one_nonce](https://prover.certora.com/output/7508195/3ab82f2bc8864721bd907d743433c024) (violated), [signature_bytes_nonce_matches_uint256_successor](https://prover.certora.com/output/7508195/7af16caed8ea4a308f432a98864fafa3) (verified).
- **P-18, broad rule.** The rule that starts from arbitrary storage fails on 11 method instances. It has no initialized-proxy, timestamp or A-16 price bound. With those bounds, the rule on initialized storage verified all 103 method instances. [same_block_price_moves_only_by_impair](https://prover.certora.com/output/7508195/7d6896f85fb04a73ab9b5652bc2bc15b) (violated).
- **`ap_full_impairment_zeroes_value_keeps_exits_open`, redeem processing at `chi == 0`.** `processPendingRedeems` reverts at its first fill when `chi == 0`. It is left out of the exit comparison. design.md:433 (Q-3) documents it: "The code reverts redeem processing at its first fill step."

## Open: P-36 and SPK-01

- **Result: not proven, and no bug shown.** The rule for P-36 is violated. But every counterexample started from a state that the proven invariants or the model rule out:
  - asset balances near 2^255;
  - the savings vault as the requester, with `minRedeem` = 0 and a head entry owned by the vault;
  - pending cancellation shares outside the queue range;
  - in the last job, `pendingCancelledDepositSavingsShares` = 1 while the cancellation queue is empty. `pending_cancellation_total_matches_queue` and `cancellation_units_only_in_pending_range` (both verified) forbid that.
- With the pending total corrected to 0, the holder loses 1 asset unit. That is inside the T-5 bound.
- The trace shows the TS-2 / D-6 mechanism: a third party's queued redeem is filled from pooled backing raised by M's deposit, before `impair`. It is not M's own redeem.
- **Conclusion:** SPK-01 is argued from the code, not demonstrated by the prover. Do not count it as a prover result. [Last job](https://prover.certora.com/output/7508195/21488b822b6d4623a88591ec31528111).

## Where the prover gave no verdict

These rules timed out or hit the job time limit after the available reformulations. The Timeout Resolver was unavailable. They are prover limits, not bugs: no counterexample on the current rule text points to a problem in the code.

| Claim | Rules without a verdict | What stays unproven |
| --- | --- | --- |
| P-21 `split_deposit_fill_never_mints_more` | [split_deposit_fill_never_mints_more](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (timed out) | Splitting a deposit fill never mints more (nested floor divisions). |
| P-27 `unprivileged_call_cannot_block_processing` | [unprivileged_call_cannot_block_cancellation_processing](https://prover.certora.com/output/7508195/3c13d20596ef46558498d07d5ed68d79) (no verdict: job time limit)<br>[unprivileged_call_cannot_block_redeem_processing](https://prover.certora.com/output/7508195/f3156678c9e54b62901d7bfcc92c4922) (no verdict: job time limit) | A role-free call cannot block cancellation or redeem processing. |
| P-25 `cancellation_processing_makes_progress` | [eligible_cancellation_processing_advances](https://prover.certora.com/output/7508195/462b98f25b6143b2a57d05544ee2025b) (timed out) | Progress for maxRequests > 1. The case maxRequests == 1 is verified. |
| P-12 `deposit_redeem_round_trip_creates_no_value` | [deposit_redeem_round_trip_creates_no_value_direct](https://prover.certora.com/output/7508195/4b33f727cbe94fb4a8753de0ff907946) (timed out)<br>[deposit_redeem_round_trip_creates_no_value_claimable](https://prover.certora.com/output/7508195/4b33f727cbe94fb4a8753de0ff907946) (timed out) | The four-call round trip, both payout routes. |
| P-22 `split_redeem_fill_never_pays_more` | [split_redeem_fill_never_pays_more_direct](https://prover.certora.com/output/7508195/bb9f8897321c49e89ad9d90fe131f70b) (timed out)<br>[split_redeem_fill_never_pays_more_claimable](https://prover.certora.com/output/7508195/bb9f8897321c49e89ad9d90fe131f70b) (timed out) | Splitting a redeem fill never pays more, both payout routes. |
| P-24 `redeem_processing_makes_progress` | [redeem_processing_makes_progress](https://prover.certora.com/output/7508195/060bf125eb0f441981405a5043fcb880) (no verdict: job time limit)<br>[redeem_processing_makes_progress_blocked_owner](https://prover.certora.com/output/7508195/060bf125eb0f441981405a5043fcb880) (timed out)<br>[redeem_processing_makes_progress_fee_only_head](https://prover.certora.com/output/7508195/060bf125eb0f441981405a5043fcb880) (timed out)<br>[redeem_processing_makes_progress_zero_savings_fill](https://prover.certora.com/output/7508195/060bf125eb0f441981405a5043fcb880) (timed out) | Redeem progress, including the blocked-owner, fee-only and zero-fill cases. |
| P-10 `net_backing_margin_never_decreases_within_block` | [net_backing_margin_processors](https://prover.certora.com/output/7508195/044ed3e6b0fc44bba68c2e5a389c491f) (timed out) | The margin claim for processPendingDeposits and processPendingRedeems. All other methods are verified. |
| P-26 `blocked_receiver_cannot_block_payout_queues` | [blocked_receiver_cannot_block_payout_queues](https://prover.certora.com/output/7508195/044ed3e6b0fc44bba68c2e5a389c491f) (no verdict: job time limit) | A blocked USDC receiver cannot block either payout queue. |
| `owner_status_never_blocks_or_changes_payout` | [owner_status_never_blocks_or_changes_payout](https://prover.certora.com/output/7508195/044ed3e6b0fc44bba68c2e5a389c491f) (no verdict: job time limit) | An owner's status change cannot block or change a payout. |
| `fallback_credits_accumulate_additively` | [fallback_credits_accumulate_additively](https://prover.certora.com/output/7508195/bd8727c910e54656a2b01964545a4bfb) (no verdict: job time limit) | Credits add up over several fills. An earlier rule text that tracked three fills per call verified. |
| P-30 `full_impairment_keeps_exits_open` | [full_impairment_keeps_exits_open](https://prover.certora.com/output/7508195/7d6896f85fb04a73ab9b5652bc2bc15b) (timed out) | processPendingDepositCancellations at chi == 0 in the linked model. The rate-accumulator model verifies it. |

## Results by area

Legend: each entry gives the claim, the outcome, what limits it, and the rules with their prover jobs. "Linked model" and "rate-accumulator model" are described under [Models](#models-of-external-contracts).

### Share supply and balances

Share supply equals the sum of balances, the redeem escrow matches its queue, and shares leave an account only with its consent.

- **P-01 `total_supply_equals_sum_of_balances`: Partial** (against the linked model) · claim [P-01](../../threat_model.md#L144)
  - Claim: `totalSupply` equals the sum of `balanceOf` over all accounts.
  - totalSupply equals the sum of balanceOf over every account. Preservation is checked for every vault method except upgradeToAndCall, with processor calls bounded to loop_iter 3. The checks start from symbolic storage of one implementation; deployment through the proxy is not modelled.
  - Rules: [total_supply_equals_sum_of_balances](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified)
- **P-02 `vault_balance_equals_pending_redeem_shares`: Partial** (against the linked model) · claim [P-02](../../threat_model.md#L145)
  - Claim: `balanceOf[vault]` equals `pendingRedeemShares`.
  - Exact escrow equation. It also relies on the separately proven invariants for reserved accounts, the escrow allowance and the share supply. Preservation is checked for every vault method except upgradeToAndCall, with processor calls bounded to loop_iter 3. The checks start from symbolic storage of one implementation; deployment through the proxy is not modelled.
  - Rules: [vault_balance_equals_pending_redeem_shares](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified)
- **P-13 `shares_leave_only_with_owner_consent`: Partial** (against the linked model) · claim [P-13](../../threat_model.md#L156)
  - Claim: For every vault method and every account `a` other than the vault: if `balanceOf[a]` falls, the caller is `a`, or the caller's allowance from `a` before the call was at least the decrease.
  - Every vault method except upgradeToAndCall, every account except the vault. Relies on total_supply_equals_sum_of_balances. Processor calls are bounded to loop_iter 3.
  - Rules: [balance_decrease_requires_authorization](https://prover.certora.com/output/7508195/3ab82f2bc8864721bd907d743433c024) (verified)
- **P-33 `self_transfer_changes_nothing`: Verified** (against the linked model) · claim [P-33](../../threat_model.md#L176)
  - Claim: A successful `transfer` or `transferFrom` whose sender and receiver are the same account leaves that account's balance and `totalSupply` unchanged.
  - Rules: [direct_self_transfer_preserves_balance_and_supply](https://prover.certora.com/output/7508195/3ab82f2bc8864721bd907d743433c024) (verified), [delegated_self_transfer_preserves_balance_and_supply](https://prover.certora.com/output/7508195/3ab82f2bc8864721bd907d743433c024) (verified)
- **`ap_asset_views_consistent_and_side_effect_free`: Verified** (against the rate-accumulator model)
  - Claim: totalAssets() == convertToAssets(totalSupply), assetsOf(o) == convertToAssets(balanceOf(o)), two holders never exceed totalAssets(), and the price views write no storage and return the same values before and after a same-block drip.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms.
  - Rules: [totalAssetsIsConvertedSupply](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [assetsOfIsConvertedBalance](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [twoHoldersWithinTotalAssets](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [totalSupplyIsSumOfBalances](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [priceViewsWriteNothing](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [priceViewsSameAfterDrip](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified)

### Queue bookkeeping

Pending totals match the live queue entries, heads only move forward, and an entry's owner and size cannot be rewritten.

- **P-03 `pending_deposit_total_matches_queue`: Partial** (against the linked model) · claim [P-03](../../threat_model.md#L146)
  - Claim: `pendingDepositSavingsShares` equals the sum of unfilled shares of deposit entries at index ≥ `processedDepositCount`.
  - The total and the range invariant together sum only live deposit entries. Preservation is checked for every vault method except upgradeToAndCall, with processor calls bounded to loop_iter 3. The checks start from symbolic storage of one implementation; deployment through the proxy is not modelled.
  - Rules: [pending_deposit_total_matches_queue](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified), [deposit_units_only_in_pending_range](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified)
- **P-04 `pending_cancellation_total_matches_queue`: Partial** (against the linked model) · claim [P-04](../../threat_model.md#L147)
  - Claim: `pendingCancelledDepositSavingsShares` equals the sum of unfilled shares of cancellation entries at index ≥ `processedDepositCancellationCount`.
  - The total and the range invariant together sum only live cancellation entries. Preservation is checked for every vault method except upgradeToAndCall, with processor calls bounded to loop_iter 3. The checks start from symbolic storage of one implementation; deployment through the proxy is not modelled.
  - Rules: [pending_cancellation_total_matches_queue](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified), [cancellation_units_only_in_pending_range](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified)
- **P-05 `pending_redeem_total_matches_queue`: Partial** (against the linked model) · claim [P-05](../../threat_model.md#L148)
  - Claim: `pendingRedeemShares` equals the sum of unfilled shares of redeem entries at index ≥ `processedRedeemCount`.
  - The total and the range invariant together sum only live redeem entries. Preservation is checked for every vault method except upgradeToAndCall, with processor calls bounded to loop_iter 3. The checks start from symbolic storage of one implementation; deployment through the proxy is not modelled.
  - Rules: [pending_redeem_total_matches_queue](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified), [redeem_units_only_in_pending_range](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified)
- **P-08 `processed_entries_are_empty_and_heads_in_range`: Partial** (against the linked model) · claim [P-08](../../threat_model.md#L151)
  - Claim: In each queue, the head counter is at most the queue length, and every entry below it has zero shares.
  - All three heads and every index below them are covered by the three range invariants and the head bound. Preservation is checked for every vault method except upgradeToAndCall, with processor calls bounded to loop_iter 3. The checks start from symbolic storage of one implementation; deployment through the proxy is not modelled.
  - Rules: [deposit_units_only_in_pending_range](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified), [cancellation_units_only_in_pending_range](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified), [redeem_units_only_in_pending_range](https://prover.certora.com/output/7508195/e03fa4bb24c94b57a49283c1cd0505bc) (verified), [heads_within_queue_lengths](https://prover.certora.com/output/7508195/185930c451de4995aa7a3e8b9e540d13) (verified)
- **P-16 `request_owner_is_immutable`: Partial** (against the linked model) · claim [P-16](../../threat_model.md#L159)
  - Claim: For every method, every queue and every entry with nonzero unfilled shares before and after the call, its owner is the same before and after.
  - upgradeToAndCall is removed from the verification setup, so the parametric check covers every other vault method. Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered.
  - Rules: [request_owner_is_immutable](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (verified)
- **P-17 `request_shares_never_increase`: Partial** (against the linked model) · claim [P-17](../../threat_model.md#L160)
  - Claim: For every method, every queue and every index below the queue length before the call, the entry's unfilled shares do not increase.
  - upgradeToAndCall is removed from the verification setup, so the parametric check covers every other vault method. Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered.
  - Rules: [request_shares_never_increase](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (verified)
- **P-31 `queue_heads_and_lengths_never_decrease`: Partial** (against the linked model) · claim [P-31](../../threat_model.md#L174)
  - Claim: No vault method decreases `processedDepositCount`, `processedDepositCancellationCount`, `processedRedeemCount`, or the length of any of the three queues.
  - upgradeToAndCall is removed from the verification setup, so the parametric check covers every other vault method. Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered.
  - Rules: [queue_heads_and_lengths_never_decrease](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (verified)
- **P-15 `cancellation_request_keeps_deposit_owner`: Verified** (against the linked model) · claim [P-15](../../threat_model.md#L158)
  - Claim: For every caller, including `OPERATOR_ROLE` and an operator that owns the request, the cancellation entry created by `requestDepositCancellation(id, s)` has the owner of deposit request `id`.
  - Rules: [cancellation_inherits_original_owner](https://prover.certora.com/output/7508195/5f146f43a16e4dd1b63212a87e507c0f) (verified)

### Claimable ledger and its backing

Credits are recorded exactly, backed by USDC held by the vault, and reduced only by the owner's own claim.

- **P-06 `total_claimable_equals_sum_of_claimable`: Partial** (against the linked model) · claim [P-06](../../threat_model.md#L149)
  - Claim: `totalClaimable` equals the sum of `claimableAssetsOf` over all accounts.
  - The sum spans every account. A processor call can add several credits; preservation covers calls within the loop bound. Preservation is checked for every vault method except upgradeToAndCall, with processor calls bounded to loop_iter 3. The checks start from symbolic storage of one implementation; deployment through the proxy is not modelled.
  - Rules: [total_claimable_equals_sum_of_claimable](https://prover.certora.com/output/7508195/185930c451de4995aa7a3e8b9e540d13) (verified)
- **P-07 `claimable_assets_are_backed`: Partial** (against the linked model) · claim [P-07](../../threat_model.md#L150)
  - Claim: The vault's asset balance is at least `totalClaimable`.
  - Compares the USDC model's balance of the vault with totalClaimable, including a blocked receiver. Preservation is checked for every vault method except upgradeToAndCall, with processor calls bounded to loop_iter 3. The checks start from symbolic storage of one implementation; deployment through the proxy is not modelled.
  - Rules: [claimable_assets_are_backed](https://prover.certora.com/output/7508195/185930c451de4995aa7a3e8b9e540d13) (verified)
- **`claimable_decreases_only_by_own_claim_to_zero`: Verified** (against the linked model)
  - Claim: claimableAssetsOf[o] decreases only through a successful claim(o), and only to zero. totalClaimable decreases only through claim, by exactly the owner's prior claimable. No other function lowers any claimable balance, admin and role functions included (impair, take, setAccountStatus, setVSR, drip).
  - Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered.
  - Rules: [claimable_never_decreases_outside_claim](https://prover.certora.com/output/7508195/2a216a34211a4144a7197cbf50f1f161) (verified), [claim_lowers_only_own_claimable_to_zero](https://prover.certora.com/output/7508195/2a216a34211a4144a7197cbf50f1f161) (verified)
- **`no_claimable_for_vault_or_zero_address`: Verified** (against the linked model)
  - Claim: claimableAssetsOf[address(this)] == 0 and claimableAssetsOf[address(0)] == 0 at all times.
  - Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered.
  - Rules: [no_claimable_for_vault_or_zero_address](https://prover.certora.com/output/7508195/b19b4b97a7244ca0b60cd0a4af01bf20) (verified)
- **`fallback_credit_equals_vault_asset_inflow`: Verified** (against the linked model)
  - Claim: In processPendingDepositCancellations and processPendingRedeems, the increase of totalClaimable equals the increase of asset.balanceOf(vault), strictly (T-7). The sum of the claimableAssetsOf increases over the owners of the entries filled in the call equals the same amount. (Involves: Payout and claim, Deposit cancellation queue, Redeem queue and redeem fee, Underlying Asset, Savings Vault.)
  - Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered.
  - Rules: [fallback_credit_equals_vault_asset_inflow](https://prover.certora.com/output/7508195/2a216a34211a4144a7197cbf50f1f161) (verified)
- **`vault_asset_balance_lowered_only_by_claim`: Verified** (against the linked model)
  - Claim: No entry point other than claim ends with a lower asset.balanceOf(vault) than it started with. requestDeposit forwards the pulled assets to the savings vault and nets zero. take, the process functions, transfers and setters never lower it. In processPendingRedeems in particular, the rise in asset.balanceOf(vault) equals exactly the rise in totalClaimable: fills are funded only from savings shares, never from asset tokens that back existing claims. (Involves: Payout and claim, Redeem queue and redeem fee, Deposit queue, Underlying Asset.)
  - Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered.
  - Rules: [vault_asset_balance_lowered_only_by_claim](https://prover.certora.com/output/7508195/2a216a34211a4144a7197cbf50f1f161) (verified), [request_deposit_forwards_assets_and_nets_zero](https://prover.certora.com/output/7508195/2a216a34211a4144a7197cbf50f1f161) (verified), [fallback_credit_equals_vault_asset_inflow](https://prover.certora.com/output/7508195/2a216a34211a4144a7197cbf50f1f161) (verified)
- **`fallback_credits_accumulate_additively`: Not proven**
  - Claim: Suppose owner O receives fallback credits a1..ak, from several entries, both payout queues, several calls or partial fills. claimableAssetsOf[O] then equals its prior value plus a1+...+ak. An earlier unclaimed credit is never overwritten or reduced. A later claim(O) pays exactly the total. (Involves: Payout and claim, Deposit cancellation queue, Redeem queue and redeem fee.)
  - No verdict on the current rule text: four instances hit the job time limit, alone and in a shared job. An earlier text that tracked three fills per call instead of four verified.
  - Rules: [fallback_credits_accumulate_additively](https://prover.certora.com/output/7508195/bd8727c910e54656a2b01964545a4bfb) (no verdict: job time limit)

### Claims

claim pays exactly the recorded credit to its owner, once, and stays available whatever the pause state, the price or the caller.

- **`claim_state_settled_before_asset_transfer`: Verified** (against the linked model)
  - Claim: In claim(owner), at the moment control reaches the asset transfer to the owner, claimableAssetsOf[owner] is already 0 and totalClaimable is already lower by the paid amount. So a re-entrant claim(owner) or process call during that transfer finds nothing to claim, and the owner's total receipt from one credit never exceeds that credit. (Involves: Payout and claim, Underlying Asset.)
  - The re-entrancy clause is checked from the settled state: the USDC model has no callbacks.
  - Rules: [claim_state_settled_before_asset_transfer](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified), [claim_with_nothing_recorded_reverts](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified)
- **`failed_claim_keeps_credit`: Verified** (against the linked model)
  - Claim: If claim(owner) reverts because the asset transfer to the owner reverts, claimableAssetsOf[owner] and totalClaimable are unchanged. Once the block is lifted, claim(owner) succeeds and pays the full recorded amount. (Involves: Payout and claim, Underlying Asset.)
  - Rules: [failed_claim_keeps_credit](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified)
- **`claims_of_different_owners_commute`: Verified** (against the linked model)
  - Claim: Take distinct owners O1 and O2 with nonzero claimable balances, neither FROZEN, with transfers to both succeeding. claim(O1) then claim(O2) succeeds exactly when claim(O2) then claim(O1) succeeds, and both orders end in identical states. One owner's claim never makes another's revert. (Involves: Payout and claim, Underlying Asset.)
  - Rules: [claims_of_different_owners_commute](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified)
- **`claim_pays_exact_balance_to_owner_once`: Verified** (against the linked model)
  - Claim: A successful claim(owner) by any caller has these effects: it sets claimableAssetsOf[owner] to 0; it lowers totalClaimable and asset.balanceOf(vault) by exactly the prior claimable; it raises asset.balanceOf(owner) by exactly that amount; it returns that amount. It leaves the caller's asset balance (when caller != owner) and every other claimable balance unchanged. A second claim(owner) with no payout fill to the owner in between reverts and transfers nothing. (Involves: Payout and claim, Underlying Asset.)
  - Rules: [claim_pays_exact_balance_to_owner_once](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified)
- **`claim_liveness_independent_of_pause_and_chi`: Verified** (against the linked model)
  - Claim: claim(owner) does not revert when neither the caller nor the owner is FROZEN, claimableAssetsOf[owner] > 0, and the asset transfer to the owner does not revert. This holds paused or not, for every chi including chi == 0, and regardless of queue state or taken liquidity. (Involves: Payout and claim, Underlying Asset, Pause control, Rate accumulator and impairment.)
  - Rules: [claim_liveness_independent_of_pause_and_chi](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified)
- **`claim_outcome_independent_of_caller`: Verified** (against the linked model)
  - Claim: From the same state, claim(owner) by two different non-FROZEN callers C1 and C2 either both revert or both succeed. When they succeed, the end states are identical. (Involves: Payout and claim, Account status (compliance).)
  - Rules: [claim_outcome_independent_of_caller](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified)
- **`freeze_and_unfreeze_preserve_claim_and_balance`: Partial** (against the linked model)
  - Claim: setAccountStatus never changes claimableAssetsOf or totalClaimable. Suppose FROZEN account a has claim c > 0 and is set to NONE or REGISTERED. Then claim(a) by any non-FROZEN caller, with the asset transfer to a not blocked, succeeds and pays exactly c plus any credits added in between. a can also transfer its full, unchanged balance. (Involves: Account status (compliance), Payout and claim, ERC-20 token and permit, Warden.)
  - The credits added between unfreeze and claim are modelled as one processor call, within the loop bound.
  - Rules: [set_account_status_preserves_claims](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified), [unfrozen_account_claim_pays_full](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified), [unfrozen_account_claim_pays_full_after_credits](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified), [unfrozen_account_transfers_full_balance](https://prover.certora.com/output/7508195/83540a06d65c4a4eaf28dc23d490eeee) (verified)
- **`claims_unaffected_by_rate_and_impairment`: Verified** (against the linked model)
  - Claim: drip, setVSR, impair and changes of nowChi() leave every claimableAssetsOf[a] and totalClaimable unchanged. (Involves: Payout and claim, Rate accumulator and impairment.)
  - Rules: [claims_unaffected_by_rate_and_impairment](https://prover.certora.com/output/7508195/2a216a34211a4144a7197cbf50f1f161) (verified), [claims_unaffected_by_price_changes](https://prover.certora.com/output/7508195/2a216a34211a4144a7197cbf50f1f161) (verified)

### Payout routing

Cancellation and redeem fills pay only the entry's owner, once, by the direct route when possible, and a blocked or re-classified owner does not stop the queue.

- **P-14 `payouts_reach_only_request_owners`: Verified** (against the linked model) · claim [P-14](../../threat_model.md#L157)
  - Claim: In `processPendingDepositCancellations` and `processPendingRedeems`, the asset balance of an account other than the vault and the savings vault, and the claimable balance of any account, rise only if that account owns a request filled in the call.
  - Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered. Verified against the linked models of the savings vault (SparkVault v1.0.1 copy), USDC and the compounding summary.
  - Rules: [payouts_reach_only_request_owners](https://prover.certora.com/output/7508195/7276d85bed1045a4b9e5cc8118d28a1b) (verified)
- **`each_fill_paid_once_and_consumes_savings_shares_once`: Partial** (against the linked model)
  - Claim: For every fill of a request owned by O in processPendingDepositCancellations or processPendingRedeems, exactly one of two outcomes holds. Either O's asset balance rises by the assets paid and claimableAssetsOf[O] stays unchanged, or O's asset balance stays unchanged and claimableAssetsOf[O] rises by the assets received. The vault's savings-share balance falls by exactly the savings shares computed for that fill. For a redeem fill that amount is savings.convertToShares(convertToAssets(burned)). This holds on both routes: a failed direct attempt consumes no savings shares in addition to the fallback. Over a whole call, the savings-share balance falls by exactly the sum of the per-fill amounts. (Involves: Payout and claim, Redeem queue and redeem fee, Deposit cancellation queue, Savings Vault.)
  - Per-fill clauses are proven on calls that visit one entry; the step to the k-th fill of a longer call is an argument from the loop body, not checked by the prover. The whole-call clause is checked directly, within the loop bound.
  - Rules: [cancellation_fill_paid_once_and_consumes_savings_shares_once](https://prover.certora.com/output/7508195/7276d85bed1045a4b9e5cc8118d28a1b) (verified), [redeem_fill_paid_once_and_consumes_savings_shares_once](https://prover.certora.com/output/7508195/7276d85bed1045a4b9e5cc8118d28a1b) (verified), [cancellation_call_consumes_sum_of_fill_savings_shares](https://prover.certora.com/output/7508195/7276d85bed1045a4b9e5cc8118d28a1b) (verified), [redeem_call_consumes_sum_of_fill_savings_shares](https://prover.certora.com/output/7508195/7276d85bed1045a4b9e5cc8118d28a1b) (verified)
- **`direct_route_used_when_owner_can_receive`: Partial** (against the linked model)
  - Claim: Consider a fill whose owner is REGISTERED at processing time, where the asset transfer to the owner does not revert and the direct call has enough gas. The owner's asset balance rises by the assets paid, and claimableAssetsOf[owner] and totalClaimable stay unchanged. (Involves: Payout and claim, Account status (compliance), Savings Vault, Underlying Asset.)
  - Proven on calls that visit one entry; the step to later fills of a longer call is an argument, not checked by the prover.
  - Rules: [direct_route_used_for_cancellation_fill](https://prover.certora.com/output/7508195/7276d85bed1045a4b9e5cc8118d28a1b) (verified), [direct_route_used_for_redeem_fill](https://prover.certora.com/output/7508195/7276d85bed1045a4b9e5cc8118d28a1b) (verified)
- **`zero_asset_fill_neither_reverts_nor_credits`: Partial** (against the linked model)
  - Claim: A fill whose savings redeem amount is zero, or whose payout is zero assets, does not make processPendingRedeems or processPendingDepositCancellations revert, whatever the owner's status. It leaves claimableAssetsOf[owner] and totalClaimable unchanged. (Involves: Payout and claim, Redeem queue and redeem fee, Deposit cancellation queue, Savings Vault.)
  - Proven on calls that visit one entry, with an operator caller, no ether, not paused for redeems, and successful drips. The redeem rule also assumes nowChi() > 0: at chi == 0 processPendingRedeems reverts in convertToShares (documented, design.md D-8), and that state is not covered.
  - Rules: [zero_asset_cancellation_fill](https://prover.certora.com/output/7508195/7276d85bed1045a4b9e5cc8118d28a1b) (verified), [zero_asset_redeem_fill](https://prover.certora.com/output/7508195/7276d85bed1045a4b9e5cc8118d28a1b) (verified)
- **`owner_status_never_blocks_or_changes_payout`: Not proven**
  - Claim: Take two states that differ only in accountStatusOf[O], where O owns a pending cancellation or redeem entry. If processPendingDepositCancellations(m, n), or processPendingRedeems(m, n) when not paused, succeeds in one state, it succeeds in the other. O's total proceeds (direct plus claimable rise) are equal in both. Queue heads and every other owner's proceeds are identical. (Involves: Payout and claim, Account status (compliance), Deposit cancellation queue, Redeem queue and redeem fee.)
  - No verdict: the two-run comparison hit the job time limit at 1800 and 3600 seconds. The rule also covers only an owner whose pending entry is in the queue the call processes.
  - Rules: [owner_status_never_blocks_or_changes_payout](https://prover.certora.com/output/7508195/044ed3e6b0fc44bba68c2e5a389c491f) (no verdict: job time limit)
- **P-26 `blocked_receiver_cannot_block_payout_queues`: Not proven** · claim [P-26](../../threat_model.md#L169)
  - Claim: For each of `processPendingDepositCancellations` and `processPendingRedeems`: from the same state, if the call succeeds when asset transfers to account X succeed, it also succeeds when asset transfers to X revert. X is neither the vault nor the savings vault.
  - No verdict: the two-run comparison hit the job time limit four times (1800 and 3600 seconds). The only counterexample, before the balance bounds were added, started from an impossible ledger state.
  - Rules: [blocked_receiver_cannot_block_payout_queues](https://prover.certora.com/output/7508195/044ed3e6b0fc44bba68c2e5a389c491f) (no verdict: job time limit)

### Backing margin

Within a block, no call except take lowers the net backing margin, and only take and redeem fills lower free backing.

- **P-10 `net_backing_margin_never_decreases_within_block`: Partial** (against the linked model) · claim [P-10](../../threat_model.md#L153)
  - Claim: Inside one block, for every vault method except `take` (and `upgradeToAndCall`), the net backing margin after the call is at least the margin before the call.
  - Verified for all 100 ordinary method instances and for initialize, and for processPendingDepositCancellations within the loop bound. processPendingDeposits and processPendingRedeems timed out at 1800 and 3600 seconds.
  - Rules: [net_backing_margin_never_decreases_within_block](https://prover.certora.com/output/7508195/b19b4b97a7244ca0b60cd0a4af01bf20) (verified), [net_backing_margin_processors](https://prover.certora.com/output/7508195/044ed3e6b0fc44bba68c2e5a389c491f) (timed out), [net_backing_margin_initialize](https://prover.certora.com/output/7508195/b19b4b97a7244ca0b60cd0a4af01bf20) (verified)
- **P-11 `free_backing_reduced_only_by_take_and_redeem_fills`: Verified** (against the linked model) · claim [P-11](../../threat_model.md#L154)
  - Claim: No vault method other than `take` and `processPendingRedeems` lowers the free backing (signed).
  - Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered. Verified against the linked models of the savings vault (SparkVault v1.0.1 copy), USDC and the compounding summary.
  - Rules: [free_backing_reduced_only_by_take_and_redeem_fills](https://prover.certora.com/output/7508195/b19b4b97a7244ca0b60cd0a4af01bf20) (verified)

### Rate accumulator

chi, rho and vsr stay in range, accrue only forward through drip, and within a block only impair moves the price.

- **P-09 `rate_state_is_sane`: Partial** (against the linked model) · claim [P-09](../../threat_model.md#L152)
  - Claim: `RAY ≤ minVSR ≤ maxVSR ≤ MAX_VSR`, `RAY ≤ vsr ≤ MAX_VSR`, and both fee rates are at most `MAX_REDEEM_FEE`. The live `vsr` need not be inside the live bounds, and the live fee need not be at most the live maximum.
  - The documented rate and fee bounds hold for initialized storage under every setter. The rate set at proxy initialization is not established by this invariant (the constructor case starts from zero storage). ap_initialization_yields_zero_rate covers initialize in its own model.
  - Rules: [rate_state_is_sane](https://prover.certora.com/output/7508195/185930c451de4995aa7a3e8b9e540d13) (verified)
- **`ap_initialization_yields_zero_rate`: Verified** (against the rate-accumulator model)
  - Claim: After initialization the accumulator, rate and both rate bounds equal RAY. The rate and its bounds always stay within [RAY, MAX_VSR]. setVSRBounds needs DEFAULT_ADMIN_ROLE and RAY <= min <= max <= MAX_VSR, and changes nothing but the bounds.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms.
  - Rules: [initializeSetsZeroYieldRate](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [vsrAndBoundsSane](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [setVSRBoundsRequirements](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [setVSRBoundsChangesOnlyBounds](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified)
- **`ap_accumulator_changes_only_by_accrual_or_impair`: Verified** (against the rate-accumulator model)
  - Claim: chi and rho are written only by the drip step (to nowChi() and block.timestamp) or by impair; vsr only by setVSR. Accrual never lowers chi, rho never decreases and is never in the future, the uint192 cast is lossless, and within a block only impair moves nowChi().
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms. Parametric rules exclude upgradeToAndCall.
  - Rules: [chiRhoVsrWriters](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [chiImpairOnlyLowers](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [accrualNeverLowersChi](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [impairDripStepNeverLowersChi](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [rhoMonotoneNotInFuture](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [accrualCastIsLossless](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [sameBlockNowChiOnlyImpair](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified)
- **`ap_accrual_compounds_with_time_and_rate`: Verified** (against the rate-accumulator model)
  - Claim: Accrual is a function of chi, vsr and elapsed time only. One second accrues exactly chi * vsr / RAY. nowChi() is non-decreasing in time and in the rate.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms. The monotonicity rules rest on _rpow axioms that are argued from the code, not checked by the prover; the exponent-0, exponent-1 and one-second checks run the real _rpow.
  - Rules: [accrualIsFunctionOfChiVsrElapsed](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [rpowExponentZero](https://prover.certora.com/output/7508195/e58eec26b45d491f9cc3640709bc46a0) (verified), [oneSecondAccrual](https://prover.certora.com/output/7508195/e58eec26b45d491f9cc3640709bc46a0) (verified), [rpowExponentOne](https://prover.certora.com/output/7508195/e58eec26b45d491f9cc3640709bc46a0) (verified), [nowChiMonotoneInTime](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [nowChiMonotoneInRate](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified)
- **`ap_drip_stores_projection_and_is_idempotent`: Verified** (against the rate-accumulator model)
  - Claim: drip (external and inside every accruing function) stores exactly nowChi() and sets rho to now. A second drip in the same block changes nothing, and drip commutes with setVSR within a block.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms.
  - Rules: [dripStoresNowChi](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [innerDripStoresNowChi](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [dripTwiceInSameBlock](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [dripNoopWhenRhoIsNow](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [dripSetVSRCommute](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified)
- **`ap_rate_change_gated_and_not_retroactive`: Verified** (against the rate-accumulator model)
  - Claim: setVSR succeeds only for OPERATOR_ROLE within the live bounds, first accrues at the old rate (never back-dated), and changes only chi, rho and vsr.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms.
  - Rules: [setVSRRequiresRoleAndBounds](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [setVSRNotRetroactive](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [setVSRChangesOnlyRateState](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified)
- **P-18 `same_block_price_moves_only_by_impair`: Partial** (against the linked model) · claim [P-18](../../threat_model.md#L161)
  - Claim: Inside one block, for every vault method except `impair` (and `upgradeToAndCall`), `nowChi()` is the same before and after the call. This includes `drip` and `setVSR`.
  - On initialized storage, nowChi() is unchanged by all 103 ordinary method instances in one block, with the documented A-16 price bound. The broader rule starts from arbitrary storage without the initialized-proxy, timestamp and A-16 bounds and fails on 11 method instances; first initialization is outside the proof. The overlapping rule sameBlockNowChiOnlyImpair of ap_accumulator_changes_only_by_accrual_or_impair verifies the same claim in a separate model.
  - Rules: [initialized_same_block_price_survives_ordinary_calls](https://prover.certora.com/output/7508195/d04f0800b1394bcfbb99c7a9b71f7793) (verified), [same_block_price_moves_only_by_impair](https://prover.certora.com/output/7508195/7d6896f85fb04a73ab9b5652bc2bc15b) (violated)
- **`ap_queue_fills_priced_at_live_accumulator`: Verified** (against the rate-accumulator model)
  - Claim: Every queue and pricing entry point drips first and prices at the block's nowChi(). An earlier same-block drip or setVSR does not change shares minted, shares burned or assets paid.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms. Processor calls are bounded to loop_iter 3.
  - Rules: [queuePricingUsesFreshChi](https://prover.certora.com/output/7508195/e0a3bade065d4929b2bb10dee3cd38a1) (verified), [earlierDripDoesNotChangeFill](https://prover.certora.com/output/7508195/e0a3bade065d4929b2bb10dee3cd38a1) (verified), [dripCommutesWithProcessing](https://prover.certora.com/output/7508195/e0a3bade065d4929b2bb10dee3cd38a1) (verified), [setVSRCommutesWithProcessing](https://prover.certora.com/output/7508195/e0a3bade065d4929b2bb10dee3cd38a1) (verified)

### Impairment

impair is gated, changes only chi, writes down within the ceil bound pro rata, and a full write-down keeps exits open.

- **`ap_impair_gated_yet_possible`: Verified** (against the rate-accumulator model)
  - Claim: impair reverts unless LOSS_MANAGER_ROLE, paused, 0 < amount <= totalAssets() and totalSupply > 0. When those hold (and drip does not revert) impair succeeds; setVSR likewise succeeds for an operator within bounds, paused or not, also at chi == 0.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms.
  - Rules: [impairAccessAndPreconditions](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [impairRemainsPossible](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [setVSRRemainsPossible](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified)
- **`ap_impair_changes_only_chi`: Verified** (against the rate-accumulator model)
  - Claim: impair writes only chi and rho: balances, supply, queues, pending sums, claimables, configuration, roles and token balances are unchanged. Later accrual starts from the new chi at the impairment time.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms.
  - Rules: [impairChangesOnlyChi](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [impairResetsAccrualBase](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified)
- **`ap_impair_write_down_bounded_and_pro_rata`: Verified** (against the rate-accumulator model)
  - Claim: impair never raises chi. After impair(a), totalAssets() is at most TA0 - a and at least TA0 - a - ceil(totalSupply / RAY); two successive impairs write down at least a1 + a2 with at most twice that slack. Every holder, the redeem escrow included, bears the same proportional loss.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms. The bound proven is ceil(totalSupply / RAY), as the property states.
  - Rules: [impairNeverRaisesChi](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [impairWriteDownAtLeastAmount](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [impairWriteDownBoundedCeil](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [splitImpairment](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [splitImpairmentBoundedCeil](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [impairProRata](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified)
- **`ap_supply_frozen_between_pause_and_impair`: Verified** (against the rate-accumulator model)
  - Claim: impair reverts when not paused, and no call that starts and ends paused changes totalSupply, so the write-down applies to the share set that existed at the pause.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms.
  - Rules: [impairRevertsWhenNotPaused](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [supplyFrozenWhilePaused](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified)
- **`ap_holder_value_falls_only_by_impair`: Verified** (against the rate-accumulator model)
  - Claim: For an account whose share balance is unchanged, assetsOf never decreases through any method other than impair, nor with the passage of time.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms.
  - Rules: [holderValueNeverFallsWithoutImpair](https://prover.certora.com/output/7508195/6c4e79296e11493bbed7d076df16d3b8) (verified), [holderValueNeverFallsOverTime](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified)
- **`ap_full_impairment_zeroes_value_keeps_exits_open`: Partial** (against the rate-accumulator model)
  - Claim: impair(totalAssets()) sets chi to 0; at chi == 0 every asset view is 0, convertToShares reverts and drip/setVSR keep chi at 0. claim, transfer, transferFrom and requestDepositCancellation never read chi, and every exit that succeeds before a full write-down still succeeds after it.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms. The exit comparison covers claim, transfer, transferFrom, requestDepositCancellation, processPendingDepositCancellations and requestRedeem. processPendingRedeems is left out: at chi == 0 it reverts at its first fill (convertToShares divides by nowChi()), which design.md Q-3 documents.
  - Rules: [fullImpairmentZeroesChi](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [zeroChiViews](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [zeroChiStaysZero](https://prover.certora.com/output/7508195/da33a5376ef44a5a807460de805c4d6e) (verified), [exitsNeverReadChi](https://prover.certora.com/output/7508195/e0a3bade065d4929b2bb10dee3cd38a1) (verified), [exitsOpenAfterFullImpairment](https://prover.certora.com/output/7508195/e0a3bade065d4929b2bb10dee3cd38a1) (verified)
- **P-30 `full_impairment_keeps_exits_open`: Partial** · claim [P-30](../../threat_model.md#L173)
  - Claim: For `claim`, `transfer`, `transferFrom`, `requestDepositCancellation` and `processPendingDepositCancellations`: if the call succeeds from a state with `chi > 0`, the same call succeeds from the state that differs only by `chi == 0`.
  - Four of the five exits verified with states that differ only in chi. The processPendingDepositCancellations instance timed out. The overlapping rule exitsOpenAfterFullImpairment of ap_full_impairment_zeroes_value_keeps_exits_open verifies all five exits, and requestRedeem, in a separate model.
  - Rules: [full_impairment_keeps_exits_open](https://prover.certora.com/output/7508195/7d6896f85fb04a73ab9b5652bc2bc15b) (timed out)

### Conversions and donations

Conversions round down and are monotone, and donations move no price, fill or payout.

- **`ap_conversions_round_down_and_monotone`: Verified** (against the rate-accumulator model)
  - Claim: convertToAssets and convertToShares round down by less than one unit, are monotone in their input, and round trips never return more than the input.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms. Rounding and round trips assume nowChi() > 0; at nowChi() == 0 convertToShares reverts.
  - Rules: [convertToAssetsRoundsDown](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [convertToSharesRoundsDown](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [convertToAssetsMonotone](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [convertToSharesMonotone](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [assetsSharesAssetsRoundTrip](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified), [sharesAssetsSharesRoundTrip](https://prover.certora.com/output/7508195/7086996c948e424fbfddc2e0138d1bcf) (verified)
- **`ap_donations_cannot_manipulate_prices_or_claims`: Verified** (against the rate-accumulator model)
  - Claim: Donating assets or savings shares to the vault changes no price, conversion, claimable or deposit fill; per filled volume, redeem and cancellation payouts are unchanged and the donation is credited to no one.
  - Verified against its own model: ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault whose price is constant within a block, and _rpow replaced by axioms.
  - Rules: [donationDoesNotMovePrices](https://prover.certora.com/output/7508195/e0a3bade065d4929b2bb10dee3cd38a1) (verified), [donationDoesNotChangeDepositFills](https://prover.certora.com/output/7508195/e0a3bade065d4929b2bb10dee3cd38a1) (verified), [donationDoesNotChangePayouts](https://prover.certora.com/output/7508195/e0a3bade065d4929b2bb10dee3cd38a1) (verified)

### Fill economics

A round trip creates no value, a redeem fill burns exactly the filled shares, and splitting a fill never pays more.

- **P-12 `deposit_redeem_round_trip_creates_no_value`: Not proven** · claim [P-12](../../threat_model.md#L155)
  - Claim: Start: user U has no pending request and no claimable assets. In one block: U `requestDeposit(a)`; operator `processPendingDeposits`; U `requestRedeem` of the shares just minted to U; operator `processPendingRedeems`. Then U's asset balance plus claimable assets is at most U's asset balance at the start.
  - Both payout-route cases timed out after two reformulations (drip-state normalization, then a payout-route case split with a nonlinear solver strategy). Earlier counterexamples started from unreachable states.
  - Rules: [deposit_redeem_round_trip_creates_no_value_direct](https://prover.certora.com/output/7508195/4b33f727cbe94fb4a8753de0ff907946) (timed out), [deposit_redeem_round_trip_creates_no_value_claimable](https://prover.certora.com/output/7508195/4b33f727cbe94fb4a8753de0ff907946) (timed out)
- **P-19 `redeem_fill_burns_exactly_filled_shares`: Verified** (against the linked model) · claim [P-19](../../threat_model.md#L162)
  - Claim: In `processPendingRedeems`, the decrease of `totalSupply` equals the decrease of `pendingRedeemShares`. So no fee is taken at fill time, and a fee change after the request does not touch it.
  - Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered.
  - Rules: [redeem_fill_burns_exactly_filled_shares](https://prover.certora.com/output/7508195/1e6a90a1d2bc40b493145226f1fae3ca) (verified)
- **P-21 `split_deposit_fill_never_mints_more`: Not proven** · claim [P-21](../../threat_model.md#L164)
  - Claim: From the same state and block: if one `processPendingDeposits` call fills `x` savings shares of the head request, and instead two calls fill `x1` then `x2` with `x1 + x2 = x`, the two calls mint the owner no more vault shares in total than the one call.
  - The comparison timed out after two reformulations (nonlinear composition of floor divisions); the hosted timeout service was unavailable. The rule compares only the mints attributable to fills of the head entry, within the loop bound.
  - Rules: [split_deposit_fill_never_mints_more](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (timed out)
- **P-22 `split_redeem_fill_never_pays_more`: Not proven** · claim [P-22](../../threat_model.md#L165)
  - Claim: From the same state and block: if one `processPendingRedeems` call burns `x` shares of the head request, and instead two calls burn `x1` then `x2` with `x1 + x2 = x`, the two calls pay the owner no more assets (direct plus claimable) in total than the one call.
  - Both payout-route cases timed out, including with a nonlinear solver strategy (superadditivity of three nested floor divisions with two symbolic prices). The hosted timeout service was unavailable.
  - Rules: [split_redeem_fill_never_pays_more_direct](https://prover.certora.com/output/7508195/bb9f8897321c49e89ad9d90fe131f70b) (timed out), [split_redeem_fill_never_pays_more_claimable](https://prover.certora.com/output/7508195/bb9f8897321c49e89ad9d90fe131f70b) (timed out)

### Loss allocation around impairment

Who bears a loss when fills, pause and impair are ordered differently in one block.

- **P-20 `queued_redeemer_bears_impairment_like_holder`: Verified** (against the linked model) · claim [P-20](../../threat_model.md#L163)
  - Claim: Start: not paused, `redeemFeeRate == 0`, enough liquidity, holder R with `s` shares, all steps in one block. Run A: R `requestRedeem(s)`; `pause`; `impair(L)`; `unpause`; `processPendingRedeems`. Run B: `pause`; `impair(L)`; `unpause`; R `requestRedeem(s)`; `processPendingRedeems`. R's proceeds (direct plus claimable) are equal in both runs.
  - Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered. Verified against the linked models of the savings vault (SparkVault v1.0.1 copy), USDC and the compounding summary. The job's separate non-vacuity check did not finish before the job time limit; the same rule text passed that check in an earlier job.
  - Rules: [queued_redeemer_bears_impairment_like_holder](https://prover.certora.com/output/7508195/9215c2659b824a36921ee4d0de630ff4) (verified)
- **P-36 `self_funded_exit_does_not_shift_impairment`: Not proven** · claim [P-36](../../threat_model.md#L179)
  - Claim: Start: not paused; free backing ≤ 0; holder M is `REGISTERED`, holds no role, and has balance ≥ `r` ≥ `minRedeem`; H is another holder that takes no action; operator, pauser and loss manager are distinct honest callers; all steps in one block; `L` is admissible in both runs. Run A: M `requestRedeem(r)`; `pause`; `impair(L)`. Run B: M `requestRedeem(r)`; M `requestDeposit(a)`; operator `processPendingRedeems`; `pause`; `impair(L)`. H's asset value `convertToAssets(balanceOf(H))` after B is at least H's asset value after A, minus the T-5 bound.
  - Open. The rule is violated, but every counterexample starts from a state that contradicts a proven invariant or the model. In the last one, pendingCancelledDepositSavingsShares = 1 while the cancellation queue is empty, which pending_cancellation_total_matches_queue and cancellation_units_only_in_pending_range rule out. With that total corrected, the holder loses 1 asset unit, inside the T-5 bound. The known issue SPK-01 is therefore argued from the code but not shown by this rule.
  - Rules: [self_funded_exit_does_not_shift_impairment](https://prover.certora.com/output/7508195/21488b822b6d4623a88591ec31528111) (violated)
- **P-37 `deposit_filled_before_impair_bears_no_prior_loss`: Violated** · claim [P-37](../../threat_model.md#L180)
  - Claim: Start: not paused; a non-cancelled deposit request of `REGISTERED` owner E is at the head; capacity is free; `L` is admissible in both runs. Run A: `processPendingDeposits`; `pause`; `impair(L)`. Run B: `pause`; `impair(L)`; `unpause`; `processPendingDeposits` with the same arguments. E's share value at the end of A is at least E's share value at the end of B, minus the T-2 and T-5 bounds.
  - Known issue L-17: a deposit filled before pause and impair absorbs part of the loss. See the finding.
  - Rules: [deposit_filled_before_impair_bears_no_prior_loss](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (violated)

### Queue liveness

The operator can always advance each queue, owners can always cancel, and a role-free account cannot block processing.

- **P-23 `deposit_processing_makes_progress`: Verified** (against the linked model) · claim [P-23](../../threat_model.md#L166)
  - Claim: `processPendingDeposits(m, n)` by `OPERATOR_ROLE` does not revert, and raises `processedDepositCount` or lowers the head entry's unfilled shares, when: not paused; `m ≥ 1`; `n ≥ 1`; a pending entry exists; every non-cancelled entry among the first `n` pending entries has a `REGISTERED` owner; `nowChi() > 0`; `savings.convertToShares(convertToAssets(availableCapacity())) ≥ 1`; `drip()` does not revert; A-16 holds.
  - Holds for processor calls within the optimistic loop bound (loop_iter 3: up to four loop bodies per call); longer queue scans are not covered. Verified against the linked models of the savings vault (SparkVault v1.0.1 copy), USDC and the compounding summary. Adds deployment facts as premises: block.timestamp below 2^64 and a healthy savings vault (chi at least RAY, vsr in range).
  - Rules: [deposit_processing_makes_progress](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (verified)
- **P-24 `redeem_processing_makes_progress`: Not proven** · claim [P-24](../../threat_model.md#L167)
  - Claim: `processPendingRedeems(m, n)` by `OPERATOR_ROLE` does not revert, and raises `processedRedeemCount` or lowers the head entry's unfilled shares, when: not paused; `m ≥ 1`; `n ≥ 1`; a pending entry exists; `nowChi() > 0`; `convertToShares(availableLiquidAssets()) ≥ 1`; `drip()` does not revert; A-16 holds. This holds when the asset transfer to the head owner reverts, when the head has zero net shares (fee-only entry), and when a fill rounds to zero savings shares.
  - No verdict: the main rule ended in an error at the job time limit and the three case rules (blocked owner, fee-only head, zero savings fill) timed out. Every earlier counterexample started from an unreachable state.
  - Rules: [redeem_processing_makes_progress](https://prover.certora.com/output/7508195/060bf125eb0f441981405a5043fcb880) (no verdict: job time limit), [redeem_processing_makes_progress_blocked_owner](https://prover.certora.com/output/7508195/060bf125eb0f441981405a5043fcb880) (timed out), [redeem_processing_makes_progress_fee_only_head](https://prover.certora.com/output/7508195/060bf125eb0f441981405a5043fcb880) (timed out), [redeem_processing_makes_progress_zero_savings_fill](https://prover.certora.com/output/7508195/060bf125eb0f441981405a5043fcb880) (timed out)
- **P-25 `cancellation_processing_makes_progress`: Partial** (against the linked model) · claim [P-25](../../threat_model.md#L168)
  - Claim: `processPendingDepositCancellations(m, n)` by `OPERATOR_ROLE` does not revert, and raises `processedDepositCancellationCount` or lowers the head entry's unfilled shares, when: `m ≥ 1`; `n ≥ 1`; a pending entry exists; `savings.maxRedeem(vault) ≥ 1`; `drip()` does not revert. This holds paused or not, for every `chi` including zero, and when the asset transfer to the head owner reverts.
  - Verified for maxRequests == 1 and every maxSavingsShares >= 1, paused or not, any chi including zero, any head owner status and a blocked receiver, with the savings vault dripped at the processing timestamp and block.timestamp below 2^64. The rule for every maxRequests >= 1 timed out three times; the hosted timeout service was unavailable. Verified against the linked models of the savings vault (SparkVault v1.0.1 copy), USDC and the compounding summary.
  - Rules: [eligible_cancellation_processing_advances](https://prover.certora.com/output/7508195/462b98f25b6143b2a57d05544ee2025b) (timed out), [one_cancellation_after_sleeve_accrual](https://prover.certora.com/output/7508195/5f146f43a16e4dd1b63212a87e507c0f) (verified)
- **P-27 `unprivileged_call_cannot_block_processing`: Not proven** · claim [P-27](../../threat_model.md#L170)
  - Claim: For each of the three `process*` functions: if the call with given arguments succeeds from a state with `nowChi() > 0`, it also succeeds, in the same block, after any single call made by an account that holds no role. A-16 holds.
  - Deposits: the literal rule fails only when a role-free owner's full cancellation or redeem lets processing reach an entry whose owner is not REGISTERED, which is documented behaviour (design.md D-4) that the claim scopes out. With that condition excluded, all 12 role-free calls verified. Cancellation and redeem processors: no verdict, every instance hit the job time limit, also with four methods per job. Every role-gated entry point reverts for a caller with no role (19 methods verified). upgradeToAndCall is not covered. The relational rules assume declared account-status values (supported by a separate verified rule) and are bounded to loop_iter 3.
  - Rules: [unprivileged_call_cannot_block_deposit_processing](https://prover.certora.com/output/7508195/c0e354b92ef34ef5b8b21f2e8fb8c631) (violated), [unprivileged_call_cannot_block_deposit_processing_without_d4](https://prover.certora.com/output/7508195/c0e354b92ef34ef5b8b21f2e8fb8c631) (verified), [unprivileged_call_cannot_block_cancellation_processing](https://prover.certora.com/output/7508195/3c13d20596ef46558498d07d5ed68d79) (no verdict: job time limit), [unprivileged_call_cannot_block_redeem_processing](https://prover.certora.com/output/7508195/f3156678c9e54b62901d7bfcc92c4922) (no verdict: job time limit), [role_free_caller_cannot_run_gated_entry_points](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (verified)
- **P-28 `registered_owner_can_always_cancel_own_deposit`: Verified** (against the linked model) · claim [P-28](../../threat_model.md#L171)
  - Claim: `requestDepositCancellation(id, s)` does not revert when: the caller owns pending deposit request `id`; the caller is `REGISTERED`; the request has `u > 0` unfilled savings shares; and `s == u`, or `minDepositCancellation ≤ s < u`; queue length and pending sums do not overflow. This holds paused or not, and for every `chi` including zero.
  - Rules: [eligible_registered_owner_can_cancel](https://prover.certora.com/output/7508195/5f146f43a16e4dd1b63212a87e507c0f) (verified)
- **P-29 `operator_can_unblock_deposit_queue`: Verified** (against the linked model) · claim [P-29](../../threat_model.md#L172)
  - Claim: Start: not paused; the head deposit request has nonzero shares and an owner that is not `REGISTERED`. Step 1: an operator cancels the head in full. Step 2: an operator calls `processPendingDeposits(0, 1)`. Step 2 does not revert when `drip()` does not revert and A-16 holds, and `processedDepositCount` rises by one.
  - Verified against the linked models of the savings vault (SparkVault v1.0.1 copy), USDC and the compounding summary. The two operator steps may run in the same block or later blocks; maxRequests is 1, so the loop bound does not cut the call.
  - Rules: [operator_can_unblock_deposit_queue](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (verified)

### Request creation

Every new queue entry carries nonzero shares.

- **P-39 `new_requests_have_nonzero_shares`: Violated** · claim [P-39](../../threat_model.md#L182)
  - Claim: Every entry appended by `requestDeposit`, `requestDepositCancellation` or `requestRedeem` has nonzero shares.
  - Cancellations verified. Deposits and redeems violated: known issue C10 (zero-share requests). The older rule new_requests_have_nonzero_shares is superseded and not counted: its counterexamples start from states the setters exclude (a zero minimum, or the vault as caller).
  - Rules: [new_requests_have_nonzero_shares_initialized](https://prover.certora.com/output/7508195/f57dd58aba884a73bc6dc9c33f05712c) (violated), [new_requests_have_nonzero_shares](https://prover.certora.com/output/7508195/a75b3a67766b48ff9812386523e45fd3) (violated)

### Roles

Role membership changes only through the admin or self-renunciation, and the operator and unpauser roles are never emptied.

- **P-32 `role_membership_changes_only_by_admin_or_self`: Verified** (against the linked model) · claim [P-32](../../threat_model.md#L175)
  - Claim: After initialization, an account's membership in any role changes only when the caller holds `DEFAULT_ADMIN_ROLE`, or when the account itself renounces its own role.
  - Rules: [membership_change_requires_admin](https://prover.certora.com/output/7508195/08cf5d6b94e9474e8b1fed1eee3cff8a) (verified), [renunciation_changes_only_own_role](https://prover.certora.com/output/7508195/08cf5d6b94e9474e8b1fed1eee3cff8a) (verified)
- **P-40 `partially_trusted_roles_never_left_empty`: Violated** · claim [P-40](../../threat_model.md#L183)
  - Claim: For `OPERATOR_ROLE` and `UNPAUSER_ROLE`: no call by an account without `DEFAULT_ADMIN_ROLE` lowers the role's member count from at least one to zero.
  - Violated only by renounceRole: the last member of OPERATOR_ROLE or UNPAUSER_ROLE can renounce, and no last-member check exists. Documented; see the finding.
  - Rules: [critical_role_remains_staffed](https://prover.certora.com/output/7508195/08cf5d6b94e9474e8b1fed1eee3cff8a) (violated)

### Allowances and permit

transferFrom needs an allowance, and permit binds the signed terms and the owner's nonce.

- **P-34 `eoa_permit_binds_signed_terms`: Violated** · claim [P-34](../../threat_model.md#L177)
  - Claim: From the same state, two successful signature-bytes `permit` calls for the same owner without code and the same signature bytes have the same spender, value and deadline. A successful `permit` raises the owner's nonce by exactly one.
  - Signed terms are bound (verified). The nonce rules fail only at nonces[owner] = 2^256 - 1, where the unchecked increment wraps to 0; both overloads are verified to set the nonce to its uint256 successor. Reaching that nonce takes 2^256 - 1 earlier permits by the same owner, so the failure is not reachable and is not a finding.
  - Rules: [signature_bytes_nonce_matches_uint256_successor](https://prover.certora.com/output/7508195/7af16caed8ea4a308f432a98864fafa3) (verified), [signature_fields_nonce_matches_uint256_successor](https://prover.certora.com/output/7508195/7af16caed8ea4a308f432a98864fafa3) (verified), [signature_bytes_bind_all_terms](https://prover.certora.com/output/7508195/3ab82f2bc8864721bd907d743433c024) (verified), [signature_bytes_consume_one_nonce](https://prover.certora.com/output/7508195/3ab82f2bc8864721bd907d743433c024) (violated), [signature_fields_consume_one_nonce](https://prover.certora.com/output/7508195/3ab82f2bc8864721bd907d743433c024) (violated)
- **P-35 `contract_owner_permit_requires_magic_value`: Partial** (against the linked model) · claim [P-35](../../threat_model.md#L178)
  - Claim: For an owner with code, `permit` succeeds only if the owner's `isValidSignature` static call succeeds and returns at least 32 bytes that decode to the ERC-1271 magic value.
  - One symbolic contract signer covers every response of a single isValidSignature call (failure, short data, wrong word). Behaviour that depends on the identity of other contract owners is not covered.
  - Rules: [wallet_must_authorize_signature_bytes](https://prover.certora.com/output/7508195/3ab82f2bc8864721bd907d743433c024) (verified), [wallet_must_authorize_signature_fields](https://prover.certora.com/output/7508195/3ab82f2bc8864721bd907d743433c024) (verified)
- **P-38 `transfer_from_requires_allowance_for_any_amount`: Violated** · claim [P-38](../../threat_model.md#L181)
  - Claim: `transferFrom(from, to, amount)` reverts when the caller is not `from` and `allowance[from][caller]` is zero, for every amount including zero and for every `from` including `address(0)`.
  - Violated at amount 0: known issue SPK-02. See the finding.
  - Rules: [delegated_transfer_requires_positive_allowance](https://prover.certora.com/output/7508195/a009b58ef0fb4dbb817c79d6d36d0aac) (violated)

## Models of external contracts

A verified result holds against the model named with it. Two models are used.

- **Linked model** (every property except `ap_*`): the vault runs against a copy of spUSDC, a USDC model and a summary of `_rpow`.
- **Rate-accumulator model** (`ap_*` only): ghost ERC20 balances with deterministic SafeERC20 summaries, a deterministic savings vault, and axioms for `_rpow`.

### Savings vault (spUSDC) copy

- Source: sparkdotfi/spark-vaults-v2 v1.0.1, commit 0a686ba2fcf874bc1542171a323779ba73ac2dc5, src/SparkVault.sol, copied into certora/harnesses/SavingsVaultHarness.sol (drip, nowChi, convert functions, maxRedeem, maxWithdraw, deposit, redeem, transfer).
- Justified: vsr is in [RAY, MAX_VSR], chi >= RAY and rho <= block.timestamp. SparkVault v1.0.1 sets these at initialization and its setter enforces the bounds (design.md A-5).
- Justified: totalSupply * nowChi() fits in uint256 and the share supply is at most 2^128. design.md A-13 and A-16.
- Justified: No callbacks into the vault. design.md A-14; SparkVault has no hooks.
- Justified: balanceOf(vault) <= totalSupply. SparkVault mints with a checked totalSupply addition.
- Rests on it: every verified or partial property outside `ap_*` (listed in verification-results.json).

### USDC model

- Source: certora/harnesses/AssetHarness.sol, written from the USDC interface and design.md A-8 to A-10; the FiatToken code was not read.
- Justified: Transfers move the exact amount, with no fee, rebasing or callback, and revert for address(0) or for one chosen blocked receiver that is never the vault or the savings vault. design.md A-8, A-9 and A-10.
- Justified: Balances sum to at most totalSupply, and totalSupply is at most 2^128. ERC-20 ledger and design.md A-16.
- Not justified: A token-wide pause, or more than one blacklisted receiver, is not modelled. Out of scope per threat_model.md L-09. A token-wide USDC pause would stop every payout; no result here covers it.
- Rests on it: every verified or partial property outside `ap_*` (listed in verification-results.json).

### Compounding summary of _rpow (linked setup)

- Source: certora/specs/scene.spec compoundAtRay, replacing _rpow in the vault and in the savings vault copy (src/SparkPrimeVault.sol:1099).
- Justified: _rpow is deterministic, equals RAY at exponent 0 and is monotone for a base of at least RAY. Matches the real routine on non-reverting inputs; the rate model's rules check exponents 0 and 1 on the real code.
- Justified: The real routine's overflow reverts are dropped. The progress rules carry a premise that drip() does not revert on the same arguments, or start from a state already dripped in the block, so no dropped revert can make them pass.
- Not justified: The rules for unprivileged_call_cannot_block_processing, split_deposit_fill_never_mints_more and deposit_filled_before_impair_bears_no_prior_loss call drip() without that premise, so an _rpow overflow revert is not modelled there. Not argued by the run.
- Not justified: The exact rounding of the assembly exponentiation is not checked.
- Rests on it: every verified or partial property outside `ap_*` (listed in verification-results.json).

### Contract signature validator

- Source: certora/harnesses/SignatureWalletHarness.sol, from the ERC-1271 call made by SparkPrimeVault._isValidSignature.
- Justified: One read-only contract signer can return any success flag, return length and first word. The vault checks only call success, return length and the decoded magic value.
- Rests on it: `contract_owner_permit_requires_magic_value`.

### Ghost ERC20 tokens with deterministic SafeERC20 summaries (rate accumulator model)

- Source: certora/specs/summaries/custom_summaries.spec and certora/specs/rate-accumulator/common.spec; interface and documentation only.
- Justified: Transfers move exactly the amount and fail only on insufficient balance or allowance. design.md A-9.
- Justified: Blocklists (A-10), the SafeERC20 failure for a token without code, and the revert on a transfer to address(0) are not modelled. No liveness rule of this model moves tokens; one-run safety rules lose only revert paths, which write nothing; two-run rules see the same token state and receiver in both runs.
- Justified: Fee-on-transfer, rebasing, hooks and re-entrancy are excluded. design.md A-9 and A-14.
- Rests on it: every `ap_*` property.

### Deterministic savings vault (rate accumulator model)

- Source: certora/specs/rate-accumulator/savings_model.spec; interface and documentation only.
- Justified: The savings price is constant within a block; deposit pulls assets and credits shares; redeem reverts deterministically or when the holder lacks shares. design.md A-12.
- Justified: Fees, allowance checks for a non-owner redeem, price moves inside a transaction and re-entrancy are excluded. SparkVault v1.0.1 has no fees and is only called by the vault for itself; A-14 excludes callbacks.
- Rests on it: every `ap_*` property.

### _rpow axioms (rate accumulator model)

- Source: certora/specs/rate-accumulator/rpow_model.spec, from src/SparkPrimeVault.sol:1099.
- Justified: A1 (exponent 0 gives RAY) and A3 (exponent 1 gives the base). Checked on the real _rpow by rpowExponentZero and rpowExponentOne.
- Justified: A2 (base RAY gives RAY), A4 (base >= RAY gives >= RAY), A5 (monotone in the exponent), A6 (monotone in the base). Argued from the code at each axiom; not checked by the prover. nowChiMonotoneInTime and holderValueNeverFallsOverTime rest on A5; accrualNeverLowersChi, impairDripStepNeverLowersChi and accrualCastIsLossless on A4; nowChiMonotoneInRate on A6; initializeSetsZeroYieldRate on A2.
- Justified: The summary reverts where the real code succeeds for a growth factor in [2^255/RAY, 2^256/RAY) with a small chi. That needs more than about 75 years at MAX_VSR without a drip; only success paths are lost.
- Rests on it: every `ap_*` property.

## Narrower proofs and assumptions

- **Loop bound.** Queue processors are checked for calls of up to four loop bodies (loop bound 3). This applies to every verified result that calls a processor.
- **`upgradeToAndCall`** is removed from the setup. Parametric rules do not cover it. No rule checks that a role-free caller cannot upgrade; `_authorizeUpgrade` requires `DEFAULT_ADMIN_ROLE` (src/SparkPrimeVault.sol:209).
- **Proxy.** The checks run on the implementation with symbolic storage. Deployment through the ERC1967 proxy and atomic initialization are not established.
- **Account status.** Queue rules assume each owner's status byte is a declared value. A separate rule proves that a readable status stays readable after every method (`account_status_stays_readable`, 29 methods). The P-27 relational rules still state this as a quantified premise.
- **Deployment facts used as premises:** `block.timestamp` below 2^64 (`rho` is a uint64) and a healthy savings vault (`chi` at least RAY, `vsr` in range, no overflow, design.md A-5, A-13, A-16).
- **Parts left out of a claim:**
  - P-25 `cancellation_processing_makes_progress`: verified only for maxRequests == 1, with the savings vault dripped at the processing timestamp.
  - P-27 `unprivileged_call_cannot_block_processing`: the deposit result excludes the documented D-4 case; the other two processors have no verdict.
  - P-21 `split_deposit_fill_never_mints_more`: compares only the mints for fills of the head entry (no verdict anyway).
  - `owner_status_never_blocks_or_changes_payout`: covers only an owner whose entry is in the queue being processed (no verdict anyway).
  - `freeze_and_unfreeze_preserve_claim_and_balance`: credits between unfreeze and claim come from one processor call.
  - `each_fill_paid_once_and_consumes_savings_shares_once`: per-fill clauses proven on one-entry calls; the step to the k-th fill of a longer call is an argument, not a proof.
  - `direct_route_used_when_owner_can_receive`: proven on one-entry calls, as above.
  - `zero_asset_fill_neither_reverts_nor_credits`: one-entry calls; the redeem case assumes nowChi() > 0, so the documented chi == 0 revert (D-8) is not covered.
  - `ap_full_impairment_zeroes_value_keeps_exits_open`: processPendingRedeems is left out of the exit comparison (documented Q-3).
  - P-35 `contract_owner_permit_requires_magic_value`: one representative contract signer.
  - P-18 `same_block_price_moves_only_by_impair`: initialized storage only; first initialization is not covered.

## Overlapping properties

The `ap_*` properties overlap four user claims. No two properties state the same thing, so all are kept and none is dropped.

- `ap_accumulator_changes_only_by_accrual_or_impair` and P-18 `same_block_price_moves_only_by_impair`: The rate-accumulator property states more (writers of chi, rho and vsr, accrual monotonicity, the uint192 cast). Its rule sameBlockNowChiOnlyImpair states the same-block clause, verified in the rate accumulator model; the P-18 statement keeps its own rules.
- `ap_full_impairment_zeroes_value_keeps_exits_open` and P-30 `full_impairment_keeps_exits_open`: The rate-accumulator property also covers the views and drip at chi == 0 and adds requestRedeem; exitsOpenAfterFullImpairment covers P-30's five exits in the rate accumulator model, where P-30's own rule timed out on one exit.
- `ap_asset_views_consistent_and_side_effect_free` and P-01 `total_supply_equals_sum_of_balances`: totalSupplyIsSumOfBalances is a helper invariant of the view property; the properties state different things.
- `ap_initialization_yields_zero_rate` and P-09 `rate_state_is_sane`: vsrAndBoundsSane is a subset of P-09 (no fee bounds); the rate-accumulator property adds initialize and setVSRBounds.

## Method difficulty, property sources, resolver

- Method difficulty: the sanity job over 105 method instances took 24.4 s in total. No method is hard. No summary was added.
- Property sources: the hosted generator did not run (401). No claim was refined with generator output.
- Timeout Resolver: not available (401). No resolver hooks.

## Changes since the previous report

- **For the 40 threat-model claims:** before, 4 verified, 4 violated, 21 partial, 9 not proven, 2 skipped. Now, 10 verified, 5 violated, 18 partial, 7 not proven, 0 skipped.
- **Now verified:** P-11, P-14, P-19 (all within the loop bound), P-20, P-23 and P-29. P-25 is verified for one entry per call.
- **Withdrawn:** the earlier violations of P-12, P-20, P-21, P-23, P-24, P-25 and P-29 came from unreachable start states, such as timestamps above 2^64, `vsr` below RAY, undeclared status bytes or the vault as user. The P-27 deposit failure is documented behaviour D-4, not griefing. The old P-39 rule is superseded.
- **New results:** P-37 now has a rule and shows L-17. P-36 has a rule but no reachable counterexample. P-27 moved from partial to not proven: its cancellation and redeem processors have no verdict.
- **Added:** 17 payout and claim statements and 15 rate-accumulator properties.
- **Unchanged:** the structural invariants, roles, share ledger and permit, and P-18 / P-30.
