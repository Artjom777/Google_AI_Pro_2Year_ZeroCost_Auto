import asyncio
import json
import os
import sys
from typing import Any, Dict, List

from automation_engine import GoogleUltraAutomator


def _load_base_config() -> Dict[str, Any]:
    raw_cfg = os.environ.get("CONFIG_JSON", "").strip()
    if raw_cfg:
        return json.loads(raw_cfg)

    cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    if os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _build_runtime_config() -> Dict[str, Any]:
    cfg = _load_base_config()

    if os.environ.get("TARGET_REGION"):
        cfg["target_region"] = os.environ["TARGET_REGION"].strip()
    else:
        cfg.setdefault("target_region", "US")

    if os.environ.get("TARGET_PLAN"):
        cfg["target_plan"] = os.environ["TARGET_PLAN"].strip()
    else:
        cfg.setdefault("target_plan", "pro_2year_zero")

    if os.environ.get("AUTO_CANCEL"):
        cfg["auto_cancel"] = os.environ["AUTO_CANCEL"].strip().lower() in ("1", "true", "yes")
    else:
        cfg.setdefault("auto_cancel", True)

    if os.environ.get("PROXY_TEMPLATE"):
        cfg["proxy_template"] = os.environ["PROXY_TEMPLATE"].strip()
    else:
        cfg.setdefault("proxy_template", "")

    card = dict(cfg.get("card", {}))
    card_env_map = {
        "CARD_NUMBER": "number",
        "CARD_EXP_MONTH": "exp_month",
        "CARD_EXP_YEAR": "exp_year",
        "CARD_CVC": "cvc",
        "CARD_HOLDER": "holder",
        "CARD_ADDRESS_LINE1": "address_line1",
        "CARD_POSTAL_CODE": "postal_code",
        "CARD_LOCALITY": "locality",
        "CARD_PROVINCE": "province",
    }
    for env_key, card_key in card_env_map.items():
        val = os.environ.get(env_key, "").strip()
        if val:
            card[card_key] = val
    cfg["card"] = card

    accounts: List[Dict[str, Any]] = list(cfg.get("accounts", []))
    raw_accounts = os.environ.get("ACCOUNTS_JSON", "").strip()
    if raw_accounts:
        accounts = json.loads(raw_accounts)
    elif os.environ.get("GOOGLE_EMAIL", "").strip():
        email = os.environ["GOOGLE_EMAIL"].strip()
        accounts = [
            {
                "id": os.environ.get("ACCOUNT_ID", email.split("@")[0]),
                "email": email,
                "password": os.environ.get("GOOGLE_PASSWORD", "").strip(),
                "totp_secret": os.environ.get("GOOGLE_TOTP_SECRET", "").strip(),
                "proxy": os.environ.get("ACCOUNT_PROXY", "").strip(),
            }
        ]
    cfg["accounts"] = accounts
    return cfg


async def main() -> int:
    cfg = _build_runtime_config()
    accounts = cfg.get("accounts", [])
    if not accounts:
        print("ERROR: No accounts configured. Set GOOGLE_EMAIL/GOOGLE_PASSWORD, ACCOUNTS_JSON, or CONFIG_JSON.", file=sys.stderr)
        return 1

    start_step = int(os.environ.get("START_STEP", "1") or "1")
    has_error = False

    for idx, acc in enumerate(accounts):
        acc_id = acc.get("id") or acc.get("email") or f"acc_{idx + 1}"
        acc.setdefault("id", acc_id)
        state: Dict[str, Any] = dict(acc)

        def on_log(msg: str, _id: str = acc_id) -> None:
            print(f"[{_id}] {msg}", flush=True)

        def on_state(patch: Dict[str, Any], _state: Dict[str, Any] = state) -> None:
            _state.update(patch)

        automator = GoogleUltraAutomator(
            account=acc,
            card=cfg.get("card", {}),
            target_region=cfg.get("target_region", "US"),
            target_plan=cfg.get("target_plan", "pro_2year_zero"),
            auto_cancel=cfg.get("auto_cancel", True),
            proxy_template=cfg.get("proxy_template", ""),
            port=9320 + idx,
            on_log=on_log,
            on_state=on_state,
        )
        await automator.run_pipeline(start_step=start_step)
        if state.get("status") == "error":
            has_error = True

    return 1 if has_error else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
