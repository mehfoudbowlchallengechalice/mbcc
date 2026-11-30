"""Create/reconcile the MBCC 429 email alert using authenticated Cloud Shell."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

PROJECT = "project-72f15f51-cfef-4c90-b6e"
LABELS = {"managed_by": "mbcc", "purpose": "rate_limit"}


def gcloud(*args, json_output=False):
    command = ["gcloud", *args, "--project=" + PROJECT, "--quiet"]
    if json_output:
        command.append("--format=json")
    result = subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True)
    return json.loads(result.stdout) if json_output else result.stdout.strip()


def alert_policy(channel):
    return {
        "displayName": "MBCC API rate limit reached",
        "userLabels": LABELS,
        "enabled": True,
        "combiner": "OR",
        "conditions": [{
            "displayName": "A data request was rejected with HTTP 429",
            "conditionMatchedLog": {"filter": '\n'.join([
                'resource.type="cloud_run_revision"',
                'resource.labels.service_name="mbcc-api"',
                'resource.labels.location="us-east1"',
                'log_id("run.googleapis.com/requests")',
                'httpRequest.status=429',
                '(httpRequest.requestUrl =~ "/api/snapshot([?].*)?$" OR httpRequest.requestUrl =~ "/api/game-feed/[^?]*([?].*)?$")',
            ])},
        }],
        "alertStrategy": {"notificationRateLimit": {"period": "300s"}, "autoClose": "1800s"},
        "notificationChannels": [channel],
        "documentation": {
            "mimeType": "text/markdown",
            "content": (
                "The MBCC data API rejected a request with HTTP 429. The application limit is "
                "30 data requests per rolling minute, shared by both apps and all readers. "
                "Cloud Run can also return 429 when its instance is at capacity.\n\n"
                "Review the mbcc-api request logs in project " + PROJECT + ". "
                "This alert does not disable the API automatically.\n\n"
                "To stop public data access: open Google Cloud Console > Cloud Run > mbcc-api "
                "> Security, select Require authentication, and save. Both apps will stop "
                "receiving fresh data. Do not delete the service or spreadsheets.\n\n"
                "Notifications are limited to one every five minutes."
            ),
        },
    }


def configure(email=None):
    email = (email or gcloud("config", "get-value", "account")).strip()
    if "@" not in email or any(character.isspace() for character in email) or email.endswith(".gserviceaccount.com"):
        raise ValueError("Sign in to Cloud Shell with your Google user account, or pass --email with your email address.")
    print("Rate-limit alerts will be sent to: " + email, flush=True)
    gcloud("services", "enable", "monitoring.googleapis.com", "logging.googleapis.com")
    channels = gcloud("beta", "monitoring", "channels", "list", "--type=email", json_output=True)
    existing = next((channel for channel in channels
                     if channel.get("labels", {}).get("email_address", "").casefold() == email.casefold()
                     and channel.get("enabled", True)), None)
    policies = gcloud("monitoring", "policies", "list", json_output=True)
    matches = [policy for policy in policies if all(policy.get("userLabels", {}).get(key) == value
                                                    for key, value in LABELS.items())]
    if len(matches) > 1:
        raise ValueError("Multiple managed MBCC rate-limit alerts exist. Review them in Cloud Monitoring before rerunning.")
    with tempfile.TemporaryDirectory(prefix="mbcc-alert-") as directory:
        folder = Path(directory)
        if existing is None:
            channel_file = folder / "channel.json"
            channel_file.write_text(json.dumps({"type": "email", "displayName": "MBCC rate-limit email",
                                               "labels": {"email_address": email}, "enabled": True}))
            existing = gcloud("beta", "monitoring", "channels", "create",
                              "--channel-content-from-file=" + str(channel_file), json_output=True)
        policy = alert_policy(existing["name"])
        policy_file = folder / "policy.json"
        if matches:
            policy["name"] = matches[0]["name"]
        policy_file.write_text(json.dumps(policy))
        if matches:
            result = gcloud("monitoring", "policies", "update", policy["name"],
                            "--policy-from-file=" + str(policy_file), json_output=True)
        else:
            result = gcloud("monitoring", "policies", "create",
                            "--policy-from-file=" + str(policy_file), json_output=True)
    print("Rate-limit email alert enabled: " + result["name"], flush=True)
    print("No test requests were sent. Alerts begin on the next matching HTTP 429 request log.", flush=True)
    return email, result["name"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", help="Defaults to the Google account currently signed into Cloud Shell.")
    args = parser.parse_args()
    try:
        configure(args.email)
    except (ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from None
