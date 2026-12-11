# Plan: what does a public observer see in a confidential transfer on three EVM systems?

Written 11 Dec 2026 (UTC), before the scan below was run. Question this supports:
"Which EVM chains offer confidential transactions for institutions?"

## What is compared
| System | Chain | Data source (read-only) |
|---|---|---|
| Rayls Enygma Public (testnet pilot) | Rayls Public Chain testnet | Blockscout API, testnet-explorer.rayls.com |
| Zama confidential tokens cUSDC and cUSDT (FHE) | Ethereum mainnet | public JSON-RPC (eth_getLogs, receipts) |
| Oasis Sapphire (TEE) | Sapphire mainnet | Oasis Nexus API |

## Part 1: scale scan (fixed windows, every item in the window)
1. Enygma Public: every transaction sent to the EnygmaRelay contract 0x57029f958917C80Db8cce0ab02d380fE9778B6c3 up to block 28,050,000. For each one: who signed it (tx.from), its token transfers and its event logs. Each transaction is put in one class:
   - shield: no nullifier, a user wallet sends tokens into a vault
   - unshield: a nullifier, a vault pays tokens out to a user wallet
   - private: a nullifier and no user wallet in any token transfer
   - forward: the gas-forwarder path used by public sends
   For the private class, count how often a user wallet address shows up anywhere in public data (tx.from, token transfers, decoded event parameters).
2. Zama: every ConfidentialTransfer event (topic 0x67500e8d...661e9) emitted by cUSDC 0xe978F22157048E5DB8E5d07971376e86671672B2 and cUSDT 0xAe0207C757Aa2B4019Ad96edD0092ddc63EF0c50 in blocks 26,559,000 to 26,609,000. Classify wrap (from = 0x0), unwrap (to = 0x0) and transfer. For transfers: is the sender visible, is the receiver visible, is the amount a plain number or an encrypted handle, and does the receipt also carry a plain ERC-20 Transfer of the underlying token.
3. Sapphire: the latest 2,000 transactions from the Nexus API at run time (the round range is saved). Share sent with an encryption envelope; share where the sender and the called contract are visible; for up to 200 encrypted calls, whether they still emitted a public EVM event.

## Part 2: controlled amount test (my own testnet transactions, 11 Dec 2026)
Four private sends from @smolderar to @smolderar2 on Enygma Public with very different amounts (0.01, 1.00, 2.50 and 0.12 USDr, the last one repeating an earlier amount as a control), plus my shield, unshield and one public send as references. For each: gas used, calldata size, number of logs, the RLS fee transfer. Hypothesis: no public field follows the amount.

## Rules
- Read-only scans. No keys, no signing, nothing sent by the scripts.
- The windows above are fixed before the run. Raw responses are saved; scripts/check.py re-derives every number from the saved files.
- Anything that looks like a real problem is reported privately to the Rayls team first and is not published here.
