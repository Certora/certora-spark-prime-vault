# spPRIME (`SparkPrimeVault`): threat model and property guidance

Target: `sparkdotfi/spark-prime-vault`, tag `v1.0.0-beta.2`, commit `a8f3d62`, contract `src/SparkPrimeVault.sol:SparkPrimeVault`.

Read this file with `design.md`. IDs `A-n`, `I-n`, `T-n`, `D-n` and `Q-n` refer to that file. Source tags as in `design.md`: `[NatSpec L]`, `[README L]`, `[CODE L]`, `[ASSUMPTION]`. Further sources: `[FIND]` = `SPARK_FINDINGS.md`, `[ANA]` = `AUTOPROVER_ANALYSIS.md`, `[UNM]` = `AUTOPROVER_UNMENTIONED_PROPERTIES.md`.

A previous AutoProver run on this commit gave 88 properties: 79 verified, 7 violated (all Informational), 2 partial [ANA §0]. It was strong on bookkeeping and weak on economics, liveness, multi-step sequences, loss allocation and zero or dust cases [ANA §2.3, Q.4]. It missed the only Low finding, SPK-01, although its violation F01 held the mechanism [ANA §3]. **This run must spend its budget on those gaps.**

---

## 1. Scope

**In scope**

- `SparkPrimeVault`: every external and public function, including the inherited role functions (`grantRole`, `revokeRole`, `renounceRole`).
- Its direct calls to the savings vault (`deposit`, `redeem`, `convertToAssets`, `convertToShares`, `maxRedeem`, `maxWithdraw`, `balanceOf`, `transfer`) and to the asset (`transferFrom`, `transfer`, `forceApprove`). [CODE 28-46, 505-508, 979-989]
- Revert behaviour of every in-scope function, including the zero-amount `transferFrom` path (SPK-02). [CODE 631-655]

**Out of scope**

- Off-chain systems: KYC screening, compliance sweeps, indexers, the planner, monitoring.
- Event and log content.
- Integrations: Morpho, the ALM controller, Pendle, rate oracles, cross-chain rate relays. [FIND SPK-03, SPK-04]
- Other holders of the savings vault and its shared liquidity buffer. The scene has no such actor. [FIND Appendix A, C7]
- Storage-layout compatibility across upgrades, and the behaviour of a successor implementation. [FIND Appendix A, M-04]
- Gas, key compromise, phishing, hash collisions.
- Overflow reverts that Solidity 0.8 already gives, and overflow horizons. They matter only as explicit conditions of liveness properties (§6). [FIND Appendix A, L-18]

**Prover scene:** `SparkPrimeVault`; a model of the savings vault copied from spark-vaults-v2 v1.0.1 that respects A-1 to A-7 and A-11 to A-15 [ANA §1.2]; a plain ERC-20 for the asset with one optional blocked receiver (A-8 to A-10).

## 2. Trust model

| Party | Trust level | What it may do in an adversarial rule |
|---|---|---|
| `DEFAULT_ADMIN_ROLE` | Trusted | Nothing adversarial. It follows the documented procedure. Its calls appear only as setup steps with valid inputs. |
| `LOSS_MANAGER_ROLE` | Trusted | Calls `impair` only while paused, with an amount that matches a real loss. It can be a step in a sequence. |
| `TAKER_ROLE` | Trusted | Calls `take` for allocation, any amount up to the balance. It can be a setup step ("all backing is taken"). The prover does not model the return of capital. |
| `WARDEN_ROLE` | Trusted | Sets statuses honestly. Any status assignment can be a setup step, including while a request waits. |
| `OPERATOR_ROLE` | Partially trusted [ANA §1.3] | Any order of `process*` calls, any `maxSavingsShares` / `maxShares` / `maxRequests`, any timing, any forced cancellation, any `setCapacity` up to the `uint128` maximum, any `setVSR` inside the bounds. It may `renounceRole`. It must not be able to redirect a payout or a mint, or take value outside these powers. |
| `PAUSER_ROLE`, `UNPAUSER_ROLE` | Partially trusted [ANA §1.3] | Pause and unpause at any time, or never, including just before or after any other call. May `renounceRole`. Pausing must not block cancellations, claims or transfers. |
| `REDEEM_FEE_SETTER_ROLE` | Partially trusted [ANA §1.3] | Any fee rate up to the live maximum, at any time, including just before a redeem request. May `renounceRole`. It must not be able to charge a request that is already queued. |
| Users (`NONE`, `REGISTERED`, `FROZEN`) | Untrusted | Any call their status allows, in any order, with any amount, including zero and dust. One address may be depositor, redeemer, canceller, claimant and holder at once. A user may hold several accounts and may donate assets or savings shares to the vault. |
| Savings vault | External, honest | Behaves as `design.md` §3. Never calls back (A-14). |
| Asset | External, honest ERC-20 | Exact-amount transfers (A-9). A transfer to one specific receiver may revert (A-10, models a USDC blacklist). Transfers to the vault and to the savings vault succeed. Liveness properties must hold under that revert. |
| ERC-1271 signer (an owner with code) | Untrusted, read-only | Returns success, revert or any data from the static call. [CODE 1053-1065] |

Rules for adversarial properties:

1. The attacker never holds a trusted role.
2. A counterexample in which a trusted party attacks the system is not a finding.
3. A counterexample in which a partially trusted role acts inside its documented powers is a finding only if a user loses funds over which that role has no documented power.

## 3. Assets at risk

| Party | Claim | What it can lose | How |
|---|---|---|---|
| Holders | Vault shares valued at `nowChi()` | Value | A larger share of an impairment than pro rata; a mint to others above value; a payout above value; a balance moved without consent. [README 36] |
| Queued depositors | Savings shares in a deposit request | Principal, savings yield, queue position | A mint below value beyond T-2; a request reassigned or shrunk; a fill out of order; a blocked queue; a fill at a price that absorbs a prior loss. [README 42-45] |
| Cancellers | Savings shares in a cancellation request | Principal, time | A refund to the wrong account; a blocked queue; a refund that stops after an impairment. [README 49-52] |
| Queued redeemers | Vault shares in escrow | Value, time | A payout below value beyond T-3; a second fee; shares burned without payment; a blocked queue. [README 56-59] |
| Claimants | Asset units in `claimableAssetsOf` | Principal, time | A credit below the assets received; a claim paid to another account; assets that are not there. [README 63-65] |
| The vault as a whole | Savings shares and asset tokens held | Solvency, liquidity | Value created by rounding or by a sequence; redeem fills that consume the backing of other claims (D-6); a price moved by an unprivileged call. |

## 4. Threat scenarios

Each scenario gives actor, lever, harmed party and functions. Every property class is worked through; a class with no scenario says why.

### Value conservation

- **TS-1 A sequence creates value.** Actor: any user. Lever: requests, cancellations, fills, claims and transfers that end with more value than they started with, or that lower the vault's net backing margin (§4 of `design.md`). Harmed: holders, vault solvency. Functions: all user functions and the three `process`*.
- **TS-2 Redeem fills consume the backing of other claims.** Actor: any `REGISTERED` holder, through routine processing. Lever: `availableLiquidAssets()` does not subtract the pending totals [CODE 431, 910-912]. Harmed: queued depositors and cancellers lose liquidity; remaining holders lose value if a loss follows. Documented as D-6; reported as SPK-01. [FIND SPK-01]
- **TS-3 A mint, a payout or a request reaches the wrong account.** Actor: the operator or any user. Lever: a forced cancellation [CODE 535-539], a request whose owner or shares change after creation, a payout to someone who owns no filled request. Harmed: the request owner. Functions: `requestDepositCancellation`, the three `process`*.

### Who absorbs a change in value over time

- **TS-4 A claim that an impairment cannot reach.** Actor: a `REGISTERED` holder who knows of an off-chain loss before the pause. Lever: vault shares are written down by `impair`; savings-share claims and claimables are not (D-10). A holder who turns her shares into assets, or into a savings-share claim, before `impair` leaves her part of the loss to the others. Harmed: remaining holders. Functions: `requestRedeem`, `requestDeposit`, `processPendingRedeems`, `pause`, `impair`.
- **TS-5 A deposit filled between a loss and its realization.** Actor: the operator (timing). Lever: deposits processed after an off-chain loss and before `pause` + `impair`. Harmed: the queued depositor, who becomes a holder at the pre-loss `chi` and absorbs part of a loss that predates her fill. [FIND Appendix A, L-17]
- **TS-6 Queueing a redeem escapes the write-down.** Actor: a holder. Lever: shares moved into redeem escrow before `impair`. Harmed: other holders, if escrowed shares bear less of the loss than held shares. Functions: `requestRedeem`, `impair`, `processPendingRedeems`.

### What going first is worth

- **TS-7 Self-funded exit before** `pause` **and** `impair`**.** Actor: one `REGISTERED` address that is holder, redeemer and depositor. Lever: her own fresh deposit raises `maxWithdraw`, so the operator's next redeem run pays her at the pre-loss `chi`. She keeps a savings-share claim that `impair` cannot reduce and that she can cancel while paused [CODE 374-411, 520-559]. Harmed: remaining holders. This is SPK-01. [FIND SPK-01]
- **TS-8 Queue jumping across calls.** Actor: any user or the operator. Lever: a head that moves back, a request topped up after creation, a later request filled before an earlier one. Harmed: earlier requesters. The previous run proved FIFO only inside one call [ANA §7 item 4].

### Rounding

- **TS-9 Splitting gains rounding.** Actor: the operator (small budgets) or a user (several small requests). Lever: each fill rounds down twice (T-2, T-3); the fee rounds up (T-4). If the sum of the parts could exceed the whole, value would leak. Harmed: holders, vault. Functions: `processPendingDeposits`, `processPendingRedeems`, `requestRedeem`. [FIND Appendix A, L-07]
- Per-fill bounds are already verified [UNM: `deposit_fill_does_not_overpay`, `redeem_fill_does_not_overpay`]. No new per-fill scenario.

### Empty state and first participant

- **TS-10 A request with zero shares.** Actor: a `REGISTERED` user (self-harm), with a small `minDeposit` or `minRedeem`. Lever: a deposit of at least `minDeposit` can receive zero savings shares [CODE 508-510]; a one-share redeem can lose everything to the fee [CODE 575-581]. The zero-share deposit entry looks cancelled and cannot be cancelled (Q-10). Harmed: the requester. [FIND Appendix A, C10]
- **TS-11 The state** `chi == 0` **after a full impairment.** Actor: none (honest loss manager). Lever: `convertToShares` reverts (D-8). Harmed: queued depositors, cancellers and claimants, if their exits also stop. Functions: `requestDepositCancellation`, `processPendingDepositCancellations`, `claim`, `transfer`.
- `totalSupply == 0` and donations: the price never reads a balance or the supply, and `impair` reverts at zero supply. The previous run verified donation immunity over five paths [ANA §6]. No new scenario.

### What must not be blocked, and who can block it

- **TS-12 A blocked receiver at the head of a queue.** Actor: a user whose asset transfers revert. Lever: the direct payout reverts. Harmed: every request behind her, if the fallback does not apply. The previous run assumed the fallback redeem succeeds [ANA Q.2 item 11]. [FIND Appendix A, L-09]
- **TS-13 An unprivileged call makes processing revert.** Actor: any user without a role. Lever: a request, cancellation, transfer or claim placed just before the operator's call. Harmed: every request in that queue. A non-`REGISTERED` head needs a warden action and is D-4, not this scenario.
- **TS-14 Processing succeeds but nothing moves.** Actor: the operator or nobody. Lever: a call with a positive budget and liquidity that returns without filling or advancing. Harmed: every queued claimant. The previous run stated no progress lower bound [ANA §7 item 3].
- **TS-15 A depositor cannot leave.** Actor: the pauser, the state after an impairment, or a blocked head. Lever: a pause, `chi == 0`, a non-`REGISTERED` head (D-4). Harmed: queued depositors. Functions: `requestDepositCancellation`, `processPendingDepositCancellations`, `processPendingDeposits`. [README 82]

### Who the attacker may be

- **TS-16 A role is gained or removed by someone who is not the admin.** Actor: an unprivileged caller or a partially trusted role. Lever: the inherited role functions. Harmed: everyone; all exits are operator-gated, and with no unpauser the vault stays paused. [FIND Appendix A, M-02]
- **TS-17 A transfer or allowance without consent.** Actor: any caller. Lever: a zero-amount `transferFrom` from any non-`FROZEN` address including `address(0)` [CODE 640-651]; a permit signature reused for other terms; a contract owner's ERC-1271 check skipped. Harmed: accounts named as `from`; permit signers. [FIND SPK-02] [FIND Appendix A, L-12]
- Unprivileged versus partially trusted: TS-1, TS-4, TS-7, TS-9, TS-10, TS-13 and TS-17 need no role. TS-3, TS-5 and TS-16 involve a partially trusted role.

### Staleness

- **TS-18 The price moves inside a block, or a rate change is back-dated.** Actor: any caller of the permissionless `drip`, or the operator through `setVSR`. Lever: a stored `chi` that differs from `nowChi()`, or a `setVSR` that does not drip first. Harmed: holders, or the party on the other side of a fill. Functions: `drip`, `setVSR`, every function that prices.
- The main staleness risk is economic: the administered `chi` stays at its pre-loss value until `impair` (TS-4, TS-5, TS-7) [ANA §4.5]. All external reads are in the same transaction, so cross-contract staleness does not apply. The prover cannot see the real loss; it models the loss as the amount `L` passed to `impair`.

### Re-entrancy

- No scenario. The only callees are the savings vault and the asset, both trusted not to call back (A-14). The ERC-1271 call is static. This is a named trust assumption, not a proof. [FIND Appendix A, L-11]

### Fees

- **TS-19 A fee charged twice or changed after the request.** Actor: the fee setter, or a defect. Lever: a burn at fill time beyond the filled shares. Harmed: queued redeemers. Functions: `setRedeemFeeRate`, `processPendingRedeems`. The fee formula at request time is already verified [UNM: `redeem_request_fee_accounting`]. [FIND Appendix A, L-04]

### Lifecycle

- Pause, unpause, impair and `chi == 0` are covered by TS-4, TS-5, TS-6, TS-11 and TS-15. The pause gates themselves are already verified [UNM: `pause_blocks_deposits_and_redemptions`, `pause_keeps_exits_and_transfers_open`].

### Two roles, one address

- Depositor = redeemer: TS-7.
- **TS-20 Sender equals receiver.** Actor: any user. Lever: `transfer` or `transferFrom` with `from == to`. Harmed: the vault, if a balance could grow from nothing. The previous run checked transfers only for distinct accounts [UNM: `transfer_moves_exact_amount`].
- Owner = operator: the operator can already cancel any request (D-13). Owning a request adds no power. Covered by P-15.
- The vault as owner or receiver: transfers to the vault revert and its status is always `NONE`, both already verified [UNM]. The savings vault as owner: spark-vaults-v2 never calls `requestDeposit` [ANA §4.2]. The vault as savings TAKER: `requestDeposit` reverts by A-7; a deployment check, not a contract property. No new property.

## 5. Prioritized property list

40 properties: 9 `RE-CHECK`, 26 `NEW` (65%), 5 `KNOWN-VIOLATION`.

- `sort`: `invariant`, `safety_property` or `attack_vector`.
- `priority`: P1 protects user funds or would have caught a real finding; P2 liveness or fairness; P3 hygiene.
- `status`: `NEW`; `RE-CHECK` (verified by the previous run, kept because other properties depend on it); `KNOWN-VIOLATION` (expected to fail; tests whether the tool catches a known issue; still written in the good direction).
- "Free backing" and "net backing margin" are defined in `design.md` §4.

| ID | title | sort | component | statement | harmed if false | class | priority | status | refs |
|---|---|---|---|---|---|---|---|---|---|
| P-01 | total_supply_equals_sum_of_balances | invariant | ERC-20 | `totalSupply` equals the sum of `balanceOf` over all accounts. | Holders, solvency | conservation | P1 | RE-CHECK | I-1; base for P-10, P-13, P-33 |
| P-02 | vault_balance_equals_pending_redeem_shares | invariant | redeem queue | `balanceOf[vault]` equals `pendingRedeemShares`. | Queued redeemers | conservation | P1 | RE-CHECK | I-2; base for P-19, P-24 |
| P-03 | pending_deposit_total_matches_queue | invariant | deposit queue | `pendingDepositSavingsShares` equals the sum of unfilled shares of deposit entries at index ≥ `processedDepositCount`. | Queued depositors | conservation | P1 | RE-CHECK | I-3; base for P-10, P-11, P-23 |
| P-04 | pending_cancellation_total_matches_queue | invariant | cancellation queue | `pendingCancelledDepositSavingsShares` equals the sum of unfilled shares of cancellation entries at index ≥ `processedDepositCancellationCount`. | Cancellers | conservation | P1 | RE-CHECK | I-4; base for P-10, P-11, P-25 |
| P-05 | pending_redeem_total_matches_queue | invariant | redeem queue | `pendingRedeemShares` equals the sum of unfilled shares of redeem entries at index ≥ `processedRedeemCount`. | Queued redeemers | conservation | P1 | RE-CHECK | I-5; base for P-19, P-24 |
| P-06 | total_claimable_equals_sum_of_claimable | invariant | payouts | `totalClaimable` equals the sum of `claimableAssetsOf` over all accounts. | Claimants | conservation | P1 | RE-CHECK | I-6; base for P-07, P-10 |
| P-07 | claimable_assets_are_backed | invariant | payouts | The vault's asset balance is at least `totalClaimable`. | Claimants: `claim` reverts | conservation | P1 | RE-CHECK | I-7; base for P-26 |
| P-08 | processed_entries_are_empty_and_heads_in_range | invariant | queues | In each queue, the head counter is at most the queue length, and every entry below it has zero shares. | All queued users | conservation | P2 | RE-CHECK | I-8; base for P-17, P-31 |
| P-09 | rate_state_is_sane | invariant | rate | `RAY ≤ minVSR ≤ maxVSR ≤ MAX_VSR`, `RAY ≤ vsr ≤ MAX_VSR`, and both fee rates are at most `MAX_REDEEM_FEE`. The live `vsr` need not be inside the live bounds, and the live fee need not be at most the live maximum. | Holders (a falling accumulator); redeemers (a fee above 1%) | staleness | P2 | RE-CHECK | I-12, I-13, I-14, D-1, D-2; base for P-18 and the `_rpow` summary |
| P-10 | net_backing_margin_never_decreases_within_block | safety_property | all | Inside one block, for every vault method except `take` (and `upgradeToAndCall`), the net backing margin after the call is at least the margin before the call. | Holders and all creditors: value leaves the vault | conservation | P1 | NEW | TS-1; I-26, T-12; [ANA Q.4 item 13] |
| P-11 | free_backing_reduced_only_by_take_and_redeem_fills | safety_property | liquidity | No vault method other than `take` and `processPendingRedeems` lowers the free backing (signed). | Queued depositors and cancellers: backing leaves by an undocumented path | conservation | P1 | NEW | TS-2; I-27, D-6; [ANA §7 item 1] |
| P-12 | deposit_redeem_round_trip_creates_no_value | attack_vector | deposit and redeem queues | Start: user U has no pending request and no claimable assets. In one block: U `requestDeposit(a)`; operator `processPendingDeposits`; U `requestRedeem` of the shares just minted to U; operator `processPendingRedeems`. Then U's asset balance plus claimable assets is at most U's asset balance at the start. | Holders, vault: value extracted by a sequence | conservation | P2 | NEW | TS-1; A-4, A-11, A-12; strict |
| P-13 | shares_leave_only_with_owner_consent | safety_property | ERC-20 | For every vault method and every account `a` other than the vault: if `balanceOf[a]` falls, the caller is `a`, or the caller's allowance from `a` before the call was at least the decrease. | Holders | attacker | P1 | NEW | TS-17; I-23 |
| P-14 | payouts_reach_only_request_owners | safety_property | payouts | In `processPendingDepositCancellations` and `processPendingRedeems`, the asset balance of an account other than the vault and the savings vault, and the claimable balance of any account, rise only if that account owns a request filled in the call. | Request owners: a payout redirected | conservation | P1 | NEW | TS-3; I-11 |
| P-15 | cancellation_request_keeps_deposit_owner | safety_property | cancellation queue | For every caller, including `OPERATOR_ROLE` and an operator that owns the request, the cancellation entry created by `requestDepositCancellation(id, s)` has the owner of deposit request `id`. | Queued depositors: a forced cancellation redirects the refund | conservation | P1 | NEW | TS-3; I-11, D-13 |
| P-16 | request_owner_is_immutable | safety_property | queues | For every method, every queue and every entry with nonzero unfilled shares before and after the call, its owner is the same before and after. | Request owners: the claim is reassigned | conservation | P1 | NEW | TS-3; I-11 |
| P-17 | request_shares_never_increase | safety_property | queues | For every method, every queue and every index below the queue length before the call, the entry's unfilled shares do not increase. | Other claimants: a claim grows without funding, or is paid twice | going-first | P1 | NEW | TS-8; I-10 |
| P-18 | same_block_price_moves_only_by_impair | attack_vector | rate | Inside one block, for every vault method except `impair` (and `upgradeToAndCall`), `nowChi()` is the same before and after the call. This includes `drip` and `setVSR`. | Holders and fill counterparties: an unprivileged or back-dated price move | staleness | P1 | NEW | TS-18; I-19 |
| P-19 | redeem_fill_burns_exactly_filled_shares | safety_property | redeem queue, fee | In `processPendingRedeems`, the decrease of `totalSupply` equals the decrease of `pendingRedeemShares`. So no fee is taken at fill time, and a fee change after the request does not touch it. | Queued redeemers: a second fee | fees | P2 | NEW | TS-19; D-14; [FIND Appendix A, L-04] |
| P-20 | queued_redeemer_bears_impairment_like_holder | safety_property | redeem queue, impairment | Start: not paused, `redeemFeeRate == 0`, enough liquidity, holder R with `s` shares, all steps in one block. Run A: R `requestRedeem(s)`; `pause`; `impair(L)`; `unpause`; `processPendingRedeems`. Run B: `pause`; `impair(L)`; `unpause`; R `requestRedeem(s)`; `processPendingRedeems`. R's proceeds (direct plus claimable) are equal in both runs. | Other holders, if escrow escapes the write-down; R, if escrow bears more | value-over-time | P2 | NEW | TS-6; D-10; strict |
| P-21 | split_deposit_fill_never_mints_more | attack_vector | deposit queue | From the same state and block: if one `processPendingDeposits` call fills `x` savings shares of the head request, and instead two calls fill `x1` then `x2` with `x1 + x2 = x`, the two calls mint the owner no more vault shares in total than the one call. | Holders: rounding gained by splitting | rounding | P2 | NEW | TS-9; T-11, A-12 |
| P-22 | split_redeem_fill_never_pays_more | attack_vector | redeem queue | From the same state and block: if one `processPendingRedeems` call burns `x` shares of the head request, and instead two calls burn `x1` then `x2` with `x1 + x2 = x`, the two calls pay the owner no more assets (direct plus claimable) in total than the one call. | Holders, vault: rounding gained by splitting | rounding | P2 | NEW | TS-9; T-11, A-10, A-12 |
| P-23 | deposit_processing_makes_progress | safety_property | deposit queue | `processPendingDeposits(m, n)` by `OPERATOR_ROLE` does not revert, and raises `processedDepositCount` or lowers the head entry's unfilled shares, when: not paused; `m ≥ 1`; `n ≥ 1`; a pending entry exists; every non-cancelled entry among the first `n` pending entries has a `REGISTERED` owner; `nowChi() > 0`; `savings.convertToShares(convertToAssets(availableCapacity())) ≥ 1`; `drip()` does not revert; A-16 holds. | All queued depositors | blocking | P2 | NEW | TS-14; D-4 kept as a condition |
| P-24 | redeem_processing_makes_progress | safety_property | redeem queue | `processPendingRedeems(m, n)` by `OPERATOR_ROLE` does not revert, and raises `processedRedeemCount` or lowers the head entry's unfilled shares, when: not paused; `m ≥ 1`; `n ≥ 1`; a pending entry exists; `nowChi() > 0`; `convertToShares(availableLiquidAssets()) ≥ 1`; `drip()` does not revert; A-16 holds. This holds when the asset transfer to the head owner reverts, when the head has zero net shares (fee-only entry), and when a fill rounds to zero savings shares. | All queued redeemers | blocking | P2 | NEW | TS-12, TS-14; A-2, A-3, A-10 |
| P-25 | cancellation_processing_makes_progress | safety_property | cancellation queue | `processPendingDepositCancellations(m, n)` by `OPERATOR_ROLE` does not revert, and raises `processedDepositCancellationCount` or lowers the head entry's unfilled shares, when: `m ≥ 1`; `n ≥ 1`; a pending entry exists; `savings.maxRedeem(vault) ≥ 1`; `drip()` does not revert. This holds paused or not, for every `chi` including zero, and when the asset transfer to the head owner reverts. | Cancellers | blocking | P2 | NEW | TS-11, TS-12, TS-14; A-2, A-3, A-10, D-12 |
| P-26 | blocked_receiver_cannot_block_payout_queues | attack_vector | payouts | For each of `processPendingDepositCancellations` and `processPendingRedeems`: from the same state, if the call succeeds when asset transfers to account X succeed, it also succeeds when asset transfers to X revert. X is neither the vault nor the savings vault. | Every canceller or redeemer behind X | blocking | P2 | NEW | TS-12; A-10; [ANA Q.2 item 11]; [FIND Appendix A, L-09] |
| P-27 | unprivileged_call_cannot_block_processing | attack_vector | queues | For each of the three `process*` functions: if the call with given arguments succeeds from a state with `nowChi() > 0`, it also succeeds, in the same block, after any single call made by an account that holds no role. A-16 holds. | Every queued claimant: griefing by a user | blocking | P2 | NEW | TS-13; does not cover a status change by the warden (D-4) |
| P-28 | registered_owner_can_always_cancel_own_deposit | safety_property | cancellation queue | `requestDepositCancellation(id, s)` does not revert when: the caller owns pending deposit request `id`; the caller is `REGISTERED`; the request has `u > 0` unfilled savings shares; and `s == u`, or `minDepositCancellation ≤ s < u`; queue length and pending sums do not overflow. This holds paused or not, and for every `chi` including zero. | Queued depositor: no exit | blocking | P2 | NEW | TS-15; D-12; Q-5; [ANA Q.4 item 15] |
| P-29 | operator_can_unblock_deposit_queue | safety_property | deposit queue | Start: not paused; the head deposit request has nonzero shares and an owner that is not `REGISTERED`. Step 1: an operator cancels the head in full. Step 2: an operator calls `processPendingDeposits(0, 1)`. Step 2 does not revert when `drip()` does not revert and A-16 holds, and `processedDepositCount` rises by one. | Queued depositors behind the blocked head | blocking | P2 | NEW | TS-15; D-4, D-13, D-15; [ANA §4.1] |
| P-30 | full_impairment_keeps_exits_open | safety_property | impairment, lifecycle | For `claim`, `transfer`, `transferFrom`, `requestDepositCancellation` and `processPendingDepositCancellations`: if the call succeeds from a state with `chi > 0`, the same call succeeds from the state that differs only by `chi == 0`. | Depositors, cancellers, claimants, holders: exits stop after a loss they do not bear | lifecycle | P2 | NEW | TS-11; D-8, D-10; `design.md` §8 `chi == 0` group |
| P-31 | queue_heads_and_lengths_never_decrease | safety_property | queues | No vault method decreases `processedDepositCount`, `processedDepositCancellationCount`, `processedRedeemCount`, or the length of any of the three queues. | Earlier requesters: re-processing (double mint or payout) or overwritten entries | going-first | P2 | NEW | TS-8; I-9; [ANA §7 item 4] |
| P-32 | role_membership_changes_only_by_admin_or_self | safety_property | roles | After initialization, an account's membership in any role changes only when the caller holds `DEFAULT_ADMIN_ROLE`, or when the account itself renounces its own role. | Everyone: a stolen role, or the operator removed so that every exit stalls | attacker | P1 | NEW | TS-16; [ANA §4.5]; [FIND Appendix A, M-02] |
| P-33 | self_transfer_changes_nothing | safety_property | ERC-20 | A successful `transfer` or `transferFrom` whose sender and receiver are the same account leaves that account's balance and `totalSupply` unchanged. | Holders: a balance grows from nothing | two-roles | P2 | NEW | TS-20; I-1 |
| P-34 | eoa_permit_binds_signed_terms | safety_property | permit | From the same state, two successful signature-bytes `permit` calls for the same owner without code and the same signature bytes have the same spender, value and deadline. A successful `permit` raises the owner's nonce by exactly one. | Permit signer: allowance reused for other terms | attacker | P3 | NEW | TS-17; [ANA §4.1]; [FIND Appendix A, L-12] |
| P-35 | contract_owner_permit_requires_magic_value | safety_property | permit | For an owner with code, `permit` succeeds only if the owner's `isValidSignature` static call succeeds and returns at least 32 bytes that decode to the ERC-1271 magic value. | Contract owner: an allowance it did not approve | attacker | P3 | NEW | TS-17; [NatSpec 750]; [ANA §4.1] |
| P-36 | self_funded_exit_does_not_shift_impairment | attack_vector | redeem queue, impairment | Start: not paused; free backing ≤ 0; holder M is `REGISTERED`, holds no role, and has balance ≥ `r` ≥ `minRedeem`; H is another holder that takes no action; operator, pauser and loss manager are distinct honest callers; all steps in one block; `L` is admissible in both runs. Run A: M `requestRedeem(r)`; `pause`; `impair(L)`. Run B: M `requestRedeem(r)`; M `requestDeposit(a)`; operator `processPendingRedeems`; `pause`; `impair(L)`. H's asset value `convertToAssets(balanceOf(H))` after B is at least H's asset value after A, minus the T-5 bound. | Remaining holders: they absorb M's part of the loss | going-first | P1 | KNOWN-VIOLATION | TS-4, TS-7; SPK-01 (PLB-01), F01; Q-8; T-5 |
| P-37 | deposit_filled_before_impair_bears_no_prior_loss | attack_vector | deposit queue, impairment | Start: not paused; a non-cancelled deposit request of `REGISTERED` owner E is at the head; capacity is free; `L` is admissible in both runs. Run A: `processPendingDeposits`; `pause`; `impair(L)`. Run B: `pause`; `impair(L)`; `unpause`; `processPendingDeposits` with the same arguments. E's share value at the end of A is at least E's share value at the end of B, minus the T-2 and T-5 bounds. | Queued depositor: she absorbs a loss that predates her fill | value-over-time | P2 | KNOWN-VIOLATION | TS-5; [FIND Appendix A, L-17] (CS SC7); README 36; Q-8 |
| P-38 | transfer_from_requires_allowance_for_any_amount | attack_vector | ERC-20 | `transferFrom(from, to, amount)` reverts when the caller is not `from` and `allowance[from][caller]` is zero, for every amount including zero and for every `from` including `address(0)`. | Accounts named as `from` (spoofed transfers); off-chain consumers of the token's history | attacker | P2 | KNOWN-VIOLATION | TS-17; SPK-02; Q-7. Expected to fail at amount zero |
| P-39 | new_requests_have_nonzero_shares | safety_property | queues | Every entry appended by `requestDeposit`, `requestDepositCancellation` or `requestRedeem` has nonzero shares. | Requester: dust paid with no claim | empty-dust | P3 | KNOWN-VIOLATION | TS-10; Q-10; [FIND Appendix A, C10]. Expected to fail for deposits (if the savings model can mint zero) and for redeems (one share, nonzero fee). Expected to hold for cancellations |
| P-40 | partially_trusted_roles_never_left_empty | safety_property | roles | For `OPERATOR_ROLE` and `UNPAUSER_ROLE`: no call by an account without `DEFAULT_ADMIN_ROLE` lowers the role's member count from at least one to zero. | All queued users; holders while paused | attacker | P3 | KNOWN-VIOLATION | TS-16; [FIND Appendix A, M-02] (CS §4.1). Expected to fail through `renounceRole` |

Checks:

- Each property names who is worse off if it is false.
- No property asserts the opposite of a `D-n` item. P-36 and P-37 compare loss outcomes: D-6 and D-10 allow the mechanisms, but no `D-n` item allows the loss shift. The bare bound "redeem fills never use pending backing" is not listed, because its negation is D-6.
- P-23 keeps D-4 in its conditions. P-28 keeps the `REGISTERED` requirement of D-3 and D-13. P-09 keeps D-1 and D-2.
- Every tolerance used has a `T-n` ID: P-36 (T-5), P-37 (T-2, T-5). All other properties are strict.

Gaps of [ANA §7, Q.4] left out on purpose, because a single-contract prover cannot check them: event integrity as such, pause-window pricing for a consumer, other asset models (fee-on-transfer, token-wide pause), integration properties, storage-layout continuity, solvency against capital deployed elsewhere.

## 6. Formalization guidance for the prover

**Sorts and verdicts**

1. VERIFIED means the good statement holds, for all three sorts. An `attack_vector` is phrased as "the exploit is impossible". A counterexample is the exploit.
2. A `KNOWN-VIOLATION` is a positive control. Report the first failing comparison and the affected party. Do not narrow it until it passes.

**Liveness**

1. Write liveness as "under conditions X, call Y does not revert". List X in full, as in P-23, P-24, P-25, P-28 and P-29. X always includes: no ether sent; `drip()` does not revert at the same timestamp, for functions that drip; A-16 for functions that convert amounts.
2. P-26, P-27 and P-30 are relational: they compare the revert outcome of two runs from the same state. They need no full list of revert causes.
3. Do not use reachability (`satisfy`) rules. Non-vacuity comes from the conf's `rule_sanity`.
4. Model the asset with one ghost "blocked receiver". Transfers to it revert. Transfers to the vault and to the savings vault never revert. Leave it unconstrained, except in P-26, where the two runs differ only in it.
5. Do not assume that the fallback redemption succeeds. Derive it from A-2, A-3 and A-10.

**Multi-step sequences**

1. At most five calls per run, written as explicit steps. Compare storage values before and after.
2. Two-run properties (P-12 with its start state, P-20, P-21, P-22, P-26, P-27, P-30, P-34, P-36, P-37) save the start state, run A, restore, run B.
3. Keep every step of P-12, P-20, P-21, P-22, P-36 and P-37 in one block, so that no accrual happens between steps.
4. In P-36 and P-37, `impair(L)` is the explicit step that realizes a loss that exists at the start. Use the same `L` in both runs and require that `impair(L)` succeeds in both. In P-36, "free backing ≤ 0" models a taker that has deployed all free backing; then only M's own deposit can fund her redeem. Do not require a zero fee in P-36: run A contains the same `requestRedeem`, so the fee burn is equal in both runs.
5. In P-20 the fee must be zero: a fee burned before `impair` changes `totalSupply` and so the new `chi`.

**Loop bound**

1. Queue loops are unrolled a few times (3 in the previous run) [ANA §1.3]. Phrase queue properties per fill, per head entry or across calls, as P-16, P-17, P-23 to P-25 and P-31 do. Do not depend on one call processing the whole queue.
2. For the progress rules, one visited entry is enough; `maxRequests = 1` is a valid instance.
3. Where a result holds only up to the loop bound, label it as bounded, not exact. The previous run labelled 36 loop-bounded properties `exact` [ANA §1.1 item 2].

`_rpow`

1. Summarize `_rpow` once, in the shared scene, so that every unit uses it. In the previous run 7 of 9 units lacked it and silently pruned every run with more than about 16 seconds of accrual [ANA §1.3, §4.3].
2. The summary: a deterministic function of base and exponent; equal to RAY for exponent zero or base RAY; at least RAY when the base is at least RAY; non-decreasing in the exponent when the base is at least RAY.
3. For liveness, treat an `_rpow` overflow as covered by the condition "`drip()` does not revert". P-18 needs only determinism of the summary.

**Preconditions**

1. Do not add "amount > 0" or "shares > 0" preconditions unless the design requires them (`minDeposit`, `minRedeem`, the partial `minDepositCancellation`, `impair`). Zero and dust were missed last time because of such preconditions [ANA Q.4 item 11].
2. Exercise zero budgets, cancelled entries, zero-share deposit entries, fee-only redeem entries and fills with zero output in the progress rules.
3. The structural invariants P-01 to P-09 may be assumed with `requireInvariant` once proven.
4. Do not assume `vsr` inside the live bounds, or the live fee at most the live maximum (D-1, D-2). Assume only P-09.
5. State the initialized-proxy assumption where a rule needs it (P-32). Exclude `upgradeToAndCall` from parametric rules; it is trusted and havocs storage.

**Tolerances**

1. Use only `design.md` §7 tolerances, cited by ID.
2. If a strict rule fails by rounding, report the violation. Do not add a tolerance that has no `T-n`.

**Per-property notes**

- P-10: compute every term in exact arithmetic (products scaled by RAY and by the savings price, no division) so that floors in the code are compared with exact values. Value savings shares at the savings vault's price, which is constant inside the block (A-12). Value vault shares at `nowChi()`. The margin can start negative; only its change matters.
- P-11: use a signed difference. After `take` the free backing can be negative.
- P-13: exclude the vault account, whose escrow is burned by the queue.
- P-14: compare the asset balance and the claimable balance of an arbitrary account before and after, and require that it owns an entry whose unfilled shares fell in the call.
- P-30: compare two states that differ only in the `chi` slot.
- P-34: assume that one ECDSA signature recovers the same nonzero address for two different digests only with negligible probability, and that the digest hash has no collisions. The digest is a packed 66-byte hash that CVL cannot rebuild; expose it through a harness if needed [ANA §4.1].
- P-35: summarize the owner's `isValidSignature` call with a ghost return value. Exercise a revert, fewer than 32 bytes, a wrong decoded value and a correct value with trailing bytes.
- P-40: use `getRoleMemberCount`. Calls by `DEFAULT_ADMIN_ROLE` are trusted and excluded.

**Savings vault model**

- Use the model copied from spark-vaults-v2 v1.0.1 [ANA §1.2]. It must respect A-1 to A-7 and A-11 to A-15. Do not give it callbacks into the vault.

## 7. Known issues and accepted behaviours

Status: finding (in `SPARK_FINDINGS.md`), known (reported or acknowledged in the rc.1 audits), design (documented, `D-n`), dropped (triaged as a non-issue), ops (operational).

| ID | One-line summary | Status | Prover-checkable | Property |
|---|---|---|---|---|
| SPK-01 (PLB-01, C1) | A holder funds her own redeem with a cancellable deposit before `impair` and shifts her loss to other holders | finding (Low) | yes | P-36 (also P-11) |
| SPK-02 (C4(b)) | Zero-amount `transferFrom` succeeds with no allowance from any non-`FROZEN` address, including `address(0)` | finding (Info) | yes, revert behaviour only | P-38 |
| SPK-03 (C2, C3, C4(a)) | Integration: pause as a public signal, falling `chi`, fee-blind price, freeze reach into pooled custody | finding (Info) | no, needs a consumer model | — |
| SPK-04 (C6, C7) | ALM `take` path uses asset units; stranded USDC repayments; TAKER cannot refill | finding (Info) | no, integration | — |
| SPK-05 (C12) | Cancellation event has no initiator; a full cancel must pass the live amount | finding (Info) | part 1 no (event); part 2 is a precondition | P-28 states the live amount |
| SPK-06 (C13) | Documentation that can mislead integrators | finding (Info) | no | P-38 covers part (d); Q-1, Q-4 to Q-8 |
| M-01 | Pooled backing (CS SC5) | known, design (D-6) | yes | P-11, P-36 |
| M-02 | Exits operator-gated; a role can lose its last member | known (CS §4.1) | yes | P-32, P-40 |
| M-03 | Compliance gate only at entry and exit | design (D-3) | yes, reproduces F02 | — |
| M-04 | Storage layout break between tags | known | no | — |
| L-01 | `setVSRBounds` leaves `vsr` out of bounds | design (D-1) | yes, reproduces F04 | P-09 keeps it |
| L-02 | `setMaxRedeemFeeRate` leaves the fee above the cap | design (D-2) | yes, reproduces F05 | P-09 keeps it |
| L-03 | `impair` double floor | dropped (T-5) | yes | — (previous run F06 and its bound rule) |
| L-04 | Fee setter front-runs a request | known (CS #004) | partly | P-19 (queued requests) |
| L-05 | Non-`REGISTERED` head blocks deposits | design (D-4) | yes, reproduces F03 | P-23 keeps it as a condition; P-29 |
| L-06 | Balance below `minRedeem` cannot be redeemed | design (D-5) | yes, reproduces F07 | — |
| L-07 | Queue dust | known (CS #002) | yes | P-21, P-22 |
| L-08 | Unbounded view getters | known (CS #005) | no (gas) | — |
| L-09 | USDC blacklist or pause | known (CS SC8) | yes for one blocked receiver; no for a token-wide pause | P-24, P-25, P-26 |
| L-10 | spUSDC dependency, unlimited approval | known | no (A-15) | — |
| L-11 | Re-entrancy lint | dropped | no (A-14) | — |
| L-12 | Permit binding, EIP-7702 | dropped | yes | P-34, P-35 |
| L-13 | Permissionless `requestRegistration` | dropped | yes, already verified | — |
| L-14 | `FROZEN` funds consume capacity | dropped (D-18) | yes | — |
| L-15 | Stray tokens, no sweep | dropped (D-9) | yes | — |
| L-16 | No gain booking, conditional solvency | known (D-11) | partly: inside one block only | P-10 |
| L-17 | Insider ordering around pause and `impair` | known (CS SC7) | yes | P-37 |
| L-18 | Overflow horizons | dropped | no (out of scope) | — |
| C5, C8, XRY-01, XRY-02 | Live staging proxies, role topology in one key, tag order, layout breaks | ops | no | — |
| C7 | Shared spUSDC buffer drainable by third parties | known (Certora rc.1) | no, actor outside the scene | — |
| C9 | Fee-on-transfer asset | dropped (A-9) | no | — |
| C10 | Zero-share and dust deposit requests | known (CS #004) | yes | P-39 |
| C11 | Unit and minimum-parameter consistency | known (CS SC2, SC6) | no (config) | — |
| C12 (PLB-02) | Redeem requests not cancellable | design (D-7) | yes, no property | — |

## 8. What the previous run already covers

All 79 verified properties hold within its bounds: at most 3 fills per call, and about 16 seconds of accrual in 7 of 9 units [ANA §1.3]. 

- Ledgers and queue sums: supply, escrow, pending totals, claimable total, claimable backing, processed entries empty [UNM: invariants].
- Compliance gates: only `WARDEN_ROLE` sets status; `FROZEN` balances and claims are immobile; mints and direct payouts only to `REGISTERED` [UNM: account-status, payouts].
- Pause gates: the four blocked functions revert; claims, transfers, `take`, `drip`, `setAccountStatus` and cancellations do not depend on the pause [UNM: administration, cancellation].
- Request gating and recording for deposits, cancellations and redeems, including the exact fee burn [UNM: deposit-queue, cancellation, redemption].
- Per-fill value bounds: deposit, redeem and cancellation fills neither overpay nor underpay beyond rounding; capacity never exceeded [UNM: deposit-queue, redemption].
- FIFO inside one call and the partial fill at the head, for all three queues [UNM].
- `claim` exactness; `claim` blocked for `FROZEN`; fallback credit equal to assets received; savings shares leave only through `take` and the two payout queues [UNM: payouts].
- Rate: `chi` changes only by accrual or `impair`; `impair` preconditions; `impair` within the T-5 bound; conversions round down and are monotone; bounds stay valid [UNM: rate; ANA §3 F06].
- ERC-20: exact transfers between distinct accounts, allowance accounting, `approve`, supply changes only in the queue functions [UNM: erc20].
- Access control of every setter, upgrade authorization, initialize once [ANA §2.3].
- Donation immunity of the price over five paths [ANA §6].
- `operator_can_always_fully_cancel` [ANA §3].
