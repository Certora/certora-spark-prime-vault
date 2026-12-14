using AssetHarness as assetHarness;
using SavingsVaultHarness as savingsVaultHarness;
using SparkPrimeVault as sparkPrimeVault;

links {
    sparkPrimeVault.savings => savingsVaultHarness;
    savingsVaultHarness.asset => [assetHarness, savingsVaultHarness, sparkPrimeVault];
}

methods {
    function _.asset() external => DISPATCHER(true);
    function _.decimals() external => DISPATCHER(true);
}
