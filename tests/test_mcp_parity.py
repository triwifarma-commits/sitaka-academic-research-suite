"""Cross-file parity tests aligning mcp_server.py, setup_cli.py, config.py, and mcp/."""

from __future__ import annotations

import json
import re
from pathlib import Path

from sitaka_research import config, mcp_server
from sitaka_research import setup_cli as setup_wizard

REPO_ROOT = Path(__file__).resolve().parents[1]
MCP_DIR = REPO_ROOT / "mcp"
MCP_README = MCP_DIR / "README.md"


def test_mcp_json_templates_are_strictly_valid_and_match_wizard() -> None:
    json_files = sorted(p.name for p in MCP_DIR.glob("*.json"))
    expected_files = sorted(setup_wizard.MCP_TEMPLATE_FILES.values())
    assert json_files == expected_files

    for mcp_id, filename in setup_wizard.MCP_TEMPLATE_FILES.items():
        path = MCP_DIR / filename
        data = json.loads(path.read_text(encoding="utf-8"))
        assert set(data.keys()) == {"mcpServers"}, (
            f"{filename} must contain only top-level 'mcpServers' key for strict copy-paste validity"
        )
        assert list(data["mcpServers"].keys()) == [mcp_id], (
            f"{filename} mcpServers key mismatch: expected [{mcp_id!r}], got {list(data['mcpServers'].keys())!r}"
        )


def test_wizard_all_selection_matches_templates_and_readme() -> None:
    all_selected = setup_wizard._parse_mcp_selection(["all"])
    assert set(all_selected) == set(setup_wizard.MCP_TEMPLATE_FILES.keys())

    readme_text = MCP_README.read_text(encoding="utf-8")
    for mcp_id, filename in setup_wizard.MCP_TEMPLATE_FILES.items():
        assert filename in readme_text, f"{filename} missing from mcp/README.md"
        assert mcp_id in readme_text or filename in readme_text


def test_mcp_readme_documents_all_tools_and_resources() -> None:
    readme_text = MCP_README.read_text(encoding="utf-8")
    for tool in mcp_server.TOOL_DEFINITIONS:
        name = tool["name"]
        assert f"`{name}(" in readme_text, f"Tool '{name}' missing from mcp/README.md"

    for res in mcp_server.STATIC_RESOURCES:
        uri = res["uri"]
        assert f"`{uri}`" in readme_text, f"Resource '{uri}' missing from mcp/README.md"

    for tpl in mcp_server.RESOURCE_TEMPLATES:
        uri_tpl = tpl["uriTemplate"]
        assert f"`{uri_tpl}`" in readme_text, f"Resource template '{uri_tpl}' missing from mcp/README.md"

    for prompt in mcp_server.PROMPT_DEFINITIONS:
        pname = prompt["name"]
        assert f"`{pname}`" in readme_text, f"Prompt '{pname}' missing from mcp/README.md"


def test_provider_specs_mcp_templates_exist() -> None:
    for spec in config.PROVIDER_SPECS:
        if spec.mcp_template:
            target = REPO_ROOT / spec.mcp_template
            assert target.is_file(), f"Provider '{spec.id}' references missing template: {spec.mcp_template}"


def test_mcp_json_templates_transport_schema() -> None:
    for mcp_id, filename in setup_wizard.MCP_TEMPLATE_FILES.items():
        data = json.loads((MCP_DIR / filename).read_text(encoding="utf-8"))
        entry = data["mcpServers"][mcp_id]
        assert isinstance(entry, dict)
        if "serverUrl" in entry:
            assert set(entry.keys()) == {"serverUrl"}, f"Unexpected keys in remote template {filename}: {entry.keys()}"
            assert isinstance(entry["serverUrl"], str) and entry["serverUrl"].startswith("https://")
        else:
            assert set(entry.keys()).issubset({"command", "args", "env"}), (
                f"Unexpected keys in stdio template {filename}: {entry.keys()}"
            )
            assert isinstance(entry.get("command"), str) and entry["command"].strip()
            assert isinstance(entry.get("args"), list) and all(isinstance(a, str) for a in entry["args"])
            if "env" in entry:
                assert isinstance(entry["env"], dict)
                assert all(isinstance(k, str) and isinstance(v, str) for k, v in entry["env"].items())


def test_antigravity_plugin_template_contract() -> None:
    plugin_dir = MCP_DIR / "antigravity-plugin"
    manifest_path = plugin_dir / "plugin.json"
    mcp_cfg_path = plugin_dir / "mcp_config.json"
    readme_path = plugin_dir / "README.md"

    assert manifest_path.is_file()
    assert mcp_cfg_path.is_file()
    assert readme_path.is_file()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", manifest["name"])
    assert isinstance(manifest.get("displayName"), str) and manifest["displayName"].strip()
    assert isinstance(manifest.get("description"), str) and manifest["description"].strip()

    logo = manifest.get("logo")
    assert isinstance(logo, str) and not logo.startswith(("http://", "https://", "/"))
    assert logo.endswith((".svg", ".png", ".jpg", ".jpeg", ".webp"))
    logo_path = plugin_dir / logo
    assert logo_path.is_file()
    svg_text = logo_path.read_text(encoding="utf-8")
    assert "<svg" in svg_text and "</svg>" in svg_text

    prompts = manifest.get("suggestedPrompts")
    assert isinstance(prompts, list) and len(prompts) == 3
    assert all(isinstance(p, str) and p.strip() for p in prompts)

    mcp_cfg = json.loads(mcp_cfg_path.read_text(encoding="utf-8"))
    assert set(mcp_cfg.keys()) == {"mcpServers"}
    assert "sitaka-mcp" in mcp_cfg["mcpServers"]
    sitaka_entry = mcp_cfg["mcpServers"]["sitaka-mcp"]
    assert isinstance(sitaka_entry["command"], str) and sitaka_entry["command"].strip()
    assert sitaka_entry["args"] == ["mcp"]

    assert "antigravity-plugin/" in MCP_README.read_text(encoding="utf-8")
