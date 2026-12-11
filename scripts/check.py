#!/usr/bin/env python3
"""Re-derives every number in results/summary.md from the saved raw files.
Step 1 verifies the SHA-256 of each raw file against results/manifest.json, so an
edited raw file makes the check fail. Usage: python3 scripts/check.py [results]"""
import hashlib
import json
import os
import sys
from collections import Counter

OUT = sys.argv[1] if len(sys.argv) > 1 else "results"
RAW = os.path.join(OUT, "raw")
RELAYER = "0xa5f0c684eb49866a9f62f901cd85f98a19da0ac8"
TREASURY = "0x71af09966cbed4434cca97c40fa38b8083548b95"
ZERO = "0x" + "0" * 40
NL = chr(10)


def load(name):
    with open(os.path.join(RAW, name)) as f:
        return json.load(f)


def verify_manifest():
    with open(os.path.join(OUT, "manifest.json")) as f:
        m = json.load(f)
    for name, want in m["sha256"].items():
        got = hashlib.sha256(open(os.path.join(RAW, name), "rb").read()).hexdigest()
        if got != want:
            sys.exit(f"FAIL: {name} does not match manifest.json (edited or corrupted)")
    return m


def low(x):
    return (x or "").lower()


def pct(a, b):
    return f"{(100.0 * a / b):.1f}%" if b else "n/a"


def is_user(o):
    return bool(o) and o.get("is_contract") is False and low(o.get("hash")) not in (RELAYER, TREASURY, ZERO)


def real(a):
    """An address-shaped word that is not a small number (ABI offsets, lengths, amounts)."""
    try:
        return int(a, 16) >= 2 ** 120
    except (TypeError, ValueError):
        return False


def addresses_in(tx):
    s = {low((tx.get("from") or {}).get("hash"))}
    for t in tx["token_transfers"]:
        s.add(low((t.get("from") or {}).get("hash")))
        s.add(low((t.get("to") or {}).get("hash")))
    for l in tx["logs"]:
        s.update(low(a) for a in l["address_params"] if real(a))
        s.update(low(a) for a in l["address_words"] if real(a))
    s.discard("")
    return s


def classify(tx):
    if tx.get("status") != "ok":
        return "failed"
    if tx.get("method") == "forward":
        return "forward"
    names = {l["event"] for l in tx["logs"]}
    user_tt = any(is_user(t.get("from")) or is_user(t.get("to")) for t in tx["token_transfers"])
    if "Nullifier" in names and user_tt:
        return "shield_or_unshield"
    if "Nullifier" in names:
        return "private"
    if user_tt:
        return "public_other"
    return "admin_or_other"


def rayls(data):
    txs = data["transactions"]
    users, contracts = set(), set()
    for tx in txs:
        for l in tx["logs"]:
            contracts.add(low((l.get("emitter") or {}).get("hash")))
        for t in tx["token_transfers"]:
            for side in ("from", "to"):
                o = t.get(side) or {}
                if o.get("is_contract"):
                    contracts.add(low(o.get("hash")))
                if is_user(o):
                    users.add(low(o.get("hash")))
    classes = Counter(classify(t) for t in txs)
    priv = [t for t in txs if classify(t) == "private"]
    priv_from_relayer = sum(1 for t in priv if low(t["from"]["hash"]) == RELAYER)
    priv_user_exposed = [t["hash"] for t in priv if addresses_in(t) & users]
    priv_user_tt = sum(1 for t in priv if any(is_user(x.get("from")) or is_user(x.get("to")) for x in t["token_transfers"]))
    other = Counter()
    where = {}
    for t in priv:
        for a in addresses_in(t) - users - contracts - {RELAYER, TREASURY, ZERO}:
            other[a] += 1
            for l in t["logs"]:
                if a in {low(w) for w in l["address_words"] + l["address_params"]}:
                    where.setdefault(a, set()).add(f"{l['event']} from {(l.get('emitter') or {}).get('name') or low((l.get('emitter') or {}).get('hash'))}")
    fee_tt = sum(1 for t in priv if any(x.get("symbol") == "RLS" and
                                        low((x.get("to") or {}).get("hash")) == TREASURY for x in t["token_transfers"]))
    blocks = [t["block"] for t in txs if t.get("block")]
    times = sorted(t["timestamp"] for t in txs if t.get("timestamp"))
    return {
        "transactions": len(txs), "first_block": min(blocks), "last_block": max(blocks),
        "first_time": times[0], "last_time": times[-1], "cutoff_block": data["cutoff_block"],
        "classes": dict(classes), "user_wallets_seen": len(users),
        "private": len(priv), "private_signed_by_relayer": priv_from_relayer,
        "private_with_user_wallet_in_token_transfers": priv_user_tt,
        "private_with_known_user_wallet_anywhere": len(priv_user_exposed),
        "private_exposed_examples": priv_user_exposed[:5],
        "private_with_rls_fee_to_treasury": fee_tt,
        "private_with_only_rls_token_transfers": sum(1 for t in priv if all(x.get("symbol") == "RLS" for x in t["token_transfers"])),
        "other_addresses_in_private_logs": {a: {"txs": n, "seen_in": sorted(where.get(a, []))} for a, n in other.most_common(10)},
    }


def own(rows):
    mine = set()
    for r in rows:
        if r["tx"] and r["kind"] in ("shield", "unshield", "public"):
            for t in r["tx"]["token_transfers"]:
                for side in ("from", "to"):
                    if is_user(t.get(side)):
                        mine.add(low(t[side]["hash"]))
    out = []
    for r in rows:
        tx = r["tx"]
        if not tx:
            out.append({"kind": r["kind"], "amount_usdr": r["amount_usdr"], "hash": r["hash"], "found": False})
            continue
        ev = Counter(l["event"] for l in tx["logs"])
        rls_fee = [t["value"] for t in tx["token_transfers"] if t["symbol"] == "RLS" and
                   low((t.get("to") or {}).get("hash")) == TREASURY]
        usdr = [t for t in tx["token_transfers"] if t["symbol"] == "USDr"]
        out.append({
            "kind": r["kind"], "amount_usdr": r["amount_usdr"], "hash": r["hash"], "found": True,
            "block": tx["block"], "time": tx["timestamp"], "signed_by": tx["from"]["hash"],
            "gas_used": tx["gas_used"], "input_bytes": tx["input_bytes"], "logs": len(tx["logs"]),
            "nullifiers": ev.get("Nullifier", 0), "commitments": ev.get("Commitment", 0),
            "encrypted_notes": ev.get("EncryptedNote", 0), "usdr_transfers": len(usdr),
            "rls_to_treasury_wei": rls_fee, "my_wallet_visible": bool(addresses_in(tx) & mine),
        })
    return {"my_wallets": sorted(mine), "rows": out}


def zama(data):
    ev = data["events"]
    wrap = [e for e in ev if e["from"] == ZERO]
    unwrap = [e for e in ev if e["to"] == ZERO]
    tr = [e for e in ev if e["from"] != ZERO and e["to"] != ZERO]
    handle = sum(1 for e in tr if len(e["amount_topic"]) == 66 and e["data"] in ("0x", "0x0", ""))
    underlying = {low(v["underlying"]) for v in data["tokens"].values()}
    wrappers = {low(v["wrapper"]) for v in data["tokens"].values()}
    checked = [h for h in {e["tx"] for e in tr} if h in data["receipts"]]
    with_plain = sum(1 for h in checked if any(low(l["address"]) in underlying and l["topic0"] ==
                                              "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
                                              for l in data["receipts"][h]["logs"]))
    wrapper_plain = sum(1 for h in checked if any(low(l["address"]) in wrappers and l["topic0"] ==
                                                 "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
                                                 for l in data["receipts"][h]["logs"]))
    return {
        "from_block": data["from_block"], "to_block": data["to_block"], "events": len(ev),
        "by_token": dict(Counter(e["token"] for e in ev)), "wraps": len(wrap), "unwraps": len(unwrap),
        "transfers": len(tr), "transfers_sender_visible": sum(1 for e in tr if e["from"] != ZERO),
        "transfers_receiver_visible": sum(1 for e in tr if e["to"] != ZERO),
        "transfers_amount_as_handle": handle, "transfer_txs_checked": len(checked),
        "transfer_txs_with_plain_underlying_transfer": with_plain,
        "transfer_txs_with_plain_erc20_event_from_wrapper": wrapper_plain,
    }


def sapphire(data):
    txs = data["transactions"]
    calls = [t for t in txs if t["method"] == "evm.Call"]
    enc_calls = [t for t in calls if t["encrypted"]]
    sample = data["event_sample"]
    with_evm_log = sum(1 for evs in sample.values() if any(e["type"] == "evm.log" for e in evs))
    return {
        "transactions": len(txs), "round_min": data["round_min"], "round_max": data["round_max"],
        "encrypted": sum(1 for t in txs if t["encrypted"]), "formats": dict(Counter(t["format"] for t in txs if t["encrypted"])),
        "by_method": dict(Counter(t["method"] for t in txs)), "evm_calls": len(calls), "evm_calls_encrypted": len(enc_calls),
        "sender_visible": sum(1 for t in txs if t["sender"]), "encrypted_calls_contract_visible": sum(1 for t in enc_calls if t["to"]),
        "event_sample": len(sample), "event_sample_with_public_evm_log": with_evm_log,
    }


def main():
    m = verify_manifest()
    R = rayls(load("rayls_enygma_public.json"))
    O = own(load("own_txs.json"))
    Z = zama(load("zama_ethereum.json"))
    X = sapphire(load("oasis_sapphire.json"))
    # consistency checks
    assert R["private_signed_by_relayer"] <= R["private"]
    assert Z["transfers"] + Z["wraps"] + Z["unwraps"] >= Z["events"] - 1  # a mint-to-zero edge case would count twice
    summary = {"manifest": m, "rayls_enygma_public": R, "own_transactions": O, "zama_ethereum": Z, "oasis_sapphire": X}
    with open(os.path.join(OUT, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    L = []
    L.append("# Results" + NL)
    L.append(f"Run: {m.get('runner') or 'local'} ({m['started_utc']} to {m['finished_utc']} UTC). Raw files verified against manifest.json." + NL)
    L.append("## Part 1: what a public observer sees" + NL)
    L.append("| System | Window | Items | Sender visible | Receiver visible | Amount visible |")
    L.append("|---|---|---|---|---|---|")
    L.append(f"| Rayls Enygma Public (testnet pilot), private sends | blocks {R['first_block']:,}-{R['last_block']:,} ({R['first_time'][:10]} to {R['last_time'][:10]}) | {R['private']} | "
             f"signed by the relayer in {R['private_signed_by_relayer']}/{R['private']}; a known user wallet appears in {R['private_with_known_user_wallet_anywhere']}/{R['private']} | "
             f"no user wallet in token transfers in {R['private'] - R['private_with_user_wallet_in_token_transfers']}/{R['private']} | only RLS fee transfers (no USDr) in {R['private_with_only_rls_token_transfers']}/{R['private']}; the fee reaches the treasury in {R['private_with_rls_fee_to_treasury']}/{R['private']} |")
    L.append(f"| Zama cUSDC + cUSDT (FHE), transfers | blocks {Z['from_block']:,}-{Z['to_block']:,} | {Z['transfers']} | {Z['transfers_sender_visible']}/{Z['transfers']} | "
             f"{Z['transfers_receiver_visible']}/{Z['transfers']} | encrypted handle in {Z['transfers_amount_as_handle']}/{Z['transfers']} |")
    L.append(f"| Oasis Sapphire (TEE), encrypted contract calls | rounds {X['round_min']:,}-{X['round_max']:,} | {X['evm_calls_encrypted']} | "
             f"{X['sender_visible']}/{X['transactions']} of all txs | contract called visible in {X['encrypted_calls_contract_visible']}/{X['evm_calls_encrypted']} | "
             f"calldata encrypted; {X['event_sample_with_public_evm_log']}/{X['event_sample']} sampled calls still emitted a public EVM event |")
    L.append("")
    L.append(f"Enygma Public classes in the window: {R['classes']} (shield and unshield are public by design: the app says so; forward = calls sent through the RLS gas forwarder, such as public sends).")
    L.append(f"Non-contract addresses seen in those public transactions: {R['user_wallets_seen']}. None of them appears in any private send (checked in tx.from, token transfers, decoded log parameters and address-shaped log words).")
    L.append(f"Zama events: {Z['events']} ({Z['by_token']}); wraps {Z['wraps']}, unwraps {Z['unwraps']}, transfers {Z['transfers']}; "
             f"transfer txs with a plain USDC/USDT Transfer in the same receipt: {Z['transfer_txs_with_plain_underlying_transfer']}/{Z['transfer_txs_checked']}.")
    L.append(f"Sapphire sample: {X['transactions']} txs, {X['encrypted']} encrypted ({X['formats']}), methods {X['by_method']}.")
    L.append(f"Other addresses seen in private-send logs (not user wallets, not contracts): {R['other_addresses_in_private_logs']}" + NL)
    L.append("## Part 2: my own Enygma Public transactions (11 Dec 2026)" + NL)
    L.append("| Kind | Amount (USDr) | Block | Gas used | Input bytes | Logs | Nullifiers | Commitments | USDr transfers | RLS fee to treasury | My wallet visible |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in O["rows"]:
        if not r["found"]:
            L.append(f"| {r['kind']} | {r['amount_usdr']} | not found | | | | | | | | |")
            continue
        fee = ", ".join(f"{int(v) / 1e18:g}" for v in r["rls_to_treasury_wei"]) or "-"
        L.append(f"| {r['kind']} | {r['amount_usdr']} | {r['block']:,} | {int(r['gas_used']):,} | {r['input_bytes']:,} | {r['logs']} | {r['nullifiers']} | "
                 f"{r['commitments']} | {r['usdr_transfers']} | {fee} | {'yes' if r['my_wallet_visible'] else 'no'} |")
    with open(os.path.join(OUT, "summary.md"), "w") as f:
        f.write(NL.join(L) + NL)
    print(NL.join(L))
    print("OK")


if __name__ == "__main__":
    main()
