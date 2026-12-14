import "payouts-and-liquidity.spec";

// Snapshot of the claim ledger at the first write of the asset transfer that
// claim makes (AssetHarness._transfer debits the vault first).
ghost bool transferReached;
ghost mathint claimableAtTransfer;
ghost mathint totalAtTransfer;
ghost address watchedClaimOwner;

hook Sstore payoutAsset.balanceOf[KEY address holder] uint256 newBalance (uint256 oldBalance) {
    if (!transferReached) {
        transferReached = true;
        claimableAtTransfer = currentContract.claimableAssetsOf[watchedClaimOwner];
        totalAtTransfer = currentContract.totalClaimable;
    }
}

function requireClaimLedger() {
    requireInvariant total_claimable_equals_sum_of_claimable();
    requireInvariant claimable_assets_are_backed();
    requireInvariant no_claimable_for_vault_or_zero_address();
}

/// @property claim_state_settled_before_asset_transfer
rule claim_state_settled_before_asset_transfer(address owner) {
    env e;
    require watchedClaimOwner == owner && !transferReached;
    mathint credit = currentContract.claimableAssetsOf[owner];
    mathint total = currentContract.totalClaimable;
    claim(e, owner);
    assert transferReached, "claim performs the asset transfer";
    assert claimableAtTransfer == 0, "The owner's claim is zero when the asset moves";
    assert totalAtTransfer == total - credit, "totalClaimable is already lower when the asset moves";
}

// Re-entry at the transfer starts from the settled state shown above
// (claimable == 0): claim(owner) then reverts and moves nothing.
/// @property claim_state_settled_before_asset_transfer
rule claim_with_nothing_recorded_reverts(address owner) {
    env e;
    require currentContract.claimableAssetsOf[owner] == 0;
    mathint ownerAssets = payoutAsset.balanceOf[owner];
    claim@withrevert(e, owner);
    assert lastReverted, "Nothing is left to claim";
    assert payoutAsset.balanceOf[owner] == ownerAssets, "Nothing is transferred";
}

/// @property failed_claim_keeps_credit
rule failed_claim_keeps_credit(address owner, address unblocked) {
    env e;
    env vaultEnv;
    env controller;
    env later;
    requireClaimLedger();
    uint256 credit = currentContract.claimableAssetsOf[owner];
    mathint total = currentContract.totalClaimable;
    // The revert is due to the asset transfer: claim's own checks pass.
    require credit > 0;
    require currentContract.accountStatusOf[e.msg.sender] != FROZEN() && currentContract.accountStatusOf[owner] != FROZEN();
    require e.msg.value == 0;
    require vaultEnv.msg.sender == currentContract && vaultEnv.msg.value == 0;
    storage start = lastStorage;
    payoutAsset.transfer@withrevert(vaultEnv, owner, credit);
    require lastReverted, "the asset transfer to the owner reverts";

    claim@withrevert(e, owner) at start;
    assert lastReverted, "claim reverts when its transfer reverts";
    assert currentContract.claimableAssetsOf[owner] == credit && currentContract.totalClaimable == total,
        "A failed claim keeps the credit";

    // The block is lifted: the controller sets another blocked receiver, and the
    // transfer to the owner now succeeds.
    require controller.msg.sender == payoutAsset.controller && controller.msg.value == 0;
    require unblocked != owner;
    payoutAsset.setBlockedReceiver(controller, unblocked);
    storage lifted = lastStorage;
    mathint ownerAssets = payoutAsset.balanceOf[owner];
    payoutAsset.transfer@withrevert(vaultEnv, owner, credit);
    require !lastReverted, "the asset transfer to the owner succeeds once the block is lifted";

    require later.msg.sender == e.msg.sender && later.msg.value == 0;
    uint256 paid = claim@withrevert(later, owner) at lifted;
    assert !lastReverted, "claim succeeds once the block is lifted";
    assert paid == credit && payoutAsset.balanceOf[owner] == ownerAssets + credit, "claim pays the full recorded amount";
}

/// @property freeze_and_unfreeze_preserve_claim_and_balance
rule set_account_status_preserves_claims(address account, ISparkPrimeVault.AccountStatus status, address x) {
    env e;
    mathint claimBefore = currentContract.claimableAssetsOf[x];
    mathint totalBefore = currentContract.totalClaimable;
    setAccountStatus(e, account, status);
    assert currentContract.claimableAssetsOf[x] == claimBefore && currentContract.totalClaimable == totalBefore,
        "setAccountStatus never changes claims";
}

/// @property freeze_and_unfreeze_preserve_claim_and_balance
rule unfrozen_account_claim_pays_full(address a, ISparkPrimeVault.AccountStatus status) {
    env warden;
    env e;
    env vaultEnv;
    requireClaimLedger();
    require currentContract.accountStatusOf[a] == FROZEN() && status != FROZEN();
    uint256 credit = currentContract.claimableAssetsOf[a];
    require credit > 0;
    setAccountStatus(warden, a, status);

    require currentContract.accountStatusOf[e.msg.sender] != FROZEN() && e.msg.value == 0;
    require vaultEnv.msg.sender == currentContract && vaultEnv.msg.value == 0;
    storage unfrozen = lastStorage;
    mathint before = payoutAsset.balanceOf[a];
    payoutAsset.transfer@withrevert(vaultEnv, a, credit);
    require !lastReverted, "the asset transfer to a is not blocked";

    uint256 paid = claim@withrevert(e, a) at unfrozen;
    assert !lastReverted, "An unfrozen account can be claimed for";
    assert paid == credit && payoutAsset.balanceOf[a] == before + credit, "claim pays exactly the credit held while frozen";
}

// Credits added between the unfreeze and the claim come from the two processors.
/// @property freeze_and_unfreeze_preserve_claim_and_balance
rule unfrozen_account_claim_pays_full_after_credits(method f, address a, ISparkPrimeVault.AccountStatus status)
filtered { f -> f.contract == currentContract && isPayoutProcessor(f) } {
    env warden;
    env operator;
    env e;
    env vaultEnv;
    calldataarg args;
    requireClaimLedger();
    require currentContract.accountStatusOf[a] == FROZEN() && status != FROZEN();
    uint256 credit = currentContract.claimableAssetsOf[a];
    require credit > 0;
    setAccountStatus(warden, a, status);
    f(operator, args);
    uint256 now_ = currentContract.claimableAssetsOf[a];

    require currentContract.accountStatusOf[e.msg.sender] != FROZEN() && e.msg.value == 0;
    require vaultEnv.msg.sender == currentContract && vaultEnv.msg.value == 0;
    storage credited = lastStorage;
    mathint before = payoutAsset.balanceOf[a];
    payoutAsset.transfer@withrevert(vaultEnv, a, now_);
    require !lastReverted, "the asset transfer to a is not blocked";

    uint256 paid = claim@withrevert(e, a) at credited;
    assert !lastReverted, "An unfrozen account can be claimed for";
    assert now_ >= credit, "The frozen-period credit is kept";
    assert paid == now_ && payoutAsset.balanceOf[a] == before + now_, "claim pays the credit plus the credits added";
}

/// @property freeze_and_unfreeze_preserve_claim_and_balance
rule unfrozen_account_transfers_full_balance(address a, address to, ISparkPrimeVault.AccountStatus status) {
    env warden;
    env e;
    require currentContract.accountStatusOf[a] == FROZEN() && status != FROZEN();
    uint256 shares = currentContract.balanceOf[a];
    setAccountStatus(warden, a, status);
    assert currentContract.balanceOf[a] == shares, "The balance is unchanged by the status change";

    require e.msg.sender == a && e.msg.value == 0;
    require to != 0 && to != currentContract && currentContract.accountStatusOf[to] != FROZEN();
    transfer@withrevert(e, to, shares);
    assert !lastReverted, "The unfrozen account can transfer its full balance";
}

/// @property claims_of_different_owners_commute
rule claims_of_different_owners_commute(address o1, address o2) {
    env e1;
    env e2;
    env vaultEnv;
    requireClaimLedger();
    require o1 != o2;
    uint256 c1 = currentContract.claimableAssetsOf[o1];
    uint256 c2 = currentContract.claimableAssetsOf[o2];
    require c1 > 0 && c2 > 0;
    require currentContract.accountStatusOf[o1] != FROZEN() && currentContract.accountStatusOf[o2] != FROZEN();
    require vaultEnv.msg.sender == currentContract && vaultEnv.msg.value == 0;
    storage init = lastStorage;
    payoutAsset.transfer@withrevert(vaultEnv, o1, c1);
    require !lastReverted, "the transfer to o1 succeeds";
    payoutAsset.transfer@withrevert(vaultEnv, o2, c2) at init;
    require !lastReverted, "the transfer to o2 succeeds";

    claim@withrevert(e1, o1) at init;
    bool a1 = lastReverted;
    claim@withrevert(e2, o2);
    bool a2 = lastReverted;
    storage orderA = lastStorage;

    claim@withrevert(e2, o2) at init;
    bool b1 = lastReverted;
    claim@withrevert(e1, o1);
    bool b2 = lastReverted;
    storage orderB = lastStorage;

    assert (!a1 && !a2) <=> (!b1 && !b2), "Both orders succeed together";
    assert (!a1 && !b1) => (!a2 && !b2), "One owner's claim never makes the other's revert";
    assert (!a1 && !a2) => (orderA[currentContract] == orderB[currentContract]
        && orderA[payoutAsset] == orderB[payoutAsset] && orderA[payoutSavings] == orderB[payoutSavings]),
        "Both orders end in the same state";
}

/// @property claim_pays_exact_balance_to_owner_once
rule claim_pays_exact_balance_to_owner_once(address owner, address other) {
    env e;
    env again;
    requireClaimLedger();
    address caller = e.msg.sender;
    require other != owner;
    uint256 credit = currentContract.claimableAssetsOf[owner];
    mathint total = currentContract.totalClaimable;
    mathint vaultAssets = payoutAsset.balanceOf[currentContract];
    mathint ownerAssets = payoutAsset.balanceOf[owner];
    mathint callerAssets = payoutAsset.balanceOf[caller];
    mathint otherCredit = currentContract.claimableAssetsOf[other];

    uint256 paid = claim(e, owner);

    assert paid == credit, "claim returns the prior claimable";
    assert currentContract.claimableAssetsOf[owner] == 0, "claim zeroes the owner's claimable";
    assert currentContract.totalClaimable == total - credit, "totalClaimable falls by the prior claimable";
    assert payoutAsset.balanceOf[currentContract] == vaultAssets - credit, "The vault pays exactly the prior claimable";
    assert payoutAsset.balanceOf[owner] == ownerAssets + credit, "The owner receives exactly the prior claimable";
    assert (caller != owner && caller != currentContract) => payoutAsset.balanceOf[caller] == callerAssets,
        "The caller receives nothing";
    assert currentContract.claimableAssetsOf[other] == otherCredit, "Other claims are untouched";

    mathint vaultAfter = payoutAsset.balanceOf[currentContract];
    mathint ownerAfter = payoutAsset.balanceOf[owner];
    claim@withrevert(again, owner);
    assert lastReverted, "A second claim reverts";
    assert payoutAsset.balanceOf[currentContract] == vaultAfter && payoutAsset.balanceOf[owner] == ownerAfter,
        "A second claim transfers nothing";
}

/// @property claim_liveness_independent_of_pause_and_chi
rule claim_liveness_independent_of_pause_and_chi(address owner) {
    env e;
    env vaultEnv;
    requireClaimLedger();
    uint256 credit = currentContract.claimableAssetsOf[owner];
    require credit > 0;
    require e.msg.value == 0;
    require currentContract.accountStatusOf[e.msg.sender] != FROZEN() && currentContract.accountStatusOf[owner] != FROZEN();
    require vaultEnv.msg.sender == currentContract && vaultEnv.msg.value == 0;
    storage start = lastStorage;
    payoutAsset.transfer@withrevert(vaultEnv, owner, credit);
    require !lastReverted, "the asset transfer to the owner does not revert";
    // No premise on paused, chi (including 0), rho, vsr, queues or taken liquidity.
    claim@withrevert(e, owner) at start;
    assert !lastReverted, "claim succeeds";
}

/// @property claim_outcome_independent_of_caller
rule claim_outcome_independent_of_caller(address owner) {
    env e1;
    env e2;
    require e1.msg.sender != e2.msg.sender;
    require e1.msg.value == 0 && e2.msg.value == 0, "claim is not payable; the property compares callers";
    require currentContract.accountStatusOf[e1.msg.sender] != FROZEN() && currentContract.accountStatusOf[e2.msg.sender] != FROZEN();
    storage init = lastStorage;
    claim@withrevert(e1, owner);
    bool r1 = lastReverted;
    storage s1 = lastStorage;
    claim@withrevert(e2, owner) at init;
    bool r2 = lastReverted;
    storage s2 = lastStorage;
    assert r1 == r2, "Both callers get the same revert outcome";
    assert !r1 => (s1[currentContract] == s2[currentContract] && s1[payoutAsset] == s2[payoutAsset]
        && s1[payoutSavings] == s2[payoutSavings]), "Both callers produce the same end state";
}
