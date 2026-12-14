/*
 * ERC20 summaries for SparkPrimeVault.
 *
 * The external ERC20 tokens the vault interacts with (the underlying asset, e.g. USDC, and the
 * savings-vault share token spUSDC) are not part of the scene. Their state is modelled with ghost
 * mappings keyed by the token address (`calledContract`).
 *
 * No hybrid dispatch: the only provided contract is SparkPrimeVault itself. It never calls itself
 * through the ERC20 interface (no `this.` calls), and CVL calls to its own ERC20 functions always
 * run its real code. Its own ERC20 state is therefore real storage, not ghost state.
 *
 * Reach: wildcard entries with the default UNRESOLVED policy. They apply to the unresolved token
 * calls the vault makes on `asset` and `savings`. SafeERC20.safeTransfer / safeTransferFrom do not
 * reach them as external calls: they are summarized in rate-accumulator/common.spec by CVL calls to
 * transferCVL / transferFromCVL below. SafeERC20.forceApprove (initialize) is summarized in
 * rate-accumulator/savings_model.spec where that file is imported (cvlForceApprove),; elsewhere it
 * runs its real code, whose token call is unresolved. The wildcard entries here reach:
 *   - IERC20Like(savings).balanceOf(address(this))
 *   - IERC20Like(asset).decimals() (in initialize)
 * allowance/totalSupply are included to complete the standard model.
 *
 * Assumptions / exclusions: tokens are standard, non-malicious ERC20s. A transfer moves exactly
 * `amount` or fails (by returning false or reverting). Excluded: fee-on-transfer, rebasing,
 * blocklists or other owner-specific reverts beyond insufficient balance or allowance, transfer hooks,
 * and reentrancy. Overflowing recipient balances are pruned (require_uint256).
 * Note: the savings vault's ERC4626 operations (deposit/redeem) are not summarized here. They
 * are AUTO-havocked, which also havocs these (non-persistent) ghosts. That is sound.
 */

methods {
    function _.balanceOf(address account) external
        => balanceOfCVL(calledContract, account) expect uint256;
    function _.allowance(address owner, address spender) external
        => allowanceCVL(calledContract, owner, spender) expect uint256;
    function _.totalSupply() external
        => totalSupplyCVL(calledContract) expect uint256;
    function _.decimals() external
        => decimalsCVL(calledContract) expect uint8;
    function _.transfer(address to, uint256 amount) external with (env e)
        => transferCVL(calledContract, e.msg.sender, to, amount) expect bool;
    function _.transferFrom(address from, address to, uint256 amount) external with (env e)
        => transferFromCVL(calledContract, e.msg.sender, from, to, amount) expect bool;
    function _.approve(address spender, uint256 amount) external with (env e)
        => approveCVL(calledContract, e.msg.sender, spender, amount) expect bool;
}

definition MAX_UINT256() returns uint256 = max_uint256;

// token => account => balance
ghost mapping(address => mapping(address => uint256)) balanceByToken;
// token => owner => spender => allowance
ghost mapping(address => mapping(address => mapping(address => uint256))) allowanceByToken;
// token => totalSupply
ghost mapping(address => uint256) totalSupplyByToken;
// token => decimals (fixed per token)
ghost mapping(address => uint8) decimalsByToken;

function balanceOfCVL(address token, address account) returns uint256 {
    return balanceByToken[token][account];
}

function allowanceCVL(address token, address owner, address spender) returns uint256 {
    return allowanceByToken[token][owner][spender];
}

function totalSupplyCVL(address token) returns uint256 {
    return totalSupplyByToken[token];
}

function decimalsCVL(address token) returns uint8 {
    return decimalsByToken[token];
}

function transferCVL(address token, address sender, address recipient, uint256 amount) returns bool {
    bool returnOnError;
    if (balanceByToken[token][sender] < amount) {
        if (returnOnError) {
            return false;
        } else {
            revert("ERC20: insufficient balance");
        }
    }
    if (sender != recipient) {
        balanceByToken[token][sender] = require_uint256(balanceByToken[token][sender] - amount);
        balanceByToken[token][recipient] = require_uint256(balanceByToken[token][recipient] + amount);
    }
    return true;
}

function transferFromCVL(address token, address spender, address from, address to, uint256 amount) returns bool {
    bool returnOnError;
    uint256 allowed = allowanceByToken[token][from][spender];
    if (allowed < amount || balanceByToken[token][from] < amount) {
        if (returnOnError) {
            return false;
        } else {
            revert("ERC20: insufficient allowance or balance");
        }
    }
    if (allowed != MAX_UINT256()) {
        allowanceByToken[token][from][spender] = require_uint256(allowed - amount);
    }
    if (from != to) {
        balanceByToken[token][from] = require_uint256(balanceByToken[token][from] - amount);
        balanceByToken[token][to] = require_uint256(balanceByToken[token][to] + amount);
    }
    return true;
}

function approveCVL(address token, address owner, address spender, uint256 amount) returns bool {
    bool returnOnError;
    bool fails;
    if (fails) {
        if (returnOnError) {
            return false;
        } else {
            revert("ERC20: approve failed");
        }
    }
    allowanceByToken[token][owner][spender] = amount;
    return true;
}
