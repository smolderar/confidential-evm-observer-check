# Which EVM chains offer confidential transactions for institutions? An observer check

EVM chains with confidential transactions include Oasis Sapphire, Zama confidential tokens, Inco, ZKsync Prividium, Besu with Paladin, and Rayls Enygma. This repo checks what a public observer actually sees on three of them: Rayls Enygma Public (testnet pilot), Zama cUSDC and cUSDT on Ethereum, and Oasis Sapphire.

- [PLAN.md](PLAN.md): method and fixed windows, committed before the run.
- [results/summary.md](results/summary.md): every number below, re-derived by [scripts/check.py](scripts/check.py) from the raw files in [results/raw](results/raw).
- Run: [GitHub Actions run 48867178770](https://github.com/smolderar/confidential-evm-observer-check/actions/runs/48867178770), 11 Dec 2026, 20:17 to 20:29 UTC.

## Results (11 Dec 2026 UTC)

| System | Window | Items | What a public observer sees |
|---|---|---|---|
| Zama cUSDC + cUSDT (FHE), Ethereum | blocks 26,559,000 to 26,609,000 | 511 transfers | sender and receiver in plain text in 511/511; amount is an encrypted handle in 511/511 |
| Oasis Sapphire | latest 2,000 transactions, rounds 16,997,596 to 17,041,516 | 113 encrypted contract calls (of 388) | sender and contract called visible in 113/113; calldata encrypted; 107/113 emitted a public event |
| Rayls Enygma Public (testnet pilot), Rayls Public Chain testnet | all 750 transactions to EnygmaRelay up to block 28,050,000 (27 Nov to 11 Dec 2026) | 165 private sends | signed by the relayer in 165/165; none of the 284 non-contract addresses seen in public shields, unshields and sends appears in any of them; only RLS fee transfers, no USDr |

## My own transactions (Enygma Public testnet pilot, 11 Dec 2026 UTC)

| Kind | Amount (USDr) | Tx | Shape on the explorer |
|---|---|---|---|
| shield | 1.00 | [0xb58d...6af2](https://testnet-explorer.rayls.com/tx/0xb58d470f2f0b4dd66d58c2d36e1fdacac7621a63c6d8ec534a58a9a4fe216af2) | public by design: my address and the amount |
| private | 0.12 | [0x58a6...885d](https://testnet-explorer.rayls.com/tx/0x58a602cfe9375be1846b09c389087b15758781162584371164f8d170333f885d) | relayer-signed, 7,812 input bytes, 13 logs, 20.88 RLS fee, no USDr transfer |
| unshield | 0.07 | [0xdfd7...1790](https://testnet-explorer.rayls.com/tx/0xdfd7232f19aeb173ffe3dfa999f0b112a4e7fbcfc4406194ff8ba6af341d1790) | public by design: receiver and amount |
| private | 0.01 | [0x3d6e...3795](https://testnet-explorer.rayls.com/tx/0x3d6eb5cb898ece5533229115e64c8a06635531c103d61c8e792a4361d9163795) | same shape as above |
| private | 1.00 | [0xdd34...d2ec](https://testnet-explorer.rayls.com/tx/0xdd3434e4f51a3ed7d967e81e93203bb4d0712aa462754d925f880bd33c68d2ec) | same shape as above |
| private | 2.50 | [0xd018...6480](https://testnet-explorer.rayls.com/tx/0xd018a1d84fd56f6d93dd4bcfed3097f8970b6bd86a975188aa59432b6f226480) | same shape as above |
| private | 0.12 | [0xc539...87ac](https://testnet-explorer.rayls.com/tx/0xc539981ae12e3db97c3f277b8bd1d8580b7fdc0682217b00cbd43642571d87ac) | same shape as above |
| public (control) | 0.05 | [0xb40c...161a](https://testnet-explorer.rayls.com/tx/0xb40cc27ed38f19e9ee5c9e460fa9be43a943b88457ce17c7f8752d6c1214161a) | my address, the receiver and 0.05 USDr all visible |

Example transactions on the other chains: Zama [0xd270...7cd9](https://etherscan.io/tx/0xd270fd158ef5b98292a2758e2184b40b6a369ddcfccda5d37f3af7f2c52e7cd9), Sapphire [0xd111...6daf](https://explorer.oasis.io/mainnet/sapphire/tx/0xd11170b6bd6927330f2eefde2ed82184943cea01dec6bb9c89f30d70b89d6daf). Both are in the raw data.

## How it works

- `scripts/scan.py` reads public APIs only (Rayls testnet Blockscout API, public Ethereum JSON-RPC endpoints, Oasis Nexus). It holds no keys and signs nothing. Each Zama log count was also asked of a second public endpoint (0 mismatches).
- `scripts/check.py` verifies the SHA-256 of every raw file against `results/manifest.json`, then re-derives every number. The workflow also runs a tamper test: one deleted Zama event must make the check fail.
- To re-run: fork the repo and start the `scan` workflow, or run `python3 scripts/scan.py results && python3 scripts/check.py results`.

## Scope

- Windows were fixed in PLAN.md before the run. Sapphire uses the latest 2,000 transactions at run time, so a re-run reads a newer window.
- Enygma Public is a testnet pilot. Shield and unshield are public by design; the Rayls architecture docs say sender, recipient and amount are "shielded from the public, but not from the auditor".
- My own sends used one pair of testnet accounts.
- Prividium, Paladin and Inco are not part of the scan.

## Sources

- Rayls architecture: https://docs.rayls.com/docs/rayls-high-level-architecture?utm_source=github&utm_medium=community&utm_campaign=the_rail&utm_content=smolderar
- Oasis Sapphire vs Ethereum: https://docs.oasis.io/build/sapphire/ethereum
- Zama ERC-7984: https://www.zama.org/post/erc-7984-the-confidential-token-standard-explained
- Zama mainnet addresses: https://docs.zama.org/protocol/protocol-apps/addresses/mainnet/ethereum
