"""Zero-dependency HTTP Host Server & Live Subtensor RPC Proxy for TaoPulse."""

from __future__ import annotations

import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import __version__
from .bench import benchmark_simulated_miners
from .rpc_client import fetch_subnets_batch, probe_network
from .scale import compute_dtao_amm_slippage
from .yuma_sim import run_weight_copying_stress_test


def _docs_dir() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs"))


class TaoPulseHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=_docs_dir(), **kwargs)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(body.decode("utf-8", errors="replace"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        if parsed.path == "/api/health":
            self._send_json(200, {"status": "ok", "service": "taopulse", "version": __version__})
            return
        if parsed.path == "/api/probe":
            net = qs.get("network", ["finney"])[0]
            try:
                self._send_json(200, probe_network(net))
            except Exception as exc:
                self._send_json(502, {"error": str(exc)})
            return
        if parsed.path == "/api/subnets":
            net = qs.get("network", ["finney"])[0]
            raw_ids = qs.get("netuids", ["1,3,4,8,9,13,18,19,34,51,56,64"])[0]
            ids = [int(x) for x in raw_ids.split(",") if x.strip().isdigit()]
            try:
                self._send_json(200, {"network": net, "subnets": fetch_subnets_batch(net, ids)})
            except Exception as exc:
                self._send_json(502, {"error": str(exc)})
            return
        super().do_GET()

    def do_POST(self) -> None:
        try:
            data = self._read_json()
        except Exception as exc:
            self._send_json(400, {"error": str(exc)})
            return

        if self.path == "/api/simulate-yuma":
            res = run_weight_copying_stress_test(
                num_miners=int(data.get("num_miners", 8)),
                copier_stake_pct=float(data.get("copier_stake_pct", 25.0)),
                commit_reveal_delay=int(data.get("commit_reveal_delay", 2)),
                liquid_alpha=bool(data.get("liquid_alpha", True)),
                kappa=float(data.get("kappa", 0.5)),
                epochs=int(data.get("epochs", 12)),
            )
            self._send_json(200, res)
            return

        if self.path == "/api/slippage":
            res = compute_dtao_amm_slippage(
                tao_in=float(data.get("tao_in", 20000.0)),
                alpha_in=float(data.get("alpha_in", 3900000.0)),
                trade_tao=float(data.get("trade_tao", 100.0)),
            )
            self._send_json(200, res)
            return

        if self.path == "/api/bench":
            res = benchmark_simulated_miners(
                num_requests=int(data.get("num_requests", 40)),
                timeout_ms=float(data.get("timeout_ms", 450.0)),
            )
            self._send_json(200, res)
            return

        self._send_json(404, {"error": "Unknown API endpoint"})

    def log_message(self, format: str, *args: Any) -> None:
        return


def create_server(host: str = "127.0.0.1", port: int = 8095) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), TaoPulseHandler)


def run_server(host: str = "127.0.0.1", port: int = 8095) -> None:
    srv = create_server(host=host, port=port)
    print(f"TaoPulse Developer Workbench listening on http://{host}:{port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
