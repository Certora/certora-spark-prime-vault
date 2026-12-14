import "scene-accounting.spec";
import "share-supply.spec";

using AssetHarness as backingAsset;
using SavingsVaultHarness as configuredSavings;

methods {
    function AssetHarness.balanceOf(address) external returns (uint256) envfree;
    function RAY() external returns (uint256) envfree;
    function MAX_VSR() external returns (uint256) envfree;
    function MAX_REDEEM_FEE() external returns (uint256) envfree;
}

// Nonpersistent mirrors follow storage rollback and external-call havoc.
// Mirror equality on reads and old values on writes gives each sum the
// same starting quantities as the corresponding Solidity ledger.

ghost mapping(uint256 => uint256) depositSharesById {
    init_state axiom forall uint256 id. depositSharesById[id] == 0;
    init_state axiom (usum uint256 id. depositSharesById[id]) == 0;
}

hook Sload uint256 value currentContract._depositRequests[INDEX uint256 id].shares {
    require value == depositSharesById[id];
}

hook Sstore currentContract._depositRequests[INDEX uint256 id].shares uint256 value (uint256 oldValue) {
    require oldValue == depositSharesById[id];
    depositSharesById[id] = value;
}

ghost mapping(uint256 => uint256) cancellationSharesById {
    init_state axiom forall uint256 id. cancellationSharesById[id] == 0;
    init_state axiom (usum uint256 id. cancellationSharesById[id]) == 0;
}

hook Sload uint256 value currentContract._depositCancellationRequests[INDEX uint256 id].shares {
    require value == cancellationSharesById[id];
}

hook Sstore currentContract._depositCancellationRequests[INDEX uint256 id].shares uint256 value (uint256 oldValue) {
    require oldValue == cancellationSharesById[id];
    cancellationSharesById[id] = value;
}

ghost mapping(uint256 => uint256) redeemSharesById {
    init_state axiom forall uint256 id. redeemSharesById[id] == 0;
    init_state axiom (usum uint256 id. redeemSharesById[id]) == 0;
}

hook Sload uint256 value currentContract._redeemRequests[INDEX uint256 id].shares {
    require value == redeemSharesById[id];
}

hook Sstore currentContract._redeemRequests[INDEX uint256 id].shares uint256 value (uint256 oldValue) {
    require oldValue == redeemSharesById[id];
    redeemSharesById[id] = value;
}

ghost mapping(address => uint256) creditsByOwner {
    init_state axiom forall address owner. creditsByOwner[owner] == 0;
    init_state axiom (usum address owner. creditsByOwner[owner]) == 0;
}

hook Sload uint256 value currentContract.claimableAssetsOf[KEY address owner] {
    require value == creditsByOwner[owner];
}

hook Sstore currentContract.claimableAssetsOf[KEY address owner] uint256 value (uint256 oldValue) {
    require oldValue == creditsByOwner[owner];
    creditsByOwner[owner] = value;
}

// Only the configured savings dependency is admitted at initialization.
// The administration may replace this implementation. Each induction step
// covers this revision's methods up to that trusted replacement.
/// @property vault_balance_equals_pending_redeem_shares
invariant vault_balance_equals_pending_redeem_shares()
    currentContract.balanceOf[currentContract] == currentContract.pendingRedeemShares
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
    preserved transfer(address to, uint256 amount) with (env e) {
        require e.msg.sender != currentContract;
    }
    preserved transferFrom(address owner, address to, uint256 amount) with (env e) {
        require e.msg.sender != currentContract;
        requireInvariant escrow_cannot_authorize_share_spender(e.msg.sender);
    }
    preserved processPendingDeposits(uint256 shares, uint256 visits) with (env e) {
        requireInvariant reserved_accounts_stay_unregistered();
    }
    preserved requestRedeem(uint256 shares) with (env e) {
        requireInvariant reserved_accounts_stay_unregistered();
        requireInvariant total_supply_equals_sum_of_balances();
    }
}

// Each queue uses the sum over its entire mirror. The matching live-range
// invariant proves that every index outside the pending interval adds zero.
/// @property pending_deposit_total_matches_queue
invariant pending_deposit_total_matches_queue()
    currentContract.pendingDepositSavingsShares == (usum uint256 id. depositSharesById[id])
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
    preserved requestDeposit(uint256 assets, uint16 referral) with (env e) {
        requireInvariant deposit_units_only_in_pending_range(currentContract._depositRequests.length);
    }
}

/// @property pending_deposit_total_matches_queue, processed_entries_are_empty_and_heads_in_range
invariant deposit_units_only_in_pending_range(uint256 id)
    (id < currentContract.processedDepositCount || id >= currentContract._depositRequests.length)
        => depositSharesById[id] == 0
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
    preserved requestDeposit(uint256 assets, uint16 referral) with (env e) {
        requireInvariant heads_within_queue_lengths();
    }
}

/// @property pending_cancellation_total_matches_queue
invariant pending_cancellation_total_matches_queue()
    currentContract.pendingCancelledDepositSavingsShares == (usum uint256 id. cancellationSharesById[id])
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
    preserved requestDepositCancellation(uint256 requestId, uint256 shares) with (env e) {
        requireInvariant cancellation_units_only_in_pending_range(currentContract._depositCancellationRequests.length);
    }
}

/// @property pending_cancellation_total_matches_queue, processed_entries_are_empty_and_heads_in_range
invariant cancellation_units_only_in_pending_range(uint256 id)
    (id < currentContract.processedDepositCancellationCount || id >= currentContract._depositCancellationRequests.length)
        => cancellationSharesById[id] == 0
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
    preserved requestDepositCancellation(uint256 requestId, uint256 shares) with (env e) {
        requireInvariant heads_within_queue_lengths();
    }
}

/// @property pending_redeem_total_matches_queue
invariant pending_redeem_total_matches_queue()
    currentContract.pendingRedeemShares == (usum uint256 id. redeemSharesById[id])
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
    preserved requestRedeem(uint256 shares) with (env e) {
        requireInvariant redeem_units_only_in_pending_range(currentContract._redeemRequests.length);
    }
}

/// @property pending_redeem_total_matches_queue, processed_entries_are_empty_and_heads_in_range
invariant redeem_units_only_in_pending_range(uint256 id)
    (id < currentContract.processedRedeemCount || id >= currentContract._redeemRequests.length)
        => redeemSharesById[id] == 0
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
    preserved requestRedeem(uint256 shares) with (env e) {
        requireInvariant heads_within_queue_lengths();
    }
}

/// @property total_claimable_equals_sum_of_claimable
invariant total_claimable_equals_sum_of_claimable()
    currentContract.totalClaimable == (usum address owner. creditsByOwner[owner])
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
}

// The scene must link the actual underlying to AssetHarness.
/// @property claimable_assets_are_backed
invariant claimable_assets_are_backed()
    backingAsset.balanceOf(currentContract) >= currentContract.totalClaimable
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
    preserved requestDeposit(uint256 assets, uint16 referral) with (env e) {
        requireInvariant reserved_accounts_stay_unregistered();
    }
}

// The live-range invariants above establish the empty processed prefixes.
/// @property processed_entries_are_empty_and_heads_in_range
invariant heads_within_queue_lengths()
    currentContract.processedDepositCount <= currentContract._depositRequests.length
    && currentContract.processedDepositCancellationCount <= currentContract._depositCancellationRequests.length
    && currentContract.processedRedeemCount <= currentContract._redeemRequests.length
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
}

// Only initialize sets savings. A real, successfully initialized deployment
// has a nonzero savings contract; the uninitialized storage image has no rate.
/// @property rate_state_is_sane
invariant rate_state_is_sane()
    currentContract.savings != 0 =>
        (RAY() <= currentContract.minVSR && currentContract.minVSR <= currentContract.maxVSR
         && currentContract.maxVSR <= MAX_VSR()
         && RAY() <= currentContract.vsr && currentContract.vsr <= MAX_VSR()
         && currentContract.redeemFeeRate <= MAX_REDEEM_FEE()
         && currentContract.maxRedeemFeeRate <= MAX_REDEEM_FEE())
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
}

// setAccountStatus rejects both reserved addresses, and no other entry point
// writes their account status.
invariant reserved_accounts_stay_unregistered()
    currentContract.accountStatusOf[currentContract] == ISparkPrimeVault.AccountStatus.NONE
    && currentContract.accountStatusOf[0] == ISparkPrimeVault.AccountStatus.NONE
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
}

// The vault cannot grant allowances on its own shares. Its implementation
// makes no external self-call to approve and has no ERC-1271 function or
// fallback that could authorize a permit on the vault's behalf.
invariant escrow_cannot_authorize_share_spender(address spender)
    currentContract.allowance[currentContract][spender] == 0
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == configuredSavings;
    }
    preserved approve(address receiver, uint256 amount) with (env e) {
        require e.msg.sender != currentContract;
    }
}
