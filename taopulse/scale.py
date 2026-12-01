"""Pure-Python Substrate SCALE Decoder for Bittensor Subtensor 4.0 dTAO RPCs.

Decodes `subnetInfo_getDynamicInfo` (Option<DynamicInfo>) and
`subnetInfo_getAllDynamicInfo` (Vec<Option<DynamicInfo>>) directly from raw
JSON-RPC byte arrays without requiring PyTorch, Rust wheels, or heavy SDKs.
"""

from __future__ import annotations

from typing import Any

RAO_PER_TAO = 1_000_000_000.0


def read_compact(buf: bytes, off: int) -> tuple[int, int]:
    """Decode a Substrate SCALE Compact<u64/u128> integer."""
    if off >= len(buf):
        raise ValueError(f"SCALE buffer underflow at offset {off}")
    mode = buf[off] & 0b11
    if mode == 0:
        return buf[off] >> 2, off + 1
    if mode == 1:
        return int.from_bytes(buf[off : off + 2], "little") >> 2, off + 2
    if mode == 2:
        return int.from_bytes(buf[off : off + 4], "little") >> 2, off + 4
    n = (buf[off] >> 2) + 4
    return int.from_bytes(buf[off + 1 : off + 1 + n], "little"), off + 1 + n


def read_vec_compact_u16_str(buf: bytes, off: int) -> tuple[str, int]:
    """Decode Bittensor's Vec<Compact<u16>> UTF-8 byte-vector string format."""
    length, off = read_compact(buf, off)
    vals = []
    for _ in range(length):
        v, off = read_compact(buf, off)
        vals.append(v & 0xFF)
    return bytes(vals).decode("utf-8", errors="replace"), off


def read_vec_u8_str(buf: bytes, off: int) -> tuple[str, int]:
    """Decode standard SCALE Vec<u8> string."""
    length, off = read_compact(buf, off)
    raw = buf[off : off + length]
    return raw.decode("utf-8", errors="replace"), off + length


def decode_dynamic_info_at(buf: bytes, off: int = 0) -> tuple[dict[str, Any] | None, int]:
    """Decode a single SCALE Option<DynamicInfo> starting at `off`."""
    if off >= len(buf):
        return None, off
    is_some = buf[off]
    off += 1
    if is_some == 0:
        return None, off

    netuid, off = read_compact(buf, off)
    owner_hotkey_hex = "0x" + buf[off : off + 32].hex()
    off += 32
    owner_coldkey_hex = "0x" + buf[off : off + 32].hex()
    off += 32

    subnet_name, off = read_vec_compact_u16_str(buf, off)
    token_symbol, off = read_vec_compact_u16_str(buf, off)

    tempo, off = read_compact(buf, off)
    last_step, off = read_compact(buf, off)
    blocks_since_last_step, off = read_compact(buf, off)
    emission, off = read_compact(buf, off)
    alpha_in, off = read_compact(buf, off)
    alpha_out, off = read_compact(buf, off)
    tao_in, off = read_compact(buf, off)
    alpha_out_emission, off = read_compact(buf, off)
    alpha_in_emission, off = read_compact(buf, off)
    tao_in_emission, off = read_compact(buf, off)
    pending_alpha_emission, off = read_compact(buf, off)
    pending_root_emission, off = read_compact(buf, off)
    subnet_volume, off = read_compact(buf, off)
    network_registered_at, off = read_compact(buf, off)

    # Best-effort extraction of trailing SubnetIdentityV3 fields (name/github/url)
    identity: dict[str, str] = {}
    tail_str = buf[off:].decode("utf-8", errors="ignore")
    for key, marker in (("github", "https://github.com/"), ("website", "https://"), ("discord", "discord.gg/")):
        idx = tail_str.find(marker)
        if idx != -1:
            end = idx
            while end < len(tail_str) and 33 <= ord(tail_str[end]) <= 126 and tail_str[end] not in ('"', "'", "<", ">"):
                end += 1
            cand = tail_str[idx:end]
            if len(cand) > len(marker) + 2:
                identity[key] = cand

    tao_in_tao = tao_in / RAO_PER_TAO
    alpha_in_tok = alpha_in / RAO_PER_TAO
    alpha_out_tok = alpha_out / RAO_PER_TAO
    spot_price = (tao_in_tao / alpha_in_tok) if alpha_in_tok > 0 else 0.0
    blocks_to_epoch = max(0, tempo - blocks_since_last_step) if tempo > 0 else 0

    return {
        "netuid": netuid,
        "name": subnet_name or f"Subnet {netuid}",
        "symbol": token_symbol or "α",
        "owner_hotkey_hex": owner_hotkey_hex,
        "owner_coldkey_hex": owner_coldkey_hex,
        "tempo": tempo,
        "last_step": last_step,
        "blocks_since_last_step": blocks_since_last_step,
        "blocks_to_next_epoch": blocks_to_epoch,
        "emission_tao": round(emission / RAO_PER_TAO, 6),
        "tao_in_tao": round(tao_in_tao, 4),
        "alpha_in": round(alpha_in_tok, 4),
        "alpha_out": round(alpha_out_tok, 4),
        "alpha_price_tao": round(spot_price, 6),
        "market_cap_tao": round((alpha_in_tok + alpha_out_tok) * spot_price, 2),
        "tao_in_emission": round(tao_in_emission / RAO_PER_TAO, 6),
        "alpha_out_emission": round(alpha_out_emission / RAO_PER_TAO, 6),
        "subnet_volume_tao": round(subnet_volume / RAO_PER_TAO, 2),
        "registered_at_block": network_registered_at,
        "identity": identity,
    }, len(buf)


def compute_dtao_amm_slippage(tao_in: float, alpha_in: float, trade_tao: float) -> dict[str, float]:
    """Compute constant-product (x * y = k) dTAO AMM buy output and price impact %."""
    if tao_in <= 0 or alpha_in <= 0 or trade_tao <= 0:
        return {"alpha_received": 0.0, "effective_price_tao": 0.0, "spot_price_tao": 0.0, "slippage_pct": 0.0}
    spot = tao_in / alpha_in
    k = tao_in * alpha_in
    new_tao = tao_in + trade_tao
    new_alpha = k / new_tao
    alpha_out = alpha_in - new_alpha
    eff_price = trade_tao / alpha_out if alpha_out > 0 else 0.0
    slippage_pct = ((eff_price - spot) / spot) * 100.0 if spot > 0 else 0.0
    return {
        "trade_tao": round(trade_tao, 4),
        "alpha_received": round(alpha_out, 4),
        "spot_price_tao": round(spot, 6),
        "effective_price_tao": round(eff_price, 6),
        "slippage_pct": round(slippage_pct, 4),
    }
