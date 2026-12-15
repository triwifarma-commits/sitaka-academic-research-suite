"""Cross-file parity tests aligning mcp_server.py, setup_cli.py, config.py, and mcp/."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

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
            assert set(entry.keys()).issubset({"serverUrl", "headers"}), (
                f"Unexpected keys in remote template {filename}: {entry.keys()}"
            )
            assert isinstance(entry["serverUrl"], str) and entry["serverUrl"].startswith("https://")
            if "headers" in entry:
                assert isinstance(entry["headers"], dict) and entry["headers"]
                assert all(isinstance(k, str) and isinstance(v, str) for k, v in entry["headers"].items())
            if mcp_id == "serpapi-mcp":
                assert entry["serverUrl"] == "https://mcp.serpapi.com/mcp"
                assert "${SERPAPI_API_KEY}" not in entry["serverUrl"]
                assert entry.get("headers") == {"Authorization": "Bearer ${SERPAPI_API_KEY}"}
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


_NPX_EXACT_PIN_RE = re.compile(r"^(?:@[a-z0-9._-]+/)?[a-z0-9._-]+@\d+\.\d+\.\d+$")
_UVX_EXACT_PIN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*==\d+\.\d+(?:\.\d+)?$")
_UVX_FLAGS_WITH_VALUE = frozenset(
    {
        "--with",
        "--with-editable",
        "--with-requirements",
        "--python",
        "-p",
        "--index-url",
        "-i",
        "--extra-index-url",
        "--index",
        "--default-index",
        "--find-links",
        "-f",
        "--cache-dir",
        "--config-file",
    }
)


def _extract_runner_package_spec(command: str, args: list[str]) -> str:
    """Extract the primary package spec executed by npx or uvx."""
    if command == "npx":
        i = 0
        while i < len(args):
            tok = args[i]
            if tok in {"-p", "--package"} and i + 1 < len(args):
                return args[i + 1]
            if tok.startswith("--package="):
                return tok.split("=", 1)[1]
            if tok.startswith("-"):
                i += 1
                continue
            return tok
        return ""

    if command == "uvx":
        i = 0
        while i < len(args):
            tok = args[i]
            if tok == "--from" and i + 1 < len(args):
                return args[i + 1]
            if tok.startswith("--from="):
                return tok.split("=", 1)[1]
            if tok in _UVX_FLAGS_WITH_VALUE:
                i += 2
                continue
            if tok.startswith("-"):
                i += 1
                continue
            return tok
        return ""

    return ""


def _assert_exact_stable_pin(command: str, args: list[str], source_label: str) -> str:
    spec = _extract_runner_package_spec(command, args)
    assert spec, f"SEC-002: could not extract package spec for {command!r} in {source_label}: {args!r}"
    if command == "npx":
        assert _NPX_EXACT_PIN_RE.fullmatch(spec), (
            f"SEC-002: npx package must be pinned to an exact stable version (pkg@x.y.z) in {source_label}; got {spec!r}"
        )
    elif command == "uvx":
        assert _UVX_EXACT_PIN_RE.fullmatch(spec), (
            f"SEC-002: uvx package must be pinned to an exact stable version (pkg==x.y.z) in {source_label}; got {spec!r}"
        )
    return spec


def test_sec002_all_npx_and_uvx_templates_and_fallbacks_are_exact_pinned(tmp_path: Path) -> None:
    template_specs: dict[str, tuple[str, str]] = {}

    for mcp_id, filename in setup_wizard.MCP_TEMPLATE_FILES.items():
        data = json.loads((MCP_DIR / filename).read_text(encoding="utf-8"))
        entry = data["mcpServers"][mcp_id]
        command = entry.get("command")
        if command not in {"npx", "uvx"}:
            continue
        spec = _assert_exact_stable_pin(command, entry["args"], f"mcp/{filename}")
        template_specs[mcp_id] = (command, spec)

    assert {"scix-mcp", "arxiv-mcp-server", "paper-search-mcp"}.issubset(template_specs.keys())

    fallback_payloads = setup_wizard._build_mcp_payloads(
        selected_mcps=sorted(template_specs.keys()),
        env_map={},
        pubmed_paths=None,
        arxiv_storage=tmp_path / "arxiv",
        mcp_dir=tmp_path / "nonexistent_mcp_dir",
    )
    for mcp_id, (expected_cmd, expected_spec) in template_specs.items():
        fb_entry = fallback_payloads[mcp_id]
        assert fb_entry["command"] == expected_cmd
        fb_spec = _assert_exact_stable_pin(fb_entry["command"], fb_entry["args"], f"setup_core fallback ({mcp_id})")
        assert fb_spec == expected_spec, (
            f"SEC-002: fallback pin mismatch for {mcp_id}: template={expected_spec!r}, fallback={fb_spec!r}"
        )


@pytest.mark.parametrize(
    ("command", "args"),
    [
        ("uvx", ["arxiv-mcp-server", "--storage-path", "/tmp/arxiv"]),
        ("uvx", ["--with", "mcp<2", "paper-search-mcp"]),
        ("uvx", ["arxiv-mcp-server>=0.8.2"]),
        ("uvx", ["arxiv-mcp-server==0.8.2rc1"]),
        ("uvx", ["--from", "paper-search-mcp", "paper-search-mcp"]),
        ("npx", ["-y", "scix-mcp"]),
        ("npx", ["-y", "scix-mcp@latest"]),
        ("npx", ["-y", "scix-mcp@^1.1.0"]),
        ("npx", ["-y", "scix-mcp@1.1.0-beta.1"]),
    ],
)
def test_sec002_pin_validator_rejects_unpinned_and_non_exact_specs(command: str, args: list[str]) -> None:
    with pytest.raises(AssertionError, match="SEC-002"):
        _assert_exact_stable_pin(command, args, "synthetic-unpinned-case")
