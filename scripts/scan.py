#!/usr/bin/env python3
"""Read-only scan: what a public observer can see in confidential transfers on
Rayls Enygma Public (testnet pilot), Zama confidential tokens (Ethereum) and
Oasis Sapphire. Saves raw responses (trimmed) to results/raw/. No keys, no signing.
The numbers are derived from these files by scripts/check.py."""
import hashlib
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone

import requests

OUT = sys.argv[1] if len(sys.argv) > 1 else "results"
RAW = os.path.join(OUT, "raw")
os.makedirs(RAW, exist_ok=True)
S = requests.Session()
S.headers["User-Agent"] = "confidential-evm-observer-check (read-only)"

# ---------- fixed windows (see PLAN.md) ----------
RAYLS_API = "https://testnet-explorer.rayls.com/api/v2"
ENYGMA_RELAY = "0x57029f958917C80Db8cce0ab02d380fE9778B6c3"
RAYLS_CUTOFF_BLOCK = 28_050_000

ETH_RPCS = ["https://eth.blockscout.com/api/eth-rpc", "https://eth.drpc.org", "https://1rpc.io/eth",
            "https://eth.llamarpc.com", "https://rpc.mevblocker.io", "https://eth-mainnet.public.blastapi.io",
            "https://cloudflare-eth.com", "https://ethereum-rpc.publicnode.com"]
CONF_TRANSFER_TOPIC = "0x67500e8d0ed826d2194f514dd0d8124f35648ab6e3fb5e6ed867134cffe661e9"
ERC20_TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZAMA_TOKENS = {
    "cUSDC": {"wrapper": "0xe978F22157048E5DB8E5d07971376e86671672B2",
              "underlying": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"},
    "cUSDT": {"wrapper": "0xAe0207C757Aa2B4019Ad96edD0092ddc63EF0c50",
              "underlying": "0xdAC17F958D2ee523a2206206994597C13D831ec7"},
}
ETH_FROM_BLOCK, ETH_TO_BLOCK, ETH_STEP = 26_559_000, 26_609_000, 5_000
ETH_MAX_RECEIPTS = 1500

NEXUS = "https://nexus.oasis.io/v1/sapphire"
SAPPHIRE_TX_COUNT = 2000
SAPPHIRE_EVENT_SAMPLE = 200

# Part 2: my own testnet transactions on Enygma Public, 11 Dec 2026 (UTC)
OWN_TXS = [
    ("shield", "1.00", "0xb58d470f2f0b4dd66d58c2d36e1fdacac7621a63c6d8ec534a58a9a4fe216af2"),
    ("private", "0.12", "0x58a602cfe9375be1846b09c389087b15758781162584371164f8d170333f885d"),
    ("unshield", "0.07", "0xdfd7232f19aeb173ffe3dfa999f0b112a4e7fbcfc4406194ff8ba6af341d1790"),
    ("private", "0.01", "0x3d6eb5cb898ece5533229115e64c8a06635531c103d61c8e792a4361d9163795"),
    ("private", "1.00", "0xdd3434e4f51a3ed7d967e81e93203bb4d0712aa462754d925f880bd33c68d2ec"),
    ("private", "2.50", "0xd018a1d84fd56f6d93dd4bcfed3097f8970b6bd86a975188aa59432b6f226480"),
    ("private", "0.12", "0xc539981ae12e3db97c3f277b8bd1d8580b7fdc0682217b00cbd43642571d87ac"),
    ("public", "0.05", "0xb40cc27ed38f19e9ee5c9e460fa9be43a943b88457ce17c7f8752d6c1214161a"),
]


def log(*a):
    print(datetime.now(timezone.utc).strftime("%H:%M:%S"), *a, flush=True)


def get(url, params=None, tries=9):
    err = None
    for i in range(tries):
        try:
            r = S.get(url, params=params, timeout=60)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
            err = f"HTTP {r.status_code}: {r.text[:200]}"
        except (requests.RequestException, ValueError) as e:
            err = str(e)[:200]
        log(f"retry {i + 1}/{tries} {url} ({err})")
        time.sleep(3 + 5 * i)
    raise RuntimeError(f"GET failed: {url} {params} ({err})")


RPC_USED = Counter()
CROSS = []


def rpc(method, params, rounds=4):
    """Public Ethereum endpoints, tried in order; the one that answers moves to the front."""
    errs = []
    for i in range(rounds):
        for url in list(ETH_RPCS):
            try:
                r = S.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=90)
                j = r.json()
                if not isinstance(j, dict):
                    errs.append(f"{url}: HTTP {r.status_code} {str(j)[:120]}")
                    continue
                if j.get("result") is not None:
                    ETH_RPCS.remove(url)
                    ETH_RPCS.insert(0, url)
                    RPC_USED[url] += 1
                    return j["result"]
                errs.append(f"{url}: {str(j.get('error'))[:120]}")
            except (requests.RequestException, ValueError) as e:
                errs.append(f"{url}: {str(e)[:120]}")
        log(f"rpc round {i + 1}/{rounds} failed for {method}: {errs[-3:]}")
        time.sleep(5 + 10 * i)
    raise RuntimeError(f"RPC failed: {method} ({errs[-len(ETH_RPCS):]})")


def rpc_two(method, params):
    """Ask other public endpoints than the one just used; returns [(url, result)] (at most 2) for a cross-check."""
    got = []
    for url in list(ETH_RPCS)[1:]:
        try:
            r = S.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=90)
            j = r.json()
            if isinstance(j, dict) and isinstance(j.get("result"), list):
                got.append((url, j["result"]))
                if len(got) == 2:
                    break
        except (requests.RequestException, ValueError):
            pass
    return got


def pages(url, params=None, sleep=0.12):
    base = dict(params or {})
    q = dict(base)
    while True:
        j = get(url, q)
        if not j:
            return
        for it in j.get("items", []):
            yield it
        nxt = j.get("next_page_params")
        if not nxt:
            return
        q = dict(base)
        q.update({k: v for k, v in nxt.items() if v is not None})
        time.sleep(sleep)


def addr(o):
    if not o:
        return None
    return {"hash": o.get("hash"), "is_contract": o.get("is_contract"), "name": o.get("name")}


def address_words(hexstr):
    """32-byte words that have the shape of an address (12 zero bytes, then 20 non-zero bytes)."""
    h = (hexstr or "0x")[2:]
    out = []
    for i in range(0, len(h) - len(h) % 64, 64):
        w = h[i:i + 64]
        if w[:24] == "0" * 24 and w[24:] != "0" * 40:
            out.append("0x" + w[24:])
    return out


def trim_log(l):
    dec = l.get("decoded") or {}
    params = dec.get("parameters") or []
    topics = [t for t in (l.get("topics") or []) if t]
    words = []
    for t in topics[1:]:
        words += address_words(t)
    words += address_words(l.get("data"))
    return {
        "emitter": addr(l.get("address")),
        "event": (dec.get("method_call") or "").split("(")[0] or None,
        "topic0": topics[0] if topics else None,
        "address_params": [p.get("value") for p in params if p.get("type") == "address"],
        "address_words": words,
        "data_bytes": (len(l.get("data") or "0x") - 2) // 2,
        "index": l.get("index"),
    }


def trim_tt(t):
    total = t.get("total") or {}
    tok = t.get("token") or {}
    return {
        "from": addr(t.get("from")), "to": addr(t.get("to")),
        "token": tok.get("address_hash") or tok.get("address"), "symbol": tok.get("symbol"),
        "value": total.get("value"), "decimals": total.get("decimals") or tok.get("decimals"),
    }


def rayls_tx(h):
    tx = get(f"{RAYLS_API}/transactions/{h}")
    if tx is None:
        return None
    logs = [trim_log(l) for l in pages(f"{RAYLS_API}/transactions/{h}/logs")]
    tts = [trim_tt(t) for t in pages(f"{RAYLS_API}/transactions/{h}/token-transfers")]
    return {
        "hash": tx.get("hash"), "block": tx.get("block_number") or tx.get("block"),
        "timestamp": tx.get("timestamp"), "from": addr(tx.get("from")), "to": addr(tx.get("to")),
        "method": tx.get("method"), "status": tx.get("status"),
        "gas_used": tx.get("gas_used"), "gas_limit": tx.get("gas_limit"),
        "input_bytes": (len(tx.get("raw_input") or "0x") - 2) // 2,
        "logs": logs, "token_transfers": tts,
    }


def scan_rayls():
    log("Rayls: listing EnygmaRelay transactions")
    hashes = []
    for it in pages(f"{RAYLS_API}/addresses/{ENYGMA_RELAY}/transactions", {"filter": "to"}):
        b = it.get("block_number") or it.get("block")
        if b is not None and b <= RAYLS_CUTOFF_BLOCK:
            hashes.append(it["hash"])
    hashes = sorted(set(hashes))
    log(f"Rayls: {len(hashes)} transactions up to block {RAYLS_CUTOFF_BLOCK}")
    txs = []
    for i, h in enumerate(hashes):
        t = rayls_tx(h)
        if t:
            txs.append(t)
        if i % 50 == 0:
            log(f"Rayls: {i}/{len(hashes)}")
        time.sleep(0.1)
    return {"relay": ENYGMA_RELAY, "cutoff_block": RAYLS_CUTOFF_BLOCK, "transactions": txs}


def scan_own():
    out = []
    for kind, amount, h in OWN_TXS:
        t = rayls_tx(h)
        out.append({"kind": kind, "amount_usdr": amount, "hash": h, "tx": t})
        time.sleep(0.2)
    return out


def scan_zama():
    for _ in range(60):  # the window is fixed in PLAN.md; wait until it is final (12 blocks past its end)
        head = int(rpc("eth_blockNumber", []), 16)
        if head >= ETH_TO_BLOCK + 12:
            break
        log(f"Zama: head {head}, waiting for block {ETH_TO_BLOCK + 12}")
        time.sleep(60)
    log("Zama: eth_getLogs")
    events = []
    for name, tk in ZAMA_TOKENS.items():
        b = ETH_FROM_BLOCK
        while b <= ETH_TO_BLOCK:
            e = min(b + ETH_STEP - 1, ETH_TO_BLOCK)
            q = [{"address": tk["wrapper"], "topics": [CONF_TRANSFER_TOPIC], "fromBlock": hex(b), "toBlock": hex(e)}]
            res = rpc("eth_getLogs", q)
            second = [(u, len(x)) for u, x in rpc_two("eth_getLogs", q)]
            CROSS.append({"token": name, "from": b, "to": e, "used": len(res), "second_opinion": second})
            if any(n != len(res) for _, n in second):
                log(f"Zama: count mismatch {name} {b}-{e}: {len(res)} vs {second}")
            for l in res:
                t = l["topics"]
                events.append({"token": name, "tx": l["transactionHash"], "block": int(l["blockNumber"], 16),
                               "log_index": int(l["logIndex"], 16), "from": "0x" + t[1][26:],
                               "to": "0x" + t[2][26:], "amount_topic": t[3], "data": l["data"]})
            b = e + 1
            time.sleep(0.2)
    log(f"Zama: {len(events)} ConfidentialTransfer events")
    zero = "0x" + "0" * 40
    tx_hashes = sorted({ev["tx"] for ev in events if ev["from"] != zero and ev["to"] != zero})
    receipts = {}
    for i, h in enumerate(tx_hashes[:ETH_MAX_RECEIPTS]):
        r = rpc("eth_getTransactionReceipt", [h])
        receipts[h] = {"from": r.get("from"), "to": r.get("to"), "status": r.get("status"),
                       "logs": [{"address": l["address"], "topic0": (l["topics"] or [None])[0]} for l in r["logs"]]}
        if i % 100 == 0:
            log(f"Zama receipts: {i}/{len(tx_hashes)}")
        time.sleep(0.1)
    return {"rpc_used": dict(RPC_USED), "log_count_cross_check": CROSS, "from_block": ETH_FROM_BLOCK, "to_block": ETH_TO_BLOCK, "tokens": ZAMA_TOKENS,
            "events": events, "receipts": receipts, "receipts_capped_at": ETH_MAX_RECEIPTS}


def scan_sapphire():
    log("Sapphire: Nexus transactions")
    txs = []
    off = 0
    while len(txs) < SAPPHIRE_TX_COUNT:
        j = get(f"{NEXUS}/transactions", {"limit": 1000, "offset": off})
        items = (j or {}).get("transactions") or []
        if not items:
            break
        for t in items:
            env = t.get("encryption_envelope") or {}
            txs.append({"hash": t.get("hash"), "eth_hash": t.get("eth_hash"), "round": t.get("round"),
                        "timestamp": t.get("timestamp"), "method": t.get("method"),
                        "sender": t.get("sender_0_eth") or t.get("sender_0"), "to": t.get("to_eth") or t.get("to"),
                        "encrypted": bool(t.get("encryption_envelope")), "format": env.get("format"),
                        "success": t.get("success")})
        off += 1000
        time.sleep(0.5)
    txs = txs[:SAPPHIRE_TX_COUNT]
    sample = [t for t in txs if t["encrypted"] and t["method"] == "evm.Call"][:SAPPHIRE_EVENT_SAMPLE]
    events = {}
    for t in sample:
        j = get(f"{NEXUS}/events", {"tx_hash": t["hash"], "limit": 100})
        evs = (j or {}).get("events") or []
        events[t["hash"]] = [{"type": e.get("type"), "has_body": bool(e.get("body"))} for e in evs]
        time.sleep(0.15)
    rounds = [t["round"] for t in txs if t["round"] is not None]
    return {"api": NEXUS, "round_min": min(rounds) if rounds else None, "round_max": max(rounds) if rounds else None,
            "transactions": txs, "event_sample": events}


def dump(name, obj):
    p = os.path.join(RAW, name)
    with open(p, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
    return p


def main():
    import traceback
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    files, errors = {}, {}
    for name, fn in (("own_txs.json", scan_own), ("oasis_sapphire.json", scan_sapphire),
                     ("rayls_enygma_public.json", scan_rayls), ("zama_ethereum.json", scan_zama)):
        try:
            files[name] = dump(name, fn())
        except Exception:
            errors[name] = traceback.format_exc()[-1500:]
            log(f"ERROR in {name}:", errors[name])
    manifest = {"started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "runner": os.environ.get("GITHUB_RUN_ID") and
                f"https://github.com/{os.environ.get('GITHUB_REPOSITORY')}/actions/runs/{os.environ.get('GITHUB_RUN_ID')}",
                "sha256": {k: hashlib.sha256(open(p, "rb").read()).hexdigest() for k, p in files.items()},
                "errors": errors}
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    log("done" if not errors else f"finished with errors in {sorted(errors)}")
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
