import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

type TabId = "overview" | "stage1" | "stage2" | "stage3" | "stage4";

interface ProviderRow {
  id: string;
  name: string;
  tier: string;
  access_model: string;
  requires_institutional_email: boolean;
  paid_branches: string[];
  status: "READY" | "NEEDS_EMAIL" | "NEEDS_API_KEY";
  env_vars: string[];
  signup_url: string;
}

interface VarInfo {
  configured: boolean;
  display: string;
  signup_url: string;
  hint: string;
}

interface WizardState {
  env_path: string;
  env_exists: boolean;
  ready_count: number;
  total_providers: number;
  breakdown: Record<string, number>;
  providers: ProviderRow[];
  shared_email: string;
  shared_email_vars: string[];
  modes: Record<string, string>;
  vars: Record<string, VarInfo>;
  packages: {
    free_key: string[];
    freemium: string[];
    institutional: string[];
    paid: string[];
    optional_upgrades: Array<{ var: string; provider_id: string }>;
  };
  mcp_prereqs: Record<string, boolean>;
  mcp_catalog: Array<{ id: string; template: string; description: string }>;
  host_catalog: Array<{ id: string; target: string }>;
}

interface PingResult {
  status: "valid" | "invalid" | "unverified";
  message: string;
}

interface Stage4Preview {
  ok: boolean;
  mcps?: string[];
  hosts?: Array<{ host: string; target: string }>;
  preview?: Record<string, unknown>;
  warnings?: string[];
  error?: string;
}

interface Stage4ApplyResult {
  ok: boolean;
  results?: Array<{
    host: string;
    status: string;
    path?: string;
    backup_path?: string | null;
    message: string;
  }>;
  warnings?: string[];
  error?: string;
}

const app = new App({ name: "Sitaka Setup Wizard", version: "1.0.0" }, {});
const root = document.getElementById("app") as HTMLElement;

let state: WizardState | null = null;
let activeTab: TabId = "overview";
let banner: { kind: "ok" | "err" | "warn"; text: string } | null = null;
let busy = false;
let canOpenLinks = false;

const draftValues: Record<string, string> = {};
const pingResults: Record<string, PingResult> = {};
const selectedMcps = new Set<string>(["sitaka-mcp"]);
const selectedHosts = new Set<string>(["antigravity"]);
let stage4Preview: Stage4Preview | null = null;
let stage4ApplyResult: Stage4ApplyResult | null = null;
let previewKey = "";

function esc(value: unknown): string {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function statusPill(status: string): string {
  if (status === "READY" || status === "valid" || status === "merged") {
    return `<span class="pill ok">${esc(status)}</span>`;
  }
  if (status === "NEEDS_EMAIL" || status === "unverified" || status === "manual_cli") {
    return `<span class="pill warn">${esc(status)}</span>`;
  }
  return `<span class="pill err">${esc(status)}</span>`;
}

function currentSelectionKey(): string {
  return `${[...selectedMcps].sort().join(",")}|${[...selectedHosts].sort().join(",")}`;
}

function parseToolPayload(result: { structuredContent?: unknown; content?: Array<{ type: string; text?: string }> }): Record<string, unknown> {
  if (result.structuredContent && typeof result.structuredContent === "object") {
    return result.structuredContent as Record<string, unknown>;
  }
  const textBlock = result.content?.find((c) => c.type === "text" && typeof c.text === "string");
  if (textBlock?.text) {
    try {
      return JSON.parse(textBlock.text) as Record<string, unknown>;
    } catch {
      return { error: textBlock.text };
    }
  }
  return {};
}

async function callAppTool(name: string, args: Record<string, unknown> = {}): Promise<Record<string, unknown>> {
  busy = true;
  render();
  try {
    const res = await app.callServerTool({ name, arguments: args });
    return parseToolPayload(res as { structuredContent?: unknown; content?: Array<{ type: string; text?: string }> });
  } catch (err) {
    return { ok: false, error: err instanceof Error ? err.message : String(err) };
  } finally {
    busy = false;
    render();
  }
}

async function refreshState(): Promise<void> {
  const payload = await callAppTool("setup_wizard_get_state", {});
  if (payload.providers) {
    state = payload as unknown as WizardState;
    if (draftValues["__SHARED_EMAIL__"] === undefined) {
      draftValues["__SHARED_EMAIL__"] = state.shared_email || "";
    }
    banner = null;
  } else if (payload.error) {
    banner = { kind: "err", text: String(payload.error) };
  }
  render();
}

function renderKeyCard(varName: string, title: string, signupFallback: string): string {
  if (!state) return "";
  const info = state.vars[varName] || { configured: false, display: "", signup_url: "", hint: "" };
  const signup = info.signup_url || signupFallback;
  const ping = pingResults[varName];
  const draft = draftValues[varName] ?? "";

  return `
    <div class="key-card">
      <div class="key-head">
        <div>
          <strong>${esc(title)}</strong>
          <span class="muted"> (${esc(varName)})</span>
        </div>
        <div class="row">
          ${info.configured ? `<span class="pill ok">Set: ${esc(info.display)}</span>` : `<span class="pill warn">Not set</span>`}
          ${ping ? statusPill(ping.status) : ""}
          ${signup && canOpenLinks ? `<button class="btn" data-open-url="${esc(signup)}">Open Signup</button>` : ""}
        </div>
      </div>
      ${info.hint ? `<div class="muted" style="margin-bottom:6px">${esc(info.hint)}</div>` : ""}
      <div class="row">
        <input type="password" placeholder="Paste ${esc(varName)}..." value="${esc(draft)}" data-draft-var="${esc(varName)}" />
        <button class="btn" data-test-var="${esc(varName)}" ${busy ? "disabled" : ""}>Test Key</button>
        <button class="btn primary" data-save-var="${esc(varName)}" ${busy ? "disabled" : ""}>Save</button>
      </div>
      ${ping ? `<div class="muted" style="margin-top:5px">${esc(ping.message)}</div>` : ""}
    </div>
  `;
}

function renderOverview(): string {
  if (!state) return "";
  const b = state.breakdown;
  const rowsHtml = state.providers
    .map(
      (p, i) => `
      <tr>
        <td>${i + 1}</td>
        <td><strong>${esc(p.name)}</strong><div class="muted">${esc(p.id)}</div></td>
        <td>${esc(p.access_model)}${p.paid_branches.length ? " +Paid" : ""}</td>
        <td>${statusPill(p.status)}</td>
        <td><code>${esc(p.env_vars.join(", ") || "-")}</code></td>
      </tr>
    `,
    )
    .join("");

  return `
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <h2>25-Provider Status Overview</h2>
          <div class="muted">Active .env: <code>${esc(state.env_path)}</code></div>
        </div>
        <div class="row">
          <span class="pill info">Tier: ${esc(state.modes.SITAKA_TIER_MODE || "balanced")}</span>
          <span class="pill ok">Ready: ${state.ready_count}/${state.total_providers}</span>
        </div>
      </div>
      <div class="row" style="margin-top:8px">
        <span class="pill">Free (No Key): ${b.free_no_key ?? 0}</span>
        <span class="pill">Free Key: ${b.free_personal_key ?? 0}</span>
        <span class="pill">Freemium: ${b.freemium_key ?? 0}</span>
        <span class="pill">Inst. Email: ${b.institutional_email_key ?? 0}</span>
        <span class="pill">Paid Only: ${b.paid_only ?? 0}</span>
      </div>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>#</th><th>Provider</th><th>Access Model</th><th>Status</th><th>Env Variable(s)</th></tr>
        </thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>
  `;
}

function renderStage1(): string {
  if (!state) return "";
  const val = draftValues["__SHARED_EMAIL__"] ?? state.shared_email ?? "";
  return `
    <div class="card">
      <h2>Stage 1/4: Shared Polite-Pool Email</h2>
      <p class="muted">
        15 free providers work out of the box. Entering 1 active academic email activates
        <strong>Unpaywall + Crossref Polite Pool + NCBI</strong> (<code>${esc(state.shared_email_vars.join(", "))}</code>)
        for <strong>18/25</strong> ready providers immediately.
      </p>
      <div class="row" style="margin-top:10px">
        <input type="email" placeholder="scholar@university.edu" value="${esc(val)}" data-draft-var="__SHARED_EMAIL__" />
        <button class="btn primary" id="btn-save-email" ${busy ? "disabled" : ""}>Apply Email to All 3 Vars</button>
      </div>
      ${state.shared_email ? `<div class="muted" style="margin-top:8px">Current saved email: <strong>${esc(state.shared_email)}</strong></div>` : ""}
    </div>
  `;
}

function renderStage2(): string {
  if (!state) return "";
  const tier = draftValues["SITAKA_TIER_MODE"] ?? state.modes.SITAKA_TIER_MODE ?? "balanced";
  const provById = Object.fromEntries(state.providers.map((p) => [p.id, p]));
  const orderedIds = [
    ...state.packages.free_key,
    ...state.packages.freemium,
    ...state.packages.institutional,
    ...state.packages.paid,
  ];
  const cards = orderedIds
    .map((pid) => {
      const p = provById[pid];
      if (!p) return "";
      return p.env_vars.map((v) => renderKeyCard(v, `${p.name} [${p.access_model}]`, p.signup_url)).join("");
    })
    .join("");

  return `
    <div class="card">
      <h2>Stage 2/4: Global Tier Mode &amp; API Key Packages</h2>
      <div class="row" style="margin-top:8px">
        <select id="sel-tier-mode">
          <option value="free" ${tier === "free" ? "selected" : ""}>free — 18 free providers only (zero API keys)</option>
          <option value="balanced" ${tier === "balanced" ? "selected" : ""}>balanced — + Free Personal Key (Recommended)</option>
          <option value="full" ${tier === "full" ? "selected" : ""}>full — All 25 providers including Freemium/Inst/Paid</option>
        </select>
        <button class="btn primary" id="btn-save-tier" ${busy ? "disabled" : ""}>Save Tier Mode</button>
      </div>
    </div>
    ${cards}
  `;
}

function renderStage3(): string {
  if (!state) return "";
  const m = state.modes;
  const modeVal = (k: string): string | undefined => draftValues[k] ?? m[k];
  const provById = Object.fromEntries(state.providers.map((p) => [p.id, p]));
  const upgradeCards = state.packages.optional_upgrades
    .map((u) => renderKeyCard(u.var, `${provById[u.provider_id]?.name || u.provider_id} (Optional Upgrade)`, provById[u.provider_id]?.signup_url || ""))
    .join("");

  return `
    <div class="card">
      <h2>Stage 3/4: API Branch Modes</h2>
      <div class="grid-2" style="margin-top:8px">
        <div>
          <label class="muted">CROSSREF_MODE</label>
          <select data-mode-key="CROSSREF_MODE">
            <option value="auto" ${modeVal("CROSSREF_MODE") === "auto" ? "selected" : ""}>auto (Plus if key set, else Polite Pool)</option>
            <option value="polite" ${modeVal("CROSSREF_MODE") === "polite" ? "selected" : ""}>polite (free email pool)</option>
            <option value="plus" ${modeVal("CROSSREF_MODE") === "plus" ? "selected" : ""}>plus (paid Metadata Plus)</option>
          </select>
        </div>
        <div>
          <label class="muted">SEMANTIC_SCHOLAR_MODE</label>
          <select data-mode-key="SEMANTIC_SCHOLAR_MODE">
            <option value="auto" ${modeVal("SEMANTIC_SCHOLAR_MODE") === "auto" ? "selected" : ""}>auto (1 RPS key if set, else public)</option>
            <option value="public" ${modeVal("SEMANTIC_SCHOLAR_MODE") === "public" ? "selected" : ""}>public (free public pool)</option>
            <option value="key" ${modeVal("SEMANTIC_SCHOLAR_MODE") === "key" ? "selected" : ""}>key (require API key)</option>
          </select>
        </div>
        <div>
          <label class="muted">SPRINGER_API_MODE</label>
          <select data-mode-key="SPRINGER_API_MODE">
            <option value="meta" ${modeVal("SPRINGER_API_MODE") === "meta" ? "selected" : ""}>meta (Metadata API v2)</option>
            <option value="openaccess" ${modeVal("SPRINGER_API_MODE") === "openaccess" ? "selected" : ""}>openaccess (OA API + PDF links)</option>
          </select>
        </div>
        <div>
          <label class="muted">CORE_API_ENDPOINT</label>
          <select data-mode-key="CORE_API_ENDPOINT">
            <option value="works" ${modeVal("CORE_API_ENDPOINT") === "works" ? "selected" : ""}>works (/v3/search/works/)</option>
            <option value="outputs" ${modeVal("CORE_API_ENDPOINT") === "outputs" ? "selected" : ""}>outputs (/v3/search/outputs/)</option>
          </select>
        </div>
        <div>
          <label class="muted">WOS_API_MODE</label>
          <select data-mode-key="WOS_API_MODE">
            <option value="expanded" ${modeVal("WOS_API_MODE") === "expanded" ? "selected" : ""}>expanded (paid WoS Expanded)</option>
            <option value="starter" ${modeVal("WOS_API_MODE") === "starter" ? "selected" : ""}>starter (WoS Starter 50/day trial)</option>
          </select>
        </div>
        <div>
          <label class="muted">NASA_ADS_BASE_URL</label>
          <select data-mode-key="NASA_ADS_BASE_URL">
            <option value="https://api.scixplorer.org/v1/search/query" ${modeVal("NASA_ADS_BASE_URL") !== "adsabs" ? "selected" : ""}>scixplorer (default, stable SSL)</option>
            <option value="adsabs" ${modeVal("NASA_ADS_BASE_URL") === "adsabs" ? "selected" : ""}>adsabs (legacy mirror)</option>
          </select>
        </div>
      </div>
      <div style="margin-top:10px">
        <button class="btn primary" id="btn-save-branches" ${busy ? "disabled" : ""}>Save Branch Modes</button>
      </div>
    </div>
    ${renderKeyCard("OPENALEX_API_KEY", "OpenAlex API Key ($1/day free vs $0.10/day anonymous)", "https://openalex.org/settings/api-key")}
    ${renderKeyCard("CROSSREF_PLUS_API_KEY", "Crossref Metadata Plus (Paid)", "https://manage.crossref.org/keys")}
    ${renderKeyCard("SCOPUS_INSTTOKEN", "Scopus Institutional Token (COMPLETE View)", "https://dev.elsevier.com/")}
    ${renderKeyCard("OPENAIRE_REFRESH_TOKEN", "OpenAIRE Refresh Token (1 month, 7,200 req/hr)", "https://develop.openaire.eu/personal-token")}
    ${upgradeCards}
  `;
}

function renderStage4(): string {
  if (!state) return "";
  const pre = state.mcp_prereqs;
  const mcpChecks = state.mcp_catalog
    .map(
      (m) => `
      <label class="check-item">
        <input type="checkbox" data-mcp-id="${esc(m.id)}" ${selectedMcps.has(m.id) ? "checked" : ""} />
        <div>
          <strong>${esc(m.id)}</strong>
          <div class="muted">${esc(m.description)}</div>
        </div>
      </label>
    `,
    )
    .join("");

  const hostChecks = state.host_catalog
    .map(
      (h) => `
      <label class="check-item">
        <input type="checkbox" data-host-id="${esc(h.id)}" ${selectedHosts.has(h.id) ? "checked" : ""} />
        <div>
          <strong>${esc(h.id)}</strong>
          <div class="muted"><code>${esc(h.target)}</code></div>
        </div>
      </label>
    `,
    )
    .join("");

  const previewCurrent = stage4Preview?.ok && previewKey === currentSelectionKey();

  const previewHtml = stage4Preview
    ? stage4Preview.ok
      ? `
        <div class="card">
          <h3>Dry-Run Preview (Secrets Masked — Zero Files Modified)</h3>
          <div class="muted">Target host(s): ${(stage4Preview.hosts || []).map((h) => `<code>${esc(h.host)} -> ${esc(h.target)}</code>`).join(" · ")}</div>
          <pre class="code">${esc(JSON.stringify(stage4Preview.preview || {}, null, 2))}</pre>
        </div>
      `
      : `<div class="banner err">${esc(stage4Preview.error || "Preview failed")}</div>`
    : "";

  const applyHtml = stage4ApplyResult
    ? `
      <div class="card">
        <h3>Apply Receipt</h3>
        ${(stage4ApplyResult.results || [])
          .map(
            (r) => `
            <div class="row" style="margin-top:6px">
              ${statusPill(r.status)}
              <strong>${esc(r.host)}</strong>
              <span class="muted">${esc(r.message)}${r.backup_path ? ` (backup: ${esc(r.backup_path)})` : ""}</span>
            </div>
          `,
          )
          .join("")}
      </div>
    `
    : "";

  return `
    <div class="card">
      <h2>Stage 4/4: MCP Auto-Setup &amp; Safe Atomic Merge</h2>
      <div class="row" style="margin-top:6px">
        <span class="pill ${pre.uv && pre.uvx ? "ok" : "warn"}">uv/uvx: ${pre.uv && pre.uvx ? "OK" : "MISSING"}</span>
        <span class="pill ${pre.git ? "ok" : "warn"}">git: ${pre.git ? "OK" : "MISSING"}</span>
        <span class="pill ${pre.npx ? "ok" : "warn"}">npx: ${pre.npx ? "OK" : "MISSING"}</span>
      </div>
      <h3 style="margin-top:12px">1. Select MCP Server(s)</h3>
      <div class="check-list">${mcpChecks}</div>
      <h3 style="margin-top:12px">2. Select Target AI Agent Host(s)</h3>
      <div class="check-list">${hostChecks}</div>
      <div class="row" style="margin-top:12px">
        <button class="btn" id="btn-preview-mcp" ${busy ? "disabled" : ""}>Preview Changes (Dry-Run)</button>
        <button class="btn primary" id="btn-apply-mcp" ${busy || !previewCurrent ? "disabled" : ""}>
          Apply to Selected Host(s)
        </button>
        ${!previewCurrent ? `<span class="muted">Run Preview first to enable Apply.</span>` : ""}
      </div>
    </div>
    ${previewHtml}
    ${applyHtml}
  `;
}

function render(): void {
  if (!state) {
    root.innerHTML = `<div class="loading">${banner ? esc(banner.text) : "Loading Sitaka Setup Wizard..."}</div>`;
    return;
  }

  const tabs: Array<{ id: TabId; label: string }> = [
    { id: "overview", label: `Overview (${state.ready_count}/${state.total_providers})` },
    { id: "stage1", label: "1. Email" },
    { id: "stage2", label: "2. Tier & Keys" },
    { id: "stage3", label: "3. Branches" },
    { id: "stage4", label: "4. MCP Setup" },
  ];

  const body =
    activeTab === "overview"
      ? renderOverview()
      : activeTab === "stage1"
        ? renderStage1()
        : activeTab === "stage2"
          ? renderStage2()
          : activeTab === "stage3"
            ? renderStage3()
            : renderStage4();

  root.innerHTML = `
    <div class="header">
      <div class="title-block">
        <h1>Sitaka Academic Research Suite — Setup Wizard</h1>
        <p class="subtitle">25 Academic Providers · 9 MCP Servers · Atomic .env &amp; Host Config Merge</p>
      </div>
      <div class="header-actions">
        <span class="pill ok">${state.ready_count}/${state.total_providers} Ready</span>
        <button class="btn" id="btn-refresh" ${busy ? "disabled" : ""}>Refresh</button>
      </div>
    </div>
    <div class="tabs">
      ${tabs.map((t) => `<button class="tab-btn ${activeTab === t.id ? "active" : ""}" data-tab="${t.id}">${esc(t.label)}</button>`).join("")}
    </div>
    ${banner ? `<div class="banner ${banner.kind}">${esc(banner.text)}</div>` : ""}
    ${body}
  `;

  bindEvents();
}

function bindEvents(): void {
  root.querySelectorAll<HTMLButtonElement>("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeTab = btn.dataset.tab as TabId;
      banner = null;
      render();
    });
  });

  root.querySelector("#btn-refresh")?.addEventListener("click", () => {
    void refreshState();
  });

  root.querySelectorAll<HTMLInputElement>("[data-draft-var]").forEach((inp) => {
    inp.addEventListener("input", () => {
      const k = inp.dataset.draftVar;
      if (k) draftValues[k] = inp.value;
    });
  });

  root.querySelectorAll<HTMLButtonElement>("[data-open-url]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const url = btn.dataset.openUrl;
      if (url && /^https?:\/\//i.test(url) && canOpenLinks) {
        void app.openLink({ url });
      }
    });
  });

  root.querySelector("#btn-save-email")?.addEventListener("click", async () => {
    const email = (draftValues["__SHARED_EMAIL__"] || "").trim();
    const res = await callAppTool("setup_wizard_save_email", { email });
    if (res.ok && res.state) {
      state = res.state as WizardState;
      banner = { kind: "ok", text: String(res.message || "Email saved.") };
    } else {
      banner = { kind: "err", text: String(res.error || "Failed to save email.") };
    }
    render();
  });

  root.querySelector<HTMLSelectElement>("#sel-tier-mode")?.addEventListener("change", (e) => {
    const sel = e.currentTarget as HTMLSelectElement;
    draftValues["SITAKA_TIER_MODE"] = sel.value;
  });

  root.querySelector("#btn-save-tier")?.addEventListener("click", async () => {
    const sel = root.querySelector<HTMLSelectElement>("#sel-tier-mode");
    if (!sel) return;
    const res = await callAppTool("setup_wizard_save_env", {
      updates: { SITAKA_TIER_MODE: draftValues["SITAKA_TIER_MODE"] ?? sel.value },
    });
    if (res.ok && res.state) {
      state = res.state as WizardState;
      delete draftValues["SITAKA_TIER_MODE"];
      banner = { kind: "ok", text: String(res.message || "Tier mode saved.") };
    } else {
      banner = { kind: "err", text: String(res.error || "Failed to save tier mode.") };
    }
    render();
  });

  root.querySelectorAll<HTMLButtonElement>("[data-test-var]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const varName = btn.dataset.testVar;
      if (!varName) return;
      const val = (draftValues[varName] || "").trim();
      if (!val) {
        banner = { kind: "warn", text: `Enter a value for ${varName} before testing.` };
        render();
        return;
      }
      const res = await callAppTool("setup_wizard_test_key", { var: varName, value: val });
      if (res.status) {
        pingResults[varName] = {
          status: res.status as PingResult["status"],
          message: String(res.message || ""),
        };
      } else {
        banner = { kind: "err", text: String(res.error || "Live key test failed.") };
      }
      render();
    });
  });

  root.querySelectorAll<HTMLButtonElement>("[data-save-var]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const varName = btn.dataset.saveVar;
      if (!varName) return;
      const val = (draftValues[varName] || "").trim();
      const res = await callAppTool("setup_wizard_save_env", {
        updates: { [varName]: val },
      });
      if (res.ok && res.state) {
        state = res.state as WizardState;
        draftValues[varName] = "";
        banner = { kind: "ok", text: String(res.message || `${varName} saved.`) };
      } else {
        banner = { kind: "err", text: String(res.error || `Failed to save ${varName}.`) };
      }
      render();
    });
  });

  root.querySelectorAll<HTMLSelectElement>("[data-mode-key]").forEach((sel) => {
    sel.addEventListener("change", () => {
      const k = sel.dataset.modeKey;
      if (k) draftValues[k] = sel.value;
    });
  });

  root.querySelector("#btn-save-branches")?.addEventListener("click", async () => {
    const updates: Record<string, string> = {};
    root.querySelectorAll<HTMLSelectElement>("[data-mode-key]").forEach((sel) => {
      const k = sel.dataset.modeKey;
      if (k) updates[k] = draftValues[k] ?? sel.value;
    });
    const res = await callAppTool("setup_wizard_save_env", { updates });
    if (res.ok && res.state) {
      state = res.state as WizardState;
      Object.keys(updates).forEach((k) => {
        delete draftValues[k];
      });
      banner = { kind: "ok", text: String(res.message || "Branch modes saved.") };
    } else {
      banner = { kind: "err", text: String(res.error || "Failed to save branch modes.") };
    }
    render();
  });

  root.querySelectorAll<HTMLInputElement>("[data-mcp-id]").forEach((cb) => {
    cb.addEventListener("change", () => {
      const id = cb.dataset.mcpId;
      if (!id) return;
      if (cb.checked) selectedMcps.add(id);
      else selectedMcps.delete(id);
      stage4ApplyResult = null;
      const selector = `[data-mcp-id="${id}"]`;
      render();
      root.querySelector<HTMLInputElement>(selector)?.focus();
    });
  });

  root.querySelectorAll<HTMLInputElement>("[data-host-id]").forEach((cb) => {
    cb.addEventListener("change", () => {
      const id = cb.dataset.hostId;
      if (!id) return;
      if (cb.checked) selectedHosts.add(id);
      else selectedHosts.delete(id);
      stage4ApplyResult = null;
      const selector = `[data-host-id="${id}"]`;
      render();
      root.querySelector<HTMLInputElement>(selector)?.focus();
    });
  });

  root.querySelector("#btn-preview-mcp")?.addEventListener("click", async () => {
    const res = await callAppTool("setup_wizard_preview_mcp", {
      mcps: [...selectedMcps],
      hosts: [...selectedHosts],
    });
    stage4Preview = res as unknown as Stage4Preview;
    stage4ApplyResult = null;
    if (stage4Preview.ok) {
      previewKey = currentSelectionKey();
      banner = { kind: "ok", text: "Preview generated. Review changes below before applying." };
    } else {
      banner = { kind: "err", text: String(stage4Preview.error || "Preview failed.") };
    }
    render();
  });

  root.querySelector("#btn-apply-mcp")?.addEventListener("click", async () => {
    const res = await callAppTool("setup_wizard_apply_mcp", {
      mcps: [...selectedMcps],
      hosts: [...selectedHosts],
    });
    stage4ApplyResult = res as unknown as Stage4ApplyResult;
    if (stage4ApplyResult.ok) {
      banner = { kind: "ok", text: "MCP configuration applied. Restart your IDE/agent to reload MCP tools." };
    } else {
      banner = { kind: "err", text: String(stage4ApplyResult.error || "Some host configurations failed.") };
    }
    render();
  });
}

// Register handlers BEFORE connect() so no initial notification is missed.
app.ontoolinput = ({ arguments: args }) => {
  const stage = (args as Record<string, unknown> | undefined)?.initial_stage;
  if (stage === "overview" || stage === "stage1" || stage === "stage2" || stage === "stage3" || stage === "stage4") {
    activeTab = stage;
  }
  render();
};

app.ontoolresult = (result) => {
  const payload = parseToolPayload(result as { structuredContent?: unknown; content?: Array<{ type: string; text?: string }> });
  if (payload.providers) {
    state = payload as unknown as WizardState;
    if (draftValues["__SHARED_EMAIL__"] === undefined) {
      draftValues["__SHARED_EMAIL__"] = state.shared_email || "";
    }
    render();
  }
};

app.onhostcontextchanged = (ctx) => {
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

async function init(): Promise<void> {
  await app.connect();
  const caps = app.getHostCapabilities() as Record<string, unknown> | undefined;
  canOpenLinks = Boolean(caps?.openLinks);
  const ctx = app.getHostContext();
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
  if (!state) {
    await refreshState();
  }
}

void init();
