<!-- file: design.md -->
# spPRIME (`SparkPrimeVault`): intended behaviour

Target: `sparkdotfi/spark-prime-vault`, tag `v1.0.0-beta.2`, commit `a8f3d62`, contract `src/SparkPrimeVault.sol:SparkPrimeVault`.

Source tags used in this file:
- `[NatSpec ISparkPrimeVault.sol:L]`: interface NatSpec. First source of intent.
- `[README:L]`: `spark-prime-vault/README.md`. Second source of intent.
- `[CODE SparkPrimeVault.sol:L]`: what the code does. Used when no intent source covers the point.
- `[ASSUMPTION]`: no source. A reasoned reading that a reviewer should confirm.

## 1. Overview

- spPRIME is an upgradeable (UUPS) vault token. Its price is an administered rate accumulator (`chi`, `vsr`), not the assets the vault holds. [README:3] [README:5]
- Deposits, deposit cancellations and redemptions are asynchronous. Each goes through its own FIFO queue, and the operator processes the queues. [README:3] [README:73]
- The backing sits in an ERC-4626 savings vault (spUSDC, spark-vaults-v2 v1.0.1). The underlying asset is USDC. [README:3] [README:10]
- There are three units. Asset units (USDC). Savings shares (spUSDC held by the vault). Vault shares (spPRIME). [NatSpec ISparkPrimeVault.sol:49-50]
- Deposit and cancellation requests are in savings shares. Redeem requests are in vault shares. Claimable balances are in asset units. [NatSpec ISparkPrimeVault.sol:49-50] [NatSpec ISparkPrimeVault.sol:1080-1085]
- RAY is ten to the power 27 and scales `chi`, `vsr`, `minVSR` and `maxVSR`. WAD is ten to the power 18 and scales the fee rates. [NatSpec ISparkPrimeVault.sol:805-806] [NatSpec ISparkPrimeVault.sol:820-821] [CODE SparkPrimeVault.sol:122-133]
- The asset value of vault shares is the shares times `nowChi()` divided by RAY, rounded down. [README:33] [NatSpec ISparkPrimeVault.sol:1088-1089]
- `totalAssets()` is the value owed to holders at the administered rate. It is not the assets held. The vault's savings-share balance does not track it. [README:5]
- Every account has a compliance status: `NONE`, `REGISTERED` or `FROZEN`. [NatSpec ISparkPrimeVault.sol:17-33]

## 2. Actors and roles

| Role or status | Functions | Power | Limits | Source |
|---|---|---|---|---|
| `DEFAULT_ADMIN_ROLE` | `setMaxRedeemFeeRate`, `setMinDeposit`, `setMinDepositCancellation`, `setMinRedeem`, `setVSRBounds`, `upgradeToAndCall`, role grants and revocations | Governs parameters, bounds, upgrades and role membership | Maximum fee rate at most 1%. Minimums nonzero. Rate bounds between RAY and `MAX_VSR`. Holds no other power unless it grants itself a role. | [README:125] [CODE SparkPrimeVault.sol:209-246]. Role administration: [ASSUMPTION] (OpenZeppelin default: this role administers every role). |
| `LOSS_MANAGER_ROLE` | `impair` | Lowers `chi` to write down `totalAssets` | Only while paused. Amount nonzero and at most `totalAssets`. Cannot increase `chi`. Changes nothing else. | [README:126] [NatSpec ISparkPrimeVault.sol:523-538] |
| `OPERATOR_ROLE` | `setCapacity`, `setVSR`, `processPendingDeposits`, `processPendingDepositCancellations`, `processPendingRedeems`, `requestDepositCancellation` for any owner | Sets capacity and the rate. Settles the three queues. Cancels any pending deposit. | Capacity at most the `uint128` maximum. Rate inside the bounds at set time. Deposit and redeem processing only while not paused. Fills follow queue order and go to the request owner. The operator cannot choose a recipient. | [README:128-129] [NatSpec ISparkPrimeVault.sol:570-634] [NatSpec ISparkPrimeVault.sol:700-702] |
| `PAUSER_ROLE` | `pause` | Blocks deposit and redeem requests and their processing | Cannot unpause. Cancellations, claims, transfers, `take` and `drip` stay open. | [README:132] [README:81-82] |
| `UNPAUSER_ROLE` | `unpause` | Reopens requests and processing | Cannot pause. | [README:133] [NatSpec ISparkPrimeVault.sol:664-668] |
| `REDEEM_FEE_SETTER_ROLE` | `setRedeemFeeRate` | Sets the fee rate for later redeem requests | At most `maxRedeemFeeRate` at set time. Does not touch requests already queued. | [README:131] [README:57] [NatSpec ISparkPrimeVault.sol:640-646] |
| `TAKER_ROLE` | `take` | Moves savings shares held by the vault to itself, including those that back pending deposits and cancellations | At most the vault's savings-share balance. Savings shares only: it cannot move asset tokens or vault shares. | [README:69] [README:130] [NatSpec ISparkPrimeVault.sol:544-550] |
| `WARDEN_ROLE` | `setAccountStatus` | Sets any status on any account | Not the zero address. Not the vault itself. | [README:87] [README:127] [NatSpec ISparkPrimeVault.sol:556-564] |
| Status `NONE` (default) | `transfer`, `transferFrom`, `approve`, `permit`, `claim`, `drip`, `requestRegistration` | Holds, sends and receives vault shares. Claims. | Cannot request a deposit or a redeem. Cannot cancel its own deposit. Its pending deposits are not filled. Its payouts are credited as claimable. | [NatSpec ISparkPrimeVault.sol:19-23] [README:89] |
| Status `REGISTERED` | All of the above, plus `requestDeposit`, `requestRedeem`, `requestDepositCancellation` on its own requests | Enters and exits. Receives minted shares and direct payouts. | Requests need the vault not paused, except cancellations. | [NatSpec ISparkPrimeVault.sol:24-27] [README:90] |
| Status `FROZEN` | `approve`, `permit`, `drip`, `requestRegistration` | None over funds | Cannot send, receive or execute transfers. Cannot request. Cannot claim or be claimed for. Its payouts are credited as claimable and stay there while frozen. | [NatSpec ISparkPrimeVault.sol:28-32] [README:91] |
| Anyone (permissionless) | `requestRegistration`, `approve`, `permit`, `drip`, view functions; `claim` when caller and owner are not `FROZEN` | Signals a registration request. Approves. Accrues the rate. Triggers a claim for an owner. | `claim` always pays the owner, never the caller. `requestRegistration` changes no state. | [README:135-136] [NatSpec ISparkPrimeVault.sol:674-680] [NatSpec ISparkPrimeVault.sol:732-738] |

Role members can be enumerated on chain. [README:138]

## 3. External dependencies and assumptions

The savings vault is spark-vaults-v2 v1.0.1 (spUSDC). It is not an arbitrary ERC-4626. [README:10]

| ID | Assumption (written so that a prover model can respect it) | Source |
|---|---|---|
| A-1 | A `redeem` on the savings vault succeeds for any amount of shares the vault holds, including zero shares and dust that is worth zero assets. | [README:16] [README:102] |
| A-2 | `maxWithdraw(vault)` assets and `maxRedeem(vault)` savings shares can be redeemed in full in the same transaction. | [README:17] [README:100] |
| A-3 | The savings vault charges no deposit fee and no exit fee. Its conversions and its executed amounts agree up to rounding. The full asset amount reaches the receiver. | [README:18] [README:98] |
| A-4 | The savings share price never decreases over time. | [README:19] [README:99] |
| A-5 | A redemption is synchronous. It pays an arbitrary receiver in the same call. | [README:20] [README:101] |
| A-6 | A `deposit` with the vault as caller and receiver succeeds. It reverts if the vault holds the savings vault's TAKER role, or if the deposit exceeds the savings vault's deposit cap. | [README:21] [README:97] |
| A-7 | An asset `transfer` succeeds for any amount, including zero. One exception is expected: a transfer to one specific owner may fail (for example a blocked receiver). Transfers to the vault itself do not fail. | [README:25] [README:102] [README:63] |
| A-8 | The savings vault's asset is the vault's asset. The vault token has the asset's decimals. | [README:7] [CODE SparkPrimeVault.sol:185-191] |
| A-9 | The savings vault rounds every conversion and every executed amount down, against the caller. | [ASSUMPTION] |
| A-10 | Inside one block the savings share price is constant. Deposits, redemptions, transfers and donations do not move it. | [ASSUMPTION] |
| A-11 | Neither the asset nor the savings vault calls back into the vault. The asset has no transfer hooks. | [ASSUMPTION] |
| A-12 | The savings vault uses its unlimited asset allowance from the vault only inside `deposit`, and only for the deposited amount. | [CODE SparkPrimeVault.sol:205] [ASSUMPTION] |
| A-13 | The asset is not fee-on-transfer and does not rebase. Balances change only through transfers. | [README:18] [ASSUMPTION] |
| A-14 | Magnitudes are realistic: the asset supply and the savings-share supply fit in 128 bits, and `nowChi()` is at most two to the power 128. Capacity is capped at the `uint128` maximum for the same reason. | [NatSpec ISparkPrimeVault.sol:574-575] [ASSUMPTION] |

## 4. State and units

| Variable | Meaning | Unit | Source |
|---|---|---|---|
| deposit request queue | Requests with owner, timestamp and unfilled savings shares | savings shares | [NatSpec ISparkPrimeVault.sol:44-56] [CODE SparkPrimeVault.sol:108] |
| deposit-cancellation request queue | Same shape. Savings shares waiting to be refunded. | savings shares | [NatSpec ISparkPrimeVault.sol:44-56] [CODE SparkPrimeVault.sol:109] |
| redeem request queue | Same shape. Vault shares waiting to be redeemed. | vault shares | [NatSpec ISparkPrimeVault.sol:44-56] [CODE SparkPrimeVault.sol:110] |
| `savings`, `asset` | The savings vault and the underlying asset | address | [NatSpec ISparkPrimeVault.sol:833-837] |
| `paused` | Pause flag | boolean | [NatSpec ISparkPrimeVault.sol:839-840] |
| `decimals`, `name`, `symbol` | Token metadata. Decimals equal the asset's. | - | [README:7] |
| `rho` | Time of the last drip | unix seconds | [NatSpec ISparkPrimeVault.sol:842-847] |
| `chi` | Rate accumulator as of `rho`. The current value is `nowChi()`. | ray | [NatSpec ISparkPrimeVault.sol:849-857] [NatSpec ISparkPrimeVault.sol:1104-1108] |
| `vsr` | Per-second compounding factor | ray | [NatSpec ISparkPrimeVault.sol:859-864] [README:31] |
| `minVSR`, `maxVSR` | Bounds checked when `vsr` is set | ray | [NatSpec ISparkPrimeVault.sol:866-870] |
| `maxCapacity` | Cap on total supply, used to size deposit fills | vault shares | [NatSpec ISparkPrimeVault.sol:872-873] [README:110] |
| `minDeposit` | Minimum assets per deposit request | asset units | [NatSpec ISparkPrimeVault.sol:875-876] |
| `minDepositCancellation` | Minimum savings shares per partial cancellation | savings shares | [NatSpec ISparkPrimeVault.sol:494] [NatSpec ISparkPrimeVault.sol:878-882] |
| `minRedeem` | Minimum vault shares per redeem request, checked before the fee | vault shares | [NatSpec ISparkPrimeVault.sol:884-885] [README:56] |
| `redeemFeeRate` | Share of a redeem request burned as a fee | wad | [NatSpec ISparkPrimeVault.sol:887-888] |
| `maxRedeemFeeRate` | Bound checked when the fee rate is set | wad | [NatSpec ISparkPrimeVault.sol:890-891] |
| `totalSupply`, `balanceOf` | Vault share supply and balances. The vault's own balance is the redeem escrow. | vault shares | [README:58] [CODE SparkPrimeVault.sol:135-149] |
| `totalClaimable`, `claimableAssetsOf` | Assets waiting for `claim`, in total and per owner | asset units | [NatSpec ISparkPrimeVault.sol:893-894] [NatSpec ISparkPrimeVault.sol:1080-1085] |
| `pendingDepositSavingsShares` | Total unfilled savings shares in the deposit queue | savings shares | [NatSpec ISparkPrimeVault.sol:896-897] |
| `pendingCancelledDepositSavingsShares` | Total unfilled savings shares in the cancellation queue | savings shares | [NatSpec ISparkPrimeVault.sol:899-903] |
| `pendingRedeemShares` | Total unfilled vault shares in the redeem queue | vault shares | [NatSpec ISparkPrimeVault.sol:905-906] |
| `processedDepositCount`, `processedDepositCancellationCount`, `processedRedeemCount` | Queue heads: the number of entries already passed | count | [NatSpec ISparkPrimeVault.sol:908-915] [README:74] |
| `accountStatusOf` | Compliance status per account | enum | [NatSpec ISparkPrimeVault.sol:1053-1058] |
| `allowance`, `nonces` | ERC-20 allowances and permit nonces | vault shares, count | [CODE SparkPrimeVault.sol:150-155] |

## 5. Components and flows

### 5.1 Rate accumulator and impairment

Entry points: `drip`, `nowChi`, `setVSR`, `impair`.

Who may call:
- `drip`: anyone, any status, paused or not. [README:82] [README:136]
- `setVSR`: `OPERATOR_ROLE`, paused or not. [NatSpec ISparkPrimeVault.sol:581-583]
- `impair`: `LOSS_MANAGER_ROLE`, only while paused. [NatSpec ISparkPrimeVault.sol:526-527]

Intended effects:
- Yield accrues continuously at `vsr`, compounding every second. [README:31]
- `drip` multiplies `chi` by `vsr` raised to the number of seconds since `rho`, and sets `rho` to now. A second `drip` in the same block changes nothing. [NatSpec ISparkPrimeVault.sol:772-774] [CODE SparkPrimeVault.sol:720]
- `nowChi()` returns the value `drip` would store, without writing. Every conversion uses `nowChi()`. [README:33] [NatSpec ISparkPrimeVault.sol:1104-1108]
- `drip` runs first in `setVSR`, `impair`, `requestDeposit`, `requestRedeem` and all three process functions. `requestDepositCancellation` does not drip. [README:32]
- `setVSR` accepts only a rate inside the current bounds. It drips first, so the old rate applies up to the current block and the new rate applies only afterwards. [NatSpec ISparkPrimeVault.sol:581-583] [README:115]
- At initialization `chi`, `vsr`, `minVSR` and `maxVSR` are all RAY: zero yield. [README:34]
- `impair` settles the pending drip. Then it sets `chi` so that `totalAssets` falls by the given amount. The amount must be nonzero and at most `totalAssets`. It reverts when the supply is zero. [NatSpec ISparkPrimeVault.sol:526-530] [README:36]
- `impair` changes `chi` only. It changes no balance, no request, no pending total and no claimable balance. [README:36] [CODE SparkPrimeVault.sol:252-265]
- `impair` cannot increase `chi`. It is not reversible. [README:126] [NatSpec ISparkPrimeVault.sol:533-535]
- Gains are not booked on chain. Yield reaches holders only through `vsr`. [README:36]

Value attribution over time:
- `vsr` accrual goes to every vault share equally. That includes the shares escrowed in the redeem queue. [README:58]
- An impairment is borne pro rata by every vault share that exists when `impair` runs. That includes the shares escrowed in the redeem queue. [README:36] [README:58]
- Pending deposits and pending cancellations are in savings shares. Claimable balances are in asset units. An impairment does not write them down. [NatSpec ISparkPrimeVault.sol:49-50] [CODE SparkPrimeVault.sol:252-265]
- The vault is paused before `impair` so that deposit and redeem requests and their processing cannot front-run the write-down. [README:36]
- A real loss in the backing does not move `chi` until `impair` runs. Until then every conversion uses the pre-loss `chi`. See Q-8. [README:36] [CODE SparkPrimeVault.sol:914-920]

Rounding:
- `convertToAssets` and `convertToShares` round down. [NatSpec ISparkPrimeVault.sol:1089] [NatSpec ISparkPrimeVault.sol:1098]
- `drip` rounds the new `chi` down. [CODE SparkPrimeVault.sol:723]
- `impair` rounds down twice: once for `totalAssets`, once for the new `chi`. So the write-down is never less than the amount. See T-4. [NatSpec ISparkPrimeVault.sol:528] [CODE SparkPrimeVault.sol:258-262]

### 5.2 Deposit queue

Entry points: `requestDeposit`, `processPendingDeposits`, `setCapacity`.

Who may call:
- `requestDeposit`: a `REGISTERED` account, while not paused. [NatSpec ISparkPrimeVault.sol:685-686]
- `processPendingDeposits`: `OPERATOR_ROLE`, while not paused. [NatSpec ISparkPrimeVault.sol:592-593]
- `setCapacity`: `OPERATOR_ROLE`, paused or not. [NatSpec ISparkPrimeVault.sol:572]

Intended effects:
- A deposit is two steps. The assets go to the savings vault at request time. Vault shares are minted later, when there is capacity. [README:40]
- `requestDeposit` needs at least `minDeposit` assets. It drips. It pulls exactly the assets from the caller and deposits them into the savings vault for the vault. [NatSpec ISparkPrimeVault.sol:685-688] [README:42]
- It appends one request, owned by the caller, holding exactly the savings shares received. It raises `pendingDepositSavingsShares` by the same amount. [README:42] [CODE SparkPrimeVault.sol:508-514]
- `processPendingDeposits` drips, then fills from the head in queue order. It visits at most `maxRequests` entries, counting fully cancelled ones. [NatSpec ISparkPrimeVault.sol:591-601]
- The savings shares filled in one call are at most `maxSavingsShares`. They are also at most the available capacity, converted to assets at `nowChi()` and then to savings shares. [NatSpec ISparkPrimeVault.sol:593-594] [README:44]
- Available capacity is `maxCapacity` minus `totalSupply`, floored at zero. [README:44]
- For each fill, the savings shares are valued in assets at the savings price. That value is converted to vault shares at the current `chi`. The shares are minted to the request owner. [README:45]
- The owner must be `REGISTERED` at processing time. A visited entry that is not cancelled and whose owner is not `REGISTERED` reverts the whole call. [NatSpec ISparkPrimeVault.sol:596-597]
- Fully cancelled entries have zero shares. They are skipped, even when the budget or the capacity is zero. [NatSpec ISparkPrimeVault.sol:594-595] [README:51]
- The last processed request may be filled in part. It then stays at the head. A fully filled entry is deleted and the head moves past it. [NatSpec ISparkPrimeVault.sol:597] [README:45] [README:74]
- The filled savings shares stay in the vault. They stop being pending-deposit backing. [CODE SparkPrimeVault.sol:358-362]

Value attribution over time, between request and fill:
- The claim is a fixed number of savings shares. The queued depositor keeps the savings yield. [README:43]
- The queued depositor does not earn `vsr`. Shares are minted at the `chi` of the fill. [README:45]
- The queued depositor does not bear an impairment that happens before the fill. After the fill, the minted shares bear later impairments like any other share. [README:36] [README:45]
- The backing is pooled. `take` and redeem fills may use it. The claim stays recorded in savings shares. [README:5] [README:69]

Rounding:
- Both conversions of a fill round down. This favours the vault and the existing holders. See T-1. [NatSpec ISparkPrimeVault.sol:1098] [README:45]
- The capacity conversion rounds down twice. A fill never takes the supply above the capacity. [README:44] [NatSpec ISparkPrimeVault.sol:573]

### 5.3 Deposit-cancellation queue

Entry points: `requestDepositCancellation`, `processPendingDepositCancellations`.

Who may call:
- `requestDepositCancellation`: the request owner if `REGISTERED`, or `OPERATOR_ROLE` whatever the owner's status. Paused or not. [NatSpec ISparkPrimeVault.sol:700-702]
- `processPendingDepositCancellations`: `OPERATOR_ROLE`, paused or not. [NatSpec ISparkPrimeVault.sol:608-609]

Intended effects:
- The deposit request must exist and still have unfilled savings shares. The amount is at most the unfilled savings shares. [NatSpec ISparkPrimeVault.sol:702-703]
- A partial cancellation moves at least `minDepositCancellation`. A full cancellation has no minimum. [NatSpec ISparkPrimeVault.sol:702-703] [CODE SparkPrimeVault.sol:550-556]
- The amount moves from the deposit request to a new cancellation request with the same owner. The two pending totals move by the same amount in opposite directions. [NatSpec ISparkPrimeVault.sol:698-699] [README:49] [CODE SparkPrimeVault.sol:543-548]
- A full cancellation removes the deposit request. Its entry stays in place with zero shares until `processPendingDeposits` skips it. A partial cancellation keeps the rest and its queue position. [NatSpec ISparkPrimeVault.sol:703-707] [README:50-51]
- The call does not drip and does not touch the rest of the deposit queue. [NatSpec ISparkPrimeVault.sol:705-707]
- `processPendingDepositCancellations` fills in queue order. It is bounded by `maxSavingsShares`, by `maxRequests`, and by the savings shares the vault can redeem. [NatSpec ISparkPrimeVault.sol:609-610] [README:52]
- Each fill redeems the filled savings shares and pays the owner (see 5.5). The last processed request may be filled in part and then stays at the head. [NatSpec ISparkPrimeVault.sol:610-612]

Value attribution over time, between the deposit request and the refund:
- The refund is made from the queued savings shares. So it includes all the savings yield accrued while queued. [README:52]
- The canceller earns no `vsr` and bears no impairment. The canceller never holds vault shares for this claim. [NatSpec ISparkPrimeVault.sol:49-50] [README:36]
- The backing is pooled. `take` may move it, and the refund then waits for liquidity. [README:52] [README:69]
- Cancellation stays available while paused, so depositors can exit during a pause. [README:82]

Rounding:
- The vault does no conversion here. The owner receives exactly what the savings vault pays for the filled savings shares. See T-6. [README:52] [CODE SparkPrimeVault.sol:394-401]

### 5.4 Redeem queue and redeem fee

Entry points: `requestRedeem`, `processPendingRedeems`, `setRedeemFeeRate`.

Who may call:
- `requestRedeem`: a `REGISTERED` account, while not paused. [NatSpec ISparkPrimeVault.sol:719-720]
- `processPendingRedeems`: `OPERATOR_ROLE`, while not paused. [NatSpec ISparkPrimeVault.sol:623-624]
- `setRedeemFeeRate`: `REDEEM_FEE_SETTER_ROLE`, paused or not. [NatSpec ISparkPrimeVault.sol:642-643]

Intended effects:
- `requestRedeem` needs at least `minRedeem` shares, checked before the fee. It drips. It moves the shares from the caller into the vault. [NatSpec ISparkPrimeVault.sol:719-722] [README:56]
- The fee is the requested shares times `redeemFeeRate` divided by WAD, rounded up. It is burned at request time. Only the rest is queued. [README:57] [NatSpec ISparkPrimeVault.sol:721-722]
- The fee rate is the one in force at request time. No fee is taken when the request is filled. [README:57]
- Queued shares are escrowed in the vault and counted in `pendingRedeemShares`. [README:58]
- A redeem request cannot be cancelled. See D-7. [CODE SparkPrimeVault.sol:520-559]
- `processPendingRedeems` drips, then fills in queue order. It is bounded by `maxShares`, by `maxRequests`, and by the available liquid assets, which are read again before each request. [NatSpec ISparkPrimeVault.sol:623-625] [README:59]
- The available liquid assets are what the vault can withdraw from the savings vault. They include the savings shares that back pending deposits and cancellations. [README:5] [README:59] [CODE SparkPrimeVault.sol:910-912]
- For each fill, the escrowed shares are burned. Their value at the current `chi` is converted to savings shares, rounding down. Those savings shares are redeemed and paid to the owner (see 5.5). [NatSpec ISparkPrimeVault.sol:626-630] [README:59]
- The last processed request may be filled in part. It then stays at the head. [NatSpec ISparkPrimeVault.sol:625-626]

Value attribution over time, between request and fill:
- Escrowed shares keep earning vault yield until they are processed. [README:58]
- A fill is priced at the `chi` of the fill. So a queued redeemer bears any impairment that happens before the fill. [NatSpec ISparkPrimeVault.sol:626-628] [README:36]
- A change of the savings share price between request and fill does not change the asset value paid. It changes only how many savings shares are redeemed. [README:59]
- A change of the fee rate after the request does not affect the request. [README:57]

Rounding:
- The fee rounds up. This favours the vault. See T-3. [README:57]
- The fill conversions round down. The owner receives at most the value of the burned shares, and the rounding stays with the vault. See T-2. [NatSpec ISparkPrimeVault.sol:626-628]

### 5.5 Payouts, fallback to claimable, `claim`

Entry points: the payout step of `processPendingDepositCancellations` and `processPendingRedeems`; `claim`.

Who may call `claim`: any caller that is not `FROZEN`, for any owner that is not `FROZEN`. Paused or not. [NatSpec ISparkPrimeVault.sol:734-736] [README:82]

Intended effects:
- If the owner is `REGISTERED` at processing time, the savings vault pays the assets straight to the owner. [README:63]
- If the owner is not `REGISTERED`, the direct payment is skipped. The assets are redeemed to the vault and credited to the owner's claimable balance. [README:63] [NatSpec ISparkPrimeVault.sol:611-612]
- The same fallback applies when the direct payment to a `REGISTERED` owner fails. So a failing owner cannot block the queue. [README:63] [CODE SparkPrimeVault.sol:974-995]
- The credit equals the assets the vault received. `totalClaimable` rises by the same amount. [README:63] [README:75]
- If the fallback redemption to the vault also fails, the whole process call reverts. [README:65]
- `claim` pays the owner's whole claimable balance to the owner. It never pays another address. It sets the balance to zero and lowers `totalClaimable` by the same amount. [NatSpec ISparkPrimeVault.sol:733-734] [README:64]
- `claim` reverts if the caller or the owner is `FROZEN`, if there is nothing to claim, or if the asset transfer fails. [NatSpec ISparkPrimeVault.sol:735-736]
- Claimable assets cannot be redirected. There is no admin sweep. [NatSpec ISparkPrimeVault.sol:737-738]

Value attribution over time:
- A claimable balance is a fixed amount of asset units. It earns no yield and bears no impairment. [NatSpec ISparkPrimeVault.sol:1080-1085] [CODE SparkPrimeVault.sol:252-265]
- Claimable assets are held as asset tokens by the vault. `take` moves savings shares only, so it cannot reach them. [README:69] [CODE SparkPrimeVault.sol:271-280]
- The claimable balance of a `FROZEN` owner stays until the owner is no longer frozen. [README:91]

Rounding: none. Credits and claims are exact. See T-7.

### 5.6 Liquidity and `take`

Entry points: `take`, `availableLiquidAssets`.

Who may call `take`: `TAKER_ROLE`, paused or not. [NatSpec ISparkPrimeVault.sol:546] [README:82]

Intended effects:
- `take` transfers the given amount of savings shares from the vault to the caller. The amount is in savings shares, not in asset units. [NatSpec ISparkPrimeVault.sol:545-548]
- The amount is at most the vault's savings-share balance. It may include the backing of pending deposits and cancellations. [README:69] [README:130]
- `take` changes no `chi`, no supply, no request, no pending total and no claimable balance. The vault's liabilities do not move. [README:5] [CODE SparkPrimeVault.sol:271-280]
- Redeem fills are sized on the savings vault's `maxWithdraw` for the vault. Cancellation fills are sized on its `maxRedeem`. [README:100]
- Capital returns to the vault as savings shares transferred to it. No vault function is needed for that. [ASSUMPTION]

Value attribution over time:
- `take` moves no value between claimant classes. It lowers the liquidity available to every exit until the capital returns. [README:5] [README:69]
- Savings yield on the shares the vault still holds stays in the pool. The vault books no gain on chain. [README:36]

Rounding: none.

### 5.7 Pause and unpause

Entry points: `pause`, `unpause`.

Who may call: `PAUSER_ROLE` for `pause`. `UNPAUSER_ROLE` for `unpause`. [README:80]

Intended effects:
- Each call sets the pause flag and nothing else. [NatSpec ISparkPrimeVault.sol:652-668] [CODE SparkPrimeVault.sol:473-485]
- While paused, `requestDeposit`, `requestRedeem`, `processPendingDeposits` and `processPendingRedeems` revert. [README:81]
- While paused, these stay available: `requestDepositCancellation`, `processPendingDepositCancellations`, `claim`, `take`, `drip`, `setAccountStatus`, transfers and approvals. [README:82]
- `impair` can be called only while paused. [README:83]

Value attribution over time:
- `chi` keeps accruing during a pause, because `drip` stays available. [README:82]
- While paused no vault share can be minted or burned. So an impairment applies to the share set that existed at the pause. [README:36] [README:81]
- Pending deposits can still leave through cancellation during a pause. Pending redeems cannot be filled or cancelled during a pause. [README:82] [README:81]

Rounding: none.

### 5.8 Account status

Entry points: `setAccountStatus`, `requestRegistration`.

Who may call: `WARDEN_ROLE` for `setAccountStatus`, paused or not. Anyone for `requestRegistration`. [NatSpec ISparkPrimeVault.sol:558] [NatSpec ISparkPrimeVault.sol:676-677] [README:82]

Intended effects:
- Any account except the zero address and the vault can be set to any of the three statuses. [NatSpec ISparkPrimeVault.sol:559-560]
- `requestRegistration` changes no state. [NatSpec ISparkPrimeVault.sol:676-677]
- The status is read when the action happens: at request time, at fill time, at payout time and at claim time. [NatSpec ISparkPrimeVault.sol:24-32] [CODE SparkPrimeVault.sol:347] [CODE SparkPrimeVault.sol:978]
- A status change moves no balance, no request and no claimable balance. [CODE SparkPrimeVault.sol:286-294]
- Vault shares are minted only to `REGISTERED` owners. Direct payouts go only to `REGISTERED` owners. [NatSpec ISparkPrimeVault.sol:24-27]
- A `FROZEN` account cannot send, receive or execute a transfer, and cannot claim or be claimed for. [NatSpec ISparkPrimeVault.sol:28-32]

Value attribution over time:
- A status never changes the amount an account is owed. It changes the route (direct payment or claimable) and the timing. [README:89-91]
- Frozen vault shares keep following `chi`: they accrue and they bear impairments. [ASSUMPTION]

Rounding: none.

### 5.9 ERC-20 and `permit`

Entry points: `transfer`, `transferFrom`, `approve`, `permit` (signature bytes, or v, r, s).

Who may call: anyone, paused or not. The status rules below apply. [README:82] [README:135-136]

Intended effects:
- A transfer to the zero address or to the vault itself is rejected. [README:7]
- A transfer is rejected if the sender or the receiver is `FROZEN`. `transferFrom` is also rejected if the caller is `FROZEN`. [README:7] [README:91]
- A `NONE` account can hold, send and receive vault shares. See D-3. [NatSpec ISparkPrimeVault.sol:19-22]
- A transfer moves exactly the amount and leaves the supply unchanged. It needs a sufficient balance. [CODE SparkPrimeVault.sol:1015-1031]
- A `transferFrom` by a spender other than the sender needs an allowance of at least the amount. A finite allowance falls by the amount. An unlimited allowance does not change. [CODE SparkPrimeVault.sol:642-651]
- `approve` sets the caller's allowance for a spender. It has no status check. [CODE SparkPrimeVault.sol:615-621]
- `permit` sets an allowance from a signature. It works until the deadline, included. The owner cannot be the zero address. It uses the owner's current nonce and raises it by one. [NatSpec ISparkPrimeVault.sol:749-756] [CODE SparkPrimeVault.sol:671-676]
- The signed message binds owner, spender, value, nonce, deadline, chain, vault address, token name and version. [CODE SparkPrimeVault.sol:678-690] [CODE SparkPrimeVault.sol:1037-1047]
- For an owner without code, the signature is a 65-byte ECDSA signature that recovers to the owner. For an owner with code, the owner's ERC-1271 check must return the magic value. [NatSpec ISparkPrimeVault.sol:750] [README:7] [CODE SparkPrimeVault.sol:1049-1078]
- The supply changes only by a mint in a deposit fill, by the fee burn in a redeem request, and by the burn in a redeem fill. [CODE SparkPrimeVault.sol:362] [CODE SparkPrimeVault.sol:441] [CODE SparkPrimeVault.sol:577]

Value attribution over time: a transfer moves value one for one. The holder at the time bears every move of `chi`. [README:33]

Rounding: none. Transfers and allowances are exact.

### 5.10 Admin configuration

Entry points and checks. Each setter checks its input only (see D-1 and D-2). Each setter changes only its own parameter; `setVSR` also drips.

| Parameter | Setter and role | Input check | Source |
|---|---|---|---|
| `maxCapacity` | `setCapacity`, `OPERATOR_ROLE` | At most the `uint128` maximum | [README:110] [NatSpec ISparkPrimeVault.sol:574-575] |
| `minDeposit` | `setMinDeposit`, `DEFAULT_ADMIN_ROLE` | Nonzero | [README:111] [NatSpec ISparkPrimeVault.sol:487-488] |
| `minDepositCancellation` | `setMinDepositCancellation`, `DEFAULT_ADMIN_ROLE` | Nonzero | [README:112] [NatSpec ISparkPrimeVault.sol:495-496] |
| `minRedeem` | `setMinRedeem`, `DEFAULT_ADMIN_ROLE` | Nonzero | [README:113] [NatSpec ISparkPrimeVault.sol:503-504] |
| `minVSR`, `maxVSR` | `setVSRBounds`, `DEFAULT_ADMIN_ROLE` | Minimum at least RAY, maximum at most `MAX_VSR` (100% a year), minimum at most maximum | [README:114] [NatSpec ISparkPrimeVault.sol:511-513] |
| `vsr` | `setVSR`, `OPERATOR_ROLE` | Inside the current bounds | [README:115] [NatSpec ISparkPrimeVault.sol:581-583] |
| `maxRedeemFeeRate` | `setMaxRedeemFeeRate`, `DEFAULT_ADMIN_ROLE` | At most `MAX_REDEEM_FEE` (1%) | [README:116] [NatSpec ISparkPrimeVault.sol:478-480] |
| `redeemFeeRate` | `setRedeemFeeRate`, `REDEEM_FEE_SETTER_ROLE` | At most `maxRedeemFeeRate` | [README:117] [NatSpec ISparkPrimeVault.sol:642-643] |

Value attribution over time: a parameter change applies to later actions only. It does not reprice a request that is already queued. [README:57] [NatSpec ISparkPrimeVault.sol:583]

Rounding: none.

### 5.11 Initialization and upgrade

Entry points: `initialize`, `upgradeToAndCall`, role grants and revocations.

Who may call: `initialize` once, on the proxy. `upgradeToAndCall`: `DEFAULT_ADMIN_ROLE`. [NatSpec ISparkPrimeVault.sol:444-445] [README:125]

Intended effects:
- `initialize` can run only once. The implementation contract itself cannot be initialized. [NatSpec ISparkPrimeVault.sol:445] [CODE SparkPrimeVault.sol:166-168]
- It takes the asset and the decimals from the savings vault. It sets `chi`, `vsr`, `minVSR` and `maxVSR` to RAY and `rho` to the current time. [NatSpec ISparkPrimeVault.sol:445-447]
- It grants `DEFAULT_ADMIN_ROLE` to the admin. It sets the three minimums, which must be nonzero. It approves the savings vault to spend the vault's assets. [NatSpec ISparkPrimeVault.sol:447-449] [CODE SparkPrimeVault.sol:193-205]
- After initialization the vault is not paused, the capacity is zero and both fee rates are zero. [CODE SparkPrimeVault.sol:115] [CODE SparkPrimeVault.sol:128-133]
- Only `DEFAULT_ADMIN_ROLE` can upgrade the implementation. [README:125] [CODE SparkPrimeVault.sol:209]
- Only `DEFAULT_ADMIN_ROLE` can grant or revoke a role. A member can give up its own role. [ASSUMPTION]

Value attribution over time: none. Rounding: none.

## 6. Intended invariants

| ID | Invariant | Source |
|---|---|---|
| I-1 | The sum of all vault share balances equals `totalSupply`. | [CODE SparkPrimeVault.sol:1023] |
| I-2 | The vault's own vault share balance equals `pendingRedeemShares`. | [README:58] |
| I-3 | `pendingDepositSavingsShares` equals the sum of the unfilled shares of the deposit requests from the head on. | [README:75] [NatSpec ISparkPrimeVault.sol:896-897] |
| I-4 | `pendingCancelledDepositSavingsShares` equals the sum of the unfilled shares of the cancellation requests from the head on. | [README:75] [NatSpec ISparkPrimeVault.sol:899-903] |
| I-5 | `pendingRedeemShares` equals the sum of the unfilled shares of the redeem requests from the head on. | [README:75] [NatSpec ISparkPrimeVault.sol:905-906] |
| I-6 | `totalClaimable` equals the sum of `claimableAssetsOf` over all accounts. | [README:75] |
| I-7 | The vault holds at least `totalClaimable` asset tokens. | [README:63] [ASSUMPTION] |
| I-8 | Each queue head is at most the queue length. Every entry before a head has zero shares. | [README:74] |
| I-9 | A queue head never moves back. Within a queue, an earlier live request is filled before a later one. | [README:73-74] |
| I-10 | `minVSR` is at least RAY, `maxVSR` is at most `MAX_VSR`, and `minVSR` is at most `maxVSR`. | [README:114] [NatSpec ISparkPrimeVault.sol:512-513] |
| I-11 | `vsr` is at least RAY and at most `MAX_VSR`. It need not be inside the live bounds (D-1). | [README:115] [README:114] [NatSpec ISparkPrimeVault.sol:512-513] |
| I-12 | `maxRedeemFeeRate` and `redeemFeeRate` are each at most `MAX_REDEEM_FEE`. The live fee need not be at most the live maximum (D-2). | [README:116-117] [NatSpec ISparkPrimeVault.sol:479-480] |
| I-13 | `minDeposit`, `minDepositCancellation` and `minRedeem` are nonzero. | [README:111-113] [NatSpec ISparkPrimeVault.sol:448-449] |
| I-14 | `maxCapacity` is at most the `uint128` maximum. | [README:110] [NatSpec ISparkPrimeVault.sol:574] |
| I-15 | `chi` changes only by accrual, which never lowers it, and by `impair`, which never raises it. | [README:31] [README:126] [NatSpec ISparkPrimeVault.sol:851-855] |
| I-16 | The status of the zero address and of the vault is `NONE`. | [NatSpec ISparkPrimeVault.sol:559-560] [README:87] |
| I-17 | A deposit fill that starts with the supply at or below the capacity ends with the supply at or below the capacity. | [README:44] [NatSpec ISparkPrimeVault.sol:573] |
| I-18 | The share balance of an account that stays `FROZEN` does not change. Its claimable balance does not decrease. | [NatSpec ISparkPrimeVault.sol:28-32] [README:91] |
| I-19 | The owner of a request never changes. All proceeds of a request go to its owner. | [NatSpec ISparkPrimeVault.sol:46-47] |
| I-20 | The unfilled shares of a request never increase. | [NatSpec ISparkPrimeVault.sol:49] [ASSUMPTION] |
| I-21 | The total supply changes only by deposit fills, redeem-request fee burns and redeem fills. | [README:45] [README:57] [README:59] |
| I-22 | Inside one block, the current price `nowChi()` changes only through `impair`. | [NatSpec ISparkPrimeVault.sol:583] [NatSpec ISparkPrimeVault.sol:1104-1108] [ASSUMPTION] |

## 7. Accepted tolerances

These are the only tolerances a property may use. Each bound follows by arithmetic from the documented rounding direction of the divisions named.

| ID | Where | Accepted bound, in words | Favours | Source |
|---|---|---|---|---|
| T-1 | Deposit fill, per fill | The asset value, at the current `chi`, of the shares minted is at most the asset value of the savings shares consumed. It falls short by less than `nowChi()` divided by RAY, plus one asset unit. | Vault and existing holders | [README:45] [NatSpec ISparkPrimeVault.sol:1089] [NatSpec ISparkPrimeVault.sol:1098] |
| T-2 | Redeem fill, per fill | The assets paid are at most the asset value of the burned shares at the current `chi`. They fall short by less than the asset value of one savings share, plus one asset unit. | Vault ("rounding stays with the vault") | [NatSpec ISparkPrimeVault.sol:626-628] [README:59] |
| T-3 | Redeem fee | The fee is the exact product of shares and rate divided by WAD, rounded up. It exceeds the exact value by less than one vault share unit. It never exceeds the requested shares. | Vault | [README:57] [NatSpec ISparkPrimeVault.sol:721-722] |
| T-4 | `impair` | `totalAssets` falls by at least the amount. It falls by less than the amount, plus `totalSupply` divided by RAY, plus one asset unit. | Nobody (the excess is written off) | [NatSpec ISparkPrimeVault.sol:527-528] [CODE SparkPrimeVault.sol:258-262] |
| T-5 | Capacity | Strict, no tolerance: a deposit fill never takes the supply above the capacity. No source bounds the capacity left unused by rounding. | - | [README:44] [NatSpec ISparkPrimeVault.sol:573] |
| T-6 | Cancellation fill | Strict, no tolerance on the vault side: the owner receives exactly what the savings vault pays for the filled savings shares. | - | [README:52] |
| T-7 | Fallback credit and `claim` | Strict, no tolerance: the credit equals the assets received, and `claim` pays exactly the claimable balance. | - | [README:63-64] [NatSpec ISparkPrimeVault.sol:733] |
| T-8 | Request recording | Strict, no tolerance: a deposit request records exactly the savings shares received, and a cancellation moves exactly the requested savings shares. | - | [README:42] [README:49] |
| T-9 | Accrual | Strict, no tolerance on direction: accrual never lowers `chi`. No source bounds the accuracy of the compounding, so no property may compare `chi` with an exact real-valued result. | - | [NatSpec ISparkPrimeVault.sol:772-774] |
| T-10 | Transfers, allowances, nonces | Strict, no tolerance. | - | [README:7] |
| T-11 | Several fills of one request | T-1 and T-2 apply to each fill separately. No source gives a tighter cumulative bound. Splitting a fill must never mint or pay more than the single fill: strict, no tolerance. | Vault | [NatSpec ISparkPrimeVault.sol:597] [NatSpec ISparkPrimeVault.sol:625-626] [ASSUMPTION] |

## 8. Lifecycle matrix

"Allowed" means the status and pause gates pass. Other checks (amounts, balances, role) still apply. For role-gated rows the caller's status does not matter, so the six cells are equal per pause state.

| Function | Gate | Not paused: `NONE` | Not paused: `REGISTERED` | Not paused: `FROZEN` | Paused: `NONE` | Paused: `REGISTERED` | Paused: `FROZEN` | Source |
|---|---|---|---|---|---|---|---|---|
| `requestDeposit` | caller status | reverts | allowed | reverts | reverts | reverts | reverts | [NatSpec ISparkPrimeVault.sol:685-686] [README:81] |
| `requestRedeem` | caller status | reverts | allowed | reverts | reverts | reverts | reverts | [NatSpec ISparkPrimeVault.sol:719-720] [README:81] |
| `requestDepositCancellation` as owner | caller status | reverts | allowed | reverts | reverts | allowed | reverts | [NatSpec ISparkPrimeVault.sol:700-702] |
| `requestDepositCancellation` as operator | `OPERATOR_ROLE`; cells show the owner's status | allowed | allowed | allowed | allowed | allowed | allowed | [NatSpec ISparkPrimeVault.sol:700-702] [README:91] |
| `claim` | caller status; the owner must not be `FROZEN` either | allowed | allowed | reverts | allowed | allowed | reverts | [NatSpec ISparkPrimeVault.sol:734-736] [README:82] |
| `transfer` | caller status; the receiver must not be `FROZEN` | allowed | allowed | reverts | allowed | allowed | reverts | [README:7] [README:82] |
| `transferFrom` | caller status; sender and receiver must not be `FROZEN` | allowed | allowed | reverts | allowed | allowed | reverts | [README:7] [README:91] |
| `approve`, `permit` | none | allowed | allowed | allowed | allowed | allowed | allowed | [README:136] [CODE SparkPrimeVault.sol:615-621] |
| `drip`, `requestRegistration` | none | allowed | allowed | allowed | allowed | allowed | allowed | [README:82] [NatSpec ISparkPrimeVault.sol:676-677] |
| `processPendingDeposits` | `OPERATOR_ROLE` | allowed | allowed | allowed | reverts | reverts | reverts | [NatSpec ISparkPrimeVault.sol:592-593] |
| `processPendingRedeems` | `OPERATOR_ROLE` | allowed | allowed | allowed | reverts | reverts | reverts | [NatSpec ISparkPrimeVault.sol:623-624] |
| `processPendingDepositCancellations` | `OPERATOR_ROLE` | allowed | allowed | allowed | allowed | allowed | allowed | [NatSpec ISparkPrimeVault.sol:608-609] |
| `setCapacity`, `setVSR` | `OPERATOR_ROLE` | allowed | allowed | allowed | allowed | allowed | allowed | [CODE SparkPrimeVault.sol:300-313] |
| `impair` | `LOSS_MANAGER_ROLE` | reverts | reverts | reverts | allowed | allowed | allowed | [NatSpec ISparkPrimeVault.sol:526-527] [README:83] |
| `take` | `TAKER_ROLE` | allowed | allowed | allowed | allowed | allowed | allowed | [README:82] |
| `setAccountStatus` | `WARDEN_ROLE` | allowed | allowed | allowed | allowed | allowed | allowed | [README:82] |
| `pause` | `PAUSER_ROLE` | allowed | allowed | allowed | allowed | allowed | allowed | [CODE SparkPrimeVault.sol:473-476] |
| `unpause` | `UNPAUSER_ROLE` | allowed | allowed | allowed | allowed | allowed | allowed | [CODE SparkPrimeVault.sol:482-485] |
| `setMaxRedeemFeeRate`, `setMinDeposit`, `setMinDepositCancellation`, `setMinRedeem`, `setVSRBounds`, `upgradeToAndCall` | `DEFAULT_ADMIN_ROLE` | allowed | allowed | allowed | allowed | allowed | allowed | [CODE SparkPrimeVault.sol:209-246] |
| `setRedeemFeeRate` | `REDEEM_FEE_SETTER_ROLE` | allowed | allowed | allowed | allowed | allowed | allowed | [CODE SparkPrimeVault.sol:464-467] |
| `initialize` | once | reverts after the first call | same | same | same | same | same | [NatSpec ISparkPrimeVault.sol:445] |

Row group: state `chi == 0` after a full impairment. The vault is paused when it enters this state. The rows hold for both pause states unless stated.

| Function | Behaviour at `chi == 0` | Source |
|---|---|---|
| `convertToShares` | Reverts. | [NatSpec ISparkPrimeVault.sol:530-532] |
| `convertToAssets`, `totalAssets`, `assetsOf` | Return zero. | [CODE SparkPrimeVault.sol:914-916] |
| `drip` | Allowed. `chi` stays zero. | [CODE SparkPrimeVault.sol:723] |
| `impair` | Reverts: `totalAssets` is zero and the amount must be nonzero. | [NatSpec ISparkPrimeVault.sol:529] |
| `processPendingRedeems` | Documented as reverting. In the code it reverts as soon as it visits a pending request with a nonzero budget. | [NatSpec ISparkPrimeVault.sol:530-532] [CODE SparkPrimeVault.sol:431] |
| `processPendingDeposits` | Documented as reverting. In the code it fills nothing and does not revert. See Q-2. | [NatSpec ISparkPrimeVault.sol:530-532] [CODE SparkPrimeVault.sol:326-329] [CODE SparkPrimeVault.sol:350] |
| `requestDepositCancellation`, `processPendingDepositCancellations` | Allowed. They do not use `convertToShares`. | [CODE SparkPrimeVault.sol:374-411] [CODE SparkPrimeVault.sol:520-559] |
| `claim`, `transfer`, `transferFrom`, `approve`, `permit`, `take`, `setAccountStatus`, `pause`, `unpause`, setters | Allowed as in the main matrix. | [CODE SparkPrimeVault.sol:594-609] |
| `requestDeposit`, `requestRedeem` | Reverting while paused. When not paused the code accepts them. No source states the intent. See Q-2. | [CODE SparkPrimeVault.sol:495-518] [CODE SparkPrimeVault.sol:561-588] |
| Recovery | Only through a contract upgrade. | [NatSpec ISparkPrimeVault.sol:533-535] [README:36] |

## 9. Documented design choices

Each item looks like a defect but is intended.

| ID | Behaviour | Source |
|---|---|---|
| D-1 | `setVSRBounds` does not re-check the live `vsr`. The live rate may sit outside the new bounds until the operator sets it again. | [NatSpec ISparkPrimeVault.sol:512-513] |
| D-2 | `setMaxRedeemFeeRate` does not re-check the live fee rate. The live fee may sit above the new maximum until it is set again. | [NatSpec ISparkPrimeVault.sol:479-480] |
| D-3 | A `NONE` account can hold, send and receive spPRIME. Only requests, mints and direct payouts need `REGISTERED`. | [NatSpec ISparkPrimeVault.sol:19-22] [README:89] [README:135] |
| D-4 | A head request that is not cancelled and whose owner is not `REGISTERED` blocks `processPendingDeposits` until the operator cancels it. | [NatSpec ISparkPrimeVault.sol:596-597] [README:45] [README:89] |
| D-5 | A balance below `minRedeem` cannot be redeemed. The minimum is checked before the fee. | [README:56] [README:113] [NatSpec ISparkPrimeVault.sol:720] |
| D-6 | The backing of pending deposits and cancellations is pooled with the rest. `take` and redeem fills can use it. | [README:5] [README:59] [README:69] [README:130] |
| D-7 | A redeem request cannot be cancelled. Only deposits have a cancellation entry point. | [CODE SparkPrimeVault.sol:520-559] [NatSpec ISparkPrimeVault.sol:697-714] |
| D-8 | `chi` can fall through `impair`. A full impairment sets `chi` to zero and makes `convertToShares` revert until an upgrade. | [NatSpec ISparkPrimeVault.sol:530-535] [NatSpec ISparkPrimeVault.sol:855] [README:36] |
| D-9 | There is no sweep. Stray assets sent to the vault, and claimable assets of an owner that can never receive, are recoverable only through an upgrade. | [NatSpec ISparkPrimeVault.sol:737-738] |
| D-10 | The capacity only sizes deposit fills. The operator may set it below the current supply; the available capacity is then zero. | [README:44] [README:110] [CODE SparkPrimeVault.sol:906-908] |
| D-11 | `approve` and `permit` have no status check. A `FROZEN` account can still set allowances; it still cannot move shares. | [README:136] [CODE SparkPrimeVault.sol:615-621] |
| D-12 | The operator can cancel any pending deposit, whatever the owner's status and without the owner's consent. The refund still goes to the owner. | [NatSpec ISparkPrimeVault.sol:700-702] [README:49] [README:91] |
| D-13 | `requestDepositCancellation` does not drip. | [NatSpec ISparkPrimeVault.sol:705] [README:32] |
| D-14 | `drip`, transfers, approvals, `claim`, `take` and `setAccountStatus` stay available while paused. `chi` keeps accruing during a pause. | [README:82] |
| D-15 | An impairment does not write down pending deposits, pending cancellations or claimable balances. | [README:36] [NatSpec ISparkPrimeVault.sol:49-50] [CODE SparkPrimeVault.sol:252-265] |
| D-16 | A fully cancelled deposit entry stays in the queue with zero shares until it is skipped. A partially filled request stays at the head. | [README:45] [README:51] [NatSpec ISparkPrimeVault.sol:705-707] |
| D-17 | A `transferFrom` where the caller is the sender needs no allowance. | [CODE SparkPrimeVault.sol:642] |
| D-18 | `claim` is permissionless for non-frozen callers. Anyone can trigger the payout of another owner's claimable balance to that owner. | [NatSpec ISparkPrimeVault.sol:734] [README:64] |
| D-19 | Gains in the backing are not booked on chain. | [README:36] |

## 10. Open questions and documentation conflicts

| ID | Question or conflict | Source A | Source B | What the code does |
|---|---|---|---|---|
| Q-1 | Must the live `vsr` stay inside the live bounds? | "`vsr` must stay within" the bounds. [README:35] | The current rate is not changed even if it falls outside the new bounds. [NatSpec ISparkPrimeVault.sol:512-513] | Follows the NatSpec: the bounds setter does not touch or check `vsr`. [CODE SparkPrimeVault.sol:236-246] |
| Q-2 | What happens to deposits at `chi == 0`? | Deposit and redeem processing revert, or are bricked, until an upgrade. [NatSpec ISparkPrimeVault.sol:530-532] [README:36] | No source covers new requests at `chi == 0`. | `processPendingDeposits` fills nothing and does not revert. `processPendingRedeems` reverts when it visits a request. When not paused, `requestDeposit` and `requestRedeem` are still accepted. [CODE SparkPrimeVault.sol:326-329] [CODE SparkPrimeVault.sol:350] [CODE SparkPrimeVault.sol:431] |
| Q-3 | Is the write-down exact? | `totalAssets` is decremented by the amount. [README:36] | `chi` is set by a formula with two rounded divisions. [NatSpec ISparkPrimeVault.sol:528] | Follows the NatSpec formula. The write-down can exceed the amount within T-4. [CODE SparkPrimeVault.sol:258-262] |
| Q-4 | Can every unfrozen depositor exit through cancellation? | "Unfrozen depositors can always exit." [README:82] | A `NONE` owner cannot call `requestDepositCancellation`; only a `REGISTERED` owner or the operator can. [README:49] [README:89] [NatSpec ISparkPrimeVault.sol:19-21] | Follows the second reading. The refund also needs an operator call. [CODE SparkPrimeVault.sol:535-539] [CODE SparkPrimeVault.sol:374-378] |
| Q-5 | Does the vault hold the savings shares of a queued depositor? | Queued depositors keep earning savings yield "since the vault holds their savings shares". [README:43] | The savings-share balance also backs other claims, and `take` and redeem fills can move it. [README:5] [README:59] [README:69] | Follows the pooled reading. [CODE SparkPrimeVault.sol:271-280] [CODE SparkPrimeVault.sol:431] [CODE SparkPrimeVault.sol:910-912] |
| Q-6 | Must a `transferFrom` by a third party with no allowance revert when the amount is zero, or when the sender is the zero address? | The token is "a standard ERC-20". [README:7] | No source covers the zero-amount case. | The shares are moved before the allowance check, and the check passes for a zero amount. There is no check on the sender address. [CODE SparkPrimeVault.sol:631-655] [CODE SparkPrimeVault.sol:1015-1031] |
| Q-7 | Does `chi()` return the current accumulator? | `chi()` "returns the current rate accumulator value". [NatSpec ISparkPrimeVault.sol:850] | `nowChi()` is the accumulator calculated up to the current block. [NatSpec ISparkPrimeVault.sol:1104-1108] | `chi()` is the value at the last drip. `nowChi()` is the current value. [CODE SparkPrimeVault.sol:123] [CODE SparkPrimeVault.sol:926-931] |
| Q-8 | Who should bear a loss when a redeem is filled before the pause out of savings shares that back pending deposits? | Pausing first is meant to stop requests and processing from front-running the impairment. [README:36] | Redeem fills are sized on all withdrawable liquidity, which includes pending-deposit backing. [README:5] [README:59] | Fills are sized on the savings vault's `maxWithdraw`. `impair` changes `chi` only. No source ranks pending-deposit claims against holders. [CODE SparkPrimeVault.sol:431] [CODE SparkPrimeVault.sol:252-265] |
| Q-9 | Can a request be created with zero shares? | The minimums are nonzero. [README:111-113] | `minDeposit` is in asset units, and `minRedeem` is checked before the fee. No source covers a request whose recorded shares are zero. | A deposit records whatever the savings vault mints, which can be zero. A redeem queues the shares minus the fee, which can be zero. A zero-share deposit entry is treated like a cancelled one. [CODE SparkPrimeVault.sol:508-510] [CODE SparkPrimeVault.sol:575-581] [CODE SparkPrimeVault.sol:341] |
| Q-10 | Is `maxCapacity` a hard cap on the supply? | "Returns the maximum total supply of shares." [NatSpec ISparkPrimeVault.sol:872] | "Max `totalSupply` used to size deposit fills"; available capacity is floored at zero. [README:110] [README:44] | Follows the README: the capacity can be set below the supply (D-10). [CODE SparkPrimeVault.sol:300-304] [CODE SparkPrimeVault.sol:906-908] |
