import "scene-accounting.spec";
import "invariants.spec";

using SavingsVaultHarness as cancelSleeve;
using AssetHarness as cancelAsset;

// Helper lemma (no property). `accountStatusOf` is a uint8-backed enum slot.
// The processor's `accountStatusOf[owner_] == REGISTERED` (src line 978) and the
// public getter both apply Solidity's enum range check to the stored byte, so a
// stored value above FROZEN makes both revert (Panic 0x21). The only writer is
// setAccountStatus (src line 286), whose AccountStatus argument is ABI-decoded
// with the same range check, and unwritten storage holds 0 = NONE. This rule
// proves that no vault method turns a readable status into an unreadable one.
// A CVL comparison of the enum cannot state this: the prover's trivial-invariant
// check reported such an invariant as a tautology (round 2, run 1).
// Excluded: view methods cannot write storage; upgradeToAndCall runs arbitrary new implementation code (as in
// invariants.spec); both permit overloads write only nonces and allowance
// (src lines 661-714) and fail only the prover's hashing-length bound on the token name.
rule account_status_stays_readable(env e, method f, calldataarg args, address account)
    filtered { f -> f.contract == currentContract && !f.isView
        && f.selector != sig:upgradeToAndCall(address,bytes).selector
        && f.selector != sig:permit(address,address,uint256,uint256,uint8,bytes32,bytes32).selector
        && f.selector != sig:permit(address,address,uint256,uint256,bytes).selector }
{
    env reader;
    require reader.msg.value == 0, "The getter is nonpayable";
    accountStatusOf@withrevert(reader, account);
    require !lastReverted, "Start from a declared status";
    f(e, args);
    accountStatusOf@withrevert(reader, account);
    assert !lastReverted;
}

// Assumes what account_status_stays_readable proves inductively from the
// all-zero (NONE) initial storage: the account's stored status is a declared member.
function requireReadableStatus(address account) {
    env reader;
    require reader.msg.value == 0, "The getter is nonpayable";
    accountStatusOf@withrevert(reader, account);
    require !lastReverted, "account_status_stays_readable: stored statuses are declared AccountStatus members";
}

/// @property cancellation_request_keeps_deposit_owner
rule cancellation_inherits_original_owner(env e, uint256 id, uint256 amount) {
    uint256 index = currentContract._depositCancellationRequests.length;
    address originalOwner = currentContract._depositRequests[id].owner;
    uint256 created = requestDepositCancellation(e, id, amount);
    assert created == index && currentContract._depositCancellationRequests.length == to_mathint(index) + 1;
    assert currentContract._depositCancellationRequests[index].owner == originalOwner;
}

/// @property cancellation_processing_makes_progress
rule eligible_cancellation_processing_advances(env e, uint256 budget, uint256 visits) {
    requireInvariant pending_cancellation_total_matches_queue();
    requireInvariant total_claimable_equals_sum_of_claimable();
    requireInvariant claimable_assets_are_backed();
    require e.msg.value == 0, "Nonpayable processor call";
    require currentContract.savings == cancelSleeve && currentContract.asset == cancelAsset
        && cancelSleeve.asset == cancelAsset, "A-1 identifies the savings sleeve and underlying";
    require cancelAsset.primeVault == currentContract && cancelAsset.savingsVault == cancelSleeve,
        "A-10 exempts both custody addresses from recipient blocking";
    require cancelAsset.totalSupply <= max_uint128 && cancelSleeve.totalSupply <= max_uint128,
        "A-16 caps external token supply";
    // Only the two custody balances are bounded. Every other holder balance stays
    // unconstrained: a direct payment that overflows it reverts inside the caught
    // owner redeem, which the property must withstand anyway.
    require to_mathint(cancelAsset.balanceOf[currentContract]) + cancelAsset.balanceOf[cancelSleeve]
        <= cancelAsset.totalSupply && cancelSleeve.balanceOf[currentContract] <= cancelSleeve.totalSupply,
        "A-9: the distinct custody addresses hold disjoint units of the issued asset and of issued savings shares";
    require cancelSleeve.vsr >= 10^27 && cancelSleeve.vsr <= cancelSleeve.MAX_VSR(e) &&
        cancelSleeve.chi >= 10^27 && cancelSleeve.rho <= e.block.timestamp,
        "SparkVault v1.0.1 initializes at RAY, constrains its VSR setters, and records the last drip time";
    require e.block.timestamp <= max_uint64,
        "SparkVault v1.0.1 and SparkPrimeVault store rho as uint64; block timestamps stay below 2^64";
    uint256 liveSavingsPrice = cancelSleeve.nowChi(e);
    require liveSavingsPrice >= cancelSleeve.chi, "A-5 forbids a falling savings share price";
    require to_mathint(cancelSleeve.totalSupply) * liveSavingsPrice <= max_uint256,
        "A-13 guarantees the sleeve's convertToAssets for its issued shares returns without arithmetic overflow";
    require budget >= 1 && visits >= 1, "P-25 positive processing limits";
    require hasRole(e, OPERATOR_ROLE(e), e.msg.sender), "P-25 operator";
    uint256 head = currentContract.processedDepositCancellationCount;
    require head < currentContract._depositCancellationRequests.length, "P-25 pending entry";
    // The unrolled loop (loop_iter = 3; the prover's unrolling reached a fourth
    // iteration in round 2, run 2) reads at most these five owners.
    // require_uint256 only drops head >= 2^256 - 4, which needs ~2^256 pushes to the queue.
    requireReadableStatus(currentContract._depositCancellationRequests[head].owner);
    requireReadableStatus(currentContract._depositCancellationRequests[require_uint256(head + 1)].owner);
    requireReadableStatus(currentContract._depositCancellationRequests[require_uint256(head + 2)].owner);
    requireReadableStatus(currentContract._depositCancellationRequests[require_uint256(head + 3)].owner);
    requireReadableStatus(currentContract._depositCancellationRequests[require_uint256(head + 4)].owner);
    uint256 remainder = currentContract._depositCancellationRequests[head].shares;
    require cancelSleeve.maxRedeem(e, currentContract) >= 1, "P-25 available savings liquidity";
    storage start = lastStorage;
    drip@withrevert(e);
    require !lastReverted, "P-25 drip succeeds from the starting state";
    processPendingDepositCancellations@withrevert(e, budget, visits) at start;
    bool success = !lastReverted;
    assert success;
    assert currentContract.processedDepositCancellationCount > head ||
        currentContract._depositCancellationRequests[head].shares < remainder;
}

/// @property registered_owner_can_always_cancel_own_deposit
rule eligible_registered_owner_can_cancel(env e, uint256 id, uint256 amount) {
    requireInvariant pending_deposit_total_matches_queue();
    require e.msg.value == 0, "Nonpayable cancellation request";
    require currentContract.processedDepositCount <= id && id < currentContract._depositRequests.length,
        "P-28 pending deposit ID";
    require currentContract._depositRequests[id].owner == e.msg.sender, "P-28 request owner";
    require currentContract.accountStatusOf[e.msg.sender] == ISparkPrimeVault.AccountStatus.REGISTERED,
        "P-28 registered caller";
    uint256 remainder = currentContract._depositRequests[id].shares;
    require remainder > 0 && (amount == remainder ||
        (amount >= currentContract.minDepositCancellation && amount < remainder)), "P-28 eligible quantity";
    require currentContract._depositCancellationRequests.length < max_uint256 &&
        to_mathint(currentContract.pendingCancelledDepositSavingsShares) + amount <= max_uint256,
        "P-28 representable queue length and aggregate";
    requestDepositCancellation@withrevert(e, id, amount);
    assert !lastReverted;
}

/// @property cancellation_processing_makes_progress
rule one_cancellation_after_sleeve_accrual(env e, uint256 budget) {
    requireInvariant pending_cancellation_total_matches_queue();
    requireInvariant total_claimable_equals_sum_of_claimable();
    requireInvariant claimable_assets_are_backed();
    require e.msg.value == 0 && budget > 0, "P-25 nonpayable call and positive share budget";
    require hasRole(e, OPERATOR_ROLE(e), e.msg.sender), "P-25 operator";
    require currentContract.savings == cancelSleeve && currentContract.asset == cancelAsset &&
        cancelSleeve.asset == cancelAsset, "A-1 identifies the deployed custody contracts";
    require cancelAsset.primeVault == currentContract && cancelAsset.savingsVault == cancelSleeve,
        "A-10 permits delivery to both custody addresses";

    // Restrict the comparison to a healthy initialized sleeve after an actual
    // successful public drip at the processing timestamp. The prime state and
    // the head owner's registration / receiver-blocking state remain symbolic.
    require e.block.timestamp >= cancelSleeve.rho && e.block.timestamp <= max_uint64,
        "SparkVault v1.0.1 stores its last drip timestamp as uint64";
    require cancelSleeve.chi >= 10^27 && cancelSleeve.vsr >= 10^27 &&
        cancelSleeve.vsr <= cancelSleeve.MAX_VSR(e), "A-5 and v1.0.1's initialized VSR bounds";
    uint256 livePrice = cancelSleeve.nowChi(e);
    require livePrice >= cancelSleeve.chi && livePrice <= max_uint192,
        "A-5 and v1.0.1's post-drip uint192 storage require a representable nondecreasing savings price";
    cancelSleeve.drip(e);
    assert cancelSleeve.chi == livePrice && cancelSleeve.rho == e.block.timestamp,
        "A successful sleeve update stores the quoted price and processing timestamp";

    require cancelAsset.totalSupply <= max_uint128 && cancelSleeve.totalSupply <= max_uint128,
        "A-16 caps external token supplies";
    require (forall address holder. cancelAsset.balanceOf[holder] <= cancelAsset.totalSupply),
        "A-9 exact ERC-20 balances are bounded by total issued tokens";
    require to_mathint(cancelAsset.balanceOf[currentContract]) + cancelAsset.balanceOf[cancelSleeve]
        <= cancelAsset.totalSupply && cancelSleeve.balanceOf[currentContract] <= cancelSleeve.totalSupply,
        "The distinct custody addresses hold disjoint units of the issued asset";

    uint256 head = currentContract.processedDepositCancellationCount;
    require head < currentContract._depositCancellationRequests.length, "P-25 pending entry";
    requireReadableStatus(currentContract._depositCancellationRequests[head].owner);
    uint256 units = currentContract._depositCancellationRequests[head].shares;
    uint256 liquid = cancelSleeve.maxRedeem(e, currentContract);
    require liquid > 0, "P-25 positive quoted liquidity";
    uint256 limit = budget < liquid ? budget : liquid;
    uint256 expectedFill = units < limit ? units : limit;

    // Test the prime drip premise from the same world as the processor.
    storage ready = lastStorage;
    drip@withrevert(e);
    require !lastReverted, "P-25 prime drip succeeds";
    processPendingDepositCancellations@withrevert(e, budget, 1) at ready;
    bool processed = !lastReverted;
    assert processed, "Processing one eligible head succeeds";
    assert currentContract.processedDepositCancellationCount ==
        (expectedFill == units ? to_mathint(head) + 1 : to_mathint(head)),
        "The head advances exactly once on a complete fill, including an empty head";
    assert currentContract._depositCancellationRequests[head].shares == to_mathint(units) - expectedFill,
        "The original head loses exactly the number of shares allowed by both limits";
}
