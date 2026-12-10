<!-- file: threat_model.md -->
# spPRIME (`SparkPrimeVault`): threat model and property guidance

Target: `sparkdotfi/spark-prime-vault`, tag `v1.0.0-beta.2`, commit `a8f3d62`, contract `src/SparkPrimeVault.sol:SparkPrimeVault`.

Read this file with `design.md`. IDs `A-n`, `I-n`, `T-n`, `D-n` and `Q-n` refer to that file. Line references without a file name are to `src/SparkPrimeVault.sol`.

A previous AutoProver run on this commit gave 88 properties: 79 verified, 7 violated (all Informational), 2 partial (`AUTOPROVER_ANALYSIS.md:14-17`). It was strong on bookkeeping and weak on economics, liveness, sequences, loss allocation and zero or dust cases (`AUTOPROVER_ANALYSIS.md:130`, `:411-417`). It missed the only Low finding, SPK-01, although its violation F01 held the mechanism (`AUTOPROVER_ANALYSIS.md:18`, `:138`). This run must spend its budget on those gaps.

## 1. Scope

In scope:
- `SparkPrimeVault`: every external and public function, including the inherited role functions.
- Its direct calls to the savings vault (`deposit`, `redeem`, the conversions, `maxRedeem`, `maxWithdraw`) and to the asset (`transfer`, `transferFrom`, `approve`).
- Revert behaviour, including the zero-amount `transferFrom` path (`:631-655`).

Out of scope:
- Off-chain systems: KYC screening, planners, monitoring, compliance sweeps.
- Event and log content.
- Integrations: Morpho, the ALM controller, Pendle, rate oracles (SPK-03 and SPK-04, `SPARK_FINDINGS.md:155-258`).
- Storage-layout compatibility across upgrades (`SPARK_FINDINGS.md:360`).
- Gas, key compromise, phishing, hash collisions.
- Overflow reverts that Solidity 0.8 already gives. They matter only as explicit conditions of liveness properties (see section 6).
- Other holders of the savings vault and its shared liquidity buffer. The scene has no such actor (`SPARK_FINDINGS.md:386`).

Prover scene: `SparkPrimeVault`, a model of the savings vault that respects A-1 to A-6 and A-9 to A-12, and a plain ERC-20 for the asset with one optional blocked receiver (A-7).

## 2. Trust model

| Party | Trust level | What it may do in an adversarial rule |
|---|---|---|
| `DEFAULT_ADMIN_ROLE` | Trusted | Nothing adversarial. It follows the documented procedure. A rule may let it call its setters with valid inputs. |
| `LOSS_MANAGER_ROLE` | Trusted | Calls `impair` only after a `pause`, with an amount that matches a real loss. |
| `TAKER_ROLE` | Trusted | Calls `take` for any amount up to the balance. It returns capital off chain; the prover does not model the return. |
| `WARDEN_ROLE` | Trusted | Sets statuses honestly. A rule may let it set any status at any time. |
| `OPERATOR_ROLE` | Partially trusted (ChainSecurity rc.1, cited at `AUTOPROVER_ANALYSIS.md:72`) | Any order of calls, any timing, any `maxRequests` and budget, any `vsr` inside the bounds, any capacity up to the `uint128` maximum, a forced cancellation of any pending deposit. It must not be able to redirect a payout or a mint, or take value outside these powers. |
| `PAUSER_ROLE` | Partially trusted | Pauses at any time, including just before or after any other call. It must not be able to block cancellations, claims or transfers. |
| `UNPAUSER_ROLE` | Partially trusted | Unpauses at any time. |
| `REDEEM_FEE_SETTER_ROLE` | Partially trusted | Sets any fee rate up to the live maximum at any time, including just before a redeem request. It must not be able to charge a request that is already queued. |
| Any user, in any status | Untrusted | Any call it is allowed to make, in any order, with any arguments. One address may be depositor, redeemer, canceller, claimant and holder at once. It may hold several accounts. It may donate assets or savings shares to the vault. |
| Savings vault | External, behaves as `design.md` section 3 | Nothing adversarial. It never calls back (A-11). |
| Asset | External, honest ERC-20 | A transfer to one specific receiver may revert. This models a USDC blacklist (`SPARK_FINDINGS.md:369`). Liveness properties must hold under that revert. Transfers to the vault succeed. |

Rules for adversarial properties:
- The attacker never holds a trusted role.
- A counterexample in which a trusted party attacks the system is not a finding.
- A counterexample in which a partially trusted role acts inside its documented powers is a finding only if a user loses funds that the role has no documented power over.

## 3. Assets at risk

| Party | Claim | What it can lose | How |
|---|---|---|---|
| Holders | Vault shares, valued at `nowChi()` | Value | A larger share of an impairment than pro rata; a mint to others above value; a wrong write-down. |
| Queued depositors | Savings shares recorded in a deposit request | Principal, savings yield, queue position | A mint below value beyond T-1; a request reassigned or shrunk; a fill out of order; a blocked queue. |
| Cancellers | Savings shares recorded in a cancellation request | Principal, time | A refund to the wrong account; a refund reduced by an impairment; a blocked queue. |
| Queued redeemers | Vault shares in escrow | Value, time | A payout below value beyond T-2; a second fee; shares burned without payment; a blocked queue. |
| Claimants | Asset units in `claimableAssetsOf` | Principal, time | A credit below the assets received; a claim that pays another account; assets that are not there. |
| The vault as a whole | Savings shares and asset tokens held | Solvency, liquidity | Value created by rounding or by a sequence; redeem fills that consume the backing of other claims (D-6); a price moved by an unprivileged call. |

## 4. Threat scenarios

Each scenario gives: actor, lever, harmed party, functions.

### Value conservation (claims against the pool)

- **TS-1. Redeem fills consume the backing of pending deposits and cancellations.** Actor: any `REGISTERED` holder, through the operator's routine processing. Lever: `availableLiquidAssets()` is the savings vault's `maxWithdraw` and does not subtract the pending totals (`:431`, `:910-912`). Harmed: queued depositors and cancellers lose liquidity; remaining holders lose value if a loss follows. Functions: `requestRedeem`, `requestDeposit`, `processPendingRedeems`, `take`. Documented as D-6; reported as SPK-01 (`SPARK_FINDINGS.md:32-61`).
- **TS-2. A mint, a payout or a request reaches the wrong account.** Actor: the operator, or any user. Lever: a forced cancellation (`:535-539`), a request whose owner or shares change after creation, a payout credited to someone who owns no filled request. Harmed: the request owner. Functions: `requestDepositCancellation`, the three process functions.
- **TS-3. A sequence creates value.** Actor: any `REGISTERED` user. Lever: a deposit followed by a redeem in the same block. Harmed: the vault and the holders. Functions: `requestDeposit`, `processPendingDeposits`, `requestRedeem`, `processPendingRedeems`.

### Who absorbs a change in value over time

- **TS-4. A claim that an impairment cannot reach.** Actor: any `REGISTERED` holder who knows of a loss before the pause. Lever: vault shares are written down by `impair`; savings-share claims and claimable balances are not (D-15). A holder who turns shares into assets, or into a savings-share claim, before `impair` leaves her part of the loss to the others. Harmed: remaining holders. Functions: `requestRedeem`, `requestDeposit`, `requestDepositCancellation`, `processPendingRedeems`, `pause`, `impair`.
- **TS-5. An impairment reaches the wrong class or the wrong amount.** Actor: none (a defect, not an attack). Lever: `impair` rewrites `chi` with two rounded divisions (`:258-262`). Harmed: holders, if the write-down exceeds T-4; cancellers and claimants, if their payout changes. Functions: `impair`, `processPendingDepositCancellations`.
- **TS-6. Waiting costs value without an impairment.** Actor: the operator, by delaying. Lever: a redeem is priced at fill time. Harmed: queued redeemers, if a later fill pays less although `chi` and the savings price did not fall. Functions: `processPendingRedeems`, `drip`.

### What going first is worth

- **TS-7. Self-funded exit before `pause` and `impair`.** Actor: one `REGISTERED` address that is holder, redeemer and depositor. Lever: her own fresh deposit raises `maxWithdraw`, so the operator's next redeem run pays her at the pre-loss `chi`. She keeps a savings-share claim that `impair` cannot reduce and that she can cancel while paused (`:520-559`, `:374-411`). Harmed: remaining holders. Functions: as TS-4. This is SPK-01 (`SPARK_FINDINGS.md:48-60`).
- **TS-8. Queue jumping across calls.** Actor: any user, or the operator. Lever: a head that moves back, a request topped up after creation, a later request filled before an earlier one in a later call. Harmed: earlier requesters. Functions: the three request functions and the three process functions. The previous run proved FIFO only inside one call (`AUTOPROVER_ANALYSIS.md:274`).

### Rounding direction, per fill and over many fills

- **TS-9. Splitting gains rounding.** Actor: the operator (several small fills) or a user (several small requests). Lever: each fill rounds down twice (T-1, T-2). If the sum of the parts could exceed the whole, value would leak. Harmed: the vault and the holders. Functions: `processPendingDeposits`, `processPendingRedeems`.
- **TS-10. Dust fills grind a request down.** Actor: the operator. Lever: a fill of one unit can mint or pay zero. Harmed: the request owner, by at most the T-1 or T-2 bound per fill. No new property: the per-fill bounds already verified cover each fill, and `design.md` T-11 accepts no tighter cumulative bound (`AUTOPROVER_UNMENTIONED_PROPERTIES.md:74`, `:136`).

### Empty state and first participant

- **TS-11. A request with zero shares.** Actor: any `REGISTERED` user. Lever: a deposit of at least `minDeposit` assets can receive zero savings shares (`:508-510`); a redeem of one share can lose everything to the fee (`:575-581`). Harmed: the requester (dust) and everyone behind a queue padded with empty entries. Functions: `requestDeposit`, `requestRedeem`. Known (`SPARK_FINDINGS.md:392`, `AUTOPROVER_ANALYSIS.md:449`); see Q-9.
- **TS-12. The state `chi == 0` after a full impairment.** Actor: none. Lever: `convertToShares` reverts (D-8). Harmed: queued depositors and cancellers, if their exit also stopped. Functions: `requestDepositCancellation`, `processPendingDepositCancellations`, `claim`.
- No scenario for `totalSupply == 0` or for donations: the price never reads a balance or the supply, and `impair` reverts at zero supply (`design.md` 5.1). The previous run verified donation immunity (`AUTOPROVER_ANALYSIS.md:420`).

### What must not be blocked, and who can block it

- **TS-13. A blocked receiver at the head of a queue.** Actor: any user whose asset transfers revert. Lever: the direct payout reverts. Harmed: every request behind it, if the fallback did not apply. Functions: `processPendingDepositCancellations`, `processPendingRedeems`. The previous run assumed the fallback redeem succeeds (`AUTOPROVER_ANALYSIS.md:378`).
- **TS-14. An unprivileged call makes processing revert.** Actor: any user without a role. Lever: a request, a cancellation, a transfer or a claim placed just before the operator's call. Harmed: every request in that queue. Functions: all user functions, then a process function. A non-`REGISTERED` head needs a warden action and is D-4, not this scenario.
- **TS-15. Processing succeeds but nothing moves.** Actor: the operator, or nobody. Lever: a call with a budget that returns without filling or advancing. Harmed: every queued claimant. Functions: the three process functions. The previous run stated no progress lower bound (`AUTOPROVER_ANALYSIS.md:273`).
- **TS-16. A depositor cannot leave.** Actor: the pauser, or the state after an impairment. Lever: a pause, a tiny remainder, `chi == 0`. Harmed: queued depositors. Functions: `requestDepositCancellation`, `processPendingDepositCancellations`, `processPendingDeposits`.

### Who the attacker may be

- **TS-17. A role is gained or removed by someone who is not the admin.** Actor: an unprivileged caller or a partially trusted role. Lever: the inherited role functions. Harmed: everyone; all exits are operator-gated (`SPARK_FINDINGS.md:358`). Functions: `grantRole`, `revokeRole`, `renounceRole`.
- No property for "a role is left with no holder". Only the trusted admin, or the member itself, can cause it. A prover would only reproduce `renounceRole` (`AUTOPROVER_ANALYSIS.md:272`).

### Staleness

- **TS-18. The price moves inside a block, or a rate change is back-dated.** Actor: any caller of the permissionless `drip`, or the operator through `setVSR`. Lever: a stored `chi` that differs from `nowChi()`, or a `setVSR` that does not drip first. Harmed: holders, or the party on the other side of a fill. Functions: `drip`, `setVSR`, every function that prices.
- The administered `chi` between a real loss and `impair` is TS-4 and TS-7. The prover cannot see the real loss; it can check that no exit is paid from backing that is not free.

### Re-entrancy

- No scenario. The only external callees are the savings vault and the asset. Both are trusted not to call back (A-11; `SPARK_FINDINGS.md:371`). This is a named trust assumption, not a proof.

### Fees

- **TS-19. A fee is charged twice or changed after the request.** Actor: the fee setter, or a defect. Lever: a burn at fill time beyond the filled shares. Harmed: queued redeemers. Functions: `setRedeemFeeRate`, `processPendingRedeems`. The fee formula at request time is already verified (`AUTOPROVER_UNMENTIONED_PROPERTIES.md:134`).

### Lifecycle

- Pause, unpause, impair and `chi == 0` are covered by TS-4, TS-5, TS-12 and TS-16. No separate scenario: the pause gates themselves are already verified (`AUTOPROVER_UNMENTIONED_PROPERTIES.md:51-52`).

### Two roles, one address

- **TS-20. One account on both sides.** Actor: any user. Lever: sender equals receiver in a transfer; depositor equals redeemer (TS-7); request owner equals operator. Harmed: the vault, if a balance could grow from nothing. Functions: `transfer`, `transferFrom`. The previous run checked transfers only for distinct accounts (`AUTOPROVER_UNMENTIONED_PROPERTIES.md:84`).
- The vault and the savings vault as owner or receiver: transfers to the vault revert and the vault's status is always `NONE`, both already verified (`AUTOPROVER_UNMENTIONED_PROPERTIES.md:85`, `:103`). No new property.

### Signatures and allowances

- **TS-21. A permit is used for another spender, value or deadline, or a contract owner's check is skipped.** Actor: any caller holding one valid signature. Harmed: the holder who signed. Functions: `permit`. Left partial by the previous run (`AUTOPROVER_ANALYSIS.md:163`).
- **TS-22. A transfer on behalf of an account that gave no allowance.** Actor: any caller. Lever: `transferFrom` moves before it checks the allowance, and the check passes for zero (`:640-651`). Harmed: off-chain consumers of the token's history; no balance moves. Functions: `transferFrom`. This is SPK-02 (`SPARK_FINDINGS.md:115-134`).

## 5. Prioritized property list

39 properties. Columns: `sort` is `invariant`, `safety_property` or `attack_vector`. `class` is one of: conservation, value-over-time, going-first, rounding, empty-dust, blocking, attacker, staleness, fees, two-roles. `priority`: P1 protects user funds or would have caught a real finding; P2 is liveness or fairness; P3 is hygiene. `status`: `NEW`, `RE-CHECK` (verified by the previous run, kept because other properties depend on it), `KNOWN-VIOLATION` (expected to fail; tests whether the tool catches a known issue).

"Free backing" means: the vault's savings-share balance, minus `pendingDepositSavingsShares`, minus `pendingCancelledDepositSavingsShares`, as a signed number.

| ID | title | sort | component | statement | harmed if false | class | priority | status | refs |
|---|---|---|---|---|---|---|---|---|---|
| P-01 | `total_supply_equals_sum_of_balances` | invariant | ERC-20 | `totalSupply` equals the sum of `balanceOf` over all accounts. | Holders: shares without backing | conservation | P1 | RE-CHECK | I-1. Kept: P-18 and P-36 depend on it. |
| P-02 | `vault_share_balance_equals_pending_redeem_shares` | invariant | Redeem queue | The vault's own share balance equals `pendingRedeemShares`. | Queued redeemers: escrow lost | conservation | P1 | RE-CHECK | I-2. Kept: P-18 and P-31 depend on it. |
| P-03 | `pending_deposit_total_matches_queue` | invariant | Deposit queue | `pendingDepositSavingsShares` equals the sum of unfilled shares of deposit requests from the head on. | Queued depositors | conservation | P1 | RE-CHECK | I-3. Kept: P-10, P-12 and P-32 depend on it. |
| P-04 | `pending_cancellation_total_matches_queue` | invariant | Cancellation queue | `pendingCancelledDepositSavingsShares` equals the sum of unfilled shares of cancellation requests from the head on. | Cancellers | conservation | P1 | RE-CHECK | I-4. Kept: P-10, P-12 and P-30 depend on it. |
| P-05 | `pending_redeem_total_matches_queue` | invariant | Redeem queue | `pendingRedeemShares` equals the sum of unfilled shares of redeem requests from the head on. | Queued redeemers | conservation | P1 | RE-CHECK | I-5. Kept: P-18 and P-31 depend on it. |
| P-06 | `total_claimable_equals_sum_of_claimable` | invariant | Payouts | `totalClaimable` equals the sum of `claimableAssetsOf` over all accounts. | Claimants | conservation | P1 | RE-CHECK | I-6. Kept: P-08 and P-14 depend on it. |
| P-07 | `processed_counters_within_queue_lengths` | invariant | All queues | Each of the three processed counters is at most the length of its queue. | Every queued claimant: a head past the end skips requests | conservation | P3 | RE-CHECK | I-8. Kept: P-24 and P-30 to P-33 depend on it. |
| P-08 | `claimable_assets_are_backed` | invariant | Payouts | The vault's asset balance is at least `totalClaimable`. | Claimants: `claim` reverts | conservation | P1 | RE-CHECK | I-7. Kept: P-28 and P-29 rely on the fallback credit being claimable. |
| P-09 | `impair_writes_down_total_assets_within_tolerance` | safety_property | Rate and impairment | A successful `impair(a)` lowers `totalAssets()`, read in the same block before and after, by at least `a` and by less than `a` plus `totalSupply` divided by RAY plus one. | Holders: an excess write-down | value-over-time | P1 | RE-CHECK | TS-5, T-4, Q-3. Replaces the strict F06 rule, which contradicts T-4 (`AUTOPROVER_ANALYSIS.md:143`). |
| P-10 | `redeem_fills_bounded_by_free_backing` | attack_vector | Redeem queue | If the free backing is not negative before a `processPendingRedeems` call, it is not negative after the call. | Queued depositors and cancellers; remaining holders on a later loss | conservation | P1 | KNOWN-VIOLATION | TS-1, SPK-01, F01. Consequence of D-6; kept as the regression for SPK-01. |
| P-11 | `self_funded_exit_does_not_shift_impairment` | attack_vector | Rate and impairment; redeem queue | Start: not paused, free backing at most zero, holder M is `REGISTERED`, H is another holder. Run A: M calls `requestRedeem(r)`; `pause`; `impair(L)`. Run B, same block: M calls `requestRedeem(r)`; M calls `requestDeposit(a)`; the operator calls `processPendingRedeems`; `pause`; `impair(L)`. Then `convertToAssets(balanceOf(H))` after B is at least its value after A. | Remaining holders: they absorb M's part of the loss | going-first | P1 | KNOWN-VIOLATION | TS-4, TS-7, SPK-01, Q-8, `AUTOPROVER_ANALYSIS.md:271`, `:439`. |
| P-12 | `free_backing_reduced_only_by_take_and_redeem_fills` | safety_property | Liquidity | No vault function other than `take` and `processPendingRedeems` decreases the free backing. | Queued depositors and cancellers: their backing leaves by an undocumented path | conservation | P1 | NEW | TS-1, D-6, `AUTOPROVER_ANALYSIS.md:451`. |
| P-13 | `deposit_redeem_round_trip_creates_no_value` | attack_vector | Deposit and redeem queues | Start: user U has no pending request and no claimable assets. In one block: U calls `requestDeposit(a)`; the operator calls `processPendingDeposits`; U calls `requestRedeem` for the shares just minted to U; the operator calls `processPendingRedeems`. Then U's asset balance plus claimable assets is at most U's asset balance at the start. | Vault and holders: value extracted by a sequence | conservation | P1 | NEW | TS-3, A-3, A-9, A-10, `AUTOPROVER_ANALYSIS.md:462`. |
| P-14 | `payouts_reach_only_request_owners` | safety_property | Payouts | In `processPendingDepositCancellations` and `processPendingRedeems`, the asset balance of an account other than the vault, and the claimable balance of any account, increase only if that account owns a request filled in the call. | Request owners: the operator redirects a payout | conservation | P1 | NEW | TS-2, I-19. |
| P-15 | `cancellation_request_keeps_deposit_owner` | safety_property | Cancellation queue | A successful `requestDepositCancellation`, by the owner or by an operator, creates a cancellation request whose owner is the owner of the deposit request. | Queued depositors: a forced cancellation redirects the refund | conservation | P1 | NEW | TS-2, D-12, I-19. |
| P-16 | `request_owner_is_immutable` | safety_property | All queues | For every call, a request that has nonzero unfilled shares before and after the call has the same owner before and after. | Request owners: the claim is reassigned | conservation | P1 | NEW | TS-2, I-19. |
| P-17 | `request_shares_never_increase` | safety_property | All queues | No call increases the unfilled shares of an existing request, in any of the three queues. | Other claimants: a claim grows without funding, or jumps the queue | going-first | P1 | NEW | TS-8, I-20. |
| P-18 | `redeem_fill_burns_exactly_filled_shares` | safety_property | Redeem queue and fee | In `processPendingRedeems`, the decrease of `totalSupply` equals the decrease of `pendingRedeemShares`. So no fee is taken at fill time. | Queued redeemers: a second fee | fees | P1 | NEW | TS-19, `design.md` 5.4. |
| P-19 | `split_deposit_fill_never_mints_more` | attack_vector | Deposit queue | From the same state and block: if one call fills x savings shares of the head deposit request, and instead two successive calls fill x1 and x2 with x1 plus x2 equal to x, the two calls mint the owner no more vault shares than the one call. | Holders: rounding gained by splitting | rounding | P1 | NEW | TS-9, T-11, `AUTOPROVER_ANALYSIS.md:275`. |
| P-20 | `split_redeem_fill_never_pays_more` | attack_vector | Redeem queue | From the same state and block: if one call burns x shares of the head redeem request, and instead two successive calls burn x1 and x2 with x1 plus x2 equal to x, the two calls pay the owner no more assets (direct plus claimable) than the one call. | Vault: rounding gained by splitting | rounding | P1 | NEW | TS-9, T-11, A-10, `AUTOPROVER_ANALYSIS.md:275`. |
| P-21 | `impair_does_not_change_cancellation_payout` | safety_property | Rate and impairment; cancellation queue | From the same paused state, each owner receives the same assets (direct plus claimable) from `processPendingDepositCancellations(m, n)` whether or not `impair(L)` is called just before it. | Cancellers: they bear a loss meant for holders | value-over-time | P1 | NEW | TS-5, D-15, `AUTOPROVER_ANALYSIS.md:276`. |
| P-22 | `waiting_does_not_reduce_redeem_payout` | safety_property | Redeem queue | From the same state, with no `impair` in between: if one run fills x shares of the head redeem request now, and another run fills the same x shares after time has passed, the later payout is at least the earlier payout minus the T-2 bound. | Queued redeemers: delay costs value | value-over-time | P2 | NEW | TS-6, T-2, A-4, I-15. |
| P-23 | `same_block_price_moves_only_by_impair` | attack_vector | Rate and impairment | Inside one block, for every vault function except `impair`, `nowChi()` is the same before and after the call. This includes `drip` and `setVSR`. | Holders and fill counterparties: an unprivileged or back-dated price move | staleness | P1 | NEW | TS-18, I-22. |
| P-24 | `processed_counters_never_decrease` | safety_property | All queues | No call decreases any of the three processed counters. | Earlier requesters: the head moves back | going-first | P2 | NEW | TS-8, I-9, `AUTOPROVER_ANALYSIS.md:274`. |
| P-25 | `new_requests_have_nonzero_shares` | safety_property | All queues | Every request appended by `requestDeposit`, `requestDepositCancellation` or `requestRedeem` has nonzero shares. | Requesters (dust lost); claimants behind padded queues | empty-dust | P3 | KNOWN-VIOLATION | TS-11, Q-9, C10 (`SPARK_FINDINGS.md:392`), `AUTOPROVER_ANALYSIS.md:449`. Expected to fail for deposits and redeems, to hold for cancellations. |
| P-26 | `registered_owner_can_always_cancel_own_deposit` | safety_property | Cancellation queue | `requestDepositCancellation(id, s)` does not revert when: the caller owns pending deposit request `id`; the caller is `REGISTERED`; the request has u unfilled savings shares with u above zero; and s equals u, or s is at least `minDepositCancellation` and below u. This holds paused or not, and for any `chi` including zero. | Queued depositors: no exit | blocking | P2 | NEW | TS-16, Q-4, `AUTOPROVER_ANALYSIS.md:423`, `:453`. |
| P-27 | `cancellation_processing_survives_zero_chi` | safety_property | Cancellation queue | With `chi == 0`, paused or not, `processPendingDepositCancellations(m, n)` called by an operator does not revert when `drip()` would not revert and A-1, A-2 and A-7 hold. | Cancellers: locked after a total loss they do not bear | blocking | P2 | NEW | TS-12, D-8, D-15, `AUTOPROVER_ANALYSIS.md:447`. |
| P-28 | `blocked_receiver_cannot_block_cancellation_processing` | attack_vector | Payouts | From the same state: if `processPendingDepositCancellations(m, n)` succeeds when asset transfers to account X succeed, it also succeeds when asset transfers to X revert. X is not the vault. | Every canceller behind X | blocking | P2 | NEW | TS-13, A-7, `AUTOPROVER_ANALYSIS.md:378`, `:443`. |
| P-29 | `blocked_receiver_cannot_block_redeem_processing` | attack_vector | Payouts | From the same state: if `processPendingRedeems(m, n)` succeeds when asset transfers to account X succeed, it also succeeds when asset transfers to X revert. X is not the vault. | Every redeemer behind X | blocking | P2 | NEW | TS-13, A-7, `AUTOPROVER_ANALYSIS.md:378`, `:443`. |
| P-30 | `cancellation_processing_makes_progress` | safety_property | Cancellation queue | If `processPendingDepositCancellations(m, n)` succeeds with a non-empty queue, m at least 1, n at least 1 and `maxRedeem` of the vault at least 1, then the processed counter increases or the head request's unfilled shares strictly decrease. | Cancellers: calls that do nothing | blocking | P2 | NEW | TS-15, `AUTOPROVER_ANALYSIS.md:273`. |
| P-31 | `redeem_processing_makes_progress` | safety_property | Redeem queue | If `processPendingRedeems(m, n)` succeeds with a non-empty queue, m at least 1, n at least 1 and `convertToShares(availableLiquidAssets())` at least 1, then the processed counter increases or the head request's unfilled shares strictly decrease. | Queued redeemers: calls that do nothing | blocking | P2 | NEW | TS-15, `AUTOPROVER_ANALYSIS.md:273`. |
| P-32 | `deposit_processing_makes_progress` | safety_property | Deposit queue | If `processPendingDeposits(m, n)` succeeds with a non-empty queue and n at least 1, then the processed counter increases or the head request's unfilled shares strictly decrease, when either the head has zero shares, or m is at least 1 and the available capacity converts to at least one savings share. | Queued depositors: calls that do nothing | blocking | P2 | NEW | TS-15, D-16, `AUTOPROVER_ANALYSIS.md:273`. |
| P-33 | `operator_can_unblock_deposit_queue` | safety_property | Deposit queue | Start: not paused; the head deposit request has nonzero shares and an owner that is not `REGISTERED`. Step 1: an operator cancels the head in full. Step 2: an operator calls `processPendingDeposits(0, 1)`. Step 2 does not revert when `drip()` would not revert and A-14 holds, and afterwards the processed counter has increased by one. | Queued depositors behind the blocked head | blocking | P2 | NEW | TS-16, D-4, D-12, `AUTOPROVER_ANALYSIS.md:164`. |
| P-34 | `unprivileged_call_cannot_block_processing` | attack_vector | All queues | For each of the three process functions: if the call with given arguments would succeed in a state with `nowChi()` above zero, it also succeeds, in the same block, after any single call made by an account that holds no role. A-14 holds. | Every queued claimant: griefing by a user | blocking | P2 | NEW | TS-14. Does not cover a status change by the warden (D-4). |
| P-35 | `role_membership_changes_only_by_admin_or_self` | safety_property | Initialization and roles | After initialization, the membership of an account in a role changes only when the caller holds `DEFAULT_ADMIN_ROLE`, or when the account itself gives up its own role. | Everyone: a stolen role, or the operator removed so that every exit stalls | attacker | P1 | NEW | TS-17, `AUTOPROVER_ANALYSIS.md:272`, `:441`. |
| P-36 | `self_transfer_changes_nothing` | safety_property | ERC-20 | A `transfer` or `transferFrom` whose sender and receiver are the same account leaves that account's balance and `totalSupply` unchanged. | Holders: a balance grows from nothing | two-roles | P1 | NEW | TS-20, I-1. |
| P-37 | `transfer_from_requires_allowance_for_any_amount` | attack_vector | ERC-20 | `transferFrom(from, to, amount)` reverts when the caller is not `from` and the caller's allowance from `from` is zero, for every amount including zero and for every `from` including the zero address. | Consumers of the token's history; no balance moves | attacker | P1 | KNOWN-VIOLATION | TS-22, SPK-02, Q-6. Expected to fail at amount zero. |
| P-38 | `permit_binds_spender_value_deadline` | safety_property | Permit | Two successful `permit` calls from the same state, for the same owner without code and the same signature bytes, have the same spender, the same value and the same deadline. | The holder who signed | attacker | P1 | NEW | TS-21, `AUTOPROVER_ANALYSIS.md:163`, `:446`. |
| P-39 | `permit_contract_owner_requires_magic_value` | safety_property | Permit | For an owner that has code, `permit` succeeds only if the owner's `isValidSignature` call succeeds and returns the ERC-1271 magic value for the permit digest and signature. | A contract holder: an allowance it did not approve | attacker | P1 | NEW | TS-21, `AUTOPROVER_ANALYSIS.md:163`, `:446`. |

Mix: 9 `RE-CHECK` (8 structural invariants and P-09), 4 `KNOWN-VIOLATION`, 26 `NEW` (67%).

Gaps of `AUTOPROVER_ANALYSIS.md` section 7 and Q.4 that are left out on purpose, because a single-contract prover cannot check them: event integrity as such (`:277`), pause-window pricing for a consumer (`:278`), other asset models (`:279`), integration properties (`:280`), storage-layout continuity (`:282`), conditional solvency against the real backing (`:452`).

## 6. Formalization guidance for the prover

Direction:
- VERIFIED means the good thing holds, for all three sorts. An `attack_vector` is written as "the attack cannot happen".
- A `KNOWN-VIOLATION` property is still written in the good direction. A violation is the expected result.

Liveness:
- Write liveness as "under conditions X, call Y does not revert". Make X complete and explicit. Do not use reachability (`satisfy`) rules as the property.
- X always includes: no ether sent with the call; `drip()` would not revert at the same timestamp, for functions that drip; A-14 for functions that convert amounts.
- P-28, P-29 and P-34 are relational: they compare the revert outcome of two runs from the same state. They need no full list of revert causes.
- Model the asset with one ghost "blocked receiver". Transfers to it revert. Transfers to the vault never revert. Leave the blocked receiver unconstrained except in P-28 and P-29, where the two runs differ only in it.
- Do not assume that the fallback redemption succeeds. Derive it from A-1, A-2 and A-7.

Multi-step sequences:
- At most five calls, written as explicit steps. Compare storage values before and after.
- P-11, P-19, P-20, P-21 and P-22 compare two runs from the same start state. Use a storage snapshot and replay.
- Keep every step of P-11, P-13, P-19, P-20 and P-21 in one block, so that no accrual happens between steps.
- In P-11 do not give M any role. The operator, the pauser and the loss manager are separate, honest callers.
- In P-11 do not require a zero fee rate. Run A contains the same `requestRedeem`, so the fee burn is equal in both runs.

Loop bound:
- Queue loops are unrolled a few times (3 in the previous run, `AUTOPROVER_ANALYSIS.md:62`). Phrase queue properties per fill, per head request, or across calls, as P-16, P-17, P-24 and P-30 to P-32 do.
- Do not depend on one call processing the whole queue.
- Where a result holds only up to the loop bound, label it as bounded, not exact (`AUTOPROVER_ANALYSIS.md:376`).

`_rpow`:
- Summarize `_rpow` in the shared scene, so that every unit uses the summary. In the previous run, 7 of 9 units lacked it and silently pruned every run with more than about 16 seconds of accrual (`AUTOPROVER_ANALYSIS.md:67`, `:181`).
- The summary: a deterministic function of base and exponent; equal to RAY for exponent zero; at least RAY when the base is at least RAY; non-decreasing in the exponent when the base is at least RAY.
- For liveness, treat an `_rpow` overflow as covered by the condition "`drip()` would not revert".
- P-23 needs only determinism of the summary.

Preconditions:
- Do not add "amount above zero" or "shares above zero" unless the design requires it. Zero and dust cases were missed last time because of such preconditions (`AUTOPROVER_ANALYSIS.md:421`, `:403`).
- The structural invariants P-01 to P-08 may be assumed in other rules once proven.
- State the initialized-proxy assumption explicitly where a rule needs it (P-35).
- Do not assume `vsr` inside the live bounds, or the live fee at most the live maximum (D-1, D-2). Assume only I-11 and I-12.

Tolerances:
- Only those of `design.md` section 7, cited by ID. P-09 uses T-4. P-22 uses T-2. Every other property in the table is strict.
- If a strict rule fails by rounding, report the violation. Do not add a tolerance that has no `T-n`.

Savings vault model:
- It must respect A-1 to A-6, A-9 and A-10. Use the model copied from spark-vaults-v2 v1.0.1 (`AUTOPROVER_ANALYSIS.md:54`).
- Do not give it callbacks into the vault (A-11).

Permit:
- P-38 needs an axiom that `ecrecover` cannot return the same nonzero signer for two different digests and one signature, and that the digest hash has no collisions. The digest is a packed 66-byte hash that the specification language cannot rebuild; expose it through a harness (`AUTOPROVER_ANALYSIS.md:163`).
- P-39 needs a summary of the owner's `isValidSignature` call with a ghost return value.

## 7. Known issues and accepted behaviours

Status: finding (in `SPARK_FINDINGS.md`), known (reported or acknowledged in the rc.1 audits), design (documented), dropped (triaged as a non-issue), ops (operational).

| ID | One-line summary | Status | Prover-checkable | Related property |
|---|---|---|---|---|
| SPK-01 | Self-funded exit before `impair`: a holder's own queued deposit pays her redeem at the pre-loss `chi` (`SPARK_FINDINGS.md:32-61`) | finding (Low) | yes | P-10, P-11, P-12 |
| SPK-02 | Zero-amount `transferFrom` with no allowance succeeds, from any non-frozen address (`SPARK_FINDINGS.md:115-134`) | finding (Info) | yes, the revert behaviour only | P-37 |
| SPK-03 | Integration hazards: pause as a public signal, falling `chi`, price ignores fee and pause, freeze reach (`SPARK_FINDINGS.md:155-183`) | finding (Info) | no, needs a consumer model | none (D-8, D-14) |
| SPK-04 | ALM `take` path uses asset units; stranded repayments (`SPARK_FINDINGS.md:216-239`) | finding (Info) | no, integration | none |
| SPK-05 | Forced cancellations look like owner cancellations in logs; a full cancel must pass the live amount (`SPARK_FINDINGS.md:262-277`) | finding (Info) | part 1 no (events); part 2 is a precondition | P-26 states the live amount |
| SPK-06 | Documentation that can mislead integrators (`SPARK_FINDINGS.md:293-306`) | finding (Info) | no | none (Q-1, Q-4, Q-5, Q-6, Q-7) |
| M-01 | Pooled savings-share backing (`SPARK_FINDINGS.md:357`) | known, design (D-6) | yes | P-10, P-12 |
| M-02 | Exits are operator-gated; role renounce (`SPARK_FINDINGS.md:358`) | known | partly | P-35 |
| M-03 | Compliance gate covers entry and exit only (`SPARK_FINDINGS.md:359`) | design (D-3) | yes, reproduces F02 | none |
| M-04 | Storage layout break between tags (`SPARK_FINDINGS.md:360`) | known | no | none |
| L-01 | `setVSRBounds` leaves `vsr` out of bounds (`SPARK_FINDINGS.md:361`) | design (D-1) | yes, reproduces F04 | none |
| L-02 | `setMaxRedeemFeeRate` leaves the fee above the maximum (`SPARK_FINDINGS.md:362`) | design (D-2) | yes, reproduces F05 | none |
| L-03 | `impair` double floor (`SPARK_FINDINGS.md:363`) | dropped; tolerance T-4 | yes | P-09 |
| L-04 | Fee-setter front-run (`SPARK_FINDINGS.md:364`) | known | no (a role inside its powers) | P-18 |
| L-05 | A non-`REGISTERED` head blocks deposits (`SPARK_FINDINGS.md:365`) | design (D-4) | yes, reproduces F03 | P-33 |
| L-06 | A balance below `minRedeem` cannot redeem (`SPARK_FINDINGS.md:366`) | design (D-5) | yes, reproduces F07 | none |
| L-07 | Queue dust (`SPARK_FINDINGS.md:367`) | known | yes | P-19, P-20, P-25 |
| L-08 | Unbounded view getters (`SPARK_FINDINGS.md:368`) | known | no (gas) | none |
| L-09 | USDC blacklist or pause (`SPARK_FINDINGS.md:369`) | known | yes for a blocked receiver; no for a token-wide pause | P-28, P-29 |
| L-10 | spUSDC dependency and unlimited approval (`SPARK_FINDINGS.md:370`) | known | no (A-12) | P-08 |
| L-11 | Re-entrancy lint (`SPARK_FINDINGS.md:371`) | dropped | no (A-11) | none |
| L-12 | Permit binding and EIP-7702 (`SPARK_FINDINGS.md:372`) | dropped | yes | P-38, P-39 |
| L-13 | Permissionless `requestRegistration` (`SPARK_FINDINGS.md:373`) | dropped | yes, already verified | none |
| L-14 | Frozen funds are inert and use capacity (`SPARK_FINDINGS.md:374`) | dropped, design | yes, no harm | none |
| L-15 | Stray tokens, no sweep (`SPARK_FINDINGS.md:375`) | dropped, design (D-9) | no | none |
| L-16 | Silent insolvency, no gain booking (`SPARK_FINDINGS.md:376`) | known | no, needs the real backing value | none |
| L-17 | Insider ordering around pause and impair (`SPARK_FINDINGS.md:377`) | known | partly | P-11 |
| L-18 | Overflow horizons (`SPARK_FINDINGS.md:378`) | dropped | no (A-14) | none |
| C7 | Shared spUSDC buffer can be drained by other holders (`SPARK_FINDINGS.md:386`) | known | no, the actor is outside the scene | P-31 (in-scene progress) |
| C8 | Role topology collapses into one key (`SPARK_FINDINGS.md:387`) | ops | no | none |
| C9 | Fee-on-transfer asset (`SPARK_FINDINGS.md:388-391`) | dropped (A-13) | no | none |
| C10 | Zero-share and dust deposit requests (`SPARK_FINDINGS.md:392`) | known | yes | P-25 |
| C11 | Units and minimum-parameter consistency (`SPARK_FINDINGS.md:393`) | known | no | none |
| C12 | Redeem requests are not cancellable (`SPARK_FINDINGS.md:394`) | design (D-7) | yes, no property | none |
| C13 | Documentation bundle (`SPARK_FINDINGS.md:395-406`) | dropped (noise) | no | none (Q-2, Q-10) |
| C14, XRY-01, XRY-02 | Coverage notes, tag order, layout history (`SPARK_FINDINGS.md:407-408`) | ops | no | none |
| Operational notice | Two open pre-release proxies on mainnet (`SPARK_FINDINGS.md:310-341`) | ops | no | none |

## 8. What the previous run already covers

Do not spend budget on these again, except the nine `RE-CHECK` rows above. All were verified, for calls with at most 3 fills (`AUTOPROVER_UNMENTIONED_PROPERTIES.md:23-27`).

- Ledgers and queue sums: supply, escrow, pending totals, claimable total, processed entries empty (`AUTOPROVER_UNMENTIONED_PROPERTIES.md:95-105`).
- Compliance gates: only the warden sets a status; frozen accounts cannot move, claim or be claimed for; mints and direct payouts only to `REGISTERED` (`:39-45`, `:111-113`).
- Pause gates: the four blocked functions revert; claims, transfers, `take`, `drip`, cancellations do not depend on the pause (`:51-52`, `:61`).
- Request gating and recording for deposits, cancellations and redeems, including the exact fee burn (`:58-60`, `:69-70`, `:133-134`).
- Per-fill value bounds: no overpay and bounded underpay for deposit and redeem fills; capacity never exceeded (`:71-74`, `:135-136`).
- FIFO inside one call, and the partial fill staying at the head, for all three queues (`:62`, `:75-76`, `:137`).
- Payout routing and `claim`: exact payment to the owner; fallback credit equals assets received; savings shares leave only through `take` and the two payout queues (`:111-116`, `:147`).
- Rate: `chi` changes only by accrual or `impair`; `impair` preconditions; conversions round down and are monotone; bounds stay valid (`:122-127`, `:144-145`).
- Sane rate state, and both fee rates at most the 1% constant (`AUTOPROVER_ANALYSIS.md:124`, `:142`).
- ERC-20: exact transfers between distinct accounts, allowance accounting for nonzero amounts, `approve` (`AUTOPROVER_UNMENTIONED_PROPERTIES.md:84-89`).
- Access control of every setter, upgrade authorization, initialize once (`AUTOPROVER_ANALYSIS.md:123`, `:127`).
- Donation immunity of the price (`AUTOPROVER_ANALYSIS.md:420`).
- The operator can always fully cancel a pending deposit (`AUTOPROVER_ANALYSIS.md:140`).
