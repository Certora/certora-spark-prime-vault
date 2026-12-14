import "summaries/SparkPrimeVault_base_summaries.spec";
import "summaries/SparkPrimeVault_call_resolution.spec";
import "erc7201.spec";
// AutoSetup copies this template and prepends the generated scene imports.
// Also inspect native rule-sanity results for each method's non-reverting paths.
rule sanity(method f) {
    env e;
    calldataarg args;
    uint256 headBefore = currentContract.processedDepositCount;

    f(e, args);

    assert currentContract.processedDepositCount >= headBefore,
        "A successful call cannot rewind the deposit queue";
}
