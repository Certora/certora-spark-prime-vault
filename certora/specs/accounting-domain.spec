// The vault domain is read-only at a fixed chain, contract and initialized metadata.
persistent ghost accountingPermitDomain(uint256) returns bytes32;

methods {
    function SparkPrimeVault._calculateDomainSeparator(uint256 chainId) internal returns (bytes32)
        => accountingPermitDomain(chainId);
}

