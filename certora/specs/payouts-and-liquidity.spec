import "scene-accounting.spec";
import "accounting-domain.spec";
import "invariants.spec";

using AssetHarness as payoutAsset;
using SavingsVaultHarness as payoutSavings;
using SignatureWalletHarness as deployedCode;

methods {
    function hasRole(bytes32, address) external returns (bool) envfree;
    function getRoleAdmin(bytes32) external returns (bytes32) envfree;
    function OPERATOR_ROLE() external returns (bytes32) envfree;
}

definition FROZEN() returns ISparkPrimeVault.AccountStatus = ISparkPrimeVault.AccountStatus.FROZEN;
definition REGISTERED() returns ISparkPrimeVault.AccountStatus = ISparkPrimeVault.AccountStatus.REGISTERED;

definition isPayoutProcessor(method f) returns bool =
    f.selector == sig:processPendingRedeems(uint256,uint256).selector
    || f.selector == sig:processPendingDepositCancellations(uint256,uint256).selector;

definition notUpgrade(method f) returns bool =
    f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector;

definition signedFreeSavings() returns mathint =
    to_mathint(payoutSavings.balanceOf[currentContract])
    - currentContract.pendingDepositSavingsShares
    - currentContract.pendingCancelledDepositSavingsShares;

// design.md section 4 net backing margin, multiplied by RAY so that every
// product is exact: savings shares at the savings price (ray), idle assets
// at RAY, vault shares at nowChi (ray).
function scaledLocalMargin(env e) returns mathint {
    mathint savingsPrice = payoutSavings.nowChi(e);
    mathint primePrice = nowChi(e);
    mathint idleLessCredits = to_mathint(payoutAsset.balanceOf[currentContract]) - currentContract.totalClaimable;
    return signedFreeSavings() * savingsPrice + idleLessCredits * 10^27
        - to_mathint(currentContract.totalSupply) * primePrice;
}

// Environment of a same-block comparison. Both rho fields are uint64 and both
// chi fields are uint192 (SparkPrimeVault.sol 116-117; SparkVault v1.0.1, modelled
// by SavingsVaultHarness). A timestamp above 2^64 or a savings price above 2^192
// truncates on the store and makes a later read in the same block differ.
// Starting at RAY with vsr <= MAX_VSR (100% APY), the price needs ~100 doublings,
// i.e. a century, to reach 2^192; Ethereum timestamps are far below 2^64.
function requireSameBlockPrices(env e) {
    require e.block.timestamp <= max_uint64, "rho is uint64; real timestamps fit";
    require payoutSavings.nowChi(e) <= max_uint192, "SparkVault chi is uint192; unreachable for a century at MAX_VSR";
}

// SparkVault v1.0.1 (ERC20 part, modelled by SavingsVaultHarness) keeps
// balanceOf[a] <= totalSupply: mint adds to both, totalSupply with a checked add.
// The harness relies on that fact for its unchecked balance increments.
function requireSavingsLedger() {
    require payoutSavings.balanceOf[currentContract] <= payoutSavings.totalSupply,
        "SparkVault ERC20 ledger: a balance never exceeds totalSupply";
}

// USDC (modelled by AssetHarness) keeps the sum of balances equal to its totalSupply,
// so two distinct balances sum to at most max_uint256.
function requireAssetLedger(address a, address b) {
    require a == b || to_mathint(payoutAsset.balanceOf[a]) + payoutAsset.balanceOf[b] <= max_uint256,
        "ERC20 ledger of the USDC model: distinct balances sum to at most totalSupply";
}

/*************************************************************************************************
 * Helper invariants
 *************************************************************************************************/

// setAccountStatus, the only writer of accountStatusOf, takes an ABI-decoded
// AccountStatus, so storage never holds a value outside the enum. A CVL read of
// the enum field carries exactly that range; the Solidity read of an
// out-of-range value would panic. (As an invariant this is a tautology in CVL.)
function requireValidStatus(address account) {
    require currentContract.accountStatusOf[account] == ISparkPrimeVault.AccountStatus.NONE
        || currentContract.accountStatusOf[account] == REGISTERED()
        || currentContract.accountStatusOf[account] == FROZEN(),
        "accountStatusOf holds only ABI-decoded AccountStatus values";
}

// Before the first initialization no account holds a role: initialize grants the
// first role, and grantRole requires the caller to hold the role's admin role.
invariant no_roles_before_initialization(bytes32 role, address account)
    currentContract.ext_openzeppelin_storage_Initializable._initialized == 0 => !hasRole(role, account)
    filtered { f -> notUpgrade(f) }
{
    preserved grantRole(bytes32 r, address a) with (env e) {
        requireInvariant no_roles_before_initialization(getRoleAdmin(r), e.msg.sender);
    }
}

// _mint is reached only from processPendingDeposits, which needs OPERATOR_ROLE.
invariant no_supply_before_initialization()
    currentContract.ext_openzeppelin_storage_Initializable._initialized == 0 => currentContract.totalSupply == 0
    filtered { f -> notUpgrade(f) }
{
    preserved processPendingDeposits(uint256 s, uint256 n) with (env e) {
        requireInvariant no_roles_before_initialization(OPERATOR_ROLE(), e.msg.sender);
    }
}

// Request owners are REGISTERED senders (or a deposit owner, for cancellations);
// neither the vault nor address(0) can be REGISTERED.
invariant deposit_owners_are_ordinary(uint256 i)
    (i < currentContract._depositRequests.length && currentContract._depositRequests[i].shares != 0)
        => (currentContract._depositRequests[i].owner != currentContract && currentContract._depositRequests[i].owner != 0)
    filtered { f -> notUpgrade(f) }
{
    preserved requestDeposit(uint256 a, uint16 r) with (env e) {
        requireInvariant reserved_accounts_stay_unregistered();
    }
}

invariant cancellation_owners_are_ordinary(uint256 i)
    (i < currentContract._depositCancellationRequests.length && currentContract._depositCancellationRequests[i].shares != 0)
        => (currentContract._depositCancellationRequests[i].owner != currentContract
            && currentContract._depositCancellationRequests[i].owner != 0)
    filtered { f -> notUpgrade(f) }
{
    preserved requestDepositCancellation(uint256 id, uint256 s) with (env e) {
        requireInvariant deposit_owners_are_ordinary(id);
    }
}

invariant redeem_owners_are_ordinary(uint256 i)
    (i < currentContract._redeemRequests.length && currentContract._redeemRequests[i].shares != 0)
        => (currentContract._redeemRequests[i].owner != currentContract && currentContract._redeemRequests[i].owner != 0)
    filtered { f -> notUpgrade(f) }
{
    preserved requestRedeem(uint256 s) with (env e) {
        requireInvariant reserved_accounts_stay_unregistered();
    }
}

function requireQueueOwnersOrdinary() {
    uint256 c = currentContract.processedDepositCancellationCount;
    uint256 r = currentContract.processedRedeemCount;
    // The optimistic unrolling of loop_iter 3 admits up to four loop bodies.
    requireInvariant cancellation_owners_are_ordinary(c);
    requireInvariant redeem_owners_are_ordinary(r);
    if (c < max_uint256) { requireInvariant cancellation_owners_are_ordinary(assert_uint256(c + 1)); }
    if (c + 1 < max_uint256) { requireInvariant cancellation_owners_are_ordinary(assert_uint256(c + 2)); }
    if (r < max_uint256) { requireInvariant redeem_owners_are_ordinary(assert_uint256(r + 1)); }
    if (r + 1 < max_uint256) { requireInvariant redeem_owners_are_ordinary(assert_uint256(r + 2)); }
    if (c + 2 < max_uint256) { requireInvariant cancellation_owners_are_ordinary(assert_uint256(c + 3)); }
    if (r + 2 < max_uint256) { requireInvariant redeem_owners_are_ordinary(assert_uint256(r + 3)); }
}

/// @property no_claimable_for_vault_or_zero_address
invariant no_claimable_for_vault_or_zero_address()
    currentContract.claimableAssetsOf[currentContract] == 0 && currentContract.claimableAssetsOf[0] == 0
    filtered { f -> notUpgrade(f) }
{
    preserved processPendingDepositCancellations(uint256 m, uint256 n) with (env e) {
        requireQueueOwnersOrdinary();
    }
    preserved processPendingRedeems(uint256 m, uint256 n) with (env e) {
        requireQueueOwnersOrdinary();
    }
}

/*************************************************************************************************
 * P-10 net backing margin
 *************************************************************************************************/

/// @property net_backing_margin_never_decreases_within_block
rule net_backing_margin_never_decreases_within_block(method f)
filtered {
    f -> notUpgrade(f)
        && f.selector != sig:take(uint256).selector
        && f.selector != sig:initialize(address,string,string,address,uint256,uint256,uint256).selector
        && f.selector != sig:processPendingDeposits(uint256,uint256).selector
        && f.selector != sig:processPendingRedeems(uint256,uint256).selector
} {
    env e;
    calldataarg args;
    requireSameBlockPrices(e);
    requireSavingsLedger();
    requireInvariant reserved_accounts_stay_unregistered();
    mathint before = scaledLocalMargin(e);
    f(e, args);
    assert scaledLocalMargin(e) >= before, "A same-block call cannot reduce the net backing margin";
}

// The two share-converting processors are split into their own rule, which runs
// in the slow part (same body).
/// @property net_backing_margin_never_decreases_within_block
rule net_backing_margin_processors(method f)
filtered {
    f -> f.contract == currentContract
        && (f.selector == sig:processPendingDeposits(uint256,uint256).selector
         || f.selector == sig:processPendingRedeems(uint256,uint256).selector)
} {
    env e;
    calldataarg args;
    requireSameBlockPrices(e);
    requireSavingsLedger();
    requireInvariant reserved_accounts_stay_unregistered();
    mathint before = scaledLocalMargin(e);
    f(e, args);
    assert scaledLocalMargin(e) >= before, "A same-block call cannot reduce the net backing margin";
}

// initialize is the remaining method. The deployment passes spUSDC as savings
// (the configured scene, as in invariants.spec). The deployed proxy has code, so
// OpenZeppelin's construction-time re-initialization branch is not available.
// (the configured scene, as in invariants.spec). The deployed proxy has code, so
// OpenZeppelin's construction-time re-initialization branch is not available.
/// @property net_backing_margin_never_decreases_within_block
rule net_backing_margin_initialize(address savings_, string name_, string symbol_, address admin,
                                   uint256 minDeposit_, uint256 minCancel_, uint256 minRedeem_) {
    env e;
    requireSameBlockPrices(e);
    require savings_ == payoutSavings, "the deployment initializes with spUSDC";
    require deployedCode.codeLength(e, currentContract) > 0, "the deployed proxy has code";
    requireInvariant no_supply_before_initialization();
    mathint before = scaledLocalMargin(e);
    initialize(e, savings_, name_, symbol_, admin, minDeposit_, minCancel_, minRedeem_);
    assert scaledLocalMargin(e) >= before, "Initialization cannot reduce the net backing margin";
}

/*************************************************************************************************
 * P-11 free backing
 *************************************************************************************************/

/// @property free_backing_reduced_only_by_take_and_redeem_fills
rule free_backing_reduced_only_by_take_and_redeem_fills(method f)
filtered {
    f -> notUpgrade(f)
        && f.selector != sig:take(uint256).selector
        && f.selector != sig:processPendingRedeems(uint256,uint256).selector
} {
    env e;
    calldataarg args;
    requireSavingsLedger();
    mathint before = signedFreeSavings();
    f(e, args);
    assert signedFreeSavings() >= before, "Free backing cannot fall on this call";
}

/*************************************************************************************************
 * Vault asset balance and claimable ledger
 *************************************************************************************************/

/// @property vault_asset_balance_lowered_only_by_claim
rule vault_asset_balance_lowered_only_by_claim(method f)
filtered { f -> notUpgrade(f) && f.selector != sig:claim(address).selector } {
    env e;
    calldataarg args;
    requireInvariant reserved_accounts_stay_unregistered();
    mathint before = payoutAsset.balanceOf[currentContract];
    f(e, args);
    assert payoutAsset.balanceOf[currentContract] >= before, "Only claim lowers the vault's asset balance";
}

/// @property vault_asset_balance_lowered_only_by_claim
rule request_deposit_forwards_assets_and_nets_zero(uint256 assets, uint16 referral) {
    env e;
    requireInvariant reserved_accounts_stay_unregistered();
    require e.msg.sender != payoutSavings, "SparkVault has no code path that calls requestDeposit";
    mathint vaultBefore = payoutAsset.balanceOf[currentContract];
    mathint savingsBefore = payoutAsset.balanceOf[payoutSavings];
    requestDeposit(e, assets, referral);
    assert payoutAsset.balanceOf[currentContract] == vaultBefore, "requestDeposit nets zero on the vault";
    assert payoutAsset.balanceOf[payoutSavings] == savingsBefore + assets, "The pulled assets reach the savings vault";
}

/// @property fallback_credit_equals_vault_asset_inflow, vault_asset_balance_lowered_only_by_claim
rule fallback_credit_equals_vault_asset_inflow(method f)
filtered { f -> f.contract == currentContract && isPayoutProcessor(f) } {
    env e;
    calldataarg args;
    requireInvariant reserved_accounts_stay_unregistered();
    requireInvariant total_claimable_equals_sum_of_claimable();
    mathint totalBefore = currentContract.totalClaimable;
    mathint assetsBefore = payoutAsset.balanceOf[currentContract];
    mathint sumBefore = (usum address a. creditsByOwner[a]);
    f(e, args);
    mathint credited = currentContract.totalClaimable - totalBefore;
    assert payoutAsset.balanceOf[currentContract] - assetsBefore == credited,
        "The rise of totalClaimable equals the vault's asset inflow";
    assert (usum address a. creditsByOwner[a]) - sumBefore == credited,
        "The claimable increases sum to the same amount";
}

/// @property claimable_decreases_only_by_own_claim_to_zero
rule claimable_never_decreases_outside_claim(method f, address o)
filtered { f -> notUpgrade(f) && f.selector != sig:claim(address).selector } {
    env e;
    calldataarg args;
    mathint claimBefore = currentContract.claimableAssetsOf[o];
    mathint totalBefore = currentContract.totalClaimable;
    f(e, args);
    assert currentContract.claimableAssetsOf[o] >= claimBefore, "Only claim lowers a claimable balance";
    assert currentContract.totalClaimable >= totalBefore, "Only claim lowers totalClaimable";
}

/// @property claimable_decreases_only_by_own_claim_to_zero
rule claim_lowers_only_own_claimable_to_zero(address owner, address o) {
    env e;
    mathint ownerBefore = currentContract.claimableAssetsOf[owner];
    mathint otherBefore = currentContract.claimableAssetsOf[o];
    mathint totalBefore = currentContract.totalClaimable;
    claim(e, owner);
    assert currentContract.claimableAssetsOf[owner] == 0, "claim lowers the owner's claimable to zero";
    assert o != owner => currentContract.claimableAssetsOf[o] == otherBefore, "claim(owner) touches only owner";
    assert currentContract.totalClaimable == totalBefore - ownerBefore, "totalClaimable falls by the prior claimable";
}

/// @property claims_unaffected_by_rate_and_impairment
rule claims_unaffected_by_rate_and_impairment(method f, address a)
filtered {
    f -> f.contract == currentContract
        && (f.selector == sig:drip().selector
         || f.selector == sig:setVSR(uint256).selector
         || f.selector == sig:impair(uint256).selector)
} {
    env e;
    calldataarg args;
    mathint claimBefore = currentContract.claimableAssetsOf[a];
    mathint totalBefore = currentContract.totalClaimable;
    f(e, args);
    assert currentContract.claimableAssetsOf[a] == claimBefore && currentContract.totalClaimable == totalBefore,
        "Rate and impairment calls leave claims unchanged";
}

// A change of nowChi() alone (time passing, no call) leaves both public claim
// getters unchanged: claims are stored in assets, not in vault shares.
/// @property claims_unaffected_by_rate_and_impairment
rule claims_unaffected_by_price_changes(address a) {
    env early;
    env late;
    require nowChi(early) != nowChi(late);
    assert claimableAssetsOf(early, a) == claimableAssetsOf(late, a), "Claimable does not move with the price";
    assert totalClaimable(early) == totalClaimable(late), "totalClaimable does not move with the price";
}
