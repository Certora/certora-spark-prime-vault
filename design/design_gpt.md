<!-- file: design.md -->
# spPRIME design

## 1. Overview

Target — sparkdotfi/spark-prime-vault v1.0.0-beta.2 (a8f3d62), src/SparkPrimeVault.sol, contract SparkPrimeVault. [CODE SparkPrimeVault.sol:L2-L11,L73-L76] [SPARK_FINDINGS.md:L3-L5]
spPRIME is a UUPS vault token with FIFO deposit, cancellation and redeem queues. [README:L3]
USDC measures cash, spUSDC savings shares measure deposit and cancellation claims, and spPRIME shares measure holdings and redeem escrow. [README:L40-L59]
spPRIME uses USDC decimals. Its administered liability differs from on-hand liquidity. [README:L5-L7]
RAY (10²⁷) scales price and growth. WAD (10¹⁸) scales fees. [CODE SparkPrimeVault.sol:L82-L88]

## 2. Actors and roles

| Role or status | Functions | Power | Limits |
|---|---|---|---|
| DEFAULT_ADMIN_ROLE | grantRole, revokeRole, upgradeToAndCall, setVSRBounds, setMaxRedeemFeeRate, setMinDeposit, setMinDepositCancellation, setMinRedeem | Manage roles, upgrades and limits | Operations need their respective roles. [README:L125-L133] [CODE AccessControlUpgradeable.sol:L124-L157] |
| LOSS_MANAGER_ROLE | impair | Write down share value | Only while paused, within accrued liabilities. [NatSpec ISparkPrimeVault.sol:L524-L532] |
| OPERATOR_ROLE | setCapacity, setVSR, requestDepositCancellation, processPendingDeposits, processPendingDepositCancellations, processPendingRedeems | Issue and settle | Queue limits in §5. [README:L128-L129] |
| TAKER_ROLE | take | Receive savings shares | At most the vault's balance. [README:L69] |
| WARDEN_ROLE | setAccountStatus | Assign statuses | Excludes zero and spPRIME. [NatSpec ISparkPrimeVault.sol:L557-L562] |
| PAUSER_ROLE | pause | Suspend deposit/redeem entry and processing | Cancellations remain open. [NatSpec ISparkPrimeVault.sol:L653-L656] |
| UNPAUSER_ROLE | unpause | Reopen suspended functions | Ordinary entry conditions still apply. [README:L80-L83] |
| REDEEM_FEE_SETTER_ROLE | setRedeemFeeRate | Change fee on future requests | Subject to current ceiling. [NatSpec ISparkPrimeVault.sol:L641-L644] |
| NONE | transfer, transferFrom, claim | Hold, transfer, claim | No owner requests or deposit fills. Credit payouts. [README:L89] |
| REGISTERED | requestDeposit, requestRedeem, requestDepositCancellation, transfers, claim | Enter, exit, cancel own deposit, receive directly | Ordinary amount and pause limits. [README:L42-L64] |
| FROZEN | Public calls and any separately held protocol roles | Retain holdings | No owner requests, deposit fills, transfers or claims. [README:L91] [CODE SparkPrimeVault.sol:L535-L539] |
| Public | drip, approve, both permit overloads, requestRegistration, views | Accrue, authorize or inspect | Permits need owner consent. renounceRole requires self-confirmation. [README:L136] [CODE AccessControlUpgradeable.sol:L175-L180] |
| Any initializer caller | initialize | Configure a fresh proxy | Once per proxy. Implementation locked. [CODE SparkPrimeVault.sol:L166-L184] |

## 3. External dependencies and assumptions

- **A-1.** The savings deployment is spUSDC, spark-vaults-v2 v1.0.1. Its asset is USDC. [README:L3-L10] [SPARK_FINDINGS.md:L3]
- **A-2.** Savings accepts funded, approved, in-cap deposits with spPRIME as caller and receiver.
  Savings rejects deposits from its own TAKER. [README:L95-L98]
- **A-3.** Fee-free savings conversions round down. The receiver gets the executed amount.
  [README:L16-L19] [NatSpec ISparkPrimeVault.sol:L625-L629]
- **A-4.** A fixed number of savings shares never falls in asset value. [README:L99]
- **A-5.** Savings honours maxWithdraw assets and maxRedeem shares in the same transaction at the quoted state.
  [README:L100]
- **A-6.** Savings pays synchronously to eligible receivers, including on zero and zero-valued dust redemptions.
  [README:L16-L20]
- **A-7.** USDC delivers exact amounts including zero. One designated receiver may reject payment. A rejected owner can be bypassed when spPRIME can receive the fallback.
  [README:L25] [README:L63-L65] [ASSUMPTION]
- **A-8.** Savings and USDC perform no state-changing callbacks or arbitrary debits. Contract-signature validation is static.
  [CODE SparkPrimeVault.sol:L1053-L1062] [ASSUMPTION]

## 4. State and units

| Storage | Meaning and unit |
|---|---|
| _depositRequests, _depositCancellationRequests | FIFO savings-share claims. [NatSpec ISparkPrimeVault.sol:L45-L50] |
| _redeemRequests | FIFO net vault-share claims. [NatSpec ISparkPrimeVault.sol:L717-L723] |
| Request.owner, timestamp, shares | Owner address, Unix seconds created, remaining queue units. [NatSpec ISparkPrimeVault.sol:L45-L55] |
| savings, asset | Savings share token and underlying token addresses. [NatSpec ISparkPrimeVault.sol:L833-L837] |
| paused | Boolean emergency gate. [NatSpec ISparkPrimeVault.sol:L653-L656] |
| decimals, name, symbol | Token precision, name and ticker. [CODE SparkPrimeVault.sol:L185-L191] |
| rho, chi | Last accrual in Unix seconds, stored share price in ray. [CODE SparkPrimeVault.sol:L122-L123] |
| vsr, minVSR, maxVSR | Live per-second factor and bounds on its next setting, in ray. [NatSpec ISparkPrimeVault.sol:L512-L515] |
| maxCapacity | Issuance ceiling in vault shares. [NatSpec ISparkPrimeVault.sol:L571-L576] |
| minDeposit, minDepositCancellation, minRedeem | Minima in assets, savings shares and gross vault shares, respectively. [NatSpec ISparkPrimeVault.sol:L455-L460] |
| redeemFeeRate, maxRedeemFeeRate | Current fee and ceiling for a new setting, in wad. [NatSpec ISparkPrimeVault.sol:L887-L891] |
| totalSupply, balanceOf | Outstanding vault shares and per-account shares, including escrow. [CODE SparkPrimeVault.sol:L1001-L1010] |
| totalClaimable, claimableAssetsOf | Aggregate and per-owner unpaid credits, in assets. [README:L75] |
| pendingDepositSavingsShares, pendingCancelledDepositSavingsShares | Unfilled savings shares by queue. [NatSpec ISparkPrimeVault.sol:L896-L903] |
| pendingRedeemShares | Net vault shares awaiting redemption. [NatSpec ISparkPrimeVault.sol:L905-L906] |
| processedDepositCount, processedDepositCancellationCount, processedRedeemCount | Queue heads, in entries passed. [README:L73-L75] |
| accountStatusOf | Compliance status for each address, initially NONE. [README:L87-L91] |
| nonces, allowance | Next permit nonce per owner. Spending authority in vault shares per owner and spender. [CODE SparkPrimeVault.sol:L674-L694] |
| Inherited state | Role membership/admin IDs/member sets, initialization version/flag and implementation address. [CODE AccessControlUpgradeable.sol:L51-L62] [CODE AccessControlEnumerableUpgradeable.sol:L19-L21] [CODE Initializable.sol:L65-L74] [CODE SparkPrimeVault.sol:L922-L923] |

## 5. Components and flows

### 5.1 Rate accumulator and impairment

In either state anyone can read nowChi for accrued price or call drip to store it once per timestamp. [CODE SparkPrimeVault.sol:L716-L730] [CODE SparkPrimeVault.sol:L926-L931]
The operator may setVSR in either state, accruing at the old rate first. The loss manager may use impair to recognize a positive loss up to totalAssets with positive supply while paused.
[NatSpec ISparkPrimeVault.sol:L524-L532] [NatSpec ISparkPrimeVault.sol:L581-L585]

Holders and queued redeemers bear VSR and impairment. Depositors and cancellers retain savings shares, claimants fixed assets.
[README:L36-L59] [CODE SparkPrimeVault.sol:L989-L992]
Rate products round nearest, ties up. The final accrual floor favours the pool. Impairment floors price and residual liability.
[CODE SparkPrimeVault.sol:L262-L265] [CODE SparkPrimeVault.sol:L723-L726] [CODE SparkPrimeVault.sol:L1099-L1117] [CODE SparkPrimeVault.sol:L914-L915]

### 5.2 Deposit queue

Unpaused, a registered caller may requestDeposit of at least minDeposit. Savings receives USDC immediately.
Queue the savings shares issued for the caller. Referral tracks attribution. [NatSpec ISparkPrimeVault.sol:L683-L691] [CODE SparkPrimeVault.sol:L506-L514]

Unpaused, the operator may processPendingDeposits within capacity, savings-share and visit limits.
Skip cancelled entries even at zero capacity. A live head must be registered. Partial fills stay first. [NatSpec ISparkPrimeVault.sol:L591-L601]

Waiting owners earn savings yield, then buy spPRIME at fill-time chi.
Capacity and mint conversions floor. Fractions stay in the pool. [README:L43-L45] [NatSpec ISparkPrimeVault.sol:L1088-L1102]

### 5.3 Deposit-cancellation queue

In either state a registered owner or the operator for any owner may requestDepositCancellation.
Move exact savings shares without dripping. Only partial cancellation has a minimum. The remainder keeps its position. [NatSpec ISparkPrimeVault.sol:L698-L710]

In either state the operator may processPendingDepositCancellations within both call limits and maxRedeem.
The owner earns savings yield until fill. Floor to assets and pay or credit the result, even at zero chi. [README:L52] [CODE SparkPrimeVault.sol:L381-L405]

### 5.4 Redeem queue and redeem fee

Unpaused, a registered holder may requestRedeem of at least minRedeem gross shares. Burn the request-time fee rounded up in shares and escrow the net.
[NatSpec ISparkPrimeVault.sol:L717-L725]
Net shares earn VSR and absorb loss until filled. The fee is final.
[README:L56-L59]

Unpaused, the operator may processPendingRedeems within both call limits. Recheck liquidity per request.
Burn filled escrow. A partial remainder stays first. [NatSpec ISparkPrimeVault.sol:L621-L632]
Floor liquidity to vault shares, burned shares to assets, then assets to savings shares.
Rounding stays with the vault. [NatSpec ISparkPrimeVault.sol:L625-L630] [CODE SparkPrimeVault.sol:L431-L445]

### 5.5 Payouts, fallback and claim

Try direct payout for a registered owner. Otherwise, or on failure,
redeem to spPRIME and credit the owner. Failed fallback reverts the entire batch. [README:L63-L65]
In either state a nonfrozen caller may claim all positive credit for a nonfrozen owner, payable only to that owner.
A failed claim preserves credit. Credits are exact assets, immune to subsequent yield or impairment. [NatSpec ISparkPrimeVault.sol:L733-L740] [CODE SparkPrimeVault.sol:L594-L608] [CODE SparkPrimeVault.sol:L989-L992]

### 5.6 Liquidity and take

availableLiquidAssets quotes savings.maxWithdraw for spPRIME. In either state take pays the taker exact savings shares
up to the balance. [README:L69] [README:L82] [CODE SparkPrimeVault.sol:L910-L912]

The taker receives the savings shares itself. Using pooled backing may delay refunds without reducing deposit or cancellation claims.
Claimants' USDC is outside take. [README:L5] [README:L59-L69]

### 5.7 Pause and unpause

The pauser may pause and the unpauser may unpause in any status.
Flag changes involve no conversion or loss recognition. [CODE SparkPrimeVault.sol:L473-L485]
Deposit/redeem entry and fills stop. Cancellations, claims, accrual, take and ERC-20 calls retain their conditions.
Each class keeps its unit exposure. [README:L80-L83] [README:L36-L59]

### 5.8 Account status

In either state the warden may setAccountStatus except on zero and spPRIME.
Anyone may requestRegistration without changing status. [NatSpec ISparkPrimeVault.sol:L557-L562] [NatSpec ISparkPrimeVault.sol:L675-L678]
Status affects access and delivery. Balances, requests and credits retain their units and amounts.
A frozen owner may receive credit. [README:L87-L91] [CODE SparkPrimeVault.sol:L286-L294]

### 5.9 ERC-20 and permit

In either state nonfrozen parties may transfer or transferFrom except to zero or spPRIME.
Delegates need sufficient allowance. Self-spend and unlimited allowances consume none. [README:L7] [CODE SparkPrimeVault.sol:L631-L650]

Any status may approve or relay either permit. Signatures bind owner, spender, value, nonce and inclusive deadline
to vault, chain, name and version. Success consumes the nonce and sets allowance. [CODE SparkPrimeVault.sol:L671-L709] [CODE SparkPrimeVault.sol:L1037-L1045]
An EOA supplies a 65-byte recoverable signature. A contract owner returns the encoded ERC-1271 magic value via static call.
[CODE SparkPrimeVault.sol:L1053-L1077]
Transfers convey exact shares and their price exposure. Approvals move no shares.
[CODE SparkPrimeVault.sol:L615-L620] [CODE SparkPrimeVault.sol:L1015-L1028]

### 5.10 Admin configuration

In either state the admin sets positive minima, ordered RAY-to-MAX_VSR bounds and a fee ceiling up to one percent.
The operator sets capacity up to the unsigned 128-bit maximum. The fee setter sets the live fee within its ceiling. [README:L110-L117]
Settings use exact units. Lower capacity preserves holdings.
Tighter bounds constrain future settings. [NatSpec ISparkPrimeVault.sol:L479-L480] [NatSpec ISparkPrimeVault.sol:L512-L513] [NatSpec ISparkPrimeVault.sol:L571-L576]

### 5.11 Initialization and upgrade

Anyone may initialize a fresh proxy once with valid dependencies and positive minima. Set metadata,
derive asset and decimals, grant the designated admin its role and approve savings to spend the asset. [NatSpec ISparkPrimeVault.sol:L444-L459]
The implementation is locked. The admin authorizes upgradeToAndCall through the active proxy in either state.
[CODE SparkPrimeVault.sol:L166-L168] [CODE SparkPrimeVault.sol:L208-L209] [CODE UUPSUpgradeable.sol:L88-L102]
Savings receives the maximum underlying allowance. The opening price, rate and both bounds are exactly RAY. Flat accrual initially transfers no value.
Initialization and upgrade authorization use no rounding.
[NatSpec ISparkPrimeVault.sol:L444-L449] [CODE SparkPrimeVault.sol:L208-L209]

## 6. Intended invariants

- **I-1. Supply** equals all spPRIME balances summed. [CODE SparkPrimeVault.sol:L1001–1027]

- **I-2. The vault’s own spPRIME balance** equals pending redeem shares after fees. [README:L56–59]

- **I-3. Pending deposit savings shares** sum all unfilled deposit entries. [README:L51,75]

- **I-4. Pending cancellation savings shares** sum all unfilled cancellation entries. [NatSpec ISparkPrimeVault.sol:L899–903]

- **I-5. Pending redeem vault shares** sum all unfilled redeem entries. [NatSpec ISparkPrimeVault.sol:L905–906]

- **I-6. Total claimable USDC** sums all credits, including frozen owners’. [README:L63–65,75]

- **I-7. Idle USDC** covers all credits. Donations may create excess. [CODE SparkPrimeVault.sol:L594–608,L986–992]

- **I-8. Each FIFO head** lies within queue length. Earlier entries owe zero. Partial fills retain position. [README:L45,52,59,73–76]

- **I-9. Total assets** equal supply valued at nowChi, floored to whole assets. [README:L5,33]

- **I-10. The zero address and spPRIME** retain NONE status. [NatSpec ISparkPrimeVault.sol:L18–23,L557–560]

## 7. Accepted tolerances

Amounts use base units. Prices are assets per share. [README:L7,18,33]

- **T-1. Deposit.** Floor savings shares’ asset value, then floor assets divided by positive vault price.
  Loss versus ideal is below one asset unit plus one vault-share unit’s price. [README:L18,45] [CODE SparkPrimeVault.sol:L354–356,L918–919]

- **T-2. Redeem.** Floor burned shares’ asset value, floor assets divided by sleeve price, then floor the resulting shares’ asset value.
  Pay or credit that integer. Shortfall is nonnegative and strictly below one asset unit plus the ceiling of the sleeve price. [NatSpec ISparkPrimeVault.sol:L623–630,L1088–1093] [README:L18,59]

- **T-3. Fee.** Round gross shares times rate divided by WAD up. Excess is below one vault-share unit. Zero rate costs zero. [README:L57]

- **T-4. Impairment.** Target equals post-drip whole total assets less loss. Floor target times RAY divided by supply for chi, then floor supply times chi divided by RAY for assets.
  For the exact excess, take the remainder after dividing target times RAY by supply. Divide that remainder by RAY and round up to obtain the extra asset write-down. Applying the same ceiling to (supply minus one) divided by RAY gives its maximum bound. [NatSpec ISparkPrimeVault.sol:L527–535] [CODE SparkPrimeVault.sol:L262–264,L914–915]

- **T-5. Sleeve.** Savings deposits floor to shares, losing less than one savings-share unit. Cancellation pays or credits floored assets, losing less than one asset unit. [README:L16–21,49–52,97–102]

- **T-6. Split fills.** At fixed prices, splitting a quantity into k fills, k at least one, yields the sum of T-1, T-2 or T-5 outputs, at most the single-fill output.
  Compared with the unrounded ideal, the aggregate shortfall is below k times T-1 or T-2, measured in assets. Against a single fill the shortfall is no greater. Cancellation loses at most k minus one asset units versus one fill.
  At fixed fee rate, k requests cost at most k minus one extra fee-share units on the same gross shares. [README:L18,45,52,57,59]

- **T-7. Accrual.** Power multiplications round to nearest ray unit, ties up. Applying the factor floors the ray quotient. No global error bound is specified. [CODE SparkPrimeVault.sol:L720–726,L1103–1116]

- **T-8. Elsewhere, strict, no tolerance.** Credits, claims and savings shares moved into cancellation are exact. [CODE SparkPrimeVault.sol:L547–555,L598–608,L989–992]

## 8. Lifecycle matrix

Triplets order callers NONE, REGISTERED, FROZEN. A means allowed given role, inputs and dependencies.
R means revert. A dash marks an unreachable state. [README:L125–136]

| Mutating entry point | Unpaused | Paused | Further conditions |
|---|---|---|---|
| **Ordinary operation** | | | Initialized proxy. [NatSpec ISparkPrimeVault.sol:L443–449] |
| initialize, fresh proxy | A/—/— | —/—/— | Valid dependencies, nonzero minima. Implementation locked. [CODE SparkPrimeVault.sol:L166–205] |
| initialize again | R/R/R | R/R/R | Single use. [NatSpec ISparkPrimeVault.sol:L443–449] |
| setMaxRedeemFeeRate | A/A/A | A/A/A | Admin, absolute cap. [NatSpec ISparkPrimeVault.sol:L476–483] |
| setMinDeposit, setMinDepositCancellation, setMinRedeem | A/A/A | A/A/A | Admin, nonzero. [NatSpec ISparkPrimeVault.sol:L485–507] |
| setVSRBounds | A/A/A | A/A/A | Admin, ordered bounds within absolute limits. [NatSpec ISparkPrimeVault.sol:L509–517] |
| impair | R/R/R | A/A/A | Loss manager, positive loss within post-drip total assets. [NatSpec ISparkPrimeVault.sol:L523–535] |
| take | A/A/A | A/A/A | Taker, savings shares held. [README:L69,82] |
| setAccountStatus | A/A/A | A/A/A | Warden, target neither zero nor spPRIME. [NatSpec ISparkPrimeVault.sol:L557–564] |
| setCapacity | A/A/A | A/A/A | Operator, at most uint128 maximum. [NatSpec ISparkPrimeVault.sol:L570–578] |
| setVSR | A/A/A | A/A/A | Operator, input in configured bounds. [NatSpec ISparkPrimeVault.sol:L580–588] |
| processPendingDeposits | A/A/A | R/R/R | Operator, visited live owners registered. [NatSpec ISparkPrimeVault.sol:L591–601] |
| processPendingDepositCancellations | A/A/A | A/A/A | Operator. Zero liquidity can give zero fills. A needed payout route must work. [NatSpec ISparkPrimeVault.sol:L605–616] |
| processPendingRedeems | A/A/A | R/R/R | Operator. Zero liquidity can give zero fills. A needed payout route must work. [NatSpec ISparkPrimeVault.sol:L620–634] |
| setRedeemFeeRate | A/A/A | A/A/A | Fee setter, submitted rate within maximum. [NatSpec ISparkPrimeVault.sol:L640–646] |
| pause, unpause | A/A/A | A/A/A | Respective roles, repeatable. [CODE SparkPrimeVault.sol:L473–485] |
| requestRegistration | A/A/A | A/A/A | Any caller and target. [NatSpec ISparkPrimeVault.sol:L674–680] |
| requestDeposit | R/A/R | R/R/R | Asset minimum, balance, allowance, sleeve acceptance. [CODE SparkPrimeVault.sol:L495–508] |
| requestDepositCancellation, owner alone | R/A/R | R/A/R | Live request, partial minimum or full remainder. [NatSpec ISparkPrimeVault.sol:L697–707] |
| requestDepositCancellation, operator | A/A/A | A/A/A | Same quantity rules, any owner status. [NatSpec ISparkPrimeVault.sol:L697–707] |
| requestRedeem | R/A/R | R/R/R | Gross shares meet minimum and caller has balance. [NatSpec ISparkPrimeVault.sol:L716–726] |
| claim | A/A/R | A/A/R | Non-frozen owner, positive credit, transfer succeeds. [NatSpec ISparkPrimeVault.sol:L732–742] |
| approve | A/A/A | A/A/A | Assign allowance. [CODE SparkPrimeVault.sol:L615–620] |
| transfer | A/A/R | A/A/R | Valid unfrozen receiver, funded. [CODE SparkPrimeVault.sol:L623–628,L1015–1027] |
| transferFrom | A/A/R | A/A/R | Also unfrozen source, delegated amount covered. [CODE SparkPrimeVault.sol:L631–654,L1015–1027] |
| permit, bytes and v/r/s | A/A/A | A/A/A | Valid, unexpired, nonzero owner. [CODE SparkPrimeVault.sol:L671–710] |
| drip | A/A/A | A/A/A | Representable accrual arithmetic. [CODE SparkPrimeVault.sol:L716–730] |
| grantRole, revokeRole | A/A/A | A/A/A | Role admin. [CODE AccessControlUpgradeable.sol:L141–158] |
| renounceRole | A/A/A | A/A/A | Caller confirms own address. [CODE AccessControlUpgradeable.sol:L171–180] |
| upgradeToAndCall | A/A/A | A/A/A | Admin, active proxy, UUPS target, optional call succeeds. [README:L125] [CODE UUPSUpgradeable.sol:L88–91,L132–146] |
| **After full impairment, chi zero** | | | Unpause may follow impairment. [NatSpec ISparkPrimeVault.sol:L529–535,L664–668] |
| impair again | R/R/R | R/R/R | No eligible positive loss. [CODE SparkPrimeVault.sol:L252–262] |
| requestDeposit and requestRedeem | R/A/R | R/R/R | Ordinary request gates. [CODE SparkPrimeVault.sol:L495–514,L561–585] |
| processPendingDeposits | A/A/A | R/R/R | Skip zero slots. Registered live head stops, ineligible head reverts. [CODE SparkPrimeVault.sol:L325–352] |
| processPendingRedeems, loop entered | R/R/R | R/R/R | First liquidity conversion divides by zero. [CODE SparkPrimeVault.sol:L425–435,L918–919] |
| processPendingRedeems, no iteration | A/A/A | R/R/R | Operator, empty queue or either budget zero. [CODE SparkPrimeVault.sol:L413–431] |
| requestDepositCancellation, owner alone | R/A/R | R/A/R | Ordinary amount gates. [CODE SparkPrimeVault.sol:L520–555] |
| requestDepositCancellation, operator | A/A/A | A/A/A | Any owner status. [CODE SparkPrimeVault.sol:L531–555] |
| processPendingDepositCancellations | A/A/A | A/A/A | Ordinary payout gates. [CODE SparkPrimeVault.sol:L374–405] |
| claim | A/A/R | A/A/R | Existing eligible credits still payable. [CODE SparkPrimeVault.sol:L594–608] |
| Other ordinary rows | As above | As above | Original gates. Rates preserve zero chi. [CODE SparkPrimeVault.sol:L306–312,L720–730] |

## 9. Documented design choices

- **D-1.** Changing VSR bounds leaves the live VSR untouched. [NatSpec ISparkPrimeVault.sol:L512–513]

- **D-2.** Lowering the maximum fee leaves the live fee untouched. [NatSpec ISparkPrimeVault.sol:L479–480]

- **D-3.** NONE accounts may hold, send and receive vault shares. [NatSpec ISparkPrimeVault.sol:L18–23]

- **D-4.** An ineligible live head blocks deposit fills until cancellation or re-registration. [README:L45,89]

- **D-5.** Below-minRedeem balances cannot redeem alone. Minimum is gross. [NatSpec ISparkPrimeVault.sol:L719–723]

- **D-6.** Pending deposit and cancellation backing is pooled. Both take and redeem fills can use it. [README:L5,59,69]

- **D-7.** Redeem requests cannot be cancelled. [README:L49–59]

- **D-8.** Impairment lowers chi. Zero chi disables vault-share conversion from assets. [NatSpec ISparkPrimeVault.sol:L527–535]

- **D-9.** No sweep for stray USDC or blocked credits. Take can move donated savings shares. [NatSpec ISparkPrimeVault.sol:L545–549,L733–739]

## 10. Open questions and documentation conflicts

- **Live bounds.** README implies a continuous VSR bound. Code follows NatSpec. Both README setter rows govern inputs. [README:L35,115,117] [NatSpec ISparkPrimeVault.sol:L479–480,L512–513] [CODE SparkPrimeVault.sol:L236–245]

- **Custody and exit.** README implies custody and unconditional exit. Code follows pooled liquidity, operator settlement and registration gates elsewhere in README and NatSpec. Seniority is unspecified. [README:L5,43,59,69,82] [NatSpec ISparkPrimeVault.sol:L698–705] [CODE SparkPrimeVault.sol:L431,L535–541]

- **Current price.** NatSpec calls both getters current. Code returns stored chi and accrues nowChi to this block. [NatSpec ISparkPrimeVault.sol:L849–855,L1104–1108] [CODE SparkPrimeVault.sol:L123,L926–931]

- **ERC-20 zero spend.** README says standard ERC-20. Code permits zero delegated spend from any unfrozen source, including zero, with zero allowance and valid endpoints. Self-spend skips allowance. [README:L7,135] [CODE SparkPrimeVault.sol:L631–654,L1015–1027]

- **Pause boundary.** README describes front-running protection. Code follows NatSpec’s four gated calls. Transfers, valuation and pre-pause fills lie outside. [README:L36,81–83] [NatSpec ISparkPrimeVault.sol:L652–656] [CODE SparkPrimeVault.sol:L623–638,L914–919]

- **Full impairment.** Docs describe processing reverting. Code divides by zero on a redeem iteration. Deposit processing may return without minting. Cancellations can settle. [README:L36] [NatSpec ISparkPrimeVault.sol:L529–532] [CODE SparkPrimeVault.sol:L325–350,L383–401,L425–433]

- **Loss amount.** README describes an exact loss. Code follows NatSpec and T-4. A positive remainder can yield zero chi. [README:L36] [NatSpec ISparkPrimeVault.sol:L527–529] [CODE SparkPrimeVault.sol:L262–264,L914–915]

- **Capacity and yield.** NatSpec calls capacity maximum supply and says shares grow. Code follows a fill cap, even below supply. VSR grows value per share. [NatSpec ISparkPrimeVault.sol:L570–585,L872–873] [README:L33,44] [CODE SparkPrimeVault.sol:L300–303,L720–730]

- **Initialization and permissions.** NatSpec describes implementation initialization. Code locks it and initializes the proxy. The inherited role interface adds membership powers to the README admin row. [NatSpec ISparkPrimeVault.sol:L443–449] [README:L125] [CODE SparkPrimeVault.sol:L166–193] [CODE AccessControlUpgradeable.sol:L36–45]

- **Empty deposit slots.** README describes zero slots as cancellations. Removal ends the economic claim. Code skips both cancelled slots and new deposits rounded to zero by the sleeve. [README:L50–51] [NatSpec ISparkPrimeVault.sol:L703–707] [CODE SparkPrimeVault.sol:L337–341,L508–514]

- **Zero transfers and delivery.** The dependency warning expects zero transfers to succeed. The payout section admits receiver-specific reverts. Code attempts the fallback or reverts the entire call as described in §5.5. [README:L16–25,L63–65] [CODE SparkPrimeVault.sol:L974–992]

- **Dust entitlement.** NatSpec describes a funded request for later conversion. The sleeve assumptions admit rounding, and the implementation records the actual returned share count, including zero. The sources give no minimum economic recovery per funded request. [NatSpec ISparkPrimeVault.sol:L683–691] [README:L16–18,L40–45] [CODE SparkPrimeVault.sol:L504–514]
