import "scene-accounting.spec";

using SignatureWalletHarness as deployedCode;

// Name, version, chain identifier and executing address are fixed across a
// permit on an initialized deployment. The model admits any resulting hash.
persistent ghost initializedPermitDomain(uint256) returns bytes32;

methods {
    function SparkPrimeVault._calculateDomainSeparator(uint256 chainId) internal returns (bytes32)
        => initializedPermitDomain(chainId);
}

/// @property same_block_price_moves_only_by_impair
rule initialized_same_block_price_survives_ordinary_calls(method f)
filtered {
    f -> f.contract == currentContract
         && f.selector != sig:impair(uint256).selector
         && f.selector != sig:upgradeToAndCall(address,bytes).selector
} {
    env caller;
    env reader;
    calldataarg args;
    require reader.block.timestamp == caller.block.timestamp && reader.msg.value == 0;
    require caller.block.timestamp <= max_uint64;
    require currentContract.ext_openzeppelin_storage_Initializable._initialized == 1
        && !currentContract.ext_openzeppelin_storage_Initializable._initializing;
    // OpenZeppelin permits repeated initializer calls during construction.
    // This scope is the deployed proxy after its first initialization.
    require deployedCode.codeLength(reader, currentContract) > 0;

    uint192 quoteBefore = nowChi(reader);
    require quoteBefore <= 2^128;
    uint192 chiBefore = currentContract.chi;
    uint64 rhoBefore = currentContract.rho;
    uint256 vsrBefore = currentContract.vsr;
    f@withrevert(caller, args);
    if (lastReverted) {
        assert currentContract.chi == chiBefore && currentContract.rho == rhoBefore
            && currentContract.vsr == vsrBefore, "A revert restores the price inputs";
    }
    uint192 quoteAfter = nowChi@withrevert(reader);
    assert !lastReverted && quoteAfter == quoteBefore,
        "The initialized vault must retain its live quote at the same timestamp";
}
