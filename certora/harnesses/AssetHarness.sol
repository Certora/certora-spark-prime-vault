// SPDX-License-Identifier: AGPL-3.0-or-later
pragma solidity 0.8.34;

/// Six-decimal, exact-transfer USDC model for the SparkPrimeVault proof scene.
contract AssetHarness {
    uint8 public constant decimals = 6;

    uint256 public totalSupply;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    address public controller;
    address public primeVault;
    address public savingsVault;
    address public blockedReceiver; // Zero disables receiver blocking.

    constructor(
        address initialHolder,
        uint128 initialSupply,
        address controller_,
        address primeVault_,
        address savingsVault_
    ) {
        require(initialHolder != address(0) && controller_ != address(0));
        require(primeVault_ != address(0) && savingsVault_ != address(0));
        require(primeVault_ != savingsVault_);
        controller = controller_;
        primeVault = primeVault_;
        savingsVault = savingsVault_;
        totalSupply = initialSupply;
        balanceOf[initialHolder] = initialSupply;
    }

    /// The environment may change which ordinary receiver can receive USDC.
    function setBlockedReceiver(address receiver) external {
        require(msg.sender == controller);
        require(receiver != primeVault && receiver != savingsVault);
        blockedReceiver = receiver;
    }

    function approve(address spender, uint256 amount) external returns (bool) {
        require(spender != address(0));
        allowance[msg.sender][spender] = amount;
        return true;
    }

    function transfer(address receiver, uint256 amount) external returns (bool) {
        _transfer(msg.sender, receiver, amount);
        return true;
    }

    function transferFrom(address owner, address receiver, uint256 amount) external returns (bool) {
        allowance[owner][msg.sender] -= amount;
        _transfer(owner, receiver, amount);
        return true;
    }

    function _transfer(address owner, address receiver, uint256 amount) internal {
        require(owner != address(0) && receiver != address(0));
        require(receiver != blockedReceiver || receiver == primeVault || receiver == savingsVault);
        balanceOf[owner] -= amount;
        balanceOf[receiver] += amount;
    }
}
