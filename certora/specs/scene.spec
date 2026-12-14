// All SafeERC20 paths used by the linked deployment call the concrete token models below.
import "summaries/OpenZeppelin/OZ_Arrays.spec";
import "summaries/OpenZeppelin/OZ_Math-SparkPrimeVault.spec";
import "erc7201.spec";

using SavingsVaultHarness as savingsModel;

using AssetHarness as sceneAsset;
using SparkPrimeVault as sceneVault;

links {
    sceneVault.savings => savingsModel;
    sceneVault.asset => sceneAsset;
    savingsModel.asset => sceneAsset;
    sceneAsset.primeVault => sceneVault;
    sceneAsset.savingsVault => savingsModel;
}

persistent ghost compoundAtRay(uint256, uint256) returns uint256 {
    axiom forall uint256 base. compoundAtRay(base, 0) == 10^27;
    axiom forall uint256 elapsed. compoundAtRay(10^27, elapsed) == 10^27;
    axiom forall uint256 base. forall uint256 elapsed.
        base >= 10^27 => compoundAtRay(base, elapsed) >= 10^27;
    axiom forall uint256 base. forall uint256 first. forall uint256 second.
        base >= 10^27 && first <= second => compoundAtRay(base, first) <= compoundAtRay(base, second);
}

methods {
    function _.safeTransfer(address token, address receiver, uint256 amount) internal
        => linkedSafeTransfer(executingContract, token, receiver, amount) expect void;
    function _.safeTransferFrom(address token, address owner, address receiver, uint256 amount) internal
        => linkedSafeTransferFrom(executingContract, token, owner, receiver, amount) expect void;
    function _.forceApprove(address token, address spender, uint256 amount) internal
        => linkedForceApprove(executingContract, token, spender, amount) expect void;
    // These are initialization reads from the deployment's supplied savings and asset addresses.
    function _.asset() external => DISPATCHER(true);
    function _.decimals() external => DISPATCHER(true);
    function SparkPrimeVault._rpow(uint256 base, uint256 elapsed) internal returns (uint256)
        => compoundAtRay(base, elapsed);
    function SavingsVaultHarness._rpow(uint256 base, uint256 elapsed) internal returns (uint256)
        => compoundAtRay(base, elapsed);
}

// Only the two linked ERC20s are valid dependencies in this deployment. Both
// return true on success and revert on failure. Capture and propagate each
// revert explicitly, including on zero-amount transfers to a blocked receiver.
function linkedSafeTransfer(address caller, address token, address receiver, uint256 amount) {
    env e;
    require e.msg.sender == caller && e.msg.value == 0;
    bool success;
    if (token == sceneAsset) {
        success = sceneAsset.transfer@withrevert(e, receiver, amount);
        if (lastReverted || !success) revert();
    } else {
        require token == savingsModel;
        success = savingsModel.transfer@withrevert(e, receiver, amount);
        if (lastReverted || !success) revert();
    }
}

function linkedSafeTransferFrom(address caller, address token, address owner, address receiver, uint256 amount) {
    env e;
    require token == sceneAsset && e.msg.sender == caller && e.msg.value == 0;
    bool success = sceneAsset.transferFrom@withrevert(e, owner, receiver, amount);
    if (lastReverted || !success) revert();
}

// AssetHarness.approve sets the allowance even if it is already positive. Its
// only failing input is a zero spender; OZ's zero-approval retry then fails too.
function linkedForceApprove(address caller, address token, address spender, uint256 amount) {
    env e;
    require token == sceneAsset && e.msg.sender == caller && e.msg.value == 0;
    bool success = sceneAsset.approve@withrevert(e, spender, amount);
    if (lastReverted || !success) revert();
}
