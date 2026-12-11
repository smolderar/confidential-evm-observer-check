# Results

Run: https://github.com/smolderar/confidential-evm-observer-check/actions/runs/48867178770 (2026-12-11T20:17:20+00:00 to 2026-12-11T20:29:58+00:00 UTC). Raw files verified against manifest.json.

## Part 1: what a public observer sees

| System | Window | Items | Sender visible | Receiver visible | Amount visible |
|---|---|---|---|---|---|
| Rayls Enygma Public (testnet pilot), private sends | blocks 25,711,709-28,049,892 (2026-11-27 to 2026-12-11) | 165 | signed by the relayer in 165/165; a known user wallet appears in 0/165 | no user wallet in token transfers in 165/165 | only RLS fee transfers (no USDr) in 165/165; the fee reaches the treasury in 165/165 |
| Zama cUSDC + cUSDT (FHE), transfers | blocks 26,559,000-26,609,000 | 511 | 511/511 | 511/511 | encrypted handle in 511/511 |
| Oasis Sapphire (TEE), encrypted contract calls | rounds 16,997,596-17,041,516 | 113 | 2000/2000 of all txs | contract called visible in 113/113 | calldata encrypted; 107/113 sampled calls still emitted a public EVM event |

Enygma Public classes in the window: {'forward': 270, 'shield_or_unshield': 312, 'private': 165, 'admin_or_other': 3} (shield and unshield are public by design: the app says so; forward = calls sent through the RLS gas forwarder, such as public sends).
Non-contract addresses seen in those public transactions: 284. None of them appears in any private send (checked in tx.from, token transfers, decoded log parameters and address-shaped log words).
Zama events: 925 ({'cUSDC': 627, 'cUSDT': 298}); wraps 198, unwraps 216, transfers 511; transfer txs with a plain USDC/USDT Transfer in the same receipt: 12/207.
Sapphire sample: 2000 txs, 113 encrypted ({'encrypted/x25519-deoxysii': 113}), methods {'rofl.Register': 1530, '': 69, 'evm.Call': 388, 'consensus.Deposit': 5, 'consensus.Withdraw': 2, 'consensus.Delegate': 1, 'roflmarket.InstanceExecuteCmds': 3, 'roflmarket.InstanceTopUp': 1, 'roflmarket.InstanceCreate': 1}.
Other addresses seen in private-send logs (not user wallets, not contracts): {'0x0b5d2d03449df2d00ebefefe0b010c2ff02fcb0a': {'txs': 165, 'seen_in': ['PriceUsed from SignedRlsRate']}}

## Part 2: my own Enygma Public transactions (11 Dec 2026)

| Kind | Amount (USDr) | Block | Gas used | Input bytes | Logs | Nullifiers | Commitments | USDr transfers | RLS fee to treasury | My wallet visible |
|---|---|---|---|---|---|---|---|---|---|---|
| shield | 1.00 | 27,980,792 | 2,387,231 | 6,916 | 17 | 1 | 3 | 3 | 20.16 | yes |
| private | 0.12 | 27,981,389 | 2,651,685 | 7,812 | 13 | 2 | 4 | 0 | 20.88 | no |
| unshield | 0.07 | 28,037,618 | 2,561,367 | 6,148 | 16 | 2 | 3 | 2 | 23.04 | yes |
| private | 0.01 | 28,040,497 | 2,514,054 | 7,812 | 13 | 2 | 4 | 0 | 20.88 | no |
| private | 1.00 | 28,040,781 | 2,476,804 | 7,812 | 13 | 2 | 4 | 0 | 20.88 | no |
| private | 2.50 | 28,041,063 | 2,540,161 | 7,812 | 13 | 2 | 4 | 0 | 20.88 | no |
| private | 0.12 | 28,041,492 | 2,476,840 | 7,812 | 13 | 2 | 4 | 0 | 20.88 | no |
| public | 0.05 | 28,046,610 | 221,094 | 1,252 | 11 | 0 | 0 | 1 | 1.49514 | yes |
