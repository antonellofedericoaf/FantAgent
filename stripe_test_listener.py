"""Configure and forward Stripe test webhooks for the local dashboard.

Run with the project virtualenv. Credentials stay in .env and the process environment.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import urlparse

from dotenv import load_dotenv, set_key
import stripe

EVENTS = ",".join(("checkout.session.completed", "customer.subscription.created",
                   "customer.subscription.updated", "customer.subscription.deleted",
                   "invoice.paid", "invoice.payment_failed"))


def main():
    env_file = Path(__file__).resolve().with_name(".env")
    load_dotenv(env_file)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stripe-bin", default=os.getenv("STRIPE_CLI_PATH") or shutil.which("stripe"))
    parser.add_argument("--origin", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    parsed = urlparse(args.origin)
    if (parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password):
        parser.error("Use a local HTTP origin without a path.")
    if not args.stripe_bin or not Path(args.stripe_bin).is_file():
        parser.error("Install Stripe CLI or provide --stripe-bin /path/to/stripe.")
    key = os.getenv("STRIPE_SECRET_KEY", "")
    if not key.startswith(("sk_test_", "rk_test_")):
        parser.error("STRIPE_SECRET_KEY must be a test secret key in .env.")
    child_env = {**os.environ, "STRIPE_API_KEY": key}
    if args.stripe_bin.lower().endswith(".exe"):
        child_env["WSLENV"] = child_env.get("WSLENV", "") + ":STRIPE_API_KEY"
    try:
        client = stripe.StripeClient(key, http_client=stripe.RequestsClient(timeout=20))
        account = client.raw_request("get", "/v1/account").data["id"]
        result = subprocess.run([args.stripe_bin, "listen", "--print-secret", "--skip-update"],
                                env=child_env, capture_output=True, text=True, timeout=45)
        secret = next((line.strip() for line in result.stdout.splitlines()
                       if re.fullmatch(r"whsec_[A-Za-z0-9]+", line.strip())), None)
        if result.returncode or not secret:
            raise RuntimeError("CLI signing secret unavailable")
        for name, value in {"STRIPE_WEBHOOK_SECRET": secret, "STRIPE_ACCOUNT_ID": account,
                            "BILLING_MODE": "test", "BILLING_PUBLIC_URL": args.origin,
                            "STRIPE_CLI_PATH": str(Path(args.stripe_bin).resolve())}.items():
            set_key(env_file, name, value)
        env_file.chmod(0o600)
    except (stripe.StripeError, subprocess.SubprocessError, RuntimeError):
        print("Stripe test configuration failed; check the key and CLI connection.", file=sys.stderr)
        return 1
    print("Stripe test forwarding configured. Restart the app to reload .env.", flush=True)
    command = [args.stripe_bin, "listen", "--skip-update", "--events", EVENTS,
               "--forward-to", args.origin + "/api/billing/webhook"]
    with subprocess.Popen(command, env=child_env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True) as listener:
        try:
            for line in listener.stdout:
                print(re.sub(r"whsec_[A-Za-z0-9]+", "[signing secret hidden]", line.replace(key, "[key hidden]")),
                      end="", flush=True)
            return listener.wait()
        except KeyboardInterrupt:
            listener.terminate()
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
