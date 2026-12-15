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
  access_label?: string;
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

const TAB_IDS: readonly TabId[] = ["overview", "stage1", "stage2", "stage3", "stage4"];

interface FocusSnapshot {
  selector: string;
  selectionStart?: number | null;
  selectionEnd?: number | null;
}

const FOCUS_ATTRS = [
  "data-tab",
  "data-draft-var",
  "data-toggle-vis",
  "data-test-var",
  "data-save-var",
  "data-request-clear",
  "data-confirm-clear",
  "data-cancel-clear",
  "data-mode-key",
  "data-mcp-id",
  "data-host-id",
  "data-open-url",
  "data-overview-filter",
  "data-jump-tab",
] as const;

type OverviewFilter = "all" | "needs_setup" | "ready";

let state: WizardState | null = null;
let activeTab: TabId = "overview";
let banner: { kind: "ok" | "err" | "warn"; text: string } | null = null;
let busy = false;
let canOpenLinks = false;
let pendingClearVar: string | null = null;
let busyRestoreFocus: FocusSnapshot | null = null;
let overviewFilter: OverviewFilter = "all";
let overviewQuery = "";
const revealedVars = new Set<string>();

function captureFocusSnapshot(): FocusSnapshot | null {
  const el = document.activeElement;
  if (!(el instanceof HTMLElement) || !root.contains(el)) return null;
  for (const attr of FOCUS_ATTRS) {
    const val = el.getAttribute(attr);
    if (val !== null) {
      const snap: FocusSnapshot = { selector: `[${attr}="${CSS.escape(val)}"]` };
      if (el instanceof HTMLInputElement && (el.type === "text" || el.type === "email" || el.type === "password" || el.type === "search")) {
        snap.selectionStart = el.selectionStart;
        snap.selectionEnd = el.selectionEnd;
      }
      return snap;
    }
  }
  if (el.id) {
    return { selector: `#${CSS.escape(el.id)}` };
  }
  return null;
}

function restoreFocusSnapshot(snap: FocusSnapshot | null): void {
  if (!snap) return;
  const target = root.querySelector<HTMLElement>(snap.selector);
  if (!target || (target instanceof HTMLButtonElement && target.disabled)) return;
  target.focus({ preventScroll: true });
  if (
    target instanceof HTMLInputElement &&
    snap.selectionStart !== undefined &&
    snap.selectionStart !== null
  ) {
    try {
      target.setSelectionRange(snap.selectionStart, snap.selectionEnd ?? snap.selectionStart);
    } catch {
      // Some input types disallow setSelectionRange.
    }
  }
}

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

const STATUS_LABELS: Record<string, string> = {
  READY: "Ready",
  NEEDS_EMAIL: "Needs Email",
  NEEDS_API_KEY: "Needs API Key",
  valid: "Valid",
  invalid: "Invalid",
  unverified: "Unverified",
  merged: "Merged",
  manual_cli: "Manual CLI",
  error: "Error",
};

const ACCESS_MODEL_FALLBACK: Record<string, string> = {
  free_no_key: "Free (No Key)",
  free_personal_key: "Free Key",
  freemium_key: "Freemium",
  institutional_email_key: "Inst. Email",
  paid_only: "Paid Only",
};

function formatAccessModel(p: ProviderRow): string {
  if (p.access_label) return p.access_label;
  let label = ACCESS_MODEL_FALLBACK[p.access_model] || p.access_model;
  if (p.requires_institutional_email && p.access_model !== "institutional_email_key") {
    label += " (Inst.)";
  } else if (p.paid_branches.length && p.access_model !== "paid_only") {
    label += " +Paid";
  }
  return label;
}

function statusPill(status: string): string {
  const label = STATUS_LABELS[status] || status;
  if (status === "READY" || status === "valid" || status === "merged") {
    return `<span class="pill ok">${esc(label)}</span>`;
  }
  if (status === "NEEDS_EMAIL" || status === "unverified" || status === "manual_cli") {
    return `<span class="pill warn">${esc(label)}</span>`;
  }
  return `<span class="pill err">${esc(label)}</span>`;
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
  busyRestoreFocus = captureFocusSnapshot();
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
    if (!captureFocusSnapshot() && busyRestoreFocus) {
      restoreFocusSnapshot(busyRestoreFocus);
    }
    busyRestoreFocus = null;
  }
}

async function refreshState(): Promise<void> {
  pendingClearVar = null;
  const payload = await callAppTool("setup_wizard_get_state", {});
  if (payload.providers) {
    state = payload as unknown as WizardState;
    if (draftValues["__SHARED_EMAIL__"] === undefined) {
      draftValues["__SHARED_EMAIL__"] = state.shared_email || "";
    }
    banner = null;
  } else if (payload.error) {
    banner = { kind: "err", text: String(payload.error) };
  } else {
    banner = { kind: "err", text: "Failed to load setup wizard state from sitaka-mcp." };
  }
  render();
}

function renderKeyCard(varName: string, title: string, signupFallback: string): string {
  if (!state) return "";
  const info = state.vars[varName] || { configured: false, display: "", signup_url: "", hint: "" };
  const signup = info.signup_url || signupFallback;
  const ping = pingResults[varName];
  const draft = draftValues[varName] ?? "";
  const hasDraft = draft.trim().length > 0;
  const canTest = hasDraft || info.configured;
  const testLabel = hasDraft ? "Test Key" : info.configured ? "Test Saved" : "Test Key";
  const isRevealed = revealedVars.has(varName);
  const confirmingClear = info.configured && pendingClearVar === varName;

  const clearControls = info.configured
    ? confirmingClear
      ? `<button type="button" class="btn danger" data-confirm-clear="${esc(varName)}" ${busy ? "disabled" : ""}>Confirm Clear</button>
         <button type="button" class="btn" data-cancel-clear="${esc(varName)}" ${busy ? "disabled" : ""}>Cancel</button>`
      : `<button type="button" class="btn" data-request-clear="${esc(varName)}" ${busy ? "disabled" : ""}>Clear</button>`
    : "";

  return `
    <div class="key-card" data-key-card="${esc(varName)}">
      <div class="key-head">
        <div>
          <strong>${esc(title)}</strong>
          <span class="muted"> (${esc(varName)})</span>
        </div>
        <div class="row">
          ${info.configured ? `<span class="pill ok">Set: ${esc(info.display)}</span>` : `<span class="pill warn">Not set</span>`}
          ${ping ? statusPill(ping.status) : ""}
          ${signup && canOpenLinks ? `<button type="button" class="btn" data-open-url="${esc(signup)}">Open Signup</button>` : ""}
        </div>
      </div>
      ${info.hint ? `<div class="muted" style="margin-bottom:6px">${esc(info.hint)}</div>` : ""}
      <div class="row">
        <input type="${isRevealed ? "text" : "password"}" aria-label="${esc(varName)} credential" placeholder="Paste ${esc(varName)}..." value="${esc(draft)}" data-draft-var="${esc(varName)}" />
        <button type="button" class="btn" data-toggle-vis="${esc(varName)}" aria-pressed="${isRevealed ? "true" : "false"}" ${busy ? "disabled" : ""}>${isRevealed ? "Hide" : "Show"}</button>
        <button type="button" class="btn" data-test-var="${esc(varName)}" ${busy || !canTest ? "disabled" : ""}>${testLabel}</button>
        <button type="button" class="btn primary" data-save-var="${esc(varName)}" ${busy || !hasDraft ? "disabled" : ""}>Save</button>
        ${clearControls}
      </div>
      ${confirmingClear ? `<div class="muted" style="margin-top:5px">Click Confirm Clear to remove ${esc(varName)} from .env.</div>` : ""}
      ${ping ? `<div class="muted" style="margin-top:5px">${esc(ping.message)}</div>` : ""}
    </div>
  `;
}

const STAGE2_VARS = new Set([
  "CORE_API_KEY",
  "NASA_ADS_API_KEY",
  "SCOPUS_API_KEY",
  "SPRINGER_API_KEY",
  "SERPAPI_API_KEY",
  "IEEE_API_KEY",
  "SEMANTIC_SCHOLAR_API_KEY",
  "WOS_API_KEY",
]);

function resolveProviderAction(p: ProviderRow): { tab: TabId; targetVar?: string; label: string } | null {
  if (!state || p.env_vars.length === 0) return null;
  const emailSet = new Set(state.shared_email_vars);
  if (p.id === "crossref") {
    if (state.modes.CROSSREF_MODE === "plus") {
      return { tab: "stage3", targetVar: "CROSSREF_PLUS_API_KEY", label: p.status === "READY" ? "Manage" : "Configure" };
    }
    return { tab: "stage1", targetVar: "__SHARED_EMAIL__", label: p.status === "READY" ? "Manage" : "Configure" };
  }
  if (p.id === "pubmed") {
    if (p.status === "NEEDS_EMAIL") {
      return { tab: "stage1", targetVar: "__SHARED_EMAIL__", label: "Configure" };
    }
    return { tab: "stage3", targetVar: "NCBI_API_KEY", label: "Manage" };
  }
  const stage2Var = p.env_vars.find((v) => STAGE2_VARS.has(v));
  if (stage2Var) {
    return { tab: "stage2", targetVar: stage2Var, label: p.status === "READY" ? "Manage" : "Configure" };
  }
  const emailVar = p.env_vars.find((v) => emailSet.has(v));
  if (emailVar) {
    return { tab: "stage1", targetVar: "__SHARED_EMAIL__", label: p.status === "READY" ? "Manage" : "Configure" };
  }
  const stage3Var = p.env_vars[0];
  return { tab: "stage3", targetVar: stage3Var, label: p.status === "READY" ? "Manage" : "Configure" };
}

function getFilteredProviders(): ProviderRow[] {
  if (!state) return [];
  const q = overviewQuery.trim().toLowerCase();
  return state.providers.filter((p) => {
    if (overviewFilter === "ready" && p.status !== "READY") return false;
    if (overviewFilter === "needs_setup" && p.status === "READY") return false;
    if (!q) return true;
    return (
      p.name.toLowerCase().includes(q) ||
      p.id.toLowerCase().includes(q) ||
      p.env_vars.some((v) => v.toLowerCase().includes(q)) ||
      formatAccessModel(p).toLowerCase().includes(q)
    );
  });
}

function renderOverviewTableContent(): string {
  if (!state) return "";
  const filtered = getFilteredProviders();
  if (filtered.length === 0) {
    return `
      <div class="empty-state">
        <p class="muted">No providers match the current filter${overviewQuery.trim() ? ` ("${esc(overviewQuery.trim())}")` : ""}.</p>
        <button type="button" class="btn" id="btn-reset-overview-filter">Reset Filters</button>
      </div>
    `;
  }

  const rowsHtml = filtered
    .map((p) => {
      const idx = state!.providers.indexOf(p) + 1;
      const action = resolveProviderAction(p);
      const actionHtml = action
        ? `<button type="button" class="btn" data-jump-tab="${action.tab}" data-jump-var="${esc(action.targetVar || "")}">${action.label}</button>`
        : `<span class="muted">No key needed</span>`;
      return `
      <tr>
        <td>${idx}</td>
        <td><strong>${esc(p.name)}</strong><div class="muted">${esc(p.id)}</div></td>
        <td>${esc(formatAccessModel(p))}</td>
        <td>${statusPill(p.status)}</td>
        <td><code>${esc(p.env_vars.join(", ") || "-")}</code></td>
        <td>${actionHtml}</td>
      </tr>
    `;
    })
    .join("");

  return `
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>#</th><th>Provider</th><th>Access Model</th><th>Status</th><th>Env Variable(s)</th><th>Action</th></tr>
        </thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>
  `;
}

function renderOverview(): string {
  if (!state) return "";
  const b = state.breakdown;
  const needsCount = state.total_providers - state.ready_count;

  return `
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <h2>25-Provider Status Overview</h2>
          <div class="muted">Active .env: <code>${esc(state.env_path)}</code></div>
        </div>
        <div class="muted">
          Tier: <strong>${esc(state.modes.SITAKA_TIER_MODE || "balanced")}</strong>
        </div>
      </div>
      <div class="summary-line">
        Free (No Key): <strong>${b.free_no_key ?? 0}</strong> ·
        Free Key: <strong>${b.free_personal_key ?? 0}</strong> ·
        Freemium: <strong>${b.freemium_key ?? 0}</strong> ·
        Inst. Email: <strong>${b.institutional_email_key ?? 0}</strong> ·
        Paid Only: <strong>${b.paid_only ?? 0}</strong>
      </div>
    </div>
    <div class="filter-bar">
      <input id="overview-search" type="search" aria-label="Filter providers by name, id, or env variable" placeholder="Filter by provider, id, or env variable..." value="${esc(overviewQuery)}" />
      <div class="filter-chips" role="group" aria-label="Filter by status">
        <button type="button" class="btn ${overviewFilter === "all" ? "active-chip" : ""}" data-overview-filter="all" aria-pressed="${overviewFilter === "all" ? "true" : "false"}">All (${state.total_providers})</button>
        <button type="button" class="btn ${overviewFilter === "needs_setup" ? "active-chip" : ""}" data-overview-filter="needs_setup" aria-pressed="${overviewFilter === "needs_setup" ? "true" : "false"}">Needs Setup (${needsCount})</button>
        <button type="button" class="btn ${overviewFilter === "ready" ? "active-chip" : ""}" data-overview-filter="ready" aria-pressed="${overviewFilter === "ready" ? "true" : "false"}">Ready (${state.ready_count})</button>
      </div>
    </div>
    <div id="overview-table-container">
      ${renderOverviewTableContent()}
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
      <div class="field-group" style="margin-top:10px">
        <label for="input-shared-email" class="muted">Academic / Polite-Pool Email</label>
        <div class="row">
          <input id="input-shared-email" type="email" placeholder="scholar@university.edu" value="${esc(val)}" data-draft-var="__SHARED_EMAIL__" />
          <button class="btn primary" id="btn-save-email" ${busy ? "disabled" : ""}>Apply Email to All 3 Vars</button>
        </div>
      </div>
      ${state.shared_email ? `<div class="muted" style="margin-top:8px">Current saved email: <strong>${esc(state.shared_email)}</strong></div>` : ""}
    </div>
  `;
}

function renderStage2(): string {
  if (!state) return "";
  const tier = draftValues["SITAKA_TIER_MODE"] ?? state.modes.SITAKA_TIER_MODE ?? "balanced";
  const provById = Object.fromEntries(state.providers.map((p) => [p.id, p]));
  const sections: Array<{ title: string; subtitle: string; ids: string[] }> = [
    {
      title: "Free Personal Key",
      subtitle: "Included in balanced and full tier modes. Free registration without paid plans.",
      ids: state.packages.free_key,
    },
    {
      title: "Freemium",
      subtitle: "Requires full tier mode; free-tier quotas apply.",
      ids: state.packages.freemium,
    },
    {
      title: "Institutional Email Required",
      subtitle: "Requires full tier mode; prioritizes institutional or organizational email domains.",
      ids: state.packages.institutional,
    },
    {
      title: "Paid Only",
      subtitle: "Requires full tier mode and a licensed Clarivate/WoS key.",
      ids: state.packages.paid,
    },
  ];

  const groupedHtml = sections
    .map((sec) => {
      const cards = sec.ids
        .map((pid) => {
          const p = provById[pid];
          if (!p) return "";
          return p.env_vars.map((v) => renderKeyCard(v, p.name, p.signup_url)).join("");
        })
        .join("");
      if (!cards) return "";
      return `
        <section class="stage-group">
          <div class="stage-group-head">
            <h3>${esc(sec.title)}</h3>
            <div class="muted">${esc(sec.subtitle)}</div>
          </div>
          ${cards}
        </section>
      `;
    })
    .join("");

  return `
    <div class="card">
      <h2>Stage 2/4: Global Tier Mode &amp; API Key Packages</h2>
      <div class="field-group" style="margin-top:8px">
        <label for="sel-tier-mode" class="muted">Global Tier Mode</label>
        <div class="row">
          <select id="sel-tier-mode">
            <option value="free" ${tier === "free" ? "selected" : ""}>free: 18 free providers only (zero API keys)</option>
            <option value="balanced" ${tier === "balanced" ? "selected" : ""}>balanced: + Free Personal Key (Recommended)</option>
            <option value="full" ${tier === "full" ? "selected" : ""}>full: All 25 providers including Freemium/Inst/Paid</option>
          </select>
          <button class="btn primary" id="btn-save-tier" ${busy ? "disabled" : ""}>Save Tier Mode</button>
        </div>
      </div>
    </div>
    ${groupedHtml}
  `;
}

function renderStage3(): string {
  if (!state) return "";
  const m = state.modes;
  const modeVal = (k: string): string | undefined => draftValues[k] ?? m[k];
  const wosDbVal = draftValues["WOS_DATABASE_ID"] ?? state.vars["WOS_DATABASE_ID"]?.display ?? "";
  const wosDefaultDb = modeVal("WOS_API_MODE") === "starter" ? "WOS" : "WOK";
  const provById = Object.fromEntries(state.providers.map((p) => [p.id, p]));
  const upgradeCards = state.packages.optional_upgrades
    .map((u) => renderKeyCard(u.var, `${provById[u.provider_id]?.name || u.provider_id} (Optional Upgrade)`, provById[u.provider_id]?.signup_url || ""))
    .join("");

  return `
    <div class="card">
      <h2>Stage 3/4: API Branch Modes</h2>
      <div class="grid-2" style="margin-top:8px">
        <div class="field-group">
          <label for="mode-CROSSREF_MODE" class="muted">CROSSREF_MODE</label>
          <select id="mode-CROSSREF_MODE" data-mode-key="CROSSREF_MODE">
            <option value="auto" ${modeVal("CROSSREF_MODE") === "auto" ? "selected" : ""}>auto (Plus if key set, else Polite Pool)</option>
            <option value="polite" ${modeVal("CROSSREF_MODE") === "polite" ? "selected" : ""}>polite (free email pool)</option>
            <option value="plus" ${modeVal("CROSSREF_MODE") === "plus" ? "selected" : ""}>plus (paid Metadata Plus)</option>
          </select>
        </div>
        <div class="field-group">
          <label for="mode-SEMANTIC_SCHOLAR_MODE" class="muted">SEMANTIC_SCHOLAR_MODE</label>
          <select id="mode-SEMANTIC_SCHOLAR_MODE" data-mode-key="SEMANTIC_SCHOLAR_MODE">
            <option value="auto" ${modeVal("SEMANTIC_SCHOLAR_MODE") === "auto" ? "selected" : ""}>auto (1 RPS key if set, else public)</option>
            <option value="public" ${modeVal("SEMANTIC_SCHOLAR_MODE") === "public" ? "selected" : ""}>public (free public pool)</option>
            <option value="key" ${modeVal("SEMANTIC_SCHOLAR_MODE") === "key" ? "selected" : ""}>key (require API key)</option>
          </select>
        </div>
        <div class="field-group">
          <label for="mode-SPRINGER_API_MODE" class="muted">SPRINGER_API_MODE</label>
          <select id="mode-SPRINGER_API_MODE" data-mode-key="SPRINGER_API_MODE">
            <option value="meta" ${modeVal("SPRINGER_API_MODE") === "meta" ? "selected" : ""}>meta (Metadata API v2)</option>
            <option value="openaccess" ${modeVal("SPRINGER_API_MODE") === "openaccess" ? "selected" : ""}>openaccess (OA API + PDF links)</option>
          </select>
        </div>
        <div class="field-group">
          <label for="mode-CORE_API_ENDPOINT" class="muted">CORE_API_ENDPOINT</label>
          <select id="mode-CORE_API_ENDPOINT" data-mode-key="CORE_API_ENDPOINT">
            <option value="works" ${modeVal("CORE_API_ENDPOINT") === "works" ? "selected" : ""}>works (/v3/search/works/)</option>
            <option value="outputs" ${modeVal("CORE_API_ENDPOINT") === "outputs" ? "selected" : ""}>outputs (/v3/search/outputs/)</option>
          </select>
        </div>
        <div class="field-group">
          <label for="mode-WOS_API_MODE" class="muted">WOS_API_MODE</label>
          <select id="mode-WOS_API_MODE" data-mode-key="WOS_API_MODE">
            <option value="expanded" ${modeVal("WOS_API_MODE") === "expanded" ? "selected" : ""}>expanded (paid WoS Expanded)</option>
            <option value="starter" ${modeVal("WOS_API_MODE") === "starter" ? "selected" : ""}>starter (WoS Starter 50/day trial)</option>
          </select>
        </div>
        <div class="field-group">
          <label for="mode-WOS_DATABASE_ID" class="muted">WOS_DATABASE_ID</label>
          <input id="mode-WOS_DATABASE_ID" type="text" data-mode-key="WOS_DATABASE_ID" placeholder="Default (${esc(wosDefaultDb)}) e.g. WOS, MEDLINE, BIOSIS" value="${esc(wosDbVal)}" />
        </div>
        <div class="field-group">
          <label for="mode-NASA_ADS_BASE_URL" class="muted">NASA_ADS_BASE_URL</label>
          <select id="mode-NASA_ADS_BASE_URL" data-mode-key="NASA_ADS_BASE_URL">
            <option value="https://api.scixplorer.org/v1/search/query" ${modeVal("NASA_ADS_BASE_URL") !== "adsabs" ? "selected" : ""}>scixplorer (default, stable SSL)</option>
            <option value="adsabs" ${modeVal("NASA_ADS_BASE_URL") === "adsabs" ? "selected" : ""}>adsabs (legacy mirror)</option>
          </select>
        </div>
      </div>
      <div style="margin-top:10px">
        <button class="btn primary" id="btn-save-branches" ${busy ? "disabled" : ""}>Save Branch Modes</button>
      </div>
    </div>
    <section class="stage-group">
      <div class="stage-group-head">
        <h3>Paid Branches, Institutional Tokens &amp; Optional Upgrades</h3>
        <div class="muted">OpenAIRE mode: <strong>${esc(m.OPENAIRE_MODE || "free")}</strong></div>
      </div>
      ${renderKeyCard("OPENALEX_API_KEY", "OpenAlex API Key ($1/day free vs $0.10/day anonymous)", "https://openalex.org/settings/api-key")}
      ${renderKeyCard("CROSSREF_PLUS_API_KEY", "Crossref Metadata Plus (Paid)", "https://manage.crossref.org/keys")}
      ${renderKeyCard("SCOPUS_INSTTOKEN", "Scopus Institutional Token (COMPLETE View)", "https://dev.elsevier.com/")}
      ${renderKeyCard("OPENAIRE_REFRESH_TOKEN", "OpenAIRE Refresh Token (1 month, 7,200 req/hr)", "https://develop.openaire.eu/personal-token")}
      ${renderKeyCard("OPENAIRE_CLIENT_ID", "OpenAIRE Registered Service Client ID", "https://develop.openaire.eu/apis")}
      ${renderKeyCard("OPENAIRE_CLIENT_SECRET", "OpenAIRE Registered Service Client Secret", "https://develop.openaire.eu/apis")}
      ${upgradeCards}
    </section>
  `;
}

function renderWarnings(warnings?: string[]): string {
  if (!warnings || warnings.length === 0) return "";
  return `
    <div class="banner warn" style="margin-top:8px">
      <strong>Warnings:</strong>
      <ul>${warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
    </div>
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
          <h3>Dry-Run Preview (Secrets Masked, Zero Files Modified)</h3>
          <div class="muted">Target host(s): ${(stage4Preview.hosts || []).map((h) => `<code>${esc(h.host)} -> ${esc(h.target)}</code>`).join(" · ")}</div>
          ${renderWarnings(stage4Preview.warnings)}
          <pre class="code">${esc(JSON.stringify(stage4Preview.preview || {}, null, 2))}</pre>
        </div>
      `
      : `<div class="banner err">${esc(stage4Preview.error || "Preview failed")}</div>${renderWarnings(stage4Preview.warnings)}`
    : "";

  const applyHtml = stage4ApplyResult
    ? `
      <div class="card">
        <h3>Apply Receipt</h3>
        ${renderWarnings(stage4ApplyResult.warnings)}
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
  const focusSnap = captureFocusSnapshot();
  const prevScrollY = window.scrollY;
  const prevShellScroll = root.scrollTop;

  if (!state) {
    if (banner?.kind === "err") {
      root.innerHTML = `
        <div class="card">
          <h2>Failed to Load Sitaka Setup Wizard</h2>
          <div class="banner err">${esc(banner.text)}</div>
          <div class="row">
            <button class="btn primary" id="btn-retry-init" ${busy ? "disabled" : ""}>Retry Connection</button>
          </div>
        </div>
      `;
      bindEvents();
      restoreFocusSnapshot(focusSnap);
    } else {
      root.innerHTML = `<div class="loading">Loading Sitaka Setup Wizard...</div>`;
    }
    return;
  }

  const tabs: Array<{ id: TabId; label: string }> = [
    { id: "overview", label: "Overview" },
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
        <h1>Sitaka Academic Research Suite: Setup Wizard</h1>
        <p class="subtitle">25 Academic Providers · 9 MCP Servers · Atomic .env &amp; Host Config Merge</p>
      </div>
      <div class="header-actions">
        <span class="pill ok">${state.ready_count}/${state.total_providers} Ready</span>
        <button class="btn" id="btn-refresh" ${busy ? "disabled" : ""}>Refresh</button>
      </div>
    </div>
    <div class="tabs" role="tablist" aria-label="Setup Wizard Stages">
      ${tabs
        .map(
          (t) =>
            `<button class="tab-btn ${activeTab === t.id ? "active" : ""}" id="tab-${t.id}" role="tab" aria-selected="${activeTab === t.id ? "true" : "false"}" aria-controls="wizard-tabpanel" tabindex="${activeTab === t.id ? "0" : "-1"}" data-tab="${t.id}">${esc(t.label)}</button>`,
        )
        .join("")}
    </div>
    ${banner ? `<div class="banner ${banner.kind}" role="status" aria-live="polite">${esc(banner.text)}</div>` : ""}
    <div id="wizard-tabpanel" role="tabpanel" aria-labelledby="tab-${activeTab}">
      ${body}
    </div>
  `;

  bindEvents();
  restoreFocusSnapshot(focusSnap);
  window.scrollTo(0, prevScrollY);
  root.scrollTop = prevShellScroll;
}

function bindOverviewTableActions(): void {
  root.querySelector("#btn-reset-overview-filter")?.addEventListener("click", () => {
    overviewFilter = "all";
    overviewQuery = "";
    render();
    root.querySelector<HTMLInputElement>("#overview-search")?.focus({ preventScroll: true });
  });

  root.querySelectorAll<HTMLButtonElement>("[data-jump-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.jumpTab as TabId | undefined;
      const targetVar = btn.dataset.jumpVar || "";
      if (!tab) return;
      activeTab = tab;
      banner = null;
      pendingClearVar = null;
      render();
      if (targetVar) {
        const targetEl = root.querySelector<HTMLElement>(`[data-draft-var="${CSS.escape(targetVar)}"]`);
        if (targetEl) {
          targetEl.scrollIntoView({ block: "center" });
          targetEl.focus({ preventScroll: true });
        }
      }
    });
  });
}

function bindEvents(): void {
  root.querySelector("#btn-retry-init")?.addEventListener("click", () => {
    banner = null;
    void refreshState();
  });

  const tablist = root.querySelector<HTMLElement>('[role="tablist"]');
  tablist?.addEventListener("keydown", (e: KeyboardEvent) => {
    const idx = TAB_IDS.indexOf(activeTab);
    if (idx < 0) return;
    let nextIdx = -1;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % TAB_IDS.length;
    else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + TAB_IDS.length) % TAB_IDS.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = TAB_IDS.length - 1;
    if (nextIdx >= 0) {
      e.preventDefault();
      activeTab = TAB_IDS[nextIdx];
      banner = null;
      pendingClearVar = null;
      render();
      root.querySelector<HTMLButtonElement>(`#tab-${activeTab}`)?.focus({ preventScroll: true });
    }
  });

  root.querySelectorAll<HTMLButtonElement>("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeTab = btn.dataset.tab as TabId;
      banner = null;
      pendingClearVar = null;
      render();
    });
  });

  root.querySelector("#btn-refresh")?.addEventListener("click", () => {
    void refreshState();
  });

  root.querySelector<HTMLInputElement>("#overview-search")?.addEventListener("input", (e) => {
    overviewQuery = (e.currentTarget as HTMLInputElement).value;
    const container = root.querySelector<HTMLElement>("#overview-table-container");
    if (container) {
      container.innerHTML = renderOverviewTableContent();
      bindOverviewTableActions();
    }
  });

  root.querySelectorAll<HTMLButtonElement>("[data-overview-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      overviewFilter = (btn.dataset.overviewFilter as OverviewFilter) || "all";
      render();
    });
  });

  bindOverviewTableActions();

  root.querySelectorAll<HTMLInputElement>("[data-draft-var]").forEach((inp) => {
    inp.addEventListener("input", () => {
      const k = inp.dataset.draftVar;
      if (!k) return;
      draftValues[k] = inp.value;
      const hasVal = inp.value.trim().length > 0;
      const escapedK = CSS.escape(k);
      const saveBtn = root.querySelector<HTMLButtonElement>(`[data-save-var="${escapedK}"]`);
      if (saveBtn) {
        saveBtn.disabled = busy || !hasVal;
      }
      const testBtn = root.querySelector<HTMLButtonElement>(`[data-test-var="${escapedK}"]`);
      if (testBtn && state) {
        const isConfigured = Boolean(state.vars[k]?.configured);
        testBtn.disabled = busy || (!hasVal && !isConfigured);
        testBtn.textContent = hasVal ? "Test Key" : isConfigured ? "Test Saved" : "Test Key";
      }
    });
  });

  root.querySelectorAll<HTMLButtonElement>("[data-toggle-vis]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const varName = btn.dataset.toggleVis;
      if (!varName) return;
      if (revealedVars.has(varName)) revealedVars.delete(varName);
      else revealedVars.add(varName);
      render();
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
      const isConfigured = Boolean(state?.vars[varName]?.configured);
      if (!val && !isConfigured) {
        banner = { kind: "warn", text: `Enter a value for ${varName} before testing.` };
        render();
        return;
      }
      const args: Record<string, unknown> = val
        ? { var: varName, value: val }
        : { var: varName, use_saved: true };
      if (varName === "OPENAIRE_CLIENT_ID") {
        const secDraft = (draftValues["OPENAIRE_CLIENT_SECRET"] || "").trim();
        if (secDraft) args.secondary_value = secDraft;
      }
      const res = await callAppTool("setup_wizard_test_key", args);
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
      if (!val) {
        banner = { kind: "warn", text: `Enter a value for ${varName} before saving, or use Clear to remove it.` };
        render();
        return;
      }
      const res = await callAppTool("setup_wizard_save_env", {
        updates: { [varName]: val },
      });
      if (res.ok && res.state) {
        state = res.state as WizardState;
        draftValues[varName] = "";
        pendingClearVar = null;
        banner = { kind: "ok", text: String(res.message || `${varName} saved.`) };
      } else {
        banner = { kind: "err", text: String(res.error || `Failed to save ${varName}.`) };
      }
      render();
    });
  });

  root.querySelectorAll<HTMLButtonElement>("[data-request-clear]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const varName = btn.dataset.requestClear || null;
      pendingClearVar = varName;
      render();
      if (varName) {
        root.querySelector<HTMLButtonElement>(`[data-cancel-clear="${CSS.escape(varName)}"]`)?.focus({ preventScroll: true });
      }
    });
  });

  root.querySelectorAll<HTMLButtonElement>("[data-cancel-clear]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const varName = btn.dataset.cancelClear || "";
      pendingClearVar = null;
      render();
      if (varName) {
        root.querySelector<HTMLButtonElement>(`[data-request-clear="${CSS.escape(varName)}"]`)?.focus({ preventScroll: true });
      }
    });
  });

  root.querySelectorAll<HTMLButtonElement>("[data-confirm-clear]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const varName = btn.dataset.confirmClear;
      if (!varName) return;
      const res = await callAppTool("setup_wizard_save_env", {
        updates: { [varName]: "" },
      });
      if (res.ok && res.state) {
        state = res.state as WizardState;
        draftValues[varName] = "";
        delete pingResults[varName];
        pendingClearVar = null;
        banner = { kind: "ok", text: `${varName} cleared from .env.` };
      } else {
        banner = { kind: "err", text: String(res.error || `Failed to clear ${varName}.`) };
      }
      render();
      root.querySelector<HTMLInputElement>(`[data-draft-var="${CSS.escape(varName)}"]`)?.focus({ preventScroll: true });
    });
  });

  root.querySelectorAll<HTMLInputElement | HTMLSelectElement>("[data-mode-key]").forEach((el) => {
    const handler = () => {
      const k = el.dataset.modeKey;
      if (k) draftValues[k] = el.value;
    };
    el.addEventListener("change", handler);
    if (el instanceof HTMLInputElement) {
      el.addEventListener("input", handler);
    }
  });

  root.querySelector("#btn-save-branches")?.addEventListener("click", async () => {
    const updates: Record<string, string> = {};
    root.querySelectorAll<HTMLInputElement | HTMLSelectElement>("[data-mode-key]").forEach((el) => {
      const k = el.dataset.modeKey;
      if (k) updates[k] = draftValues[k] ?? el.value;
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
      render();
    });
  });

  root.querySelectorAll<HTMLInputElement>("[data-host-id]").forEach((cb) => {
    cb.addEventListener("change", () => {
      const id = cb.dataset.hostId;
      if (!id) return;
      if (cb.checked) selectedHosts.add(id);
      else selectedHosts.delete(id);
      stage4ApplyResult = null;
      render();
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
