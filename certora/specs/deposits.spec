import "scene-accounting.spec";
import "accounting-domain.spec";
import "invariants.spec";

using AssetHarness as depositAsset;
using SavingsVaultHarness as depositSavings;

// Queue numbers follow the storage declarations: deposit, cancellation, redeem.
definition queueLength(uint8 queue) returns uint256 =
    queue == 0 ? currentContract._depositRequests.length :
    queue == 1 ? currentContract._depositCancellationRequests.length :
                 currentContract._redeemRequests.length;

definition queueUnits(uint8 queue, uint256 id) returns uint256 =
    queue == 0 ? currentContract._depositRequests[id].shares :
    queue == 1 ? currentContract._depositCancellationRequests[id].shares :
                 currentContract._redeemRequests[id].shares;

definition queueOwner(uint8 queue, uint256 id) returns address =
    queue == 0 ? currentContract._depositRequests[id].owner :
    queue == 1 ? currentContract._depositCancellationRequests[id].owner :
                 currentContract._redeemRequests[id].owner;

/// @property request_owner_is_immutable
rule request_owner_is_immutable(method f, uint8 queue, uint256 id)
filtered {
    f -> f.contract == currentContract && !f.isView
        && f.selector != sig:upgradeToAndCall(address,bytes).selector
} {
    env e;
    calldataarg args;
    require queue < 3 && id < queueLength(queue);
    require queueUnits(queue, id) > 0;
    address owner = queueOwner(queue, id);
    f(e, args);
    assert (id < queueLength(queue) && queueUnits(queue, id) > 0) => queueOwner(queue, id) == owner,
        "An outstanding request retains its owner";
}

/// @property request_shares_never_increase
rule request_shares_never_increase(method f, uint8 queue, uint256 id)
filtered {
    f -> f.contract == currentContract && !f.isView
        && f.selector != sig:upgradeToAndCall(address,bytes).selector
} {
    env e;
    calldataarg args;
    require queue < 3 && id < queueLength(queue);
    mathint before = queueUnits(queue, id);
    f(e, args);
    assert id < queueLength(queue) => queueUnits(queue, id) <= before,
        "No call increases an existing request's remaining units";
}

/// @property queue_heads_and_lengths_never_decrease
rule queue_heads_and_lengths_never_decrease(method f)
filtered {
    f -> f.contract == currentContract && !f.isView
        && f.selector != sig:upgradeToAndCall(address,bytes).selector
} {
    env e;
    calldataarg args;
    uint256 depositHead = currentContract.processedDepositCount;
    uint256 cancellationHead = currentContract.processedDepositCancellationCount;
    uint256 redeemHead = currentContract.processedRedeemCount;
    uint256 depositLength = queueLength(0);
    uint256 cancellationLength = queueLength(1);
    uint256 redeemLength = queueLength(2);
    f(e, args);
    assert currentContract.processedDepositCount >= depositHead &&
           currentContract.processedDepositCancellationCount >= cancellationHead &&
           currentContract.processedRedeemCount >= redeemHead &&
           queueLength(0) >= depositLength && queueLength(1) >= cancellationLength &&
           queueLength(2) >= redeemLength, "Queue indices are append-only and heads do not retreat";
}

/**********************************************************************************************/
/*** Shared premises                                                                        ***/
/**********************************************************************************************/

definition RAY_UNITS() returns mathint = 10^27;

// Integer form of the design.md bound "less than q / RAY + 1" for an integer
// shortfall: shortfall < q/RAY + 1  <=>  shortfall <= ceil(q / RAY).
definition ceilDivRay(mathint q) returns mathint = (q + RAY_UNITS() - 1) / RAY_UNITS();

// Scene facts and A-16 for the call env `e`.
function requireDepositsDomain(env e) {
    require e.msg.value == 0, "The processing and request entry points are nonpayable";
    require currentContract.savings == depositSavings && currentContract.asset == depositAsset,
        "A-1: the configured savings vault is spUSDC v1.0.1 over the vault's asset (the linked scene)";
    require depositAsset.totalSupply <= max_uint128 && depositSavings.totalSupply <= max_uint128,
        "A-16: the asset supply and the savings-share supply fit in 128 bits";
    require currentContract.maxCapacity <= max_uint128,
        "A-16: capacity is capped at type(uint128).max (setCapacity enforces it, initialize leaves it 0)";
    require nowChi(e) <= 2^128, "A-16: nowChi() is at most 2^128";
    requireChainTime(e);
}

function requireChainTime(env e) {
    require currentContract.rho <= e.block.timestamp && e.block.timestamp <= max_uint64,
        "Chain time: rho is only ever written as a past block.timestamp, block timestamps never decrease, and execution clients hold the header timestamp as uint64";
}

// The deployed savings vault (SparkVault v1.0.1, modelled by SavingsVaultHarness).
function requireHealthySleeve(env e) {
    require depositSavings.chi >= RAY_UNITS() && depositSavings.vsr >= RAY_UNITS()
        && depositSavings.vsr <= depositSavings.MAX_VSR(e) && depositSavings.rho <= e.block.timestamp,
        "SparkVault v1.0.1 starts chi at RAY and never lowers it (A-5), setVsr keeps vsr in [RAY, MAX_VSR], and rho is a past block.timestamp";
    uint256 savingsPrice = depositSavings.nowChi@withrevert(e);
    require !lastReverted, "A-13: savings view functions (convertToAssets, convertToShares, maxRedeem, maxWithdraw) do not revert";
    require to_mathint(depositSavings.totalSupply) * savingsPrice <= max_uint256,
        "A-13 and A-2: totalAssets() of the issued savings shares and the drip inside savings.redeem do not overflow (round-2 CEX)";
}

// A-9 exact ERC-20 ledgers: no single balance exceeds the issued supply.
function requireExactTokenLedgers() {
    require (forall address holder. depositAsset.balanceOf[holder] <= depositAsset.totalSupply),
        "A-9: the honest asset never credits more than it issued";
    require (forall address holder. depositSavings.balanceOf[holder] <= depositSavings.totalSupply),
        "SparkVault v1.0.1 mints and burns balances together with totalSupply";
}

/**********************************************************************************************/
/*** P-21: split deposit fill                                                               ***/
/**********************************************************************************************/

// Mints are attributed to the deposit entry whose owner the processing loop
// read last. In processPendingDeposits every `_mint` is preceded, in the same
// loop iteration, by the read of `request_.owner` of the entry being filled,
// and `_mint` is the only upward write of totalSupply in the vault.
ghost uint256 fillCursor;
ghost uint256 trackedEntry;
ghost mathint trackedMint;

hook Sload address entryOwner currentContract._depositRequests[INDEX uint256 id].owner {
    fillCursor = id;
}

hook Sstore currentContract.totalSupply uint256 newSupply (uint256 oldSupply) {
    if (newSupply > oldSupply && fillCursor == trackedEntry) {
        trackedMint = trackedMint + newSupply - oldSupply;
    }
}

/// @property split_deposit_fill_never_mints_more
rule split_deposit_fill_never_mints_more(env e,
    uint256 whole, uint256 wholeVisits, uint256 partOne, uint256 visitsOne,
    uint256 partTwo, uint256 visitsTwo) {
    // Reachable rate state at a real block: without these the vault's own
    // drip truncates rho to uint64 and the next nowChi() in the same block
    // re-accrues with an unconstrained compounding value (round-2 CEX).
    requireInvariant rate_state_is_sane();
    require currentContract.savings == depositSavings, "A-1: the configured savings vault (the linked scene)";
    requireChainTime(e);
    requireHealthySleeve(e);
    uint256 head = currentContract.processedDepositCount;
    require head < queueLength(0), "P-21: there is a head request";
    mathint startUnits = queueUnits(0, head);
    // Ghost bookkeeping only: track the mints of fills of the head entry.
    require trackedEntry == head && trackedMint == 0, "start the head-fill mint counter at zero";
    storage start = lastStorage;

    // One call fills x of the head request.
    processPendingDeposits(e, whole, wholeVisits);
    mathint x = startUnits - queueUnits(0, head);
    mathint singleMint = trackedMint;

    // From the same state and block, two calls fill x1 then x2.
    processPendingDeposits(e, partOne, visitsOne) at start;
    mathint x1 = startUnits - queueUnits(0, head);
    processPendingDeposits(e, partTwo, visitsTwo);
    mathint x2 = startUnits - x1 - queueUnits(0, head);
    require x1 + x2 == x, "P-21: the split fills sum to the single fill";

    assert trackedMint <= singleMint,
        "Two fills of the head request mint its owner no more than one fill of the same total";
}

/**********************************************************************************************/
/*** P-23: deposit processing progress                                                      ***/
/**********************************************************************************************/

/// @property deposit_processing_makes_progress
rule deposit_processing_makes_progress(env e, uint256 budget, uint256 visits) {
    requireInvariant heads_within_queue_lengths();
    requireInvariant pending_deposit_total_matches_queue();
    requireInvariant total_supply_equals_sum_of_balances();
    requireInvariant rate_state_is_sane();
    requireDepositsDomain(e);
    requireHealthySleeve(e);
    require hasRole(e, OPERATOR_ROLE(e), e.msg.sender), "P-23: caller holds OPERATOR_ROLE";
    require !currentContract.paused && budget >= 1 && visits >= 1, "P-23: not paused, m >= 1, n >= 1";
    uint256 head = currentContract.processedDepositCount;
    uint256 length = queueLength(0);
    require head < length, "P-23: a pending entry exists";
    uint256 initialUnits = queueUnits(0, head);
    require (forall uint256 id. (head <= id && id < length && id < to_mathint(head) + visits
        && currentContract._depositRequests[id].shares != 0)
        => currentContract.accountStatusOf[currentContract._depositRequests[id].owner]
           == ISparkPrimeVault.AccountStatus.REGISTERED),
        "P-23: every non-cancelled entry among the first n pending entries has a REGISTERED owner";
    require nowChi(e) > 0, "P-23: nowChi() > 0";
    require depositSavings.convertToShares(e, convertToAssets(e, availableCapacity(e))) >= 1,
        "P-23: savings.convertToShares(convertToAssets(availableCapacity())) >= 1";
    storage start = lastStorage;
    drip@withrevert(e);
    require !lastReverted, "P-23: drip() does not revert";
    processPendingDeposits@withrevert(e, budget, visits) at start;
    bool ok = !lastReverted;
    assert ok, "An eligible deposit-processing call does not revert";
    assert currentContract.processedDepositCount > head || queueUnits(0, head) < initialUnits,
        "An eligible deposit-processing call advances its head or consumes head units";
}

/**********************************************************************************************/
/*** P-29: operator unblocks the deposit queue                                              ***/
/**********************************************************************************************/

/// @property operator_can_unblock_deposit_queue
rule operator_can_unblock_deposit_queue(env canceller, env processor) {
    requireInvariant heads_within_queue_lengths();
    requireInvariant pending_deposit_total_matches_queue();
    requireInvariant rate_state_is_sane();
    require hasRole(canceller, OPERATOR_ROLE(canceller), canceller.msg.sender), "P-29: step 1 caller is an operator";
    require hasRole(processor, OPERATOR_ROLE(processor), processor.msg.sender), "P-29: step 2 caller is an operator";
    require canceller.block.timestamp <= processor.block.timestamp && canceller.block.number <= processor.block.number,
        "P-29: step 2 happens after step 1 (same or a later block)";
    require !currentContract.paused, "P-29: start not paused";
    uint256 head = currentContract.processedDepositCount;
    require head < queueLength(0), "P-29: there is a head deposit request";
    uint256 remainder = queueUnits(0, head);
    require remainder > 0, "P-29: the head has nonzero shares";
    require currentContract.accountStatusOf[queueOwner(0, head)] != ISparkPrimeVault.AccountStatus.REGISTERED,
        "P-29: the head owner is not REGISTERED";

    // Step 1: an operator cancels the head in full.
    requestDepositCancellation(canceller, head, remainder);

    // Step 2 premises, on the state step 2 starts from.
    requireDepositsDomain(processor);
    requireHealthySleeve(processor);
    storage afterCancel = lastStorage;
    drip@withrevert(processor);
    require !lastReverted, "P-29: drip() does not revert";

    // Step 2: an operator calls processPendingDeposits(0, 1).
    processPendingDeposits@withrevert(processor, 0, 1) at afterCancel;
    bool processed = !lastReverted;
    assert processed, "Step 2 does not revert";
    assert currentContract.processedDepositCount == to_mathint(head) + 1,
        "Step 2 raises processedDepositCount by one";
}

/**********************************************************************************************/
/*** P-27: an unprivileged call cannot block processing                                     ***/
/**********************************************************************************************/

// The entry points that a caller holding no role can complete. Every other
// non-view vault entry point reverts for such a caller, which the companion
// rule `role_free_caller_cannot_run_gated_entry_points` proves; a reverted
// call leaves the state unchanged, so it cannot change a processor's outcome.
definition roleFreeCallable(method f) returns bool =
    f.selector == sig:transfer(address,uint256).selector
    || f.selector == sig:transferFrom(address,address,uint256).selector
    || f.selector == sig:approve(address,uint256).selector
    || f.selector == sig:permit(address,address,uint256,uint256,bytes).selector
    || f.selector == sig:permit(address,address,uint256,uint256,uint8,bytes32,bytes32).selector
    || f.selector == sig:claim(address).selector
    || f.selector == sig:drip().selector
    || f.selector == sig:requestRegistration(address).selector
    || f.selector == sig:requestDeposit(uint256,uint16).selector
    || f.selector == sig:requestDepositCancellation(uint256,uint256).selector
    || f.selector == sig:requestRedeem(uint256).selector
    || f.selector == sig:renounceRole(bytes32,address).selector;

definition holdsNoRole(address account) returns bool =
    (forall bytes32 role. !currentContract.ext_openzeppelin_storage_AccessControl._roles[role].hasRole[account]);

function requireUnprivilegedScenario(env user, env operator) {
    requireInvariant total_supply_equals_sum_of_balances();
    requireInvariant vault_balance_equals_pending_redeem_shares();
    requireInvariant pending_deposit_total_matches_queue();
    requireInvariant pending_cancellation_total_matches_queue();
    requireInvariant pending_redeem_total_matches_queue();
    requireInvariant heads_within_queue_lengths();
    requireInvariant total_claimable_equals_sum_of_claimable();
    requireInvariant claimable_assets_are_backed();
    requireInvariant rate_state_is_sane();
    requireInvariant reserved_accounts_stay_unregistered();
    requireInvariant escrow_cannot_authorize_share_spender(user.msg.sender);
    requireDepositsDomain(operator);
    requireHealthySleeve(operator);
    requireExactTokenLedgers();
    require nowChi(operator) > 0, "P-27: the state has nowChi() > 0";
    require user.block.timestamp == operator.block.timestamp && user.block.number == operator.block.number,
        "P-27: the processor call is repeated in the same block";
    require holdsNoRole(user.msg.sender), "P-27: the caller holds no role";
    // Requested structural invariant account_status_is_declared (not yet proven):
    // setAccountStatus is the only writer and takes an ABI-checked enum argument,
    // so storage never holds an undeclared status; reading one would panic (round-2 CEX).
    require (forall address a. currentContract.accountStatusOf[a] == ISparkPrimeVault.AccountStatus.NONE
        || currentContract.accountStatusOf[a] == ISparkPrimeVault.AccountStatus.REGISTERED
        || currentContract.accountStatusOf[a] == ISparkPrimeVault.AccountStatus.FROZEN),
        "Pending invariant account_status_is_declared";
    require user.msg.sender != currentContract,
        "The vault makes no external call to itself, so it is never the caller of its own entry points";
    require user.msg.sender != depositSavings && user.msg.sender != depositAsset,
        "A-14: neither the asset nor the savings vault calls back into the vault";
    require (forall address holder. currentContract.balanceOf[holder] <= currentContract.totalSupply),
        "Consequence of the proven total_supply_equals_sum_of_balances: its hook constrains a balance only when loaded, and _burn reads totalSupply first (round-2 CEX)";
}

// A-13 and A-16 are standing assumptions about the deployed savings vault and
// asset. They hold in every state, so also after the role-free call.
function requireExternalStateAfterAction(env operator) {
    require depositAsset.totalSupply <= max_uint128 && depositSavings.totalSupply <= max_uint128,
        "A-16: the asset supply and the savings-share supply fit in 128 bits";
    uint256 savingsPrice = depositSavings.nowChi@withrevert(operator);
    require !lastReverted, "A-13: savings view functions do not revert";
    require to_mathint(depositSavings.totalSupply) * savingsPrice <= max_uint256,
        "A-13: convertToAssets / maxWithdraw over the issued savings shares do not overflow (round-2 CEX)";
}

// SparkPrimeVault.sol:501: requestDeposit requires a REGISTERED caller, and the
// proven reserved_accounts_stay_unregistered keeps address(0) and the vault NONE,
// so no live deposit entry is owned by either (round-2 CEX used both as owners).
function requireValidDepositOwners() {
    require (forall uint256 id. (id >= currentContract.processedDepositCount
        && id < currentContract._depositRequests.length
        && currentContract._depositRequests[id].shares != 0)
        => (currentContract._depositRequests[id].owner != 0
            && currentContract._depositRequests[id].owner != currentContract)),
        "Live deposit entries are owned by accounts that were REGISTERED at request time (SparkPrimeVault.sol:501), never address(0) or the vault";
}

/// @property unprivileged_call_cannot_block_processing
rule unprivileged_call_cannot_block_deposit_processing(method action, env user, env operator,
    uint256 maxShares, uint256 maxRequests)
filtered { action -> action.contract == currentContract && !action.isView && roleFreeCallable(action) } {
    calldataarg actionArgs;
    requireUnprivilegedScenario(user, operator);
    requireValidDepositOwners();
    storage start = lastStorage;
    processPendingDeposits@withrevert(operator, maxShares, maxRequests);
    bool beforeWorks = !lastReverted;
    action@withrevert(user, actionArgs) at start;
    requireExternalStateAfterAction(operator);
    processPendingDeposits@withrevert(operator, maxShares, maxRequests);
    bool afterWorks = !lastReverted;
    assert beforeWorks => afterWorks, "A role-free call cannot make a succeeding deposit-processing call revert";
}

/// @property unprivileged_call_cannot_block_processing
// Narrower (recorded): the start state satisfies P-23's D-4 condition, i.e. every
// non-cancelled entry among the first maxRequests pending entries has a REGISTERED
// owner. threat_model.md scopes D-4 out of P-27 (TS-13 is griefing by a user,
// "does not cover a status change by the warden (D-4)").
rule unprivileged_call_cannot_block_deposit_processing_without_d4(method action, env user, env operator,
    uint256 maxShares, uint256 maxRequests)
filtered { action -> action.contract == currentContract && !action.isView && roleFreeCallable(action) } {
    calldataarg actionArgs;
    requireUnprivilegedScenario(user, operator);
    requireValidDepositOwners();
    uint256 head = currentContract.processedDepositCount;
    uint256 length = currentContract._depositRequests.length;
    require (forall uint256 id. (head <= id && id < length && id < to_mathint(head) + maxRequests
        && currentContract._depositRequests[id].shares != 0)
        => currentContract.accountStatusOf[currentContract._depositRequests[id].owner]
           == ISparkPrimeVault.AccountStatus.REGISTERED),
        "D-4 excluded: no non-REGISTERED live entry among the first maxRequests pending entries";
    storage start = lastStorage;
    processPendingDeposits@withrevert(operator, maxShares, maxRequests);
    bool beforeWorks = !lastReverted;
    action@withrevert(user, actionArgs) at start;
    requireExternalStateAfterAction(operator);
    processPendingDeposits@withrevert(operator, maxShares, maxRequests);
    bool afterWorks = !lastReverted;
    assert beforeWorks => afterWorks, "Without a D-4 blocker, a role-free call cannot make a succeeding deposit-processing call revert";
}

/// @property unprivileged_call_cannot_block_processing
rule unprivileged_call_cannot_block_cancellation_processing(method action, env user, env operator,
    uint256 maxShares, uint256 maxRequests)
filtered { action -> action.contract == currentContract && !action.isView && roleFreeCallable(action) } {
    calldataarg actionArgs;
    requireUnprivilegedScenario(user, operator);
    storage start = lastStorage;
    processPendingDepositCancellations@withrevert(operator, maxShares, maxRequests);
    bool beforeWorks = !lastReverted;
    action@withrevert(user, actionArgs) at start;
    requireExternalStateAfterAction(operator);
    processPendingDepositCancellations@withrevert(operator, maxShares, maxRequests);
    bool afterWorks = !lastReverted;
    assert beforeWorks => afterWorks, "A role-free call cannot make a succeeding cancellation-processing call revert";
}

/// @property unprivileged_call_cannot_block_processing
rule unprivileged_call_cannot_block_redeem_processing(method action, env user, env operator,
    uint256 maxShares, uint256 maxRequests)
filtered { action -> action.contract == currentContract && !action.isView && roleFreeCallable(action) } {
    calldataarg actionArgs;
    requireUnprivilegedScenario(user, operator);
    storage start = lastStorage;
    processPendingRedeems@withrevert(operator, maxShares, maxRequests);
    bool beforeWorks = !lastReverted;
    action@withrevert(user, actionArgs) at start;
    requireExternalStateAfterAction(operator);
    processPendingRedeems@withrevert(operator, maxShares, maxRequests);
    bool afterWorks = !lastReverted;
    assert beforeWorks => afterWorks, "A role-free call cannot make a succeeding redeem-processing call revert";
}

/// @property unprivileged_call_cannot_block_processing
rule role_free_caller_cannot_run_gated_entry_points(method f, env user)
filtered {
    f -> f.contract == currentContract && !f.isView && !roleFreeCallable(f)
        && f.selector != sig:upgradeToAndCall(address,bytes).selector
} {
    calldataarg args;
    require holdsNoRole(user.msg.sender), "P-27: the caller holds no role";
    require currentContract.ext_openzeppelin_storage_Initializable._initialized != 0
        && !currentContract.ext_openzeppelin_storage_Initializable._initializing,
        "threat_model.md section 6: the deployed proxy is initialized atomically at deployment";
    f@withrevert(user, args);
    assert lastReverted, "Every other entry point reverts for a caller that holds no role";
}

/**********************************************************************************************/
/*** P-37: deposit filled before impair (KNOWN-VIOLATION, good direction)                   ***/
/**********************************************************************************************/

/// @property deposit_filled_before_impair_bears_no_prior_loss
rule deposit_filled_before_impair_bears_no_prior_loss(env operator, env pauser, env lossManager, env unpauser,
    uint256 budget, uint256 visits, uint256 loss) {
    requireInvariant heads_within_queue_lengths();
    requireInvariant pending_deposit_total_matches_queue();
    requireInvariant total_supply_equals_sum_of_balances();
    requireInvariant rate_state_is_sane();
    requireDepositsDomain(operator);
    requireHealthySleeve(operator);
    require pauser.block.timestamp == operator.block.timestamp && lossManager.block.timestamp == operator.block.timestamp
        && unpauser.block.timestamp == operator.block.timestamp
        && pauser.block.number == operator.block.number && lossManager.block.number == operator.block.number
        && unpauser.block.number == operator.block.number,
        "threat_model.md section 6 multi-step note 3: every step of P-37 is in one block";
    require !currentContract.paused, "P-37: start not paused";
    uint256 head = currentContract.processedDepositCount;
    require head < queueLength(0), "P-37: a deposit request is at the head";
    address depositor = queueOwner(0, head);
    require queueUnits(0, head) > 0, "P-37: the head request is not cancelled";
    require currentContract.accountStatusOf[depositor] == ISparkPrimeVault.AccountStatus.REGISTERED,
        "P-37: its owner E is REGISTERED";
    require depositSavings.convertToShares(operator, convertToAssets(operator, availableCapacity(operator))) >= budget,
        "P-37: capacity is free (it does not limit the run-A fill)";
    mathint fillPrice = nowChi(operator);
    storage start = lastStorage;

    // Run A: processPendingDeposits; pause; impair(L).
    processPendingDeposits(operator, budget, visits);
    mathint supplyAtImpair = currentContract.totalSupply;
    pause(pauser);
    impair(lossManager, loss);
    mathint valueA = assetsOf(operator, depositor);

    // Run B: pause; impair(L); unpause; processPendingDeposits with the same arguments.
    pause(pauser) at start;
    impair(lossManager, loss);
    unpause(unpauser);
    require depositSavings.convertToShares(operator, convertToAssets(operator, availableCapacity(operator))) >= budget,
        "P-37: capacity is free (it does not limit the run-B fill)";
    processPendingDeposits(operator, budget, visits);
    mathint valueB = assetsOf(operator, depositor);

    // T-2 at the run-A fill price and T-5 at the run-A supply: the larger of the
    // two runs' bounds (design.md section 7; T-5 in its integer form ceil(totalSupply/RAY)).
    assert valueA + ceilDivRay(fillPrice) + ceilDivRay(supplyAtImpair) >= valueB,
        "E's share value after filling before impair is at least her value after filling after impair, minus T-2 and T-5";
}

/// @property new_requests_have_nonzero_shares
rule new_requests_have_nonzero_shares(method f, uint256 id)
filtered {
    f -> f.contract == currentContract &&
        (f.selector == sig:requestDeposit(uint256,uint16).selector
         || f.selector == sig:requestDepositCancellation(uint256,uint256).selector
         || f.selector == sig:requestRedeem(uint256).selector)
} {
    env e;
    calldataarg args;
    uint8 queue = f.selector == sig:requestDeposit(uint256,uint16).selector ? 0
        : f.selector == sig:requestDepositCancellation(uint256,uint256).selector ? 1 : 2;
    uint256 initialLength = queueLength(queue);
    f(e, args);
    assert (initialLength <= id && id < queueLength(queue)) => queueUnits(queue, id) > 0,
        "Every newly appended request must carry a nonzero claim";
}
