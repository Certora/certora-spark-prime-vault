# Rate and impairment

- P-18 compares the live quote on both sides of each ordinary call at one timestamp. It starts with a nonzero savings-vault address, which the initializer sets. The scope covers the initialized vault. First initialization, impairment and trusted implementation changes fall outside this check.
- P-30 forks storage, sets only the packed `chi` field to zero on one branch and compares admission of all five exit methods. Both branches use the same caller, calldata and environment.
- Both rules use the shared deterministic compounding summary. A check of the underlying assembly exponentiation requires a separate arithmetic proof.
- The supplemental P-18 rule checks the OpenZeppelin initializer version and in-progress flag directly. It admits a deployed contract in completed version 1, any block timestamp representable in `rho`, and the A-16 bound on the actual pre-call quote. A separate read-only caller observes the price even when the tested call reverts. The rule checks rollback of all three price inputs and compares the quote after both outcomes. It models initialized proxy storage on the implementation target. The deployment transaction itself remains outside this rule.

The [final results](../report/verification-results.json) record the selected cloud verdict for each rule and its independent prerequisites.
