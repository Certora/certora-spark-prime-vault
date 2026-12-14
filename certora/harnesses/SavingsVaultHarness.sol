// SPDX-License-Identifier: AGPL-3.0-or-later
pragma solidity 0.8.34;

import {AssetHarness} from "./AssetHarness.sol";

/// Directly called spUSDC functionality from sparkdotfi/spark-vaults-v2
/// v1.0.1, commit 0a686ba2fcf874bc1542171a323779ba73ac2dc5, src/SparkVault.sol.
contract SavingsVaultHarness {
    uint256 public constant RAY = 1e27;
    uint256 public constant MAX_VSR = 1.000000021979553151239153027e27;

    AssetHarness public asset;
    address public manager;
    mapping(address => bool) public isTaker;
    uint64 public rho;
    uint192 public chi;
    uint256 public vsr;
    uint256 public depositCap;
    uint256 public totalSupply;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    constructor(AssetHarness asset_, address manager_) {
        require(address(asset_) != address(0) && manager_ != address(0));
        asset = asset_;
        manager = manager_;
        chi = uint192(RAY);
        rho = uint64(block.timestamp);
        vsr = RAY;
    }

    // Only the environment sets the sleeve's configuration between vault calls.
    function setDepositCap(uint256 cap) external {
        require(msg.sender == manager);
        depositCap = cap;
    }

    function setTaker(address account, bool enabled) external {
        require(msg.sender == manager);
        isTaker[account] = enabled;
    }

    function setVsr(uint256 rate) external {
        require(msg.sender == manager && rate >= RAY && rate <= MAX_VSR);
        drip();
        vsr = rate;
    }

    function nowChi() public view returns (uint256) {
        return block.timestamp > rho ? _rpow(vsr, block.timestamp - rho) * chi / RAY : chi;
    }

    function drip() public returns (uint256 price) {
        price = nowChi();
        if (block.timestamp > rho) {
            // Preserve the deployed event-amount arithmetic and its potential revert.
            uint256 accruedAssets = totalSupply * price / RAY - totalSupply * chi / RAY;
            chi = uint192(price);
            rho = uint64(block.timestamp);
            emit Drip(price, accruedAssets);
        }
    }

    event Drip(uint256 price, uint256 accruedAssets);

    function convertToAssets(uint256 shares) public view returns (uint256) {
        return shares * nowChi() / RAY;
    }

    function convertToShares(uint256 assets) public view returns (uint256) {
        return assets * RAY / nowChi();
    }

    function totalAssets() public view returns (uint256) {
        return convertToAssets(totalSupply);
    }

    function maxRedeem(address owner) external view returns (uint256) {
        uint256 liquidShares = convertToShares(asset.balanceOf(address(this)));
        uint256 owned = balanceOf[owner];
        return liquidShares > owned ? owned : liquidShares;
    }

    function maxWithdraw(address owner) external view returns (uint256) {
        uint256 liquidAssets = asset.balanceOf(address(this));
        uint256 ownedAssets = convertToAssets(balanceOf[owner]);
        return liquidAssets > ownedAssets ? ownedAssets : liquidAssets;
    }

    function deposit(uint256 assets, address receiver) external returns (uint256 shares) {
        shares = assets * RAY / drip();
        require(receiver != address(0) && receiver != address(this));
        require(!isTaker[msg.sender] && !isTaker[receiver]);
        require(totalAssets() + assets <= depositCap);
        require(asset.transferFrom(msg.sender, address(this), assets));
        totalSupply += shares;
        unchecked {
            balanceOf[receiver] += shares;
        }
    }

    function redeem(uint256 shares, address receiver, address owner) external returns (uint256 assets) {
        assets = shares * drip() / RAY;
        uint256 balance = balanceOf[owner];
        require(balance >= shares);
        _spendShares(owner, shares);
        unchecked {
            balanceOf[owner] = balance - shares;
            totalSupply -= shares;
        }
        require(assets <= asset.balanceOf(address(this)));
        require(asset.transfer(receiver, assets));
    }

    function approve(address spender, uint256 shares) external returns (bool) {
        allowance[msg.sender][spender] = shares;
        return true;
    }

    function transfer(address receiver, uint256 shares) external returns (bool) {
        _transfer(msg.sender, receiver, shares);
        return true;
    }

    function transferFrom(address owner, address receiver, uint256 shares) external returns (bool) {
        _spendShares(owner, shares);
        _transfer(owner, receiver, shares);
        return true;
    }

    function _transfer(address owner, address receiver, uint256 shares) internal {
        require(receiver != address(0) && receiver != address(this));
        uint256 balance = balanceOf[owner];
        require(balance >= shares);
        unchecked {
            balanceOf[owner] = balance - shares;
            balanceOf[receiver] += shares;
        }
    }

    function _spendShares(address owner, uint256 shares) internal {
        if (owner == msg.sender) return;
        uint256 allowed = allowance[owner][msg.sender];
        if (allowed == type(uint256).max) return;
        allowance[owner][msg.sender] = allowed - shares;
    }

    function _rpow(uint256 x, uint256 n) internal pure returns (uint256 z) {
        assembly {
            switch x case 0 {switch n case 0 {z := RAY} default {z := 0}}
            default {
                switch mod(n, 2) case 0 { z := RAY } default { z := x }
                let half := div(RAY, 2)  // for rounding.
                for { n := div(n, 2) } n { n := div(n,2) } {
                    let xx := mul(x, x)
                    if iszero(eq(div(xx, x), x)) { revert(0,0) }
                    let xxRound := add(xx, half)
                    if lt(xxRound, xx) { revert(0,0) }
                    x := div(xxRound, RAY)
                    if mod(n,2) {
                        let zx := mul(z, x)
                        if and(iszero(iszero(x)), iszero(eq(div(zx, x), z))) { revert(0,0) }
                        let zxRound := add(zx, half)
                        if lt(zxRound, zx) { revert(0,0) }
                        z := div(zxRound, RAY)
                    }
                }
            }
        }
    }

}
