# AutoProver properties not mentioned in AUTOPROVER_ANALYSIS.md

For the FV reviewer: these are the properties from the spPRIME AutoProver run (`spark-prime-vault/certora/`) that `AUTOPROVER_ANALYSIS.md` never names. That file only discusses properties that were violated, partially verified, debated, or quoted as an example.

## Counts

- The run has **88** properties: 79 verified, 7 violated, 2 partially verified.
- **24** are named in the analysis by property id.
- **4** are named only by their CVL rule name (listed at the end).
- **60 are not mentioned at all.** They are listed below. **All 60 are VERIFIED.**

## Method

A property counts as mentioned if its id or any of its rule names appears as a whole word in `AUTOPROVER_ANALYSIS.md`. Sources:
- property ids and verdicts: `report/verification-results.json`
- statements: `properties/<unit>.property-suite.json`
- per-unit rules and helpers: `properties/<unit>.property_rules.json`

The 85 helper rules (satisfy witnesses and lemmas) are out of scope here. Find them under `helper_rules` in each `<unit>.property_rules.json`.

## Caveats for reading "VERIFIED" (from the quorum review)

1. **Queue processing is only checked for short calls.**
   - The prover unrolls loops 3 times (`loop_iter 3` + `optimistic_loop`).
   - So every rule that reaches `processPending*` is verified only for calls with at most 3 fills (4 queue entries visited).
   - `verification-results.json` still labels these results `exact`.
   - Longer queues were covered by the fuzz and invariant campaign (`campaign/SCOREBOARD.md`), not by the prover.
2. **Most units only cover very short accrual times.**
   - `_rpow` is summarized only in the `rate-accumulator-and-loss-realization` and `payouts-claims-and-liquidity` units.
   - In the other units its assembly loop is unrolled, which prunes executions with more than about 16 seconds of unaccrued time.
3. **Invariants are assumed in other units.**
   - Rules use `requireInvariant` on invariants proven in the `invariants` unit.
   - Each such result depends on that invariant run (see `invariant_dependencies_conditional` in the rules files).

## account-status-and-compliance (7)

| Property id | Statement | Rule(s) | Spec |
|---|---|---|---|
| `only_warden_changes_status` | accountStatusOf changes only through setAccountStatus called by WARDEN_ROLE. | `only_warden_changes_status` | account-status-and-compliance.spec |
| `status_of_zero_and_vault_never_set` | setAccountStatus reverts for the zero address and for the vault's own address. | `setAccountStatus_reverts_for_vault`, `setAccountStatus_reverts_for_zero_address` | account-status-and-compliance.spec |
| `frozen_balance_is_immutable` | For every method, the share balance of an account that is FROZEN before and after the call is unchanged. | `frozen_balance_is_immutable` | account-status-and-compliance.spec |
| `frozen_claimable_never_decreases` | For every method, claimableAssetsOf of an account that is FROZEN before and after the call does not decrease. | `frozen_claimable_never_decreases` | account-status-and-compliance.spec |
| `frozen_accounts_cannot_move_tokens` | transfer and transferFrom revert when the sender, the receiver, or the transferFrom caller is FROZEN. | `transferFrom_reverts_if_caller_frozen`, `transferFrom_reverts_if_receiver_frozen`, `transferFrom_reverts_if_sender_frozen`, `transfer_reverts_if_receiver_frozen`, `transfer_reverts_if_sender_frozen` | account-status-and-compliance.spec |
| `only_registered_create_requests` | A new deposit or redemption request is appended only for a caller that is REGISTERED; a new cancellation request is appended only when the caller is OPERATOR_ROLE or the REGISTERED owner. | `only_operator_or_registered_owner_append_cancellations`, `only_registered_append_deposit_requests`, `only_registered_append_redeem_requests` | account-status-and-compliance.spec |
| `minted_shares_only_to_registered` | For every method, an account's share balance increases by minting only if the account is REGISTERED. | `minted_shares_only_to_registered` | account-status-and-compliance.spec |

## administration-and-pausing (2)

| Property id | Statement | Rule(s) | Spec |
|---|---|---|---|
| `pause_blocks_deposits_and_redemptions` | While paused, requestDeposit, requestRedeem, processPendingDeposits and processPendingRedeems revert. | `paused_blocks_processPendingDeposits`, `paused_blocks_processPendingRedeems`, `paused_blocks_requestDeposit`, `paused_blocks_requestRedeem` | administration-and-pausing.spec |
| `pause_keeps_exits_and_transfers_open` | Whether the vault is paused does not affect whether claim, transfer, transferFrom, take, drip or setAccountStatus succeed. | `pause_does_not_affect_claim`, `pause_does_not_affect_drip`, `pause_does_not_affect_setAccountStatus`, `pause_does_not_affect_take`, `pause_does_not_affect_transfer`, `pause_does_not_affect_transferFrom` | administration-and-pausing.spec |

## deposit-cancellation-queue (6)

| Property id | Statement | Rule(s) | Spec |
|---|---|---|---|
| `cancellation_never_exceeds_unfilled` | requestDepositCancellation never moves more savings shares than the request's unfilled shares, and moves exactly the requested amount. | `cancellationMovesExactlyRequestedWithinUnfilled` | deposit-cancellation-queue.spec |
| `cancellation_conserves_pending_savings_shares` | requestDepositCancellation leaves pendingDepositSavingsShares + pendingCancelledDepositSavingsShares unchanged and moves exactly the cancelled amount between them. | `cancellationConservesPendingSavingsShares` | deposit-cancellation-queue.spec |
| `partial_cancellation_respects_minimum` | A cancellation that leaves a nonzero remainder in the deposit request moves at least minDepositCancellation savings shares. | `partialCancellationRespectsMinimum` | deposit-cancellation-queue.spec |
| `owner_can_cancel_while_paused` | Whether the vault is paused does not affect whether requestDepositCancellation or processPendingDepositCancellations succeeds. | `pausedDoesNotAffectProcessPendingDepositCancellations`, `pausedDoesNotAffectRequestDepositCancellation` | deposit-cancellation-queue.spec |
| `cancellation_fills_are_fifo` | processPendingDepositCancellations never reduces a cancellation request while an earlier cancellation request still has unfilled shares. | `cancellationFillsAreFifo` | deposit-cancellation-queue.spec |
| `cancellation_fills_bounded_by_redeemable` | processPendingDepositCancellations redeems in total no more savings shares than min(maxSavingsShares, savings.maxRedeem(vault)) at call time. | `cancellationFillsBoundedByRedeemable` | deposit-cancellation-queue.spec |

## deposit-queue (10)

| Property id | Statement | Rule(s) | Spec |
|---|---|---|---|
| `deposit_request_gating` | requestDeposit succeeds only when the vault is not paused, the caller is REGISTERED and assets >= minDeposit. | `requestDepositGating` | deposit-queue.spec |
| `deposit_request_records_received_savings_shares` | A successful requestDeposit(assets) pulls exactly assets from the caller, appends one deposit request owned by the caller holding exactly the savings shares the savings vault minted for it, and raises pendingDepositSavingsShares by the same amount. | `requestDepositRecordsReceivedSavingsShares` | deposit-queue.spec |
| `deposit_fill_never_exceeds_capacity` | After processPendingDeposits, totalSupply <= maxCapacity whenever totalSupply <= maxCapacity held before; when totalSupply >= maxCapacity before, no shares are minted. | `depositFillKeepsSupplyWithinCapacity`, `depositFillMintsNothingWhenFull` | deposit-queue.spec |
| `deposit_fill_mints_only_to_registered_owners` | processPendingDeposits mints vault shares only to owners whose status is REGISTERED at processing time. | `depositFillMintsOnlyToRegistered` | deposit-queue.spec |
| `deposit_fill_does_not_overpay` | For each deposit fill, the asset value (at the current chi) of the vault shares minted does not exceed the asset value of the savings shares consumed. | `depositFillDoesNotOverpay` | deposit-queue.spec |
| `deposit_fill_does_not_underpay_beyond_rounding` | For each deposit fill, the vault shares minted equal convertToShares of the savings shares' asset value rounded down, so the depositor loses at most the rounding of two floor divisions. | `depositFillLossBoundedByTwoFloors`, `depositFillMintsRoundedDownValue` | deposit-queue.spec |
| `deposit_fills_are_fifo` | processPendingDeposits never reduces the shares of a deposit request while an earlier, not fully cancelled request in the queue still has unfilled shares. | `depositFillsAreFifo` | deposit-queue.spec |
| `deposit_fill_keeps_partial_entry_at_head` | After processPendingDeposits, every request before processedDepositCount has zero shares, and a partially filled request is at index processedDepositCount. | `depositPartialFillStaysAtHead`, `depositProcessedEntriesAreEmpty` | deposit-queue.spec |
| `deposit_processing_preserves_other_balances` | processPendingDeposits changes the share balance only of owners of filled requests, and changes no claimable balance or account status. | `depositProcessingPreservesOtherBalances` | deposit-queue.spec |
| `capacity_setter_bounds` | setCapacity succeeds only for OPERATOR_ROLE and capacity <= type(uint128).max, and sets maxCapacity to the value. | `setCapacityBounds` | deposit-queue.spec |

## erc20-and-permit (6)

| Property id | Statement | Rule(s) | Spec |
|---|---|---|---|
| `transfer_moves_exact_amount` | A successful transfer or transferFrom of amount from a to b (a != b) decreases balanceOf[a] by amount, increases balanceOf[b] by amount, and leaves totalSupply unchanged. | `transfer_moves_exact_amount_transfer`, `transfer_moves_exact_amount_transferFrom` | erc20-and-permit.spec |
| `transfer_to_zero_or_vault_reverts` | transfer and transferFrom revert when the receiver is the zero address or the vault. | `transfer_to_zero_or_vault_reverts_transfer`, `transfer_to_zero_or_vault_reverts_transferFrom` | erc20-and-permit.spec |
| `transfer_from_respects_allowance` | transferFrom by a spender other than from succeeds only if allowance >= amount, decreases a finite allowance by exactly amount, and leaves an infinite allowance unchanged. | `transfer_from_respects_allowance` | erc20-and-permit.spec |
| `third_party_balances_unaffected` | transfer, transferFrom, approve and permit change no balance other than the sender's and the receiver's. | `third_party_balances_unaffected_approve_permit`, `third_party_balances_unaffected_transfer`, `third_party_balances_unaffected_transferFrom` | erc20-and-permit.spec |
| `total_supply_changes_only_through_queues` | totalSupply changes only in processPendingDeposits (mint), requestRedeem (fee burn) and processPendingRedeems (burn). | `total_supply_change_direction_in_queue_functions`, `total_supply_changes_only_through_queues` | erc20-and-permit.spec |
| `approve_sets_allowance` | approve(spender, amount) sets allowance[caller][spender] to amount and changes no other allowance. | `approve_sets_allowance` | erc20-and-permit.spec |

## invariants (11)

| Property id | Statement | Rule(s) | Spec |
|---|---|---|---|
| `total_supply_equals_sum_of_balances` | totalSupply equals the sum of balanceOf over all accounts. | `total_supply_equals_sum_of_balances` | invariants.spec |
| `vault_balance_equals_pending_redeem_shares` | balanceOf[vault] equals pendingRedeemShares. | `vault_balance_equals_pending_redeem_shares` | invariants.spec |
| `pending_deposit_total_matches_queue` | pendingDepositSavingsShares equals the sum of shares of deposit requests at indices >= processedDepositCount. | `pending_deposit_total_matches_queue` | invariants.spec |
| `pending_cancellation_total_matches_queue` | pendingCancelledDepositSavingsShares equals the sum of shares of cancellation requests at indices >= processedDepositCancellationCount. | `pending_cancellation_total_matches_queue` | invariants.spec |
| `pending_redeem_total_matches_queue` | pendingRedeemShares equals the sum of shares of redemption requests at indices >= processedRedeemCount. | `pending_redeem_total_matches_queue` | invariants.spec |
| `total_claimable_equals_sum_of_claimable` | totalClaimable equals the sum of claimableAssetsOf over all accounts. | `total_claimable_equals_sum_of_claimable` | invariants.spec |
| `processed_counters_within_queue_lengths` | processedDepositCount, processedDepositCancellationCount and processedRedeemCount never exceed the length of their queue. | `processed_counters_within_queue_lengths` | invariants.spec |
| `processed_entries_are_empty` | Every request at an index below its queue's processed counter has zero shares. | `processed_cancellation_entries_are_empty`, `processed_deposit_entries_are_empty`, `processed_redeem_entries_are_empty` | invariants.spec |
| `zero_and_vault_status_is_none` | accountStatusOf[address(0)] and accountStatusOf[vault] are NONE. | `zero_and_vault_status_is_none` | invariants.spec |
| `max_capacity_fits_uint128` | maxCapacity <= type(uint128).max. | `max_capacity_fits_uint128` | invariants.spec |
| `total_supply_fits_uint128` | totalSupply <= type(uint128).max. | `total_supply_fits_uint128` | invariants.spec |

## payouts-claims-and-liquidity (6)

| Property id | Statement | Rule(s) | Spec |
|---|---|---|---|
| `direct_payout_only_to_registered` | processPendingDepositCancellations and processPendingRedeems never increase the underlying asset balance of an owner whose status is not REGISTERED. | `directPayoutOnlyToRegistered` | payouts-claims-and-liquidity.spec |
| `claim_pays_owner_exactly` | A successful claim(owner) transfers exactly the pre-call claimableAssetsOf[owner] to owner, sets it to zero, decreases totalClaimable by the same amount and changes no other account's claimable balance. | `claimPaysOwnerExactly` | payouts-claims-and-liquidity.spec |
| `claim_blocked_for_frozen` | claim reverts when the caller or the owner is FROZEN. | `claimBlockedForFrozen` | payouts-claims-and-liquidity.spec |
| `claim_always_possible_for_non_frozen` | claim(owner) succeeds for any non-FROZEN caller and non-FROZEN owner with nonzero claimable assets, provided the asset transfer to owner succeeds. | `claimAlwaysPossibleForNonFrozen` | payouts-claims-and-liquidity.spec |
| `only_taker_and_queues_move_savings_shares_out` | The vault's savings share balance decreases only through take (TAKER_ROLE), processPendingDepositCancellations or processPendingRedeems. | `onlyTakerAndQueuesMoveSavingsSharesOut`, `onlyTakerAndQueuesMoveSavingsSharesOutTransferFrom` | payouts-claims-and-liquidity.spec |
| `take_bounded_by_balance` | take succeeds only for TAKER_ROLE and an amount not exceeding the vault's savings share balance, and transfers exactly that amount to the caller. | `takeBoundedByBalance` | payouts-claims-and-liquidity.spec |

## rate-accumulator-and-loss-realization (6)

| Property id | Statement | Rule(s) | Spec |
|---|---|---|---|
| `accrual_does_not_move_balances_or_queues` | drip changes no share balance, total supply, queue entry, pending total or claimable balance; it only updates chi and rho. | `drip_does_not_move_balances_or_queues` | rate-accumulator-and-loss-realization.spec |
| `vsr_bounds_stay_valid` | For every method, if RAY <= minVSR <= maxVSR <= MAX_VSR holds before the call, it holds after the call. | `vsr_bounds_stay_valid` | rate-accumulator-and-loss-realization.spec |
| `only_operator_changes_vsr` | Only an OPERATOR_ROLE holder can change vsr, and only DEFAULT_ADMIN_ROLE can change minVSR or maxVSR. | `only_admin_changes_vsr_bounds`, `only_operator_changes_vsr` | rate-accumulator-and-loss-realization.spec |
| `impair_preconditions` | impair succeeds only when called by LOSS_MANAGER_ROLE while paused, with 0 < assets <= totalAssets() and totalSupply > 0. | `impair_preconditions` | rate-accumulator-and-loss-realization.spec |
| `conversion_round_trip_does_not_create_value` | convertToShares(convertToAssets(s)) <= s and convertToAssets(convertToShares(a)) <= a for all s and a. | `conversion_round_trip_assets`, `conversion_round_trip_shares` | rate-accumulator-and-loss-realization.spec |
| `conversions_are_monotonic` | convertToAssets and convertToShares are non-decreasing in their input. | `convertToAssets_monotonic`, `convertToShares_monotonic` | rate-accumulator-and-loss-realization.spec |

## redemption-queue (6)

| Property id | Statement | Rule(s) | Spec |
|---|---|---|---|
| `redeem_request_gating` | requestRedeem succeeds only when the vault is not paused, the caller is REGISTERED and shares >= minRedeem. | `requestRedeemGating` | redemption-queue.spec |
| `redeem_request_fee_accounting` | A successful requestRedeem(shares) decreases the caller's balance by shares, burns exactly ceil(shares * redeemFeeRate / WAD), queues shares minus that fee for the caller, and raises pendingRedeemShares by the queued amount. | `requestRedeemBurnsExactFee`, `requestRedeemDebitsCaller`, `requestRedeemQueuesNetShares`, `requestRedeemRaisesPendingByQueued` | redemption-queue.spec |
| `redeem_fill_does_not_overpay` | For each redemption fill, the assets paid to the owner (directly or as claimable) do not exceed convertToAssets of the vault shares burned at the current chi. | `redeemFillDoesNotOverpay` | redemption-queue.spec |
| `redeem_fill_does_not_underpay_beyond_rounding` | For each redemption fill, the assets paid fall short of convertToAssets of the burned shares by at most the rounding of the share-to-savings-share conversion. | `redeemFillDoesNotUnderpayBeyondRounding` | redemption-queue.spec |
| `redeem_fills_are_fifo` | processPendingRedeems never reduces a redemption request while an earlier redemption request still has unfilled shares. | `redeemFillsAreFifo` | redemption-queue.spec |
| `escrowed_shares_leave_only_through_processing` | The vault's own share balance decreases only through processPendingRedeems (burn) or the fee burn in requestRedeem. | `escrowedSharesLeaveOnlyThroughProcessing` | redemption-queue.spec |

## Named in the analysis only by rule name

| Property id | Rule name(s) found in the analysis |
|---|---|
| `chi_changes_only_by_accrual_or_impairment` | `impair_never_increases_chi` |
| `impair_never_increases_value_per_share` | `impair_never_increases_chi` |
| `redeem_fills_bounded_by_liquidity` | `redeemPayoutBoundedByMaxWithdrawSharesBind` |
| `fallback_credit_matches_assets_received` | `blockedOwnerCreditedCancellations`, `blockedOwnerCreditedRedeems` |
