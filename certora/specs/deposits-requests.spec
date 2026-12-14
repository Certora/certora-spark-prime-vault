import "scene-accounting.spec";

using AssetHarness as requestAsset;
using SavingsVaultHarness as requestSavings;

// P-39 on an initialized deployment. Queue numbers follow the storage
// declarations: deposit, cancellation, redeem.
definition requestQueueLength(uint8 queue) returns uint256 =
    queue == 0 ? currentContract._depositRequests.length :
    queue == 1 ? currentContract._depositCancellationRequests.length :
                 currentContract._redeemRequests.length;

definition requestQueueUnits(uint8 queue, uint256 id) returns uint256 =
    queue == 0 ? currentContract._depositRequests[id].shares :
    queue == 1 ? currentContract._depositCancellationRequests[id].shares :
                 currentContract._redeemRequests[id].shares;

/// @property new_requests_have_nonzero_shares
rule new_requests_have_nonzero_shares_initialized(method f, uint256 id)
filtered {
    f -> f.contract == currentContract &&
        (f.selector == sig:requestDeposit(uint256,uint16).selector
         || f.selector == sig:requestDepositCancellation(uint256,uint256).selector
         || f.selector == sig:requestRedeem(uint256).selector)
} {
    env e;
    calldataarg args;
    require currentContract.minDeposit != 0 && currentContract.minDepositCancellation != 0
        && currentContract.minRedeem != 0,
        "_setMinDeposit/_setMinDepositCancellation/_setMinRedeem reject 0 (SparkPrimeVault.sol:953/:959/:965) and initialize calls all three (:201-203); the deployed proxy is initialized (threat_model.md section 6)";
    require e.msg.sender != currentContract,
        "The vault makes no external call to itself, so it never calls its own request functions";
    require e.msg.sender != requestSavings && e.msg.sender != requestAsset,
        "A-14: neither the asset nor the savings vault calls back into the vault";
    uint8 queue = f.selector == sig:requestDeposit(uint256,uint16).selector ? 0
        : f.selector == sig:requestDepositCancellation(uint256,uint256).selector ? 1 : 2;
    uint256 initialLength = requestQueueLength(queue);
    f(e, args);
    assert (initialLength <= id && id < requestQueueLength(queue)) => requestQueueUnits(queue, id) > 0,
        "Every newly appended request must carry a nonzero claim";
}
