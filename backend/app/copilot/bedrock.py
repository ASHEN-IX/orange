"""Amazon Bedrock Converse tool-use loop. Credentials come from the EC2 IAM role (boto3 chain)."""

from __future__ import annotations

import json
from typing import Any

SYSTEM = (
    "You are the CX PULSE analyst copilot. Use tools for every number; never compute or guess "
    "metrics. Data may be synthetic: say so. Never claim an action was created; use "
    "propose_action and tell the user it needs confirmation."
)
MAX_STEPS = 4


class BedrockUnavailable(RuntimeError):
    pass


def _tools() -> dict[str, Any]:
    from app.copilot.service import TOOL_SPECS

    def schema(spec: dict[str, Any]) -> dict[str, Any]:
        props = {k: {"type": "string"} for k in spec["input"]}
        return {
            "toolSpec": {
                "name": spec["name"],
                "description": spec["description"],
                "inputSchema": {
                    "json": {"type": "object", "properties": props, "required": list(props)}
                },
            }
        }

    return {"tools": [schema(s) for s in TOOL_SPECS]}


def run_bedrock(svc: Any, message: str, history: list[dict[str, str]]) -> dict[str, Any]:
    s = svc.settings
    if not s.bedrock_model_id:
        raise BedrockUnavailable("BEDROCK_MODEL_ID is not configured.")
    try:
        import boto3
        from botocore.config import Config

        client = boto3.client(
            "bedrock-runtime",
            region_name=s.bedrock_region,
            config=Config(
                read_timeout=s.bedrock_timeout_seconds,
                connect_timeout=5,
                retries={"max_attempts": 1},
            ),
        )
    except Exception as exc:  # missing boto3 or no region/credentials
        raise BedrockUnavailable(f"Bedrock client unavailable: {type(exc).__name__}") from exc
    messages = [
        {"role": h["role"], "content": [{"text": h["content"]}]}
        for h in history
        if h.get("role") in ("user", "assistant") and h.get("content")
    ]
    messages.append({"role": "user", "content": [{"text": message}]})
    calls: list[dict[str, Any]] = []
    proposal = None
    for _ in range(MAX_STEPS):
        try:
            resp = client.converse(
                modelId=s.bedrock_model_id,
                system=[{"text": SYSTEM}],
                messages=messages,
                toolConfig=_tools(),
            )
        except Exception as exc:
            raise BedrockUnavailable(f"Bedrock call failed: {type(exc).__name__}") from exc
        out = resp["output"]["message"]
        messages.append(out)
        uses = [b["toolUse"] for b in out["content"] if "toolUse" in b]
        if not uses:
            text = " ".join(b.get("text", "") for b in out["content"]).strip()
            return {
                "mode": "bedrock",
                "reply": text,
                "tool_calls": calls,
                "proposal": proposal,
                "data_mode": svc.dataset.metadata["data_mode"],
            }
        results = []
        for use in uses:
            args = use.get("input") or {}
            try:
                if use["name"] == "propose_action":
                    proposal = svc.propose(args["customer_id"])
                    res: dict[str, Any] = {
                        "proposed": True,
                        "proposal_id": proposal["proposal_id"],
                        "executed": False,
                    }
                else:
                    res = svc.run_tool(use["name"], args)
            except Exception as exc:
                res = {"error": str(exc)}
            calls.append({"tool": use["name"], "args": args, "result": res})
            results.append(
                {
                    "toolResult": {
                        "toolUseId": use["toolUseId"],
                        "content": [{"json": json.loads(json.dumps(res, default=str))}],
                    }
                }
            )
        messages.append({"role": "user", "content": results})
    raise BedrockUnavailable("Tool loop did not converge.")
