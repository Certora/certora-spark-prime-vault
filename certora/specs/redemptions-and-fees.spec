import "scene-accounting.spec";
import "invariants.spec";

using AssetHarness as redeemAsset;
using SavingsVaultHarness as redeemSavings;

methods {
    function DEFAULT_ADMIN_ROLE() external returns (bytes32) envfree;
    function LOSS_MANAGER_ROLE() external returns (bytes32) envfree;
    function OPERATOR_ROLE() external returns (bytes32) envfree;
    function PAUSER_ROLE() external returns (bytes32) envfree;
    function REDEEM_FEE_SETTER_ROLE() external returns (bytes32) envfree;
    function TAKER_ROLE() external returns (bytes32) envfree;
    function UNPAUSER_ROLE() external returns (bytes32) envfree;
    function WARDEN_ROLE() external returns (bytes32) envfree;
    function hasRole(bytes32,address) external returns (bool) envfree;
}

definition RAY_UNIT() returns mathint = 10^27;

definition ownerProceeds(address owner) returns mathint =
    to_mathint(redeemAsset.balanceOf[owner]) + currentContract.claimableAssetsOf[owner];

function holdsNoRole(address account) returns bool {
    return !hasRole(DEFAULT_ADMIN_ROLE(), account) && !hasRole(LOSS_MANAGER_ROLE(), account)
        && !hasRole(OPERATOR_ROLE(), account) && !hasRole(PAUSER_ROLE(), account)
        && !hasRole(REDEEM_FEE_SETTER_ROLE(), account) && !hasRole(TAKER_ROLE(), account)
        && !hasRole(UNPAUSER_ROLE(), account) && !hasRole(WARDEN_ROLE(), account);
}

// AssetHarness._transfer reverts exactly for a zero address or the blocked
// receiver (never the vault or the savings vault). With that and a REGISTERED
// owner, _redeemSavings pays directly; otherwise it credits a claim.
definition payoutGoesDirect(address owner) returns bool =
    currentContract.accountStatusOf[owner] == ISparkPrimeVault.AccountStatus.REGISTERED
    && owner != 0
    && (owner != redeemAsset.blockedReceiver || owner == currentContract || owner == redeemSavings);

function sameBlock(env a, env b) {
    require a.block.timestamp == b.block.timestamp;
    require a.block.number == b.block.number;
}

function requireSavingsScene() {
    require currentContract.savings == redeemSavings && currentContract.asset == redeemAsset;
    require redeemSavings.asset == redeemAsset;
    require redeemAsset.primeVault == currentContract && redeemAsset.savingsVault == redeemSavings;
}

// Proven structural invariants (certora/specs/invariants.spec, share-supply.spec).
function requireStructure() {
    requireInvariant total_supply_equals_sum_of_balances();
    requireInvariant vault_balance_equals_pending_redeem_shares();
    requireInvariant pending_deposit_total_matches_queue();
    requireInvariant pending_cancellation_total_matches_queue();
    requireInvariant pending_redeem_total_matches_queue();
    requireInvariant total_claimable_equals_sum_of_claimable();
    requireInvariant claimable_assets_are_backed();
    requireInvariant heads_within_queue_lengths();
    requireInvariant rate_state_is_sane();
    requireInvariant reserved_accounts_stay_unregistered();
    requireShareMirror(currentContract);
}

// share-supply.spec's Sload hook equates sharesByOwner[a] with balanceOf[a] on
// every contract read; CVL reads bypass hooks, so restate that equality for
// accounts a rule reads directly. invariants.spec's redeem hook does the same
// for redeemSharesById.
function requireShareMirror(address a) {
    require sharesByOwner[a] == currentContract.balanceOf[a], "share-supply.spec Sload hook mirror equality";
}

function requireRedeemMirror(uint256 id) {
    require redeemSharesById[id] == currentContract._redeemRequests[id].shares, "invariants.spec Sload hook mirror equality";
}

// Stored statuses are declared AccountStatus members. The contract's
// enum read panics on an undeclared byte, and a CVL enum comparison does not
// constrain that raw slot (run 3 counterexamples), so check readability through
// the public getter, as deposit-cancellations.spec does. Proven inductively by
// deposit-cancellations.spec:account_status_stays_readable (setAccountStatus is
// the only writer and ABI-checks its enum argument; unwritten storage is NONE).
// Requested as structural invariant account_status_is_declared.
function requireDeclaredStatus(address a) {
    env reader;
    require reader.msg.value == 0, "The getter is nonpayable";
    accountStatusOf@withrevert(reader, a);
    require !lastReverted, "account_status_stays_readable: stored statuses are declared members";
}

// Drip-state normalization (WLOG) for same-block safety comparisons: each
// sequence starts with a vault call whose first action is drip(), and every
// savings read sees the nowChi() that its first deposit()/redeem() drip
// stores. A state with rho < now behaves exactly like the state with
// chi := nowChi(), rho := now (chi stays arbitrary), so requiring rho == now
// for both vaults keeps every behaviour except drips whose event arithmetic
// would revert, which only removes failing paths. Not used for P-24 (liveness)
// or P-36 (expected-to-fail).
function requireDrippedThisBlock(env e) {
    require currentContract.rho == e.block.timestamp && redeemSavings.rho == e.block.timestamp,
        "Drip-state normalization (WLOG), see requireDrippedThisBlock";
}

// Clock and savings-vault model state shared by every rule.
function requireClockAndSavingsModel(env e) {
    require e.block.timestamp <= max_uint64,
        "Both vaults store rho as uint64; real timestamps stay below 2^64 for ~5.8e11 years";
    require redeemSavings.vsr >= 10^27 && redeemSavings.vsr <= redeemSavings.MAX_VSR(e)
        && redeemSavings.chi >= 10^27 && redeemSavings.rho <= e.block.timestamp,
        "SparkVault v1.0.1 initializes chi = vsr = RAY, setVsr enforces RAY <= vsr <= MAX_VSR (A-5), and drip records the current timestamp";
}

// A-16: asset and savings supplies fit in 128 bits. AssetHarness and
// SavingsVaultHarness only move balances between accounts or mint/burn
// against totalSupply, so no balance exceeds its token's supply.
function requireRealisticMagnitudes(env e) {
    require redeemAsset.totalSupply <= max_uint128 && redeemSavings.totalSupply <= max_uint128, "A-16";
    require forall address a. redeemAsset.balanceOf[a] <= redeemAsset.totalSupply;
    require redeemSavings.balanceOf[currentContract] <= redeemSavings.totalSupply;
    require nowChi(e) <= 2^128, "A-16";
}

// P-12 permits partial FIFO fills and all zero- and dust-valued branches on
// which the four specified protocol calls succeed. Split on U's payout path
// (status and blocked receiver are not changed by the four calls); the two
// rules together cover every user.
function roundTripCreatesNoValue(
    env user, env operator, uint256 assets, uint16 referral,
    uint256 depositBudget, uint256 depositVisits, uint256 redeemBudget, uint256 redeemVisits
) returns bool {
    sameBlock(user, operator);
    requireSavingsScene();
    requireStructure();
    requireClockAndSavingsModel(user);
    requireDrippedThisBlock(user);
    address owner = user.msg.sender;
    requireShareMirror(owner);
    // Start state of the property: no pending request and no claimable assets.
    require currentContract.claimableAssetsOf[owner] == 0;
    require forall uint256 i. (i >= currentContract.processedDepositCount &&
        i < currentContract._depositRequests.length) => currentContract._depositRequests[i].owner != owner;
    require forall uint256 i. (i >= currentContract.processedDepositCancellationCount &&
        i < currentContract._depositCancellationRequests.length) => currentContract._depositCancellationRequests[i].owner != owner;
    require forall uint256 i. (i >= currentContract.processedRedeemCount &&
        i < currentContract._redeemRequests.length) => currentContract._redeemRequests[i].owner != owner;
    mathint cashBefore = redeemAsset.balanceOf[owner];

    requestDeposit(user, assets, referral);
    uint256 sharesBefore = currentContract.balanceOf[owner];
    processPendingDeposits(operator, depositBudget, depositVisits);
    // processPendingDeposits only mints, so the delta is nonnegative.
    uint256 minted = require_uint256(to_mathint(currentContract.balanceOf[owner]) - sharesBefore);
    requestRedeem(user, minted);
    processPendingRedeems(operator, redeemBudget, redeemVisits);
    return ownerProceeds(owner) <= cashBefore;
}

/// @property deposit_redeem_round_trip_creates_no_value
rule deposit_redeem_round_trip_creates_no_value_direct(
    env user, env operator, uint256 assets, uint16 referral,
    uint256 depositBudget, uint256 depositVisits, uint256 redeemBudget, uint256 redeemVisits
) {
    require payoutGoesDirect(user.msg.sender), "Case split: direct payout (the claimable case is the sibling rule)";
    assert roundTripCreatesNoValue(user, operator, assets, referral, depositBudget, depositVisits, redeemBudget, redeemVisits),
        "One-block settlement cannot increase the user's assets";
}

/// @property deposit_redeem_round_trip_creates_no_value
rule deposit_redeem_round_trip_creates_no_value_claimable(
    env user, env operator, uint256 assets, uint16 referral,
    uint256 depositBudget, uint256 depositVisits, uint256 redeemBudget, uint256 redeemVisits
) {
    require !payoutGoesDirect(user.msg.sender), "Case split: claimable payout (the direct case is the sibling rule)";
    assert roundTripCreatesNoValue(user, operator, assets, referral, depositBudget, depositVisits, redeemBudget, redeemVisits),
        "One-block settlement cannot increase the user's assets";
}

// P-19 compares native-unit changes independently of either price or fee.
/// @property redeem_fill_burns_exactly_filled_shares
rule redeem_fill_burns_exactly_filled_shares(env e, uint256 shares, uint256 visits) {
    mathint supply = currentContract.totalSupply;
    mathint pending = currentContract.pendingRedeemShares;
    processPendingRedeems(e, shares, visits);
    assert supply - currentContract.totalSupply == pending - currentContract.pendingRedeemShares,
        "Burned supply must equal the net redeem units settled";
}

// P-20 uses the same clocks, inputs and queue budgets on both branches.
// "Enough liquidity": run A fully settles the new request. Run B must then
// succeed, settle the same request and pay the same.
/// @property queued_redeemer_bears_impairment_like_holder
rule queued_redeemer_bears_impairment_like_holder(
    env owner, env pauser, env manager, env unpauser, env operator,
    uint256 shares, uint256 loss, uint256 budget, uint256 visits
) {
    sameBlock(owner, pauser);
    sameBlock(owner, manager);
    sameBlock(owner, unpauser);
    sameBlock(owner, operator);
    requireSavingsScene();
    requireStructure();
    requireClockAndSavingsModel(owner);
    requireDrippedThisBlock(owner);
    requireShareMirror(owner.msg.sender);
    require !currentContract.paused && currentContract.redeemFeeRate == 0;
    require currentContract.balanceOf[owner.msg.sender] == shares, "R holds s shares and redeems all of them";
    storage initial = lastStorage;

    uint256 id = requestRedeem(owner, shares);
    pause(pauser);
    impair(manager, loss);
    unpause(unpauser);
    processPendingRedeems(operator, budget, visits);
    require currentContract.processedRedeemCount > id;
    mathint proceedsA = ownerProceeds(owner.msg.sender);

    pause@withrevert(pauser) at initial;
    bool pauseReverted = lastReverted;
    impair@withrevert(manager, loss);
    bool impairReverted = lastReverted;
    unpause@withrevert(unpauser);
    bool unpauseReverted = lastReverted;
    uint256 idB = requestRedeem@withrevert(owner, shares);
    bool requestReverted = lastReverted;
    processPendingRedeems@withrevert(operator, budget, visits);
    bool processReverted = lastReverted;
    assert !pauseReverted && !impairReverted && !unpauseReverted && !requestReverted && !processReverted
        && idB == id && currentContract.processedRedeemCount > idB
        && ownerProceeds(owner.msg.sender) == proceedsA,
        "The same shares must bear the same booked loss on either side of escrow";
}

// P-22. Both branches start from the same state and block; each call visits
// only the head (maxRequests = 1), so "burns" = supply decrease (P-19).
// Drip-state normalization: see requireDrippedThisBlock. The payout path is
// split into the direct and claimable cases; the two rules together cover
// every head owner.
function splitPaysNoMore(env e, uint256 x1, uint256 x2, address owner) returns bool {
    uint256 x = require_uint256(x1 + x2);
    mathint supply0 = currentContract.totalSupply;
    storage initial = lastStorage;

    processPendingRedeems(e, x, 1);
    require supply0 - currentContract.totalSupply == to_mathint(x);
    mathint paidSingle = ownerProceeds(owner);

    processPendingRedeems(e, x1, 1) at initial;
    require supply0 - currentContract.totalSupply == to_mathint(x1);
    processPendingRedeems(e, x2, 1);
    require supply0 - currentContract.totalSupply == to_mathint(x);
    return ownerProceeds(owner) <= paidSingle;
}

function requireSplitScene(env e) returns address {
    requireSavingsScene();
    requireStructure();
    requireClockAndSavingsModel(e);
    requireDrippedThisBlock(e);
    uint256 head = currentContract.processedRedeemCount;
    require head < currentContract._redeemRequests.length;
    requireRedeemMirror(head);
    return currentContract._redeemRequests[head].owner;
}

/// @property split_redeem_fill_never_pays_more
rule split_redeem_fill_never_pays_more_direct(env e, uint256 x1, uint256 x2) {
    address owner = requireSplitScene(e);
    require payoutGoesDirect(owner), "Case split: direct payout (the claimable case is the sibling rule)";
    assert splitPaysNoMore(e, x1, x2, owner),
        "Splitting the same burn across calls must not increase total owner receipts";
}

/// @property split_redeem_fill_never_pays_more
rule split_redeem_fill_never_pays_more_claimable(env e, uint256 x1, uint256 x2) {
    address owner = requireSplitScene(e);
    require !payoutGoesDirect(owner), "Case split: claimable payout (the direct case is the sibling rule)";
    assert splitPaysNoMore(e, x1, x2, owner),
        "Splitting the same burn across calls must not increase total owner receipts";
}

// P-24. All listed conditions, the operator caller, no ether, the proven
// structural invariants and the savings model state. An independent dry run
// checks the stated drip precondition; the savings dry run is A-2 (SparkVault
// v1.0.1 redeem() starts with drip(), and redeem succeeds up to maxRedeem).
// Restore pre-drip state for the call under test.
function redeemProgressHolds(env e, uint256 budget, uint256 visits) returns bool {
    requireSavingsScene();
    requireStructure();
    requireClockAndSavingsModel(e);
    requireRealisticMagnitudes(e);
    require e.msg.value == 0 && hasRole(OPERATOR_ROLE(), e.msg.sender);
    require !currentContract.paused && budget >= 1 && visits >= 1;
    uint256 head = currentContract.processedRedeemCount;
    require head < currentContract._redeemRequests.length;
    uint256 headBefore = currentContract._redeemRequests[head].shares;
    requireRedeemMirror(head);
    // Every entry one call can visit under the unrolled loop (run 5 showed a
    // 4th iteration with loop_iter 3) must have a readable status; +4 is margin.
    requireDeclaredStatus(currentContract._redeemRequests[head].owner);
    requireDeclaredStatus(currentContract._redeemRequests[require_uint256(head + 1)].owner);
    requireDeclaredStatus(currentContract._redeemRequests[require_uint256(head + 2)].owner);
    requireDeclaredStatus(currentContract._redeemRequests[require_uint256(head + 3)].owner);
    requireDeclaredStatus(currentContract._redeemRequests[require_uint256(head + 4)].owner);
    require nowChi(e) > 0;
    require convertToShares(e, availableLiquidAssets(e)) >= 1;
    storage initial = lastStorage;
    drip@withrevert(e);
    require !lastReverted, "P-24 premise: drip() does not revert";
    redeemSavings.drip@withrevert(e) at initial;
    require !lastReverted, "A-2: the savings redeem, which begins with drip(), succeeds";
    processPendingRedeems@withrevert(e, budget, visits) at initial;
    bool reverted = lastReverted;
    return !reverted && (currentContract.processedRedeemCount > head ||
        currentContract._redeemRequests[head].shares < headBefore);
}

/// @property redeem_processing_makes_progress
rule redeem_processing_makes_progress(env e, uint256 budget, uint256 visits) {
    assert redeemProgressHolds(e, budget, visits),
        "A funded redemption queue must make progress";
}

/// @property redeem_processing_makes_progress
rule redeem_processing_makes_progress_blocked_owner(env e, uint256 budget, uint256 visits) {
    uint256 head = currentContract.processedRedeemCount;
    address owner = currentContract._redeemRequests[head].owner;
    require currentContract._redeemRequests[head].shares > 0;
    require currentContract.accountStatusOf[owner] == ISparkPrimeVault.AccountStatus.REGISTERED
        && owner == redeemAsset.blockedReceiver && owner != 0
        && owner != currentContract && owner != redeemSavings,
        "Case of the property: the asset transfer to the head owner reverts";
    assert redeemProgressHolds(e, budget, visits),
        "Progress must survive a head owner whose asset transfer reverts";
}

/// @property redeem_processing_makes_progress
rule redeem_processing_makes_progress_fee_only_head(env e, uint256 budget, uint256 visits) {
    require currentContract._redeemRequests[currentContract.processedRedeemCount].shares == 0,
        "Case of the property: the head has zero net shares";
    assert redeemProgressHolds(e, budget, visits),
        "Progress must survive a fee-only head entry";
}

/// @property redeem_processing_makes_progress
rule redeem_processing_makes_progress_zero_savings_fill(env e, uint256 budget, uint256 visits) {
    uint256 headShares = currentContract._redeemRequests[currentContract.processedRedeemCount].shares;
    uint256 liquidShares = convertToShares(e, availableLiquidAssets(e));
    uint256 fill = headShares < budget ? (headShares < liquidShares ? headShares : liquidShares)
                                       : (budget < liquidShares ? budget : liquidShares);
    require headShares > 0 && redeemSavings.convertToShares(e, convertToAssets(e, fill)) == 0,
        "Case of the property: the head fill rounds to zero savings shares";
    assert redeemProgressHolds(e, budget, visits),
        "Progress must survive a fill that rounds to zero savings shares";
}
