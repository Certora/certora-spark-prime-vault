# Spark Prime Vault (spPRIME) v1.0.0-beta.2: findings to share with Spark

- **Target:** `sparkdotfi/spark-prime-vault` tag `v1.0.0-beta.2`, commit `a8f3d62`. In scope: `src/SparkPrimeVault.sol` and how it plugs into the Spark/Sky stack (spUSDC = spark-vaults-v2 v1.0.1, USDC FiatTokenV2_2, the Spark Liquidity Layer / ALM controller, downstream DeFi venues).
- **Baseline:** the two public rc.1 reports (`a1b60c3`): Certora (1 Low, 2 Info, attack vectors, trust assumptions) and ChainSecurity ("CS": #001-#005, SC1-SC9). Anything already reported or acknowledged there is excluded unless we add a genuinely new angle, which is then stated per item.
- **Status:** 2026-12-10. All line numbers refer to `src/SparkPrimeVault.sol` at `a8f3d62` unless another file is named. Every item below was re-checked against the code for this document. Each has a passing Foundry PoC and a campaign property (`campaign/spec/SPEC.md`, results in `campaign/SCOREBOARD.csv`).

## Summary

| ID | Title | Severity | Novelty vs rc.1 audits | Evidence |
|---|---|---|---|---|
| **SPK-01** (PLB-01) | Self-funded pre-impair exit: a holder's own queued deposit pays her redeem at pre-loss `chi`, turning junior spPRIME into a senior claim that `impair` cannot write down | **Low** | New angle on CS SC5 + SC7 (+ OPERATOR worst case). New: the user manufactures the liquidity herself | `test/triage/PLB-01.t.sol` (6/6), `test/explore/plamen-b/PLB01.t.sol` (6/6); P-BAK-06 breaks (5 tools incl. fork), P-BAK-07 (fix) holds |
| **SPK-02** (C4(b)) | Anyone can make spPRIME emit forged zero-value `Transfer` logs (from any non-FROZEN address, from `address(0)`, from the vault escrow) with no allowance | Info | New (neither report) | `PLA.t.sol::test_PLA01_*`, `TOBA.t.sol::test_TOBA02_*`; P-TOK-16 breaks (fuzz, invariant, symbolic) |
| **SPK-03** (C2/C3/C4(a)) | Integration safety: `pause` is a public loss signal while `convertToAssets` keeps accruing; `chi` can fall; price ignores the redeem fee and pause; per-address freeze cannot reach pooled custody | Info (advisory; High for a careless integrator) | New angle. CS SC7 and Certora "act privately" cover the vault-internal side only; no third-party victim is discussed | `IntegrationHazards.t.sol::test_ECB0*`, `TOBA.t.sol::test_TOBA01_*`; P-INT-02/03/04/05 break (fork: 242,079 USDC bad debt on real Morpho) |
| **SPK-04** (C6, + C7) | SLL integration: the ALM `takeFromSparkVault` path calls spPRIME `take` with the same selector but asset units; USDC repayments are stranded; an ALM proxy that is also spUSDC TAKER cannot refill; returned liquidity sits in spUSDC's shared buffer | Info | New angle on CS SC1 / §4.2 (PAU out of scope) and Certora "Liquidity starvation" | `FFY01_ALMTakerIntegration.t.sol`, `PLA.t.sol::test_PLA02_*`, `ECA.t.sol`; P-INT-06 breaks on the real controller v1.11; P-LIV-08 breaks on real spUSDC |
| **SPK-05** (C12) | `requestDepositCancellation`: operator force-cancels are indistinguishable from owner cancels in logs; a full cancel reverts if a partial fill lands first (no "cancel all") | Info | New (neither report) | `TOBB.t.sol::test_TOBB03_*`, `TOBA.t.sol::test_TOBA04_*`; P-CAN-11 and P-CAN-10 break |
| **SPK-06** (§T.3 + C13) | Documentation that could lead an integrator into an unsafe integration (pooled backing described as held, `chi()` described as current, `vsr` bounds, "standard ERC-20", pause scope) | Info | New. CS #003 lists other inconsistencies; none of these | P-BAK-04, P-RAT-04, P-RAT-15, P-TOK-16, P-INT-02 break |

**Severity counts (code findings):** Critical 0 · High 0 · Medium 0 · **Low 1** · **Informational 5**. Total 6.

**Not counted:** one out-of-band operational notice (two live, open, pre-KYC spPRIME proxies on mainnet). See [Operational notice](#operational-notice-out-of-band-urgent).

**What was cut, and why:** [Appendix A](#appendix-a-excluded-and-why) has one line per excluded candidate. Items unsure either way are flagged there with "(borderline)".

**Where the files differ from the session summary** (the files win):
1. The Morpho spUSDC/USDC market used as the "live template" for SPK-03 exists (oracle `0x6B84…C238`, LLTV 96.5%). At block 26598000 it held **1.0 USDC of supply and 0.9 USDC of borrows**. It proves the template is ready to use; it is not a large live exposure.
2. The shared spUSDC buffer lead (ECA-02) is mapped only to CS in `explore/CONSOLIDATED.md`. The Certora rc.1 report also lists it as attack vector "Liquidity starvation: draining spUSDC liquidity stalls all exit queues". It is therefore not a standalone item; its operational lesson is folded into SPK-04.
3. `FINDINGS.md` M-04 still says the staging proxy is "the only configured proxy". The fork campaign found a second open proxy (`0xb82169…48d1`). The summary context is right; FINDINGS.md row M-04 is stale.
4. The PLB-01 fix (P-BAK-07) holds in invariant, Medusa, fuzz and fork runs. In symbolic it holds **for a single call only**.

---

## SPK-01: Self-funded pre-impair exit (PLB-01)

**Severity:** Low (Impact: Medium · Likelihood: Low)
**Novelty vs rc.1:** The outcome (redeems paid at a stale `chi` after an unrealised loss, remaining holders absorb it) is CS SC7 and CS §4.1 OPERATOR worst case "pay out redemptions after a loss but before it is realized". The funding path (pending-request spUSDC pays other users' exits, and `impair` does not reduce pending claims) is CS SC5, marked intended. Certora rc.1 lists "Commingled liquidity" and assumes "roles act in the order pause, adjust, unpause … privately". **New:** an unprivileged REGISTERED holder can create that liquidity herself, on demand, with a cancellable deposit. So:
- SC7 exposure is not bounded by how illiquid Spark keeps the vault;
- the CS "Users" worst case (griefing only) understates what a user can do;
- the obvious operational mitigation ("process cancellations before redeems") does not close it.

**Affected code**
- `:431` `uint256 fillable_ = _min(remaining_, convertToShares(availableLiquidAssets()));`: redeem fills are sized on the whole withdrawable spUSDC position.
- `:910-912` `availableLiquidAssets()` returns `savings.maxWithdraw(address(this))`. It does not subtract `pendingDepositSavingsShares` or `pendingCancelledDepositSavingsShares`.
- `:443-445` the fill is priced at the current (pre-loss) `chi` and paid from the pooled spUSDC.
- `:495-517` `requestDeposit` only queues (no instant fill since rc.1 → beta.2). The deposit stays a spUSDC-denominated claim.
- `:520-558` `requestDepositCancellation` has no `whenNotPaused`; `:374-378` `processPendingDepositCancellations` has no `whenNotPaused`.
- `:252-265` `impair` rewrites only `chi`, i.e. only spPRIME absorbs the write-down. Pending deposit and cancellation claims (in spUSDC shares) are untouched.

**Description**
The vault is fully deployed (the taker has `take`n most backing) and capacity is full. A REGISTERED holder, Mallory, knows of an off-chain loss that Spark has not yet paused for. She:
1. calls `requestRedeem(R)`;
2. calls `requestDeposit(≈R)` with fresh USDC (optionally cancelling it straight away; the cancellation backing is counted the same way).

The operator's routine `processPendingRedeems` then sees her own deposit's spUSDC as liquidity and pays her redeem (and any redeems queued ahead of her) at the pre-loss `chi`. She gets her USDC back at once. She is left with a deposit (or cancellation) claim of equal size, denominated in spUSDC shares, which:
- `impair` cannot reduce;
- she can cancel and collect, including while the vault is paused.

**Impact**
- Her share of the coming write-down (≈ R × loss rate) moves to the holders who were not paid.
- PoC: the remaining holder's loss goes from 20% to 40%. With a funded FIFO prefix, an outside holder's loss goes from 20% to 60%. On the fork (real spUSDC), two remaining holders each take 30% instead of 20%.
- The vault stays solvent and no value is created. The shift is bounded by her position plus any prefix she funds.

**Likelihood**
Low. All of these are needed:
- private knowledge of an unrealised loss before `pause`;
- a redeem-processing run inside that window;
- full capacity, or a deposit backlog ahead of her, so her deposit is not filled into spPRIME before the impairment;
- transient capital equal to every unpaid redeem ahead of her plus her own.

Cost: the redeem fee (≤ 1%) plus the VSR-minus-spUSDC spread while she waits. No flash loan is possible, because processing is a separate operator transaction.

**PoC / tests**
- `spark-prime-vault/test/explore/plamen-b/PLB01.t.sol` (6/6), including:
  - `test_PLB01_selfFundedExit_shiftsLossToRemainingHolders`;
  - `test_PLB01_cancellationsFirstPolicy_doesNotHelp`.
- `spark-prime-vault/test/triage/PLB-01.t.sol` (6/6):
  - `fifo_mustFundPrefix`, `upfrontCancel_redeemsFirst_works`, `upfrontCancel_cancellationsFirst_defeats`, `capacityFree_depositsFirst_noGain`;
  - fix tests on `test/triage/PLB-01/SparkPrimeVaultPatched.sol`: `fix_blocksSelfFunded`, `fix_nettingViaDepositsFirst`.
- Campaign:
  - **P-BAK-06** (stock code) breaks as expected in invariant, Medusa, fuzz, symbolic and fork (`test/campaign/fork/ForkScenarios.t.sol::test_P_BAK_06_monitor_selfFundedExit_realSpUSDC`, `test/campaign/fuzz/SpecMonitorFuzz.t.sol::testFuzz_BAK06_07_selfFundedExit`).
  - **P-BAK-07** (patched) holds (`test_P_BAK_07_patched_blocksSelfFundedExit_realSpUSDC`, `test/campaign/invariant/CampInvariants.t.sol::invariant_PLB01_patchedHolds`).

**Recommendation**
1. **Code (preferred): cap redeem fills at free backing.** This blocks both the self-funded and the natural (SC5) variants, and it needs no operator discipline. The diff below was tested on a copy; `src` is unchanged:
   ```diff
   @@ processPendingRedeems
   -            uint256 fillable_ = _min(remaining_, convertToShares(availableLiquidAssets()));
   +            uint256 fillable_ = _min(remaining_, convertToShares(_freeLiquidAssets()));
   @@ internal helpers
   +    // Liquidity usable by redemptions excludes the savings shares that back pending deposits
   +    // and cancellations, so redeems can never be paid from claims that `impair` cannot reduce.
   +    function _freeLiquidAssets() internal view returns (uint256) {
   +        uint256 balance_  = IERC20Like(savings).balanceOf(address(this));
   +        uint256 reserved_ = pendingDepositSavingsShares + pendingCancelledDepositSavingsShares;
   +
   +        if (balance_ <= reserved_) return 0;
   +
   +        return _min(
   +            IERC4626Like(savings).convertToAssets(balance_ - reserved_),
   +            availableLiquidAssets()
   +        );
   +    }
   ```
   **Trade-off.** Redeems can no longer net against queued deposits while capacity is full (the CS §3.4 "redeems first, then fill deposits into the freed capacity" pattern). The operator can still net by filling deposits first, raising capacity temporarily if needed (`fix_nettingViaDepositsFirst`). Because this changes documented behaviour (README l.59, CS SC5 "intended"), it is a design decision for Spark.
2. **If no code change:**
   - The planner must never let a redeem consume pending deposit or cancellation backing unless the same amount of deposits is filled in the same transaction.
   - Otherwise it must pass `maxShares_` = the spPRIME-share value of `savings.balanceOf(vault) − pendingDepositSavingsShares − pendingCancelledDepositSavingsShares`.
   - Note that this operational cap is unit-fragile: `maxShares_` is in spPRIME shares, while the sibling `process*` budgets are in spUSDC shares (TOBA-05 PoC `test_TOBA05_assetUnitsSlip_spendsQueuedBacking`). It is a weaker control than the code cap.
   - "Process cancellations before redeems" is **not** sufficient: the deposit-only variant still works.
3. **Either way:**
   - Document that a holder can fund her own redeem with a cancellable deposit, so pause latency after a credit event must be short even when the vault is illiquid (SC7 monitoring).
   - Fix README l.43/l.82 (see SPK-06).

---

## SPK-02: Forged zero-value `Transfer` logs (C4(b))

**Severity:** Info (Impact: Low, off-chain only · Likelihood: Medium). It would be Low if Spark's compliance sweep consumes Transfer logs without filtering zero values.
**Novelty vs rc.1:** New. Certora L-01 concerns zero-value transfers of the *underlying* token reverting; nothing in either report covers spPRIME's own `transferFrom` emitting unauthorised events.

**Affected code**
- `:631-655` `transferFrom`:
  - calls `_transfer(from_, to_, amount_)` before the allowance check;
  - the check is `require(allowance_ >= amount_)` at `:646`, which passes for `amount_ = 0` with zero allowance;
  - there is no `from_ != address(0)` check.
- `:1015-1031` `_transfer` checks only FROZEN status and `balance_ >= amount_` (true for 0), then emits `Transfer(from_, to_, amount_)`.
- `accountStatusOf[address(0)]` is always `NONE` (`setAccountStatus` rejects `address(0)`, `:291`), so `from_ = address(0)` is not blocked.

**Description**
Any caller can make the genuine spPRIME contract emit:
- `Transfer(victim, X, 0)` for any non-FROZEN victim, without the victim's consent;
- `Transfer(address(0), X, 0)`, which looks like a mint;
- `Transfer(vault, X, 0)`, which looks like an escrow release.

No state changes. The README calls spPRIME "a standard ERC-20" (l.7); OpenZeppelin's ERC-20 rejects `from = address(0)` and requires a spender relationship.

**Impact**
spPRIME's compliance model relies on off-chain screening (WARDEN sets statuses; transfers to `NONE` accounts are allowed by design, M-03 / CS-known). A sweep or indexer that follows Transfer logs (for example "flag everyone who received spPRIME from a sanctioned address", or the "sweep all Transfer recipients" practice we recommended for M-03) can be poisoned for free:
- **Innocent accounts get tainted.** If a tainted REGISTERED depositor is then set `NONE`/`FROZEN`, `processPendingDeposits` reverts at their entry (`:345-347`, the known L-05 behaviour) until the operator force-cancels it. One spoofed log can therefore stall the deposit queue (`test_PLA01_falsePositiveFreezeBlocksDepositQueue`).
- **Holder and mint indexers record phantom mints and escrow releases.**

**Likelihood**
Medium for the spoof itself: it is permissionless and costs only gas. Low for actual harm, which depends on how Spark's off-chain pipeline filters logs.

**PoC / tests**
- `spark-prime-vault/test/explore/plamen-a/PLA.t.sol::test_PLA01_zeroValueTransferFromForgesTransferLog`, `::test_PLA01_falsePositiveFreezeBlocksDepositQueue`.
- `spark-prime-vault/test/explore/tob-a/TOBA.t.sol::test_TOBA02_zeroValueTransferFromSpoofsMintEscrowAndThirdPartyEvents`.
- Campaign **P-TOK-16** breaks as expected (`test/campaign/fuzz/Erc20PermitFuzz.t.sol::testFuzz_MON_C4b_zeroValueForgedTransfer`, `test/campaign/symbolic/SymERC20.t.sol::check_E4_noForgedZeroValueTransfer_C4b`, invariant monitor).

**Recommendation**
- **Code (cheap):** in `transferFrom`, add `require(from_ != address(0))`, and when `from_ != msg.sender` require an existing allowance (`allowance_ != 0`) even for `amount_ == 0`. This keeps EIP-20's "zero-value transfers fire the event" for genuine transfers and removes third-party spoofing. An alternative is to make third-party zero-value `transferFrom` a no-op.
- **Off-chain:** compliance sweeps and indexers must ignore zero-value `Transfer` logs and must not treat `from == address(0)` or `from == vault` logs as mints or escrow releases unless they match a `Deposit`/`Redeem` event in the same transaction.

---

## SPK-03: Integration safety: pause window, falling `chi`, fee-blind price, freeze reach (C2/C3/C4(a))

**Severity:** Info for spPRIME (advisory; no loss to spPRIME holders). For a lending market or rate oracle that integrates spPRIME naively the impact is High; see Likelihood.
**Novelty vs rc.1:**
- CS SC7 treats stale values as a vault-internal matter covered by monitoring.
- Certora assumes "pause, adjust, unpause … privately".
- Neither report discusses third parties that price spPRIME, rate oracles that assume a monotone accumulator, or KYC reach into pooled custody.
- New: the victim is an external market's lenders, and the actor is unprivileged.

**Affected code**
- `:252-253` `impair` requires `paused`, so a loss can only be realised after a public `pause()` (`:473-476`).
- `:914-916`, `:926-931` `convertToAssets` / `nowChi` keep accruing during the pause; they read neither `paused` nor `redeemFeeRate`.
- `:262-264` `chi` falls in one step at `impair`.
- `:623-629` `transfer` has no pause check.
- `:561-567` `requestRedeem` is `whenNotPaused` and REGISTERED-only, so nobody (and no liquidator, typically `NONE`) can exit through the vault in the window.
- `:286-293`, `:1015-1031` FROZEN is per address.

**Description**
1. **Pause as a public signal.** Between `pause` and `impair`, a `convertToAssets`-priced oracle reports the pre-loss value and keeps rising, while the secondary price falls. Anyone can buy spPRIME at a discount, post it as collateral and borrow at the oracle price. When `impair` lands, the oracle drops in one block and liquidators receive unredeemable spPRIME. Even without an attacker, max-LTV loopers become bad debt once the impairment exceeds 1 − LLTV (3.5% at 96.5% LLTV).
2. **`chi` can fall.** Sky's `SSRAuthOracle` (cross-chain rate relay) rejects a decreasing accumulator, and Pendle's PY index ignores decreases. After an impairment they freeze at the old, higher value.
3. **Not ERC-4626.** spPRIME passes view-side ERC-4626 detection (`asset`, `totalAssets`, `convertToAssets/Shares`) but has no `deposit`/`redeem`. `totalAssets()` is a liability that does not move on `take`, and `convertToAssets` ignores the redeem fee of up to 1%, which is up to 28.6% of a 96.5%-LLTV buffer.
4. **Freeze reach.** spPRIME deposited in a pooled custodian (Morpho, an AMM) can be withdrawn by a FROZEN owner to a fresh address. Freezing the custodian instead bricks `withdrawCollateral`/`liquidate` for every user of that market.

**Impact**
None on spPRIME's own accounting. For an integrator the loss can be large:
- ECB-01 PoC: lenders lose 176,679 USDC per 1M borrowed.
- Fork, with the real Morpho factory oracle using the house spUSDC template: **242,079 USDC of lender bad debt** from a 5% impair on a 10M looper.

The KYC perimeter that spPRIME enforces at entry and exit is lost once spPRIME sits in a permissionless venue.

**Likelihood**
Low today. No spPRIME market exists, and the identical spUSDC template market holds 1.0 USDC. It rises sharply if Spark/Sky lists spPRIME as collateral (SparkLend, Morpho), in Pendle or Curve rate pools, or relays its rate cross-chain with the SSR oracle pattern.

**PoC / tests**
- `spark-prime-vault/test/explore/ecosystem-downstream/IntegrationHazards.t.sol`:
  - `test_ECB01_pauseWindowBorrowThenImpair_badDebt_liquidatorCannotRedeem`, `test_ECB01_looperBadDebtThreshold`, `test_ECB01_priceIsForecastable`;
  - `test_ECB02_*`, `test_ECB03_*`, `test_ECB04_partialERC4626Surface`, `test_ECB05_oracleIgnoresRedeemFee`.
- `test/explore/tob-a/TOBA.t.sol::test_TOBA01_pauseSignalsImpairWhilePriceAccruesAndTransfersStayOpen`.
- `test/explore/forefy/FFY02_PauseWindowOracle.t.sol`.
- Campaign (all break as expected):
  - **P-INT-02** (`test/campaign/fork/ForkIntegrations.t.sol::test_P_INT_02_monitor_pauseWindowThenImpair_realMorpho`, `testFuzz_P_INT_02_badDebtThreshold`);
  - **P-INT-03** (`CampMonitorsTest::invariant_monitor_ECB03_priceNeverFalls`);
  - **P-INT-04** (`SpecMonitorFuzz.t.sol::testFuzz_MON_INT04_feeBlindPrice`);
  - **P-INT-05** (`ForkIntegrations.t.sol::test_P_INT_05_monitor_freezeReachIntoMorpho`).

**Recommendation**
- **Ops / structural:** make loss realisation atomic. Give one Safe (or a small executor) both PAUSER and LOSS_MANAGER, and send `pause → impair (→ setVSR / unpause)` as one private bundle, so the pause is never observable before `chi` moves.
- **Code (optional):** add an exit-value view for integrators, e.g. `convertToExitAssets(shares)` that:
  - applies `(1 − redeemFeeRate)`;
  - returns 0 or reverts while `paused`.

  Alternatively, expose an explicit "impairment pending" flag.
- **Docs / governance:** state in the README and NatSpec that spPRIME:
  - is not ERC-4626;
  - `convertToAssets` is an administered NAV that can fall, ignores the fee and the pause, and must not be used bare as an oracle;
  - integrators must gate on `paused()`.

  Before any Spark/Sky listing of spPRIME (collateral, rate pools, cross-chain rate relays), run a risk review against these four points. Restrict venues to custodians that enforce the same KYC status, or accept that per-address freezing does not reach them.

---

## SPK-04: Spark Liquidity Layer `take` / refill path mismatch (C6, with C7)

**Severity:** Info (pre-deployment integration hazard; trusted roles)
**Novelty vs rc.1:**
- CS SC1 and §4.2 assume the PAU "return[s] spUSDC to the vault in time" and that its rate limits are "configured appropriately". The PAU and Planner are out of scope there.
- Certora lists "Liquidity starvation".
- New: the existing ALM code path is unit-incompatible with spPRIME although ABI-compatible. Its repayment convention strands funds. And the current mainnet spUSDC TAKER cannot be the party that refills spPRIME.

**Affected code**
- `:271-279` `take(uint256 savingsShares_)`, amount in **spUSDC shares**, same selector `0x4fd9efc4` as spark-vaults-v2 `take(uint256 value)` (asset units).
- `:185-188` `asset` = USDC; `:594-609` `claim` is the only USDC exit, so USDC transferred to the vault outside the flows is neither liquidity nor claimable (no sweep; NatSpec `ISparkPrimeVault.sol:737-738`).
- `:910-912` liquidity counts only the vault's spUSDC `maxWithdraw`, which is bounded by spUSDC's shared idle USDC; `:430-433` `if (fillable_ == 0) break;` means a drained buffer makes processing succeed with zero fills.

**Description**
1. spark-alm-controller `MainnetController.takeFromSparkVault(sparkVault, assetAmount)` (and diamond-PAU `SparkVaultFacet`) encodes `take(uint256)`. Pointed at spPRIME, the rate limit is charged in "asset units" while spUSDC **shares** move. On the fork with controller v1.11: a 1,000,000e6 limit moved **1,043,794.07 USDC** of value (+4.38%), and the gap grows with spUSDC's `chi`.
2. The spark-spells repayment convention for Spark Vaults V2 is `transferAsset(vault.asset(), vault)` (a USDC transfer). In spPRIME that USDC is stranded until an upgrade.
3. Mainnet spUSDC TAKER is the legacy `ALM_PROXY`. spark-vaults-v2 rejects deposits from or to a TAKER (`taker-cannot-deposit`), so if that proxy is also spPRIME's TAKER it cannot mint spUSDC to restore spPRIME's liquidity.
4. Even when liquidity is returned correctly, spPRIME can only redeem against spUSDC's shared idle USDC. A large spUSDC holder can redeem the buffer just before `process*` (or back-run a top-up) and re-deposit for about 1 share-wei. The base risk is known (Certora "Liquidity starvation", CS §4.2); the actionable point is that top-up and processing must be atomic.

**Impact**
- Taken value is under-counted by rate limits.
- Repayments made by the existing convention are stranded, and redeemers stay unpaid until a non-taker relayer re-mints spUSDC or an upgrade sweeps the USDC.
- Processing calls can be griefed into zero fills.
- No user principal is lost on-chain, but exits stall (M-02 class).

**Likelihood**
Low to Medium at onboarding. Onboarding spPRIME to the SLL needs only a rate-limit spell on the existing path. No spPRIME onboarding spell exists yet.

**PoC / tests**
- `spark-prime-vault/test/explore/forefy/FFY01_ALMTakerIntegration.t.sol` (`selectorCollision_takeMovesSharesNotAssets`, `sparkVaultStyleRepaymentStrandsUSDC`, `almProxyAsSpUsdcTakerCannotMintReplacementShares`, control).
- `test/explore/plamen-a/PLA.t.sol::test_PLA02_*`.
- `test/explore/ecosystem-sll/ECA.t.sol` (ECA-02, 4 tests).
- Campaign:
  - **P-INT-06** breaks on the real controller v1.11 (`test/campaign/fork/ForkScenarios.t.sol::test_P_INT_06_monitor_realControllerTakeUnits`, `::test_P_INT_06_monitor_usdcRepaymentStrandedAndNoRefill`, control `::test_P_INT_06_control_shareReturnWorks`);
  - **P-LIV-08** breaks on real spUSDC with the real top holder (`::test_P_LIV_08_monitor_realWhaleFrontRunFillsZero`, `::test_P_LIV_08_monitor_backRunSllTopUp`, control `::test_P_LIV_08_control_atomicTopUpAndProcess`).

**Recommendation**
- Give spPRIME a dedicated controller path whose amount is in spUSDC shares, with the rate limit converted at spUSDC `convertToAssets`. Do not reuse `takeFromSparkVault` / `LIMIT_SPARK_VAULT_TAKE` for spPRIME.
- Return capital only as spUSDC **shares** transferred to spPRIME, never as USDC. Do not configure `LIMIT_ASSET_TRANSFER(USDC, spPRIME)`.
- Add a deployment and spell check: `!spUSDC.hasRole(TAKER_ROLE, spPRIME.TAKER holder)`, or a documented non-taker relayer for refills.
- Perform the spUSDC top-up and `process*` atomically (same agent `batchCall`) or through private orderflow.
- Optionally, a planner-side minimum-fill check, so a zero-fill run is detected.
- Optionally, in code: an operator-callable sweep of stray `asset` into spUSDC for the vault (deposit to self), to rescue mis-sent USDC.

---

## SPK-05: Deposit-cancellation observability and "cancel all" race (C12: TOBA-07/TOBB-03, TOBA-04)

**Severity:** Info (monitoring / integration ergonomics)
**Novelty vs rc.1:** New. Operator force-cancel of any owner's deposit was introduced by #103 (beta.2). The rc.1-era audit fixes added `caller` to every other privileged event; this one was missed.

**Affected code**
- `:535-539` the OPERATOR can cancel any owner's deposit (bypassing owner and status checks).
- `:558` `emit DepositCancellationRequest(requestId_, newRequestId_, owner_, savingsShares_)`: the event has no initiator (`ISparkPrimeVault.sol:136-141`). Compare `CapacitySet(address indexed caller, …)` `:79`, `Take(address indexed caller, …)` `:303` and the other privileged events.
- `:541` `require(savingsShares_ <= requestSavingsShares_)` and `:550` full cancel only when `savingsShares_ == requestSavingsShares_`. There is no sentinel for "all remaining".

**Description**
1. An operator force-cancel produces a log byte-identical to an owner's own cancel. With Safe/MultiSend or agent execution, `tx.from` is not the operator either. Event-based monitoring (Spark's own, or a user's) cannot detect operator censorship of REGISTERED users or a compromised operator draining the deposit queue into cancellations.
2. A UI or integrator contract that reads `shares` and submits a full cancel reverts with `SavingsSharesTooHigh` if the operator partially fills in between. `type(uint256).max` also reverts.

**Impact**
(1) A monitoring blind spot for the most powerful queue action against a trusted-but-not-fully-trusted role (CS rates OPERATOR "partially trusted"). (2) Failed cancellations and stuck integrator flows; no fund loss.

**Likelihood**
(1) Certain wherever event-based monitoring is used. (2) Whenever processing runs concurrently with user cancels.

**PoC / tests**
- `spark-prime-vault/test/explore/tob-b/TOBB.t.sol::test_TOBB03_forcedCancelEmitsSameEventAsSelfCancel`.
- `test/explore/tob-a/TOBA.t.sol::test_TOBA04_fullCancelRevertsAfterPartialFill`.
- Campaign **P-CAN-11** (`test/campaign/fuzz/SpecMonitorFuzz.t.sol::testFuzz_MON_CAN11_cancelEventHasNoInitiator`) and **P-CAN-10** (`::testFuzz_MON_CAN10_fullCancelRacesPartialFill`) break as expected.

**Recommendation**
- Add `address indexed caller` (or `bool byOperator`) to `DepositCancellationRequest`, and alert on operator-initiated cancels of REGISTERED owners.
- Treat `savingsShares_ >= requestSavingsShares_` (or `type(uint256).max`) as "cancel all remaining", clamped to the live amount.

---

## SPK-06: Documentation that can mislead integrators (one consolidated item)

**Severity:** Info
**Novelty vs rc.1:** New. CS #003 (Inconsistencies) covers other points (drip placement, ID checks, `implementation()` naming, paused-cancellation wording); none of these. Only mismatches that could lead to an unsafe integration are listed; cosmetic ones are in Appendix A.

| # | Statement | Code | Why it matters | Check |
|---|---|---|---|---|
| a | README l.43 "Queued depositors keep earning savings yield … since the vault holds their savings shares"; l.82 "Deposit cancellations stay available so unfrozen depositors can always exit"; NatSpec `ISparkPrimeVault.sol:1075` `availableLiquidAssets` as withdrawable liquidity | Backing is pooled: `take` (`:271-279`) and redeem fills (`:431`, `:910-912`) can spend pending deposit and cancellation backing. Exits need the operator. `NONE` owners cannot self-cancel (`:535-538`). README l.5/59/69 say the opposite of l.43. | A wrapper, desk or integrator could treat queued deposits as segregated and risk-free. They are not (M-01 / CS SC5; SPK-01). | P-BAK-04 breaks |
| b | NatSpec `ISparkPrimeVault.sol:850` `chi()` "Returns the current rate accumulator" | Returns the last-dripped value; the current value is `nowChi()` (`:926-931`) | An integrator pricing with `chi()` uses a stale value | P-RAT-15 breaks (`MON_D01_chiIsStale`) |
| c | README l.35 "`vsr` must stay within `[minVSR, maxVSR]`" | `setVSRBounds` leaves `vsr` unchanged (NatSpec `:512-513` says so) | A downstream rate guard keyed on `maxVSR` can be violated | P-RAT-04 breaks |
| d | README l.7 "a standard ERC-20" | Zero-value `transferFrom` from any address or `address(0)` succeeds and emits `Transfer` without an allowance (SPK-02). Self-`transferFrom` ignores allowance (`:642`). | Indexers and compliance tooling assume OZ semantics | P-TOK-16 breaks |
| e | README l.36 "Pausing first blocks deposit and redeem requests … so they cannot front-run the impairment" | True only for the vault's own queues. Transfers and `convertToAssets` stay live while paused (SPK-03), and pre-pause processing pays stale `chi` (SPK-01). | Integrators may read the pause as protection | P-INT-02 breaks |

**Recommendation:** correct these five statements, and add a short "Integrating spPRIME" section to the README (it ties together SPK-02, SPK-03 and SPK-04).

---

## Operational notice (out-of-band, urgent)

Not a code finding and not counted above. Recommend telling Spark directly and separately from the report.

Read-only checks at block 26598000 (2026-12-10) via Tenderly, plus fork simulation (`campaign/fork/RESULTS.md`, raw dumps under `campaign/fork/onchain/`). Two spPRIME proxies are **live, unpaused and open to anyone**:

| | Staging proxy `0x3a4000FfAF78A4e9AC2788D24BCB8664CdCeE63d` | Pre-rc.0 proxy `0xb82169c151c339f795b9055fb35b2CA39D3648d1` |
|---|---|---|
| Implementation | rc.0 `0x5d40DE5D…d631` | pre-rc.0 `0x5D65ad49…0a42` (found via its `Upgraded` log, block 26291885) |
| Name / symbol | Spark Prime USDC / spPRIME (production branding) | same |
| Wired to | real USDC and real spUSDC; USDC allowance to spUSDC = max | same |
| paused / maxCapacity / mins | false / 10,000,000e6 / 1e6 each | same |
| KYC | none (rc.0 has no WARDEN; 0 members) | none |
| Roles | all 7 roles held by one EIP-7702-delegated EOA `0xDEEEf33399ea7A96C0B53e1b9f476C539bF9d51C` | same |
| Exposure to date | totalSupply 0; no USDC/spUSDC transfers | same |
| Fork simulation | an unregistered random EOA deposits 100 USDC and is minted 99.999999 spPRIME at once | same |

**Why it matters.**
- Any user (including a sanctioned one) can mint "spPRIME" under the production name with no KYC, on code that predates the compliance gate.
- One hot EOA, with a delegated code path, controls `take`, upgrade and `impair` over whatever is deposited.
- Neither proxy can be upgraded in place to beta.2: the storage layout is incompatible (M-04; it also broke at beta.0 → beta.1, XRY-02).

Evidence: `test/campaign/fork/ForkScenarios.t.sol::test_P_INT_07_monitor_stagingOpen`, `::test_P_INT_07_monitor_preRc0ProxyOpen` (P-INT-07).

**Recommended now:** from `0xDEEE…d51C`, call `pause()` and `setCapacity(0)` on both proxies.

**Before launch:**
- Decommission both: renounce roles, or upgrade to an inert implementation.
- Deploy beta.2 behind a fresh proxy only.
- Add a storage-layout diff to CI.
- Fix tag hygiene: semver sorts `v1.0.0-rc.1` above `v1.0.0-beta.2` (XRY-01).
- Do not concentrate OPERATOR/WARDEN/TAKER in one planner key (ECA-04).

---

## Appendix A: Excluded and why

Legend:
- **KNOWN-CS / KNOWN-Certora:** reported or acknowledged in the rc.1 reports with no new angle.
- **KNOWN-doc:** documented by Spark (README, NatSpec or PR).
- **DROP:** triaged as a non-issue or trivial.
- **MERGED:** folded into an item above.
- **OPS:** operational, not a code finding.
- **noise:** cosmetic.
- **(borderline):** a judgement call the user may want to revisit.

**Pre-triage candidates (`FINDINGS.md`)**
- M-01 pooled spUSDC backing: KNOWN-CS (SC5) and KNOWN-Certora ("Commingled liquidity"); its new angle is SPK-01, and its doc part is SPK-06(a).
- M-02 exits operator-gated / role renounce: KNOWN-CS (§4.1 operator partially trusted); doc part in SPK-06(a).
- M-03 compliance gate covers only entry and exit (freeze evasion, front-running a freeze): KNOWN-doc (PR #101/#103 design); integration part in SPK-03(4).
- M-04 rc.1 → beta.2 storage layout break: KNOWN-doc (PR #101 "not deployed yet"). OPS lesson in the Operational notice.
- L-01 `setVSRBounds` leaves `vsr` out of bounds: KNOWN-doc (NatSpec :512-513) and CS SC2. README part in SPK-06(c).
- L-02 `setMaxRedeemFeeRate` leaves the fee above max: KNOWN-doc (NatSpec :479-480), CS SC2.
- L-03 `impair` double floor / partial brick: DROP (≤ 1 wei; needs a > 99.99999999% write-off). The chi = 0 doc nit is noise.
- L-04 fee-setter front-run: KNOWN-CS (#004 no slippage protection); trusted role, 1% cap.
- L-05 non-REGISTERED head blocks deposits: KNOWN-CS (SC9) and README l.45/89; used only as the consequence in SPK-02.
- L-06 balance < `minRedeem` cannot redeem: KNOWN-CS (SC6); nothing is lost.
- L-07 queue dust: KNOWN-CS (#002) and Certora "Gas griefing"; beta.2 fixes the rc.1 "Remainder lock".
- L-08 unbounded view getters: KNOWN-CS (#005); paginated getters exist.
- L-09 USDC blacklist / pause: KNOWN-CS (§4.2, SC8) and Certora "Fund lock".
- L-10 spUSDC dependency / infinite approval: KNOWN-CS (§4.2) and Certora trust assumptions. Exact-amount approve is optional hardening only.
- L-11 Slither reentrancy-no-eth: DROP (no untrusted callee).
- L-12 permit binding / EIP-7702: DROP (digest binds all fields; the 7702 → ERC-1271 routing is deliberate, CS §3.7).
- L-13 permissionless `requestRegistration`: DROP (non-issue). The README §9 event signature `RegistrationRequest(account)` vs `(caller, account)` is noise.
- L-14 frozen funds inert / consume capacity: DROP (design; `setCapacity` fixes capacity).
- L-15 stray tokens / no sweep: DROP. Stray spUSDC is recoverable via `take`; the SLL USDC case is in SPK-04.
- L-16 silent insolvency / no gain booking: KNOWN-CS (§6.1/§8.1) and Certora trust assumption "prime vsr does not exceed what the backing earns".
- L-17 insider ordering around pause / impair: KNOWN-CS (SC7, OPERATOR worst case) and Certora "act privately"; its unprivileged residual is SPK-01.
- L-18 overflow horizons: DROP (76.6 years at 100% APY); Certora I-02 (capacity overflow) fixed.

**Exploration round 2 (`explore/CONSOLIDATED.md`)**
- C1 / PLB-01 (+TOBA-05): reported as SPK-01. TOBA-05 (operator cap unit-fragile) is MERGED into its recommendation.
- C2 (ECB-01, FFY-02, PLA-03, PLB-03, TOBA-01, ECB-05) and C3 (ECB-03, ECB-04): MERGED into SPK-03.
- C4(a) ECB-02, freeze reach into pooled custody: MERGED into SPK-03(4). C4(b) PLA-01/TOBA-02 is SPK-02.
- C5 ECA-01, live staging proxy (+ the pre-rc.0 proxy): OPS (Operational notice).
- C6 FFY-01/ECA-03/PLA-02: reported as SPK-04.
- C7 ECA-02, shared spUSDC buffer: KNOWN-Certora ("Liquidity starvation") and CS §4.2. The atomic top-up + process lesson is MERGED into SPK-04 (borderline).
- C8 ECA-04 (role topology collapses into one planner key), ECA-05 (Arkis losses not coupled to `impair`): OPS; trusted-role configuration questions; ECA-04 is mentioned in the Operational notice.
- C9 PSH-01, fee-on-transfer asset: excluded (borderline).
  - It does not apply to the USDC deployment; the fork confirms exact-amount moves (P-BAK-13 holds on real USDC).
  - A fee-on-transfer asset also violates the README's savings-vault requirement "the full asset amount reaches the receiver" (l.18) and would break spUSDT-style savings itself.
  - Spark should hear about it only if a USDT-based spPRIME is planned.
- C10 zero-share / dust deposit requests (PSH-02, TOBA-03, PLA-05, TOBB-02(b), INV-01): KNOWN-CS (#004 acknowledged, #002).
- C11 units / min-parameter consistency (TOBB-01, TOBB-02(a)): KNOWN-CS (SC2, SC6).
- C12 PLB-02, redeem requests not cancellable: KNOWN-doc (PR #21 design). TOBA-04 and TOBA-07/TOBB-03 are SPK-05.
- C13 documentation bundle (TOBA-06, TOBB-04, PLA-04): integrator-relevant parts MERGED into SPK-06. The rest is noise:
  - `setVSR` "user shares grow" wording;
  - LOSS_MANAGER "adjust" wording;
  - `minDepositCancellation` getter wording;
  - `processedDepositCount` / `pendingDepositRequestsLength` counter semantics;
  - `maxCapacity` "maximum total supply";
  - `initialize` NatSpec;
  - README l.51 zero-share meaning;
  - the README roles table omitting role-admin;
  - the `DepositCancellationRequest` field rename (no rc.1 deployment);
  - the chi = 0 deposit-processing wording;
  - the PR #74 description.
- C14 coverage results (XRY-03, FFY-03, invariant runs, #106 diff): not leads (positive results only).
- XRY-01 semver tag order, XRY-02 layout broke at two release boundaries: OPS (Operational notice).

**Campaign (`campaign/SCOREBOARD.md`)**
- BREAK-NEW: 0, so the campaign adds no new item.
- The one HOLD failure, P-DIF-03, was a mock-fidelity bug in our harness (USDC `approve`), fixed. Not a finding.
- All other expected-break monitors map to the items above or to the KNOWN/DROP lines in this appendix.
