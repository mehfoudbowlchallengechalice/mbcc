import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from cloudrun.config_updates import config_updates, DELIMITER
from cloudrun import setup_rate_limit_alert as alerts
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class DeploymentConfigTests(unittest.TestCase):
    def test_config_is_additive_and_excludes_private_keywords(self):
        updates = config_updates(ROOT / "cloudrun/env.yaml")
        self.assertTrue(updates.startswith("^" + DELIMITER + "^"))
        values = dict(item.split("=", 1) for item in updates.split("^", 2)[2].split(DELIMITER))
        self.assertEqual(values["MBCC_HISTORY_SHEET_ID"], values["MBCC_CHALLENGE_SHEET_ID"])
        self.assertEqual(values["MBCC_RATE_LIMIT_PER_MINUTE"], "30")
        self.assertNotIn("MBCC_SUB_KEYWORD", values)
        self.assertNotIn("MBCC_COMBINED_KEYWORD", values)

    def test_yaml_quoted_values_preserve_json_commas_and_equals(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "env.yaml"
            path.write_text('FIRST: "a=b,c"\nSECOND: \'{"scores":"Player\'\'s scores"}\' # comment\n')
            values = dict(item.split("=", 1) for item in config_updates(path).split("^", 2)[2].split(DELIMITER))
            self.assertEqual(values["FIRST"], "a=b,c")
            self.assertEqual(json.loads(values["SECOND"]), {"scores": "Player's scores"})
            path.write_text('MBCC_SUB_KEYWORD: "do-not-echo-this-value"\n')
            with self.assertRaises(ValueError) as caught:
                config_updates(path)
            self.assertNotIn("do-not-echo", str(caught.exception))
            path.write_text('MBCC_CHRISTOPHER_KEYWORD: "do-not-echo-this-value"\n')
            with self.assertRaises(ValueError):
                config_updates(path)

    def test_update_script_does_not_replace_existing_container_variables(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            command_log = folder / "command.json"
            fake = folder / "gcloud"
            fake.write_text('#!/usr/bin/env python3\nimport json, os, sys\n'
                            'with open(os.environ["MBCC_TEST_COMMAND_LOG"], "w") as f: json.dump(sys.argv[1:], f)\n'
                            'raise SystemExit(19)\n')
            fake.chmod(0o755)
            result = subprocess.run(["bash", "cloudrun/update-live-source.sh"], cwd=ROOT,
                                    env=dict(os.environ, PATH=str(folder) + os.pathsep + os.environ["PATH"],
                                             MBCC_TEST_COMMAND_LOG=str(command_log)), capture_output=True, text=True)
            self.assertEqual(result.returncode, 19)
            args = json.loads(command_log.read_text())
            self.assertIn("deploy", args)
            self.assertTrue(any(arg.startswith("--update-env-vars=") for arg in args))
            self.assertFalse(any(arg.startswith(("--env-vars-file=", "--set-env-vars=")) for arg in args))
            self.assertFalse(any("KEYWORD=" in arg for arg in args))

    def test_rate_limiter_is_in_runtime_upload_allowlists(self):
        for name in (".dockerignore", ".gcloudignore"):
            self.assertIn("!backend/rate_limit.py", (ROOT / name).read_text().splitlines())
        self.assertIn("backend/rate_limit.py", (ROOT / "Dockerfile").read_text())


class RateLimitAlertTests(unittest.TestCase):
    def test_creates_email_channel_and_log_alert_for_active_google_user(self):
        created = {}
        def fake(*args, **kwargs):
            if args[:3] == ("config", "get-value", "account"):
                return "owner@example.com"
            if args[:2] == ("services", "enable"):
                return ""
            if args[-1] == "list":
                return []
            if "--type=email" in args:
                return []
            for argument in args:
                if argument.startswith("--channel-content-from-file="):
                    created["channel"] = json.loads(Path(argument.split("=", 1)[1]).read_text())
                    return {"name": "projects/fixture/notificationChannels/123"}
                if argument.startswith("--policy-from-file="):
                    created["policy"] = json.loads(Path(argument.split("=", 1)[1]).read_text())
                    return {"name": "projects/fixture/alertPolicies/456"}
            self.fail("Unexpected gcloud arguments: " + str(args))
        with patch.object(alerts, "gcloud", side_effect=fake):
            email, _ = alerts.configure()
        self.assertEqual(email, "owner@example.com")
        self.assertEqual(created["channel"]["labels"]["email_address"], email)
        policy = created["policy"]
        self.assertEqual(policy["notificationChannels"], ["projects/fixture/notificationChannels/123"])
        log_filter = policy["conditions"][0]["conditionMatchedLog"]["filter"]
        self.assertIn('httpRequest.status=429', log_filter)
        self.assertIn('resource.labels.service_name="mbcc-api"', log_filter)
        self.assertIn('log_id("run.googleapis.com/requests")', log_filter)
        self.assertIn('/api/snapshot', log_filter)
        self.assertIn('/api/game-feed/', log_filter)
        self.assertEqual(policy["alertStrategy"]["notificationRateLimit"]["period"], "300s")

    def test_rerunning_reuses_email_channel_and_updates_only_managed_alert(self):
        channel = {"name": "projects/fixture/notificationChannels/123", "labels": {"email_address": "owner@example.com"}}
        managed = {"name": "projects/fixture/alertPolicies/456", "userLabels": alerts.LABELS}
        def fake(*args, **kwargs):
            if "channels" in args:
                self.assertIn("list", args)
                self.assertIn("--type=email", args)
                return [channel]
            if args == ("monitoring", "policies", "list"):
                return [{"name": "unrelated"}, managed]
            if args[:3] == ("monitoring", "policies", "update"):
                self.assertEqual(args[3], managed["name"])
                policy = json.loads(Path(args[4].split("=", 1)[1]).read_text())
                self.assertEqual(policy["name"], managed["name"])
                return managed
            return ""
        with patch.object(alerts, "gcloud", side_effect=fake) as commands:
            alerts.configure("owner@example.com")
        self.assertFalse(any("create" in call.args for call in commands.call_args_list))

    def test_service_accounts_are_not_used_as_email_recipients(self):
        with patch.object(alerts, "gcloud", return_value="reader@fixture.iam.gserviceaccount.com") as commands:
            with self.assertRaisesRegex(ValueError, "Google user account"):
                alerts.configure()
        self.assertEqual(commands.call_count, 1)

    def test_channel_listing_uses_the_dedicated_type_option(self):
        result = subprocess.CompletedProcess([], 0, stdout="[]")
        with patch.object(alerts.subprocess, "run", return_value=result) as run:
            self.assertEqual(alerts.gcloud("beta", "monitoring", "channels", "list",
                                           "--type=email", json_output=True), [])
        args = run.call_args.args[0]
        self.assertIn("--type=email", args)
        self.assertFalse(any(arg.startswith("--filter=") for arg in args))
        self.assertNotIn("shell", run.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
