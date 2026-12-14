// Merged from AutoProver run e6d1c269 (Rate accumulator and impairment). Own model:
// ERC20 ghosts (summaries/custom_summaries.spec), deterministic savings vault
// (savings_model.spec), axiomatized _rpow (rpow_model.spec). No harness links.
// Shared infrastructure for every SparkPrimeVault spec buffer.
// Mandatory imports (AutoSetup + protocol ERC20 ghost model for `asset` / `savings` share token).
import "../summaries/SparkPrimeVault_base_summaries.spec";
import "../summaries/custom_summaries.spec";

methods {
    function chi() external returns (uint192) envfree;
    function rho() external returns (uint64) envfree;
    function vsr() external returns (uint256) envfree;
    function minVSR() external returns (uint256) envfree;
    function maxVSR() external returns (uint256) envfree;
    function paused() external returns (bool) envfree;
    function totalSupply() external returns (uint256) envfree;
    function balanceOf(address) external returns (uint256) envfree;
    function claimableAssetsOf(address) external returns (uint256) envfree;
    function totalClaimable() external returns (uint256) envfree;
    function pendingDepositSavingsShares() external returns (uint256) envfree;
    function pendingCancelledDepositSavingsShares() external returns (uint256) envfree;
    function pendingRedeemShares() external returns (uint256) envfree;
    function processedDepositCount() external returns (uint256) envfree;
    function processedDepositCancellationCount() external returns (uint256) envfree;
    function processedRedeemCount() external returns (uint256) envfree;
    function allowance(address, address) external returns (uint256) envfree;
    function maxCapacity() external returns (uint256) envfree;
    function minDeposit() external returns (uint256) envfree;
    function minDepositCancellation() external returns (uint256) envfree;
    function minRedeem() external returns (uint256) envfree;
    function redeemFeeRate() external returns (uint256) envfree;
    function maxRedeemFeeRate() external returns (uint256) envfree;
    function savings() external returns (address) envfree;
    function asset() external returns (address) envfree;
    function hasRole(bytes32, address) external returns (bool) envfree;
    function LOSS_MANAGER_ROLE() external returns (bytes32) envfree;
    function OPERATOR_ROLE() external returns (bytes32) envfree;
    function PAUSER_ROLE() external returns (bytes32) envfree;
    function DEFAULT_ADMIN_ROLE() external returns (bytes32) envfree;
}

// Deterministic SafeERC20 transfers (OZ 5.x lib/oz/contracts/token/ERC20/utils/SafeERC20.sol:
// safeTransfer / safeTransferFrom call token.transfer / transferFrom and revert unless the call
// succeeds and returns true or nothing). Modelled as the ghost ERC20 of custom_summaries.spec
// (transferCVL / transferFromCVL, spender = the vault) with a revert on `false`. They replace the
// generic OZ_SafeERC20.spec summaries, whose CVL-level `token.transfer(e, ..)` call draws a fresh
// env per call and is dispatched to whatever scene contract implements the method (without an
// extra ERC20 in the scene that is only SparkPrimeVault itself, which made requestDeposit always
// revert). Failure conditions kept: insufficient balance, insufficient allowance (transferFrom).
methods {
    function SafeERC20.safeTransfer(address token, address to, uint256 value) internal
        => safeTransferDet(executingContract, token, to, value);
    function SafeERC20.safeTransferFrom(address token, address from, address to, uint256 value) internal
        => safeTransferFromDet(executingContract, token, from, to, value);
}

function safeTransferDet(address vault, address token, address to, uint256 value) {
    if (!transferCVL(token, vault, to, value)) {
        revert("SafeERC20: transfer returned false");
    }
}

function safeTransferFromDet(address vault, address token, address from, address to, uint256 value) {
    if (!transferFromCVL(token, vault, from, to, value)) {
        revert("SafeERC20: transferFrom returned false");
    }
}

definition RAYc() returns mathint = 1000000000000000000000000000;
definition MAXVSRc() returns mathint = 1000000021979553151239153027;

// Functions whose body calls drip() (accrual) -- design: setVSR, impair, requestDeposit,
// requestRedeem and the three processPending* functions, plus drip itself.
definition dripsInternally(method f) returns bool =
       f.selector == sig:drip().selector
    || f.selector == sig:setVSR(uint256).selector
    || f.selector == sig:impair(uint256).selector
    || f.selector == sig:requestDeposit(uint256,uint16).selector
    || f.selector == sig:requestRedeem(uint256).selector
    || f.selector == sig:processPendingDeposits(uint256,uint256).selector
    || f.selector == sig:processPendingDepositCancellations(uint256,uint256).selector
    || f.selector == sig:processPendingRedeems(uint256,uint256).selector;

definition isInitialize(method f) returns bool =
    f.selector == sig:initialize(address,string,string,address,uint256,uint256,uint256).selector;

// ASSUMPTION (threat_model.md "State the initialized-proxy assumption"): we reason about the
// initialized proxy. OZ Initializable stores `_initialized == 1` after `initialize`
// (the implementation contract itself has it at type(uint64).max). A deployed proxy has code,
// so the `construction` re-initialization path of the `initializer` modifier is closed.
function requireInitialized() {
    require currentContract.ext_openzeppelin_storage_Initializable._initialized == 1,
        "initialized proxy (threat model assumption)";
    require nativeCodesize[currentContract] > 0, "deployed proxy has code";
}

// Call nowChi() at timestamp t, with no ether attached (view function).
function nowChiAt(uint256 t) returns uint192 {
    env eV;
    require eV.block.timestamp == t, "the view is evaluated at timestamp t";
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    return nowChi(eV);
}

function totalAssetsAt(uint256 t) returns uint256 {
    env eV;
    require eV.block.timestamp == t, "the view is evaluated at timestamp t";
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    return totalAssets(eV);
}

function assetsOfAt(uint256 t, address o) returns uint256 {
    env eV;
    require eV.block.timestamp == t, "the view is evaluated at timestamp t";
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    return assetsOf(eV, o);
}

function convertToAssetsAt(uint256 t, uint256 s) returns uint256 {
    env eV;
    require eV.block.timestamp == t, "the view is evaluated at timestamp t";
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    return convertToAssets(eV, s);
}

function convertToSharesAt(uint256 t, uint256 a) returns uint256 {
    env eV;
    require eV.block.timestamp == t, "the view is evaluated at timestamp t";
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    return convertToShares(eV, a);
}
