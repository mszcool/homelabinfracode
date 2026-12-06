import json
import os
from pathlib import Path
import subprocess

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "playbooks/ring1/apps-evcc-configure.yaml"
TEMPLATE = ROOT / "playbooks/ring1/templates/evcc.yaml.j2"
POLESTAR = {
    "name": "car",
    "type": "template",
    "template": "polestar-data-portal",
    "clientId": "client: #1",
    "clientSecret": 'secret: "quoted"',
    "accountId": "account: #1",
}


def run_playbook(tmp_path, play):
    playbook = tmp_path / "test.yml"
    playbook.write_text(json.dumps([play]))
    env = {**os.environ, "ANSIBLE_LOCAL_TEMP": str(tmp_path / "ansible-tmp")}
    env.pop("ANSIBLE_CONFIG", None)
    return subprocess.run(
        ["ansible-playbook", "-i", "localhost,", str(playbook)],
        capture_output=True, text=True, env=env, cwd=tmp_path, timeout=120,
    )


@pytest.mark.parametrize(
    ("vehicles", "error"),
    [
        ([POLESTAR], None),
        ([{"name": "legacy", "template": "polestar"}], "legacy"),
        ([{**POLESTAR, "user": "old-user"}], "legacy"),
        ([{**POLESTAR, "password": "old-password"}], "legacy"),
        ([{key: value for key, value in POLESTAR.items() if key != "clientSecret"}], "credentials"),
        ([{"name": "other", "template": "other", "user": "user", "password": "password"}], None),
    ],
)
def test_polestar_auth_validation(tmp_path, vehicles, error):
    pre_tasks = yaml.safe_load(PLAYBOOK.read_text())[0]["pre_tasks"]
    tasks = [
        task for task in pre_tasks
        if task["name"] in ("Reject legacy Polestar authentication", "Validate Polestar Data Portal credentials")
    ]
    assert len(tasks) == 2
    result = run_playbook(tmp_path, {
        "hosts": "localhost", "gather_facts": False, "connection": "local",
        "vars": {"evcc_vehicles": vehicles}, "tasks": tasks,
    })
    output = result.stdout + result.stderr
    assert (result.returncode == 0) is (error is None), output
    assert POLESTAR["clientSecret"] not in output
    assert "old-password" not in output
    if error == "legacy":
        assert "Polestar requires the polestar-data-portal template" in output
    elif error == "credentials":
        assert "Validate Polestar Data Portal credentials" in output


def test_vehicle_template_only_renders_supported_credentials(tmp_path):
    rendered = tmp_path / "evcc.yaml"
    result = run_playbook(tmp_path, {
        "hosts": "localhost", "gather_facts": False, "connection": "local",
        "vars": {
            "evcc_network": {"schema": "http", "host": "0.0.0.0", "port": 7070},
            "evcc_interval": "60s",
            "evcc_meters": [],
            "evcc_vehicles": [
                {**POLESTAR, "user": "old-user", "password": "old-password"},
                {"name": "legacy", "type": "template", "template": "polestar",
                 "user": "old-user", "password": "old-password"},
                {"name": "other", "type": "template", "template": "other",
                 "user": "user", "password": "password"},
            ],
        },
        "tasks": [{"ansible.builtin.template": {"src": str(TEMPLATE), "dest": str(rendered)}}],
    })
    assert result.returncode == 0, result.stdout + result.stderr
    polestar, legacy, other = yaml.safe_load(rendered.read_text())["vehicles"]
    assert (polestar["clientid"], polestar["clientsecret"], polestar["accountid"]) == (
        POLESTAR["clientId"], POLESTAR["clientSecret"], POLESTAR["accountId"],
    )
    assert "user" not in polestar and "password" not in polestar
    assert "user" not in legacy and "password" not in legacy
    assert (other["user"], other["password"]) == ("user", "password")
