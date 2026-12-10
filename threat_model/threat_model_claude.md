<!-- file: threat_model.md -->
# spPRIME (SparkPrimeVault) — threat model for property extraction

Target: `sparkdotfi/spark-prime-vault`, tag `v1.0.0-beta.2`, commit `a8f3d62`, contract `src/SparkPrimeVault.sol:SparkPrimeVault`.

Source tags as in `design.md`: `[NatSpec L]`, `[README L]`, `[CODE L]`, `[ASSUMPTION]`. Further sources: `[FIND §]` = `SPARK_FINDINGS.md`, `[ANA §]` = `AUTOPROVER_ANALYSIS.md`, `[UNM]` = `AUTOPROVER_UNMENTIONED_PROPERTIES.md`. Design IDs (`A-n`, `I-n`, `T-n`, `D-n`, `Q-n`) refer to `design.md`.

---

## 1. Scope

**In scope**
- `SparkPrimeVault`: every external and public function, including the inherited `AccessControlEnumerable` functions (`grantRole`, `revokeRole`, `renounceRole`).
- Its direct calls to the savings vault (`deposit`, `redeem`, `convertToAssets`, `convertToShares`, `maxRedeem`, `maxWithdraw`, `balanceOf`, `transfer`) and to the asset (`transferFrom`, `transfer`, `forceApprove`). [CODE 28-46, 505-508, 979-989]
- Revert behaviour of every in-scope function, including the zero-amount `transferFrom` path (SPK-02). [FIND SPK-02]

**Out of scope**
- Off-chain systems: compliance sweeps, indexers, the planner, monitoring.
- Event and log content.
- Integrations: Morpho, the ALM controller, Pendle, rate oracles, cross-chain rate relays. [FIND SPK-03, SPK-04]
- Storage-layout compatibility across upgrades. [FIND Appendix A, M-04]
- Gas, key compromise, phishing, hash collisions.
- Overflow reverts that Solidity 0.8 already gives, and overflow horizons. [FIND Appendix A, L-18]

## 2. Trust model

| Party | Trust level | What it may do in an adversarial rule |
|---|---|---|
| `DEFAULT_ADMIN_ROLE` | Trusted | Nothing adversarial. It follows the documented procedure. Its calls appear only as setup steps. |
| `LOSS_MANAGER_ROLE` | Trusted | Calls `impair` only while paused, with an amount that matches a real loss. It can be a step in a sequence. |
| `TAKER_ROLE` | Trusted | Calls `take` for allocation. It can be a setup step (for example "all backing is taken"). |
| `WARDEN_ROLE` | Trusted | Sets statuses honestly. Any status assignment can be a setup step. |
| `OPERATOR_ROLE` | Partially trusted [ANA §1.3] | Any order of `process*` calls, any `maxSavingsShares` / `maxShares` / `maxRequests`, any timing, any forced cancellation, any `setCapacity` and any `setVSR` inside the bounds. It may `renounceRole`. It does not steal outside these powers. |
| `PAUSER_ROLE`, `UNPAUSER_ROLE` | Partially trusted [ANA §1.3] | Pause and unpause at any time, or never. May `renounceRole`. |
| `REDEEM_FEE_SETTER_ROLE` | Partially trusted [ANA §1.3] | Any fee rate up to `maxRedeemFeeRate`, at any time. May `renounceRole`. |
| Users (`NONE`, `REGISTERED`, `FROZEN`) | Untrusted | Any call any status allows, in any order, with any amount, including zero and dust. One address may hold several user roles at once: depositor, redeemer, canceller, claimant, holder. |
| Savings vault | External, honest | Behaves as `design.md` §3 (A-1 to A-7, A-11 to A-15). |
| Asset | External, honest ERC-20 | Exact-amount transfers (A-9). A transfer to one specific receiver may revert (A-10). Liveness properties must hold under that revert. |

Rules:
- An adversarial rule never gives the attacker a trusted role.
- A counterexample where a trusted party attacks the system is not a finding.
- A partially trusted role may act against users only through the powers listed above.

## 3. Assets at risk

| Party | What it can lose | Where |
|---|---|---|
| Holders | Share value: by a loss shifted onto them, by value created for others, by a balance moved without consent | `impair`, redeem fills, transfers [README 36] |
| Queued depositors | Savings-share claim: by mis-accounting, by a zero-share entry, by a fill at a price that absorbs a prior loss, by a changed owner | Deposit queue, `impair` timing [README 42-45] |
| Cancellers | Savings-share claim: by mis-accounting, by a blocked queue, by a changed owner | Cancellation queue [README 49-52] |
| Queued redeemers | Escrowed shares and payout: by a fee changed after request, by under-payment beyond T-3, by a blocked queue | Redeem queue [README 56-59] |
| Claimants | Fixed asset claim: by under-backing, by a payout to another address | `claim`, fallback [README 63-65] |
| Vault solvency | Backing versus claims: pending sums, `totalClaimable`, escrow | All ledgers (I-1 to I-8) |

## 4. Threat scenarios

Each scenario names actor, lever, harmed party and functions.

### Value conservation
- **TS-1** Actor: any user. Lever: a sequence of requests, cancellations, claims and transfers that ends with more value than it started with. Harmed: holders, vault solvency. Functions: `requestDeposit`, `requestDepositCancellation`, `requestRedeem`, `claim`, `transfer`, `transferFrom`.
- **TS-2** Actor: operator. Lever: a forced cancellation or a processing call that changes who receives a request's proceeds. Harmed: depositors, cancellers, redeemers. Functions: `requestDepositCancellation`, `process*`. [NatSpec 700-702]

### Who absorbs a change in value over time
- **TS-3** Actor: a `REGISTERED` holder who knows of an off-chain loss before the pause; the operator processes redeems as usual. Lever: `requestRedeem`, then a cancellable `requestDeposit` whose savings shares become redeem liquidity (D-6). Her redeem is paid at the pre-loss `chi`. Her deposit claim is in savings shares, which `impair` does not reduce (D-10). Harmed: the remaining holders, who absorb her share of the loss. Functions: `requestRedeem`, `requestDeposit`, `processPendingRedeems`, `pause`, `impair`. [FIND SPK-01]
- **TS-4** Actor: operator (timing). Lever: deposits processed after an off-chain loss and before `pause` + `impair`. Harmed: the queued depositor, who becomes a holder at the pre-loss `chi` and absorbs part of a loss that predates her fill. Functions: `processPendingDeposits`, `pause`, `impair`. [FIND Appendix A, L-17]

### What going first is worth
- **TS-5** Actor: any user or operator during a pause. Lever: a change of the holder set or of the free backing between `pause` and `impair`. Harmed: holders. Functions: every function open while paused. [README 36, 81-82]
- **TS-6** Actor: a depositor. Lever: a partial cancellation that moves her request in the queue, or another request ahead of hers. Harmed: other depositors. Functions: `requestDepositCancellation`. [README 50]
- TS-3 also belongs here: the holder who funds her own exit goes first.

### Rounding
- **TS-7** Actor: operator, through budget choice, or any sequence of partial fills. Lever: one fill split into several. Harmed: holders, if the split mints or pays more in total. Functions: `processPendingDeposits`, `processPendingRedeems`. [FIND Appendix A, L-07]
- Per-fill rounding is already verified [UNM: `deposit_fill_does_not_overpay`, `redeem_fill_does_not_overpay`].

### Empty state and first participant
- **TS-8** Actor: a depositor (self-harm), or a config with a small `minDeposit`. Lever: a dust deposit for which the savings vault mints zero shares. The entry then looks cancelled and cannot be cancelled (Q-10). Harmed: the depositor. Functions: `requestDeposit`, `requestDepositCancellation`. [FIND Appendix A, C10]
- `totalSupply == 0` and donations: the price is administered and does not read balances. The previous run verified donation immunity [ANA §2.2]. No new scenario.
- `chi == 0`: see TS-12.

### What must not be blocked, and who can block it
- **TS-9** Actor: a user who becomes blacklisted, `NONE` or `FROZEN`; an operator with a small budget. Lever: a head entry whose payout reverts, a cancelled head, zero liquidity. Harmed: every entry behind the head. Functions: the three `process*` functions. [README 63-65] [NatSpec 596]
- **TS-10** Actor: none (state). Lever: a pause, which must not block a `REGISTERED` owner's own cancellation. Harmed: queued depositors. Functions: `requestDepositCancellation`. [README 82]

### Who the attacker may be
- **TS-11** Actor: the last holder of a partially trusted role. Lever: `renounceRole`. With no operator, no queue moves. With no unpauser, the vault stays paused. Harmed: all queued users; holders who want to exit. Functions: `renounceRole`, `revokeRole`. [FIND Appendix A, M-02]
- **TS-12** Actor: any caller. Lever: a zero-amount `transferFrom` from any non-`FROZEN` address, or a reused permit signature. Harmed: accounts named as `from`; permit owners. Functions: `transferFrom`, `permit`. [FIND SPK-02] [FIND Appendix A, L-12]
- Unprivileged versus partially trusted: TS-1, TS-3, TS-7, TS-8 and TS-12 need no role. TS-2, TS-4 and TS-11 need a partially trusted role.

### Staleness
- **TS-13** Actor: operator. Lever: a `setVSR` that changes accrual for time before the call. Harmed: holders and queued redeemers. Functions: `setVSR`. [NatSpec 582]
- TS-3 and TS-4 are the main staleness scenarios: the administered `chi` stays at its pre-loss value until `impair`. All external reads are in the same transaction, so cross-contract staleness does not apply.

### Re-entrancy
- No scenario. The asset and the savings vault do not call back (A-14). The previous triage dropped the reentrancy lead [FIND Appendix A, L-11].

### Fees
- **TS-14** Actor: a redeemer. Lever: one redeem split into several requests to lower the total fee. Harmed: holders. Functions: `requestRedeem`.
- **TS-15** Actor: fee setter. Lever: a rate change after a request. Harmed: the queued redeemer. Functions: `setRedeemFeeRate`, `processPendingRedeems`. [README 57]

### Lifecycle
- **TS-16** Actor: loss manager (honest) with a full or near-full impairment. Lever: `chi == 0`. Harmed: queued depositors, cancellers, claimants, if their exits stop. Functions: `requestDepositCancellation`, `processPendingDepositCancellations`, `claim`, `transfer`. [NatSpec 530-536]
- **TS-17** Actor: loss manager. Lever: an `impair` that reverts although its documented preconditions hold, so a real loss cannot be realized. Harmed: remaining holders, as redeemers keep exiting at the stale `chi`. Functions: `impair`. [NatSpec 526-530]
- TS-5 covers pause; TS-11 covers unpause.

### Two roles, one address
- Depositor = redeemer: TS-3.
- Owner = operator: the operator can already cancel any request (D-13). Owning a request adds no power. No scenario.
- The vault as owner or receiver: transfers to the vault revert, its status cannot be set, and it never calls request functions [README 7] [NatSpec 559]. No scenario.
- The savings vault as owner: spark-vaults-v2 never calls `requestDeposit` (A-1) [ANA §4.2]. No scenario.
- The vault as savings TAKER: `requestDeposit` reverts by A-7. This is a deployment check, not a contract property.

## 5. Prioritized property list

35 properties: 8 `RE-CHECK`, 22 `NEW`, 5 `KNOWN-VIOLATION`. VERIFIED means the good statement holds.

| ID | title | sort | component | statement | harmed if false | class | priority | status | refs |
|---|---|---|---|---|---|---|---|---|---|
| P-01 | total_supply_equals_sum_of_balances | invariant | ERC-20 | `totalSupply` equals the sum of `balanceOf` over all accounts. | Holders, solvency | conservation | P1 | RE-CHECK | I-1; base for P-09, P-14; kept from [UNM] as a dependency |
| P-02 | vault_balance_equals_pending_redeem_shares | invariant | redeem queue | `balanceOf[vault]` equals `pendingRedeemShares`. | Queued redeemers | conservation | P1 | RE-CHECK | I-2; base for P-10, P-21; [UNM] |
| P-03 | pending_deposit_total_matches_queue | invariant | deposit queue | `pendingDepositSavingsShares` equals the sum of unfilled shares of deposit entries at index ≥ `processedDepositCount`. | Queued depositors | conservation | P1 | RE-CHECK | I-3; base for P-09, P-15, P-28; [UNM] |
| P-04 | pending_cancellation_total_matches_queue | invariant | cancellation queue | `pendingCancelledDepositSavingsShares` equals the sum of unfilled shares of cancellation entries at index ≥ `processedDepositCancellationCount`. | Cancellers | conservation | P1 | RE-CHECK | I-4; base for P-09, P-15, P-26; [UNM] |
| P-05 | pending_redeem_total_matches_queue | invariant | redeem queue | `pendingRedeemShares` equals the sum of unfilled shares of redeem entries at index ≥ `processedRedeemCount`. | Queued redeemers | conservation | P1 | RE-CHECK | I-5; base for P-09, P-25; [UNM] |
| P-06 | total_claimable_equals_sum_of_claimable | invariant | payouts | `totalClaimable` equals the sum of `claimableAssetsOf` over all accounts. | Claimants | conservation | P1 | RE-CHECK | I-6; base for P-07, P-09; [UNM] |
| P-07 | claimable_assets_are_backed | invariant | payouts | The vault's asset balance is at least `totalClaimable`. | Claimants | conservation | P1 | RE-CHECK | I-7; [ANA §2.2] |
| P-08 | processed_entries_are_empty | invariant | queues | In each queue, the head counter is at most the length, and every entry below it has zero shares. | All queued users | conservation | P2 | RE-CHECK | I-8; base for P-11, P-27; [UNM] |
| P-09 | unprivileged_call_creates_no_value_for_caller | attack_vector | all | For every vault method except `transferFrom` with caller ≠ `from`, a call by an account with no role does not raise that account's position value. Position value = its asset balance + its claimable assets + the savings value of its pending deposit and cancellation shares + the value at `nowChi` of its balance plus its pending redeem shares. Measure before and after at the same `nowChi` and savings price. | Holders, solvency | conservation | P1 | NEW | TS-1; I-1, I-3 to I-6; strict |
| P-10 | shares_leave_only_with_owner_consent | safety_property | ERC-20 | For every method and every account `a` other than the vault: if `balanceOf[a]` falls, then the caller is `a`, or the caller's allowance from `a` before the call was at least the decrease. | Holders | attacker | P1 | NEW | TS-1; I-23 |
| P-11 | request_shares_never_increase | safety_property | queues | For every method, every queue and every index below the queue length before the call, the entry's unfilled shares do not increase. | Holders, solvency (double payment) | conservation | P1 | NEW | TS-1; I-10 |
| P-12 | request_owner_never_changes_while_pending | safety_property | queues | For every method, every queue and every entry with nonzero unfilled shares after the call, its owner is the same as before the call. | Depositors, cancellers, redeemers | attacker | P1 | NEW | TS-2; I-11, I-28 |
| P-13 | operator_cancellation_keeps_deposit_owner | safety_property | cancellation queue | For every caller, including `OPERATOR_ROLE`, the cancellation entry created by `requestDepositCancellation(id, s)` has the owner of deposit request `id`. | Depositors | attacker | P1 | NEW | TS-2; I-11; D-13 |
| P-14 | pause_freezes_total_supply | safety_property | pause | For every method, if `paused` is true before and after the call, `totalSupply` is unchanged. | Holders (loss base moves before `impair`) | lifecycle | P1 | NEW | TS-5; I-24 |
| P-15 | pause_freezes_free_backing | safety_property | pause, liquidity | For every vault method except `take`, if `paused` is true before and after the call, the signed value `savings.balanceOf(vault) − pendingDepositSavingsShares − pendingCancelledDepositSavingsShares` is unchanged. | Holders | going-first | P1 | NEW | TS-5; D-6, D-12 |
| P-16 | self_funded_redeem_cannot_shift_impairment | attack_vector | redeem queue, impairment | Start: not paused; the vault holds zero savings shares; account M is `REGISTERED` with balance ≥ R ≥ `minRedeem`; holder B takes no action; L is a loss that exists before the sequence. Trace A: M `requestRedeem(R)`; M `requestDeposit(D)`; operator `processPendingRedeems(x, n)`; `pause`; `impair(L)`. Trace B: the same without M's deposit. B's share value at the end of A is at least B's share value at the end of B, minus T-5. | Remaining holders | going-first | P1 | KNOWN-VIOLATION | TS-3; SPK-01 (PLB-01); F01; T-5. Expected to fail under D-6. The bare free-backing bound is not listed, because its negation is D-6. |
| P-17 | deposit_filled_before_impair_bears_no_prior_loss | attack_vector | deposit queue, impairment | Start: not paused; a non-cancelled deposit request of `REGISTERED` owner E is at the head; capacity is free; L is a loss that exists before the sequence. Trace A: `processPendingDeposits`; `pause`; `impair(L)`. Trace B: `pause`; `impair(L)`; `unpause`; `processPendingDeposits` with the same arguments. E's share value at the end of A is at least E's share value at the end of B, minus T-2 and T-5. | Queued depositor | staleness | P1 | KNOWN-VIOLATION | TS-4; L-17 (CS SC7); README 36; T-2, T-5 |
| P-18 | set_vsr_is_not_retroactive | safety_property | rate | A successful `setVSR` leaves `nowChi` unchanged in the block of the call. | Holders, queued redeemers | staleness | P2 | NEW | TS-13; I-25 |
| P-19 | impair_succeeds_when_preconditions_hold | safety_property | impairment | `impair(L)` by `LOSS_MANAGER_ROLE` does not revert when paused, `totalSupply > 0`, `0 < L ≤ totalAssets()` after accrual, and `drip` does not revert. | Remaining holders | lifecycle | P2 | NEW | TS-17; NatSpec 526-530 |
| P-20 | deposit_split_fills_never_mint_more | attack_vector | deposit queue | From the same start state, in one block, with no savings price change between calls: two `processPendingDeposits` calls that fill s1 then s2 savings shares of one request mint in total no more vault shares than one call that fills s1 + s2. | Holders | rounding | P2 | NEW | TS-7; T-10; A-13 |
| P-21 | redeem_split_fills_never_pay_more | attack_vector | redeem queue | From the same start state, in one block, with no savings price change between calls: two `processPendingRedeems` calls that fill r1 then r2 shares of one request pay in total, directly or as a claim, no more assets than one call that fills r1 + r2. | Holders | rounding | P2 | NEW | TS-7; T-10; A-13 |
| P-22 | redeem_split_requests_never_lower_fee | attack_vector | redeem fee | From the same start state, in one block: two `requestRedeem` calls of s1 and s2 by one account burn in total at least the fee that one `requestRedeem(s1 + s2)` burns. | Holders | fees | P3 | NEW | TS-14; T-4, T-10 |
| P-23 | redeem_fee_rate_locked_at_request | safety_property | redeem fee | From the same start state with a pending redeem request: running `setRedeemFeeRate(x)` before `processPendingRedeems` does not change that request's unfilled shares after processing, nor the assets paid for it. | Queued redeemer | fees | P3 | NEW | TS-15; D-14; L-04 |
| P-24 | deposit_processing_makes_progress | safety_property | deposit queue | `processPendingDeposits(m, n)` by `OPERATOR_ROLE` does not revert, and raises `processedDepositCount` or lowers the head entry's unfilled shares, when: not paused; m ≥ 1; n ≥ 1; a pending entry exists; the first non-cancelled pending entry has a `REGISTERED` owner, or every visited entry is cancelled; `nowChi > 0`; `savings.convertToShares(convertToAssets(availableCapacity())) ≥ 1`. | All queued depositors | not-blocked | P2 | NEW | TS-9; D-4 kept in conditions |
| P-25 | redeem_processing_makes_progress | safety_property | redeem queue | `processPendingRedeems(m, n)` by `OPERATOR_ROLE` does not revert, and raises `processedRedeemCount` or lowers the head entry's unfilled shares, when: not paused; m ≥ 1; n ≥ 1; a pending entry exists; `nowChi > 0`; `convertToShares(availableLiquidAssets()) ≥ 1`. This holds also when the asset transfer to the head owner reverts. | All queued redeemers | not-blocked | P2 | NEW | TS-9; A-2, A-3, A-10; L-09 |
| P-26 | cancellation_processing_makes_progress | safety_property | cancellation queue | `processPendingDepositCancellations(m, n)` by `OPERATOR_ROLE` does not revert, and raises `processedDepositCancellationCount` or lowers the head entry's unfilled shares, when: m ≥ 1; n ≥ 1; a pending entry exists; `savings.maxRedeem(vault) ≥ 1`. This holds paused or not, for every `chi` including zero, and also when the asset transfer to the head owner reverts. | Cancellers | not-blocked | P2 | NEW | TS-9, TS-16; A-2, A-3, A-10; D-12 |
| P-27 | queue_heads_never_move_back | safety_property | queues | For every method, `processedDepositCount`, `processedDepositCancellationCount` and `processedRedeemCount` do not decrease. | All queued users (re-processing) | conservation | P2 | NEW | TS-9; I-9 |
| P-28 | registered_owner_can_always_cancel_in_full | safety_property | cancellation queue | `requestDepositCancellation(id, s)` by the owner of deposit request `id` does not revert when the owner is `REGISTERED`, `id` is below the queue length, and `s` equals the request's unfilled shares with `s > 0`. This holds paused or not and for every `chi`. | Queued depositor | not-blocked | P2 | NEW | TS-10; README 82; D-12 |
| P-29 | full_impairment_keeps_exits_open | safety_property | impairment, lifecycle | For `claim`, `transfer`, `transferFrom`, `requestDepositCancellation` and `processPendingDepositCancellations`: if the call succeeds from a state with `chi > 0`, the same call succeeds from the state that differs only by `chi == 0`. | Depositors, cancellers, claimants, holders | lifecycle | P2 | NEW | TS-16; D-8; design §8 `chi == 0` group |
| P-30 | partial_cancellation_keeps_queue_position | safety_property | cancellation queue | After a successful partial `requestDepositCancellation(id, s)`, deposit request `id` keeps its index, owner and timestamp, and `processedDepositCount` is unchanged. | Queued depositor | going-first | P3 | NEW | TS-6; README 50 |
| P-31 | partially_trusted_roles_never_left_empty | safety_property | roles | For `OPERATOR_ROLE` and for `UNPAUSER_ROLE`: no call by an account without `DEFAULT_ADMIN_ROLE` lowers the role's member count from at least one to zero. | All queued users; holders while paused | attacker | P2 | KNOWN-VIOLATION | TS-11; M-02 (CS §4.1) |
| P-32 | deposit_request_queues_nonzero_savings_shares | safety_property | deposit queue | Every successful `requestDeposit` appends an entry with nonzero savings shares. | Depositor | empty-state | P1 | KNOWN-VIOLATION | TS-8; C10 (CS #004); Q-10. Fails only if the savings model can mint zero shares for a dust deposit [ASSUMPTION] |
| P-33 | third_party_zero_transfer_from_reverts | attack_vector | ERC-20 | `transferFrom(from, to, amount)` by a caller other than `from` reverts when `allowance[from][caller]` is zero, for every amount, zero included. | Accounts named as `from` (spoofed transfers) | attacker | P1 | KNOWN-VIOLATION | TS-12; SPK-02; Q-7 |
| P-34 | permit_signature_binds_all_fields | safety_property | permit | From the same state, two successful signature-bytes `permit` calls for the same owner without code and with the same signature bytes have the same spender, value and deadline. | Permit owner | attacker | P3 | NEW | TS-12; L-12; partial in previous run [ANA §4.1] |
| P-35 | contract_owner_permit_requires_magic_value | safety_property | permit | A `permit` for an owner with code succeeds only if the owner's `isValidSignature` call succeeds and returns the ERC-1271 magic value in its first 32 bytes. | Contract owner | attacker | P3 | NEW | TS-12; NatSpec 750; partial in previous run [ANA §4.1] |

Checks:
- Each property names who is worse off if it is false (column "harmed if false").
- No property's negation is a `D-n` item. P-16 and P-17 compare loss outcomes. D-6 and D-10 allow the mechanisms; no `D-n` item allows the loss shift.
- P-24 keeps D-4 in its conditions, and P-28 keeps the `REGISTERED` requirement of D-3 and D-13.

## 6. Formalization guidance for the prover

**Sorts and verdicts**
1. VERIFIED means the good statement holds, for all three sorts.
2. An `attack_vector` is phrased as "the exploit is impossible". A counterexample is the exploit.

**Liveness**
1. Write liveness as "under conditions X, call Y does not revert". List X in full, as in P-24, P-25 and P-26.
2. Do not use reachability (`satisfy`) rules. Non-vacuity comes from the conf's `rule_sanity`.
3. For liveness, model the asset so that a transfer to one chosen receiver may revert (A-10). The redeem to the vault itself succeeds.

**Multi-step sequences**
1. Use at most 4 or 5 calls. Write each as an explicit step. Compare storage values before and after.
2. Ordering and split properties (P-16, P-17, P-20, P-21, P-22, P-23) compare two executions from the same start state. Save the start state, run trace A, restore, run trace B.
3. In P-16 and P-17, `impair(L)` is the explicit step that realizes a loss that exists at the start. Use the same `L` in both traces, and require that `impair(L)` succeeds in both.
4. In P-16, "the vault holds zero savings shares" models the taker having deployed all backing. Then only M's own deposit can fund her redeem.

**Loop bound**
1. Phrase queue properties per fill, per iteration or across calls (P-11, P-12, P-27). Do not depend on one call that processes the whole queue.
2. For the progress rules (P-24 to P-26), one visited entry is enough. `maxRequests = 1` is a valid instance.

**`_rpow`**
1. Summarize `_rpow` in **every** unit, in the shared scene, as a function that is monotone in the elapsed time and at or above RAY when `vsr ≥ RAY`.
2. If a unit cannot use the summary, state its elapsed-time bound in the property text. In the previous run, units without the summary pruned executions with more than about 16 seconds of accrual. [ANA §1.3, §4.3]

**Preconditions**
1. Do not add "amount > 0" or "shares > 0" preconditions unless the design requires them. Zero and dust were missed last time because of such preconditions. [ANA Q.4]
2. Design-required nonzero conditions are listed in the statements (for example P-28: a request with zero shares is a cancelled entry, D-15).

**Tolerances**
1. Use only `design.md` §7 tolerances, cited by ID.
2. P-09, P-20, P-21, P-22 and P-33 are strict.

**Per-property notes**
- P-09: keep a per-owner sum of unfilled shares for each queue with ghost bookkeeping. Convert the sum of balance and pending redeem shares once, not each part, so that rounding does not create false gains.
- P-10: exclude the vault account, whose escrow is burned by the queue.
- P-15: use a signed difference. After `take` the value can be negative.
- P-29: compare two states that differ only in the `chi` slot.
- P-31: use `getRoleMemberCount`. Calls by `DEFAULT_ADMIN_ROLE` are trusted and excluded.
- P-34: assume that one ECDSA signature recovers the same nonzero address for two different digests only with negligible probability. [ASSUMPTION]

## 7. Known issues and accepted behaviours

| ID | Summary | Status | Prover-checkable | Property |
|---|---|---|---|---|
| SPK-01 (PLB-01) | A holder funds her own redeem with a cancellable deposit before `impair` and shifts her loss to other holders | finding (Low) | yes | P-16 |
| SPK-02 | Zero-amount `transferFrom` succeeds with no allowance from any non-`FROZEN` address | finding (Info) | yes (revert behaviour) | P-33 |
| SPK-03 | Integration: pause signal, falling `chi`, fee-blind price, freeze reach | finding (Info) | no (integration) | — |
| SPK-04 | ALM `take` units, stranded USDC repayments, TAKER refill | finding (Info) | no (integration) | — |
| SPK-05 | Cancellation event has no initiator; full cancel races a partial fill | finding (Info) | no (event; stale read) | — |
| SPK-06 | Documentation that can mislead integrators | finding (Info) | no (docs) | P-33 covers part (d) |
| M-01 | Pooled backing (CS SC5) | known (D-6) | yes | P-15, P-16 |
| M-02 | Exits operator-gated; a role can lose its last member | known (CS §4.1) | yes | P-31 |
| M-03 | Compliance gate only at entry and exit | known (D-3) | yes | — (negation is D-3) |
| M-04 | Storage layout break rc.1 → beta.2 | known | no | — |
| L-01 | `setVSRBounds` leaves `vsr` out of bounds | design (D-1) | yes | — (negation is D-1) |
| L-02 | `setMaxRedeemFeeRate` leaves the fee above the cap | design (D-2) | yes | — (negation is D-2) |
| L-03 | `impair` double floor | dropped (T-5) | yes | — (previous run F06) |
| L-04 | Fee setter front-runs a request | known (CS #004) | partly | P-23 (queued requests) |
| L-05 | Non-`REGISTERED` head blocks deposits | design (D-4) | yes | P-24 keeps D-4 as a condition |
| L-06 | Balance below `minRedeem` cannot be redeemed | design (D-5) | yes | — (negation is D-5) |
| L-07 | Queue dust | known (CS #002) | yes | P-20, P-21 |
| L-08 | Unbounded view getters | known (CS #005) | no (gas) | — |
| L-09 | USDC blacklist or pause | known (CS SC8) | partly | P-25, P-26 (owner blacklist) |
| L-10 | spUSDC dependency, infinite approval | known | no (trust) | — |
| L-11 | Reentrancy lead | dropped | no (A-14) | — |
| L-12 | Permit binding, EIP-7702 | dropped | yes | P-34, P-35 |
| L-13 | Permissionless `requestRegistration` | dropped | yes | — (previous run) |
| L-14 | `FROZEN` funds consume capacity | dropped (design) | yes | — |
| L-15 | Stray tokens, no sweep | dropped (D-9) | yes | — (negation is D-9) |
| L-16 | No gain booking, silent insolvency | known (D-11) | no (off-chain backing) | — |
| L-17 | Insider ordering around pause and `impair` | known (CS SC7) | yes | P-17 |
| L-18 | Overflow horizons | dropped | no (out of scope) | — |
| C2, C3 | Pause-window pricing, falling `chi`, partial ERC-4626 surface | merged into SPK-03 | no | — |
| C4(a) | Freeze reach into pooled custody | merged into SPK-03 | no | — |
| C5, XRY-01, XRY-02 | Live staging proxies, tag order, layout breaks | ops | no | — |
| C6 | ALM `take` unit mismatch | SPK-04 | no | — |
| C7 | Shared spUSDC buffer drainable by third parties | known (Certora rc.1) | no (multi-contract) | — |
| C8 | Role topology in one planner key | ops | no | — |
| C9 | Fee-on-transfer asset | excluded | no (A-9) | — |
| C10 | Zero-share and dust deposit requests | known (CS #004) | yes | P-32 |
| C11 | Unit and minimum-parameter consistency | known (CS SC2, SC6) | no (config) | — |
| C12 | Redeem requests not cancellable | design (D-7) | yes | — (negation is D-7) |
| C13 | Cosmetic documentation | noise | no | — |

## 8. What the previous run already covers

All 79 verified properties hold within its bounds: at most 3 fills per call, and about 16 seconds of accrual in 7 units [ANA §1.3]. Do not spend budget again on:
- the ledger and queue-sum invariants (re-checked here only as dependencies, P-01 to P-08);
- per-fill value bounds: deposit, redeem and cancellation fills neither overpay nor underpay beyond rounding;
- compliance gates: only `WARDEN_ROLE` sets status; `FROZEN` balances and claims are immobile; mints and direct payouts only to `REGISTERED`;
- request gating and fee accounting at request time;
- role gating of all setters, `vsr` and fee caps, nonzero minimums, initialize-once, upgrade authorization;
- pause blocking exactly the four deposit and redeem paths, and leaving the other paths open;
- `impair` preconditions ("only if" direction), `chi` changes only by accrual or `impair`, conversion round trips and monotonicity;
- donation immunity over five paths, and the zero-allowance pull of savings shares and assets;
- `claim` exactness, `claim` blocked for `FROZEN`, fallback credit equal to assets received, a failed direct payout not blocking the queue;
- `operator_can_always_fully_cancel`, and within-call FIFO for all three queues.
