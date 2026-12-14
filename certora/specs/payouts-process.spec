import "payouts-and-liquidity.spec";

// The P-10 processor rule of payouts-and-liquidity.spec runs in this spec's slow part.
use rule net_backing_margin_processors;

/*************************************************************************************************
 * Fill observers
 *
 * A positive fill lowers the pending total of its queue and then, in the same
 * loop iteration, reads the owner of the entry being filled (SparkPrimeVault.sol
 * 393-401 and 436-448). The owner read that follows a pending decrease is the
 * owner of the filled entry.
 *************************************************************************************************/

ghost bool fillOpen;
ghost mapping(address => mathint) fillsOwnedBy;
ghost mathint burnFills;
ghost mathint burned0;
ghost mathint burned1;
ghost mathint burned2;
ghost mathint burned3;

hook Sstore currentContract.pendingRedeemShares uint256 newValue (uint256 oldValue) {
    if (oldValue > newValue) {
        fillOpen = true;
        if (burnFills == 0) { burned0 = oldValue - newValue; }
        else if (burnFills == 1) { burned1 = oldValue - newValue; }
        else if (burnFills == 2) { burned2 = oldValue - newValue; }
        else if (burnFills == 3) { burned3 = oldValue - newValue; }
        burnFills = burnFills + 1;
    }
}

hook Sstore currentContract.pendingCancelledDepositSavingsShares uint256 newValue (uint256 oldValue) {
    if (oldValue > newValue) {
        fillOpen = true;
    }
}

hook Sload address owner currentContract._redeemRequests[INDEX uint256 index].owner {
    if (fillOpen) {
        fillsOwnedBy[owner] = fillsOwnedBy[owner] + 1;
        fillOpen = false;
    }
}

hook Sload address owner currentContract._depositCancellationRequests[INDEX uint256 index].owner {
    if (fillOpen) {
        fillsOwnedBy[owner] = fillsOwnedBy[owner] + 1;
        fillOpen = false;
    }
}

// Each credit raises totalClaimable right after the owner's claimable
// (SparkPrimeVault.sol 990-991). At each rise, the watched owner's claimable
// must be unchanged or higher by exactly the credited amount.
ghost address creditWatch;
ghost mathint creditWatchLast;
ghost mathint creditsToWatch;
ghost bool creditsAdditive;

hook Sstore currentContract.totalClaimable uint256 newValue (uint256 oldValue) {
    if (newValue > oldValue) {
        mathint current = currentContract.claimableAssetsOf[creditWatch];
        creditsAdditive = creditsAdditive
            && (current == creditWatchLast || current == creditWatchLast + newValue - oldValue);
        creditsToWatch = creditsToWatch + current - creditWatchLast;
        creditWatchLast = current;
    }
}

function minOf(mathint x, mathint y) returns mathint {
    return x < y ? x : y;
}

// SparkVault v1.0.1 has no code path that calls requestDeposit or requestRedeem
// on spPRIME, so the savings vault never owns a request.
function requireOwnerIsNotSavings(address owner) {
    require owner != payoutSavings, "SparkVault never creates spPRIME requests";
}

function redeemFillSavingsShares(env e, mathint burned) returns mathint {
    if (burned == 0) {
        return 0;
    }
    return payoutSavings.convertToShares(e, convertToAssets(e, assert_uint256(burned)));
}

/*************************************************************************************************
 * P-14
 *************************************************************************************************/

/// @property payouts_reach_only_request_owners
rule payouts_reach_only_request_owners(method f, address account)
filtered { f -> f.contract == currentContract && isPayoutProcessor(f) } {
    env e;
    calldataarg args;
    require !fillOpen;
    mathint cash = payoutAsset.balanceOf[account];
    mathint credits = currentContract.claimableAssetsOf[account];
    mathint fills = fillsOwnedBy[account];
    f(e, args);
    bool paid = account != currentContract && account != payoutSavings && payoutAsset.balanceOf[account] > cash;
    bool credited = currentContract.claimableAssetsOf[account] > credits;
    assert (paid || credited) => fillsOwnedBy[account] > fills,
        "Proceeds accrue only to the owner of a request filled in the call";
}

/*************************************************************************************************
 * Per-fill accounting. A call with maxRequests == 1 makes exactly the head fill.
 * The loop body reads neither the stored head counter nor anything the earlier
 * iterations of the same call leave besides storage, so these rules over
 * arbitrary starting states cover every fill of a longer call.
 *************************************************************************************************/

/// @property each_fill_paid_once_and_consumes_savings_shares_once
rule cancellation_fill_paid_once_and_consumes_savings_shares_once(uint256 maxShares) {
    env e;
    requireSameBlockPrices(e);
    uint256 head = currentContract.processedDepositCancellationCount;
    require head < currentContract._depositCancellationRequests.length;
    address owner = currentContract._depositCancellationRequests[head].owner;
    requireInvariant cancellation_owners_are_ordinary(head);
    requireOwnerIsNotSavings(owner);
    mathint expectedShares = minOf(currentContract._depositCancellationRequests[head].shares,
        minOf(maxShares, payoutSavings.maxRedeem(e, currentContract)));
    mathint ownerAssets = payoutAsset.balanceOf[owner];
    mathint ownerCredit = currentContract.claimableAssetsOf[owner];
    mathint savingsAssets = payoutAsset.balanceOf[payoutSavings];
    mathint vaultSavings = payoutSavings.balanceOf[currentContract];

    processPendingDepositCancellations(e, maxShares, 1);

    mathint paid = savingsAssets - payoutAsset.balanceOf[payoutSavings];
    assert (payoutAsset.balanceOf[owner] == ownerAssets + paid && currentContract.claimableAssetsOf[owner] == ownerCredit)
        || (payoutAsset.balanceOf[owner] == ownerAssets && currentContract.claimableAssetsOf[owner] == ownerCredit + paid),
        "The fill is paid on exactly one route";
    assert payoutSavings.balanceOf[currentContract] == vaultSavings - expectedShares,
        "The fill consumes exactly its savings shares once";
}

/// @property each_fill_paid_once_and_consumes_savings_shares_once
rule redeem_fill_paid_once_and_consumes_savings_shares_once(uint256 maxShares) {
    env e;
    requireSameBlockPrices(e);
    uint256 head = currentContract.processedRedeemCount;
    require head < currentContract._redeemRequests.length;
    address owner = currentContract._redeemRequests[head].owner;
    requireInvariant redeem_owners_are_ordinary(head);
    requireOwnerIsNotSavings(owner);
    mathint ownerAssets = payoutAsset.balanceOf[owner];
    mathint ownerCredit = currentContract.claimableAssetsOf[owner];
    mathint savingsAssets = payoutAsset.balanceOf[payoutSavings];
    mathint vaultSavings = payoutSavings.balanceOf[currentContract];
    mathint pending = currentContract.pendingRedeemShares;

    processPendingRedeems(e, maxShares, 1);

    mathint burned = pending - currentContract.pendingRedeemShares;
    mathint paid = savingsAssets - payoutAsset.balanceOf[payoutSavings];
    assert (payoutAsset.balanceOf[owner] == ownerAssets + paid && currentContract.claimableAssetsOf[owner] == ownerCredit)
        || (payoutAsset.balanceOf[owner] == ownerAssets && currentContract.claimableAssetsOf[owner] == ownerCredit + paid),
        "The fill is paid on exactly one route";
    assert payoutSavings.balanceOf[currentContract] == vaultSavings - redeemFillSavingsShares(e, burned),
        "The fill consumes savings.convertToShares(convertToAssets(burned)) once";
}

/// @property each_fill_paid_once_and_consumes_savings_shares_once
rule cancellation_call_consumes_sum_of_fill_savings_shares(uint256 maxShares, uint256 maxRequests) {
    env e;
    mathint vaultSavings = payoutSavings.balanceOf[currentContract];
    mathint pending = currentContract.pendingCancelledDepositSavingsShares;
    processPendingDepositCancellations(e, maxShares, maxRequests);
    // Each cancellation fill deducts exactly its savings shares from the pending total.
    assert vaultSavings - payoutSavings.balanceOf[currentContract] == pending - currentContract.pendingCancelledDepositSavingsShares,
        "The call consumes the sum of its fills' savings shares";
}

/// @property each_fill_paid_once_and_consumes_savings_shares_once
rule redeem_call_consumes_sum_of_fill_savings_shares(uint256 maxShares, uint256 maxRequests) {
    env e;
    requireSameBlockPrices(e);
    require burnFills == 0;
    mathint vaultSavings = payoutSavings.balanceOf[currentContract];
    processPendingRedeems(e, maxShares, maxRequests);
    // The optimistic unrolling of loop_iter 3 admits up to four loop bodies.
    assert burnFills <= 4, "the unrolled loop bounds the fills of one call";
    mathint first = burnFills > 0 ? redeemFillSavingsShares(e, burned0) : 0;
    mathint second = burnFills > 1 ? redeemFillSavingsShares(e, burned1) : 0;
    mathint third = burnFills > 2 ? redeemFillSavingsShares(e, burned2) : 0;
    mathint fourth = burnFills > 3 ? redeemFillSavingsShares(e, burned3) : 0;
    assert vaultSavings - payoutSavings.balanceOf[currentContract] == first + second + third + fourth,
        "The call consumes the sum of its fills' savings shares";
}

/*************************************************************************************************
 * Direct route
 *************************************************************************************************/

/// @property direct_route_used_when_owner_can_receive
rule direct_route_used_for_cancellation_fill(uint256 maxShares) {
    env e;
    uint256 head = currentContract.processedDepositCancellationCount;
    require head < currentContract._depositCancellationRequests.length;
    address owner = currentContract._depositCancellationRequests[head].owner;
    requireOwnerIsNotSavings(owner);
    require currentContract.accountStatusOf[owner] == REGISTERED();
    // The asset transfer to the owner does not revert: AssetHarness._transfer, for an
    // amount the savings vault holds, reverts only for a zero or blocked receiver or
    // on receiver overflow.
    require owner != 0 && owner != payoutAsset.blockedReceiver;
    requireAssetLedger(payoutSavings, owner);
    mathint ownerAssets = payoutAsset.balanceOf[owner];
    mathint savingsAssets = payoutAsset.balanceOf[payoutSavings];
    mathint ownerCredit = currentContract.claimableAssetsOf[owner];
    mathint total = currentContract.totalClaimable;

    processPendingDepositCancellations(e, maxShares, 1);

    assert payoutAsset.balanceOf[owner] == ownerAssets + savingsAssets - payoutAsset.balanceOf[payoutSavings],
        "The owner receives the assets paid";
    assert currentContract.claimableAssetsOf[owner] == ownerCredit && currentContract.totalClaimable == total,
        "No credit is recorded";
}

/// @property direct_route_used_when_owner_can_receive
rule direct_route_used_for_redeem_fill(uint256 maxShares) {
    env e;
    uint256 head = currentContract.processedRedeemCount;
    require head < currentContract._redeemRequests.length;
    address owner = currentContract._redeemRequests[head].owner;
    requireOwnerIsNotSavings(owner);
    require currentContract.accountStatusOf[owner] == REGISTERED();
    // As above: the asset transfer to the owner does not revert.
    require owner != 0 && owner != payoutAsset.blockedReceiver;
    requireAssetLedger(payoutSavings, owner);
    mathint ownerAssets = payoutAsset.balanceOf[owner];
    mathint savingsAssets = payoutAsset.balanceOf[payoutSavings];
    mathint ownerCredit = currentContract.claimableAssetsOf[owner];
    mathint total = currentContract.totalClaimable;

    processPendingRedeems(e, maxShares, 1);

    assert payoutAsset.balanceOf[owner] == ownerAssets + savingsAssets - payoutAsset.balanceOf[payoutSavings],
        "The owner receives the assets paid";
    assert currentContract.claimableAssetsOf[owner] == ownerCredit && currentContract.totalClaimable == total,
        "No credit is recorded";
}

/*************************************************************************************************
 * Zero-asset fills. Premises outside the fill: the caller is an operator sending
 * no ether, redeems are not paused, and both accruals succeed at this timestamp
 * (each drip is idempotent within the block, so the processor's own drips are then
 * no-ops on the same state).
 *************************************************************************************************/

/// @property zero_asset_fill_neither_reverts_nor_credits
rule zero_asset_cancellation_fill(uint256 maxShares) {
    env e;
    env accrual;
    requireSameBlockPrices(e);
    require accrual.block.timestamp == e.block.timestamp && accrual.msg.value == 0;
    require hasRole(OPERATOR_ROLE(), e.msg.sender) && e.msg.value == 0;
    requireInvariant heads_within_queue_lengths();
    requireInvariant pending_cancellation_total_matches_queue();
    drip(accrual);
    payoutSavings.drip(accrual);
    uint256 head = currentContract.processedDepositCancellationCount;
    require head < currentContract._depositCancellationRequests.length;
    requireInvariant cancellation_units_only_in_pending_range(head);
    address owner = currentContract._depositCancellationRequests[head].owner;
    requireValidStatus(owner);
    mathint savingsShares = minOf(currentContract._depositCancellationRequests[head].shares,
        minOf(maxShares, payoutSavings.maxRedeem(e, currentContract)));
    require payoutSavings.convertToAssets(e, assert_uint256(savingsShares)) == 0, "the fill pays zero assets";
    mathint ownerCredit = currentContract.claimableAssetsOf[owner];
    mathint total = currentContract.totalClaimable;

    processPendingDepositCancellations@withrevert(e, maxShares, 1);

    assert !lastReverted, "A zero-asset fill does not revert";
    assert currentContract.claimableAssetsOf[owner] == ownerCredit && currentContract.totalClaimable == total,
        "A zero-asset fill credits nothing";
}

/// @property zero_asset_fill_neither_reverts_nor_credits
rule zero_asset_redeem_fill(uint256 maxShares) {
    env e;
    env accrual;
    requireSameBlockPrices(e);
    require accrual.block.timestamp == e.block.timestamp && accrual.msg.value == 0;
    require hasRole(OPERATOR_ROLE(), e.msg.sender) && e.msg.value == 0;
    require !currentContract.paused;
    requireInvariant heads_within_queue_lengths();
    requireInvariant pending_redeem_total_matches_queue();
    requireInvariant vault_balance_equals_pending_redeem_shares();
    requireInvariant total_supply_equals_sum_of_balances();
    drip(accrual);
    payoutSavings.drip(accrual);
    uint256 head = currentContract.processedRedeemCount;
    require head < currentContract._redeemRequests.length;
    requireInvariant redeem_units_only_in_pending_range(head);
    address owner = currentContract._redeemRequests[head].owner;
    requireValidStatus(owner);
    // A getter read links the vault's share balance to the supply ledger mirror.
    mathint escrowed = balanceOf(e, currentContract);
    mathint fillable = minOf(maxShares, convertToShares(e, availableLiquidAssets(e)));
    mathint burned = minOf(currentContract._redeemRequests[head].shares, fillable);
    mathint savingsShares = redeemFillSavingsShares(e, burned);
    require payoutSavings.convertToAssets(e, assert_uint256(savingsShares)) == 0, "the fill pays zero assets";
    mathint ownerCredit = currentContract.claimableAssetsOf[owner];
    mathint total = currentContract.totalClaimable;

    processPendingRedeems@withrevert(e, maxShares, 1);

    assert !lastReverted, "A zero-asset fill does not revert";
    assert currentContract.claimableAssetsOf[owner] == ownerCredit && currentContract.totalClaimable == total,
        "A zero-asset fill credits nothing";
}

/*************************************************************************************************
 * Credits accumulate
 *************************************************************************************************/

/// @property fallback_credits_accumulate_additively
rule fallback_credits_accumulate_additively(method f, method g, address owner)
filtered {
    f -> f.contract == currentContract && isPayoutProcessor(f),
    g -> g.contract == currentContract && isPayoutProcessor(g)
} {
    env first;
    env second;
    env claimer;
    calldataarg firstArgs;
    calldataarg secondArgs;
    uint256 prior = currentContract.claimableAssetsOf[owner];
    require creditWatch == owner && creditWatchLast == prior && creditsToWatch == 0 && creditsAdditive;
    f(first, firstArgs);
    g(second, secondArgs);
    assert creditsAdditive, "Each credit adds to the owner's claimable; nothing is overwritten or reduced";
    assert currentContract.claimableAssetsOf[owner] == prior + creditsToWatch, "Claimable equals prior plus credits";
    uint256 paid = claim(claimer, owner);
    assert paid == prior + creditsToWatch, "A later claim pays exactly the total";
}

/*************************************************************************************************
 * Slow comparisons of two runs
 *************************************************************************************************/

/// @property blocked_receiver_cannot_block_payout_queues
rule blocked_receiver_cannot_block_payout_queues(method f, address receiver)
filtered { f -> f.contract == currentContract && isPayoutProcessor(f) } {
    env operator;
    env controller;
    calldataarg args;
    require receiver != currentContract && receiver != payoutSavings;
    require payoutAsset.blockedReceiver != receiver;
    requireInvariant total_claimable_equals_sum_of_claimable();
    requireInvariant claimable_assets_are_backed();
    requireAssetLedger(currentContract, payoutSavings);
    require controller.msg.value == 0 && controller.msg.sender == payoutAsset.controller;
    require controller.block.timestamp == operator.block.timestamp && controller.block.number == operator.block.number;
    storage start = lastStorage;

    f@withrevert(operator, args);
    bool ordinarilySucceeds = !lastReverted;
    payoutAsset.setBlockedReceiver(controller, receiver) at start;
    f@withrevert(operator, args);
    bool blockedSucceeds = !lastReverted;
    assert ordinarilySucceeds => blockedSucceeds,
        "A receiver rejecting the asset cannot prevent this queue call from succeeding";
}

/// @property owner_status_never_blocks_or_changes_payout
rule owner_status_never_blocks_or_changes_payout(method f, uint256 entry, address other,
                                                 ISparkPrimeVault.AccountStatus status)
filtered { f -> f.contract == currentContract && isPayoutProcessor(f) } {
    env operator;
    env warden;
    calldataarg args;
    bool redeems = f.selector == sig:processPendingRedeems(uint256,uint256).selector;
    address owner = redeems ? currentContract._redeemRequests[entry].owner
                            : currentContract._depositCancellationRequests[entry].owner;
    // owner holds a pending entry in the queue f processes.
    require redeems
        ? (entry >= currentContract.processedRedeemCount && entry < currentContract._redeemRequests.length
           && currentContract._redeemRequests[entry].shares > 0)
        : (entry >= currentContract.processedDepositCancellationCount
           && entry < currentContract._depositCancellationRequests.length
           && currentContract._depositCancellationRequests[entry].shares > 0);
    requireInvariant redeem_owners_are_ordinary(entry);
    requireInvariant cancellation_owners_are_ordinary(entry);
    requireOwnerIsNotSavings(owner);
    requireValidStatus(owner);
    require redeems => !currentContract.paused;
    require other != owner;
    require other != currentContract, "the vault owns no request (owner invariants)";
    requireInvariant total_claimable_equals_sum_of_claimable();
    requireInvariant claimable_assets_are_backed();
    requireAssetLedger(currentContract, payoutSavings);
    storage start = lastStorage;

    f@withrevert(operator, args);
    bool revertedA = lastReverted;
    mathint ownerA = payoutAsset.balanceOf[owner] + currentContract.claimableAssetsOf[owner];
    mathint otherA = payoutAsset.balanceOf[other] + currentContract.claimableAssetsOf[other];
    uint256 cancelHeadA = currentContract.processedDepositCancellationCount;
    uint256 redeemHeadA = currentContract.processedRedeemCount;
    uint256 depositHeadA = currentContract.processedDepositCount;

    setAccountStatus(warden, owner, status) at start;
    f@withrevert(operator, args);
    bool revertedB = lastReverted;
    mathint ownerB = payoutAsset.balanceOf[owner] + currentContract.claimableAssetsOf[owner];
    mathint otherB = payoutAsset.balanceOf[other] + currentContract.claimableAssetsOf[other];

    assert revertedA == revertedB, "The owner's status never decides success";
    assert !revertedA => (ownerA == ownerB && otherA == otherB
        && cancelHeadA == currentContract.processedDepositCancellationCount
        && redeemHeadA == currentContract.processedRedeemCount
        && depositHeadA == currentContract.processedDepositCount),
        "The owner's status never changes proceeds or queue heads";
}
