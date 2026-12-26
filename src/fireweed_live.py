#!/usr/bin/env python3
"""Live fireweed-mcp adjudication demo over stdio JSON-RPC (no mock, no private imports).

Demonstrates:
  1. remember() ADMITTING a grounded claim from EUvsDisinfo evidence.
  2. remember() REFUSING an over-claimed sentence (asserts_more_than_evidence).
  3. forget() issuing a signed erasure certificate for a bystander account.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "data" / "processed" / "verification" / "fireweed_live_demo.json"


def send_rpc(proc: subprocess.Popen[str], req_id: int, method: str, params: dict | None = None) -> dict:
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        payload["params"] = params
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()
    while True:
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError("fireweed-mcp closed stdout unexpectedly")
        msg = json.loads(line)
        if msg.get("id") == req_id:
            return msg


def call_tool(proc: subprocess.Popen[str], req_id: int, name: str, arguments: dict) -> str:
    resp = send_rpc(proc, req_id, "tools/call", {"name": name, "arguments": arguments})
    if "error" in resp:
        return json.dumps(resp["error"])
    content = resp.get("result", {}).get("content", [])
    return "\n".join(c.get("text", "") for c in content if c.get("type") == "text")


def main() -> None:
    cmd = ["fireweed-mcp"] if shutil.which("fireweed-mcp") else ["uvx", "fireweed-mcp"]
    if not shutil.which(cmd[0]):
        raise SystemExit(
            "Install `fireweed-mcp` (`pip install fireweed-mcp`) or `uv` (`uvx fireweed-mcp`) to run live adjudication."
        )

    store_dir = tempfile.mkdtemp(prefix="fireweed_io_demo_")
    env = os.environ.copy()
    env["FIREWEED_MCP_STORE"] = store_dir

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        send_rpc(
            proc,
            1,
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "io-investigations", "version": "1.0"},
            },
        )
        # Notify initialized (no response expected).
        assert proc.stdin is not None
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()

        # 1. Grounded IO finding — should be ADMITTED.
        admitted = call_tool(
            proc,
            2,
            "remember",
            {
                "claim": "Cluster C010 contains 25 RightTroll accounts with density 0.9167.",
                "evidence": "Cluster C010 contains 25 RightTroll accounts with density 0.9167 and 475,967 synchronized co-posts.",
            },
        )

        # 2. Over-claimed sentence — should be REFUSED deterministically.
        refused = call_tool(
            proc,
            3,
            "remember",
            {
                "claim": "Cluster C010 contains 25 RightTroll accounts funded directly by a foreign ministry.",
                "evidence": "Cluster C010 contains 25 RightTroll accounts with density 0.9167 and 475,967 synchronized co-posts.",
            },
        )

        # 3. Store & erase a bystander control handle (surfaces real handle-extraction behavior).
        bystander_add = call_tool(
            proc,
            4,
            "remember",
            {
                "claim": "ControlUser42 shared a breaking news link once during the election.",
                "evidence": "ControlUser42 shared a breaking news link once during the election.",
            },
        )
        erased_handle = call_tool(proc, 5, "forget", {"subject": "ControlUser42"})

        # 4. Also test standard person-name erasure to compare certificate issuance.
        person_add = call_tool(
            proc,
            6,
            "remember",
            {
                "claim": "Alex Rivera shared a breaking news link once during the election.",
                "evidence": "Alex Rivera shared a breaking news link once during the election.",
            },
        )
        erased_person = call_tool(proc, 7, "forget", {"subject": "Alex Rivera"})

        result = {
            "server_cmd": " ".join(cmd),
            "admitted_claim": admitted,
            "refused_overclaim": refused,
            "bystander_handle_added": bystander_add,
            "bystander_handle_erasure": erased_handle,
            "bystander_person_added": person_add,
            "bystander_person_erasure_certificate": erased_person,
        }
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")

        print("=== Live fireweed-mcp Adjudication Results ===")
        print(f"\n[1] Grounded claim:\n{admitted}")
        print(f"\n[2] Over-claimed sentence (should REFUSE):\n{refused}")
        print(f"\n[3] Handle erasure (ControlUser42):\n{erased_handle}")
        print(f"\n[4] Standard-name erasure (Alex Rivera):\n{erased_person}")
        print(f"\nSaved to: {OUT_PATH.relative_to(ROOT)}")
    finally:
        proc.terminate()
        shutil.rmtree(store_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
