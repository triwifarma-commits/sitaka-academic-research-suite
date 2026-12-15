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
  "data-copy-text",
  "data-nav-tab",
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
let bulkTestProgress: string | null = null;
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
const pingTestedValues: Record<string, string> = {};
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
  stage4Preview = null;
  stage4ApplyResult = null;
  previewKey = "";
  const payload = await callAppTool("setup_wizard_get_state", {});
  if (payload.providers) {
    state = payload as unknown as WizardState;
    draftValues["__SHARED_EMAIL__"] = state.shared_email || "";
    banner = null;
  } else if (payload.error) {
    banner = { kind: "err", text: String(payload.error) };
  } else {
    banner = { kind: "err", text: "Failed to load setup wizard state from sitaka-mcp." };
  }
  render();
}

const ACADEMIC_KEY_HINTS: Record<string, string> = {
  CORE_API_KEY: "Free account with 1,000 searches/day and open-access full text.",
  NASA_ADS_API_KEY: "Free SciX / NASA ADS token for astronomy and physics (5,000 searches/day).",
  SCOPUS_API_KEY: "Free Elsevier developer key for Scopus search (20,000 requests/week).",
  SPRINGER_API_KEY: "Free Basic Plan gives 500 searches/day across Springer Nature journals.",
  SERPAPI_API_KEY: "Free SerpAPI plan includes 250 Google Scholar searches per month.",
  IEEE_API_KEY: "Requires a university or organization email (reviewed by IEEE on weekdays).",
  SEMANTIC_SCHOLAR_API_KEY: "Works free without a key; a dedicated key gives steady speed (institutional email preferred).",
  WOS_API_KEY: "Needs a Clarivate license, or use the free WoS Starter trial (50 searches/day).",
  OPENALEX_API_KEY: "Free account raises your daily OpenAlex budget 10x ($1/day vs $0.10 anonymous).",
  CROSSREF_PLUS_API_KEY: "Only needed if your institution subscribes to Crossref Metadata Plus.",
  SCOPUS_INSTTOKEN: "Optional Elsevier institutional token for full abstracts off-campus.",
  OPENAIRE_REFRESH_TOKEN: "Personal token valid for 1 month (raises OpenAIRE limit to 7,200 requests/hr).",
  OPENAIRE_CLIENT_ID: "Client ID from an OpenAIRE Registered Service (Basic) account.",
  OPENAIRE_CLIENT_SECRET: "Paired with Client ID above for OpenAIRE Registered Service access.",
  NCBI_API_KEY: "Free NCBI account raises PubMed speed from 3 to 10 requests/second.",
  ZENODO_ACCESS_TOKEN: "Free Zenodo token raises results per page from 25 to 100.",
  DOAJ_API_KEY: "Only for journal editors uploading to DOAJ. Searching DOAJ is already free.",
  OPENCITATIONS_ACCESS_TOKEN: "Optional free email token; OpenCitations already allows 180 requests/min without one.",
};

const ACADEMIC_MCP_DESCRIPTIONS: Record<string, string> = {
  "sitaka-mcp": "Main Sitaka tool covering 25 databases, SUPP.AI, and Maktabah Shamela.",
  "pubmed-mcp": "PubMed search and open-access biomedical PDFs.",
  "arxiv-mcp-server": "Download and read arXiv preprints locally.",
  "paper-search-mcp": "Extra multi-database search helper.",
  "serpapi-mcp": "Google Scholar search through SerpAPI.",
  "openalex-mcp": "Direct OpenAlex scholarly search.",
  "hal-mcp": "HAL French open archive (free, no account needed).",
  "scix-mcp": "NASA ADS / SciX astronomy and physics search.",
  "shamela-mcp": "8,000+ classical Arabic and Islamic books.",
};

const HOST_DISPLAY_NAMES: Record<string, string> = {
  antigravity: "Antigravity",
  hermes: "Hermes",
  claude: "Claude Code",
  codex: "Codex",
  cursor: "Cursor",
  windsurf: "Windsurf",
  gemini: "Gemini CLI",
  opencode: "OpenCode",
  copilot: "GitHub Copilot",
};

const TIER_LABELS: Record<string, string> = {
  free: "Free Only (18 databases)",
  balanced: "Balanced (Free + Personal Keys)",
  full: "Full (All 25 databases)",
};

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
  const hintText = ACADEMIC_KEY_HINTS[varName] || info.hint;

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
        </div>
        <div class="row">
          ${info.configured ? `<span class="pill ok">Saved: ${esc(info.display)}</span>` : `<span class="pill warn">Not set</span>`}
          ${ping ? statusPill(ping.status) : ""}
          ${signup && canOpenLinks ? `<button type="button" class="btn ghost" data-open-url="${esc(signup)}">Get Key</button>` : ""}
        </div>
      </div>
      ${hintText ? `<div class="muted mb-1">${esc(hintText)}</div>` : ""}
      <div class="row">
        <input type="${isRevealed ? "text" : "password"}" aria-label="${esc(title)} API key" placeholder="Paste your key here..." value="${esc(draft)}" data-draft-var="${esc(varName)}" />
        <button type="button" class="btn" data-toggle-vis="${esc(varName)}" aria-pressed="${isRevealed ? "true" : "false"}" ${busy || !hasDraft ? "disabled" : ""}>${isRevealed ? "Hide" : "Show"}</button>
        <button type="button" class="btn" data-test-var="${esc(varName)}" ${busy || !canTest ? "disabled" : ""}>${testLabel}</button>
        <button type="button" class="btn primary" data-save-var="${esc(varName)}" ${busy || !hasDraft ? "disabled" : ""}>Save</button>
        ${clearControls}
      </div>
      ${confirmingClear ? `<div class="muted mt-1">Click Confirm Clear to remove this saved key.</div>` : ""}
      ${ping ? `<div class="muted mt-1">${esc(ping.message)}</div>` : ""}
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
        : `<span class="muted">Ready to use</span>`;
      return `
      <tr>
        <td>${idx}</td>
        <td><strong>${esc(p.name)}</strong></td>
        <td>${esc(formatAccessModel(p))}</td>
        <td>${statusPill(p.status)}</td>
        <td>${actionHtml}</td>
      </tr>
    `;
    })
    .join("");

  return `
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>#</th><th>Database</th><th>Access</th><th>Status</th><th>Action</th></tr>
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
  const tierKey = state.modes.SITAKA_TIER_MODE || "balanced";
  const tierLabel = TIER_LABELS[tierKey] || tierKey;

  return `
    <div class="card">
      <div class="row row-between">
        <div>
          <h2>Scholarly Databases Overview</h2>
          <p class="guide-note">Start with Step 1 (Email) to activate 18 free databases right away. Steps 2 and 3 are optional.</p>
        </div>
        <div class="muted">
          Access Level: <strong>${esc(tierLabel)}</strong>
        </div>
      </div>
      <div class="summary-line">
        Free (No Key): <strong>${b.free_no_key ?? 0}</strong> ·
        Free Key: <strong>${b.free_personal_key ?? 0}</strong> ·
        Freemium: <strong>${b.freemium_key ?? 0}</strong> ·
        Inst. Email: <strong>${b.institutional_email_key ?? 0}</strong> ·
        Paid Only: <strong>${b.paid_only ?? 0}</strong>
      </div>
      <details class="tech-details">
        <summary>Technical details</summary>
        <div class="tech-details-body">
          Settings file: <code>${esc(state.env_path)}</code> · Mode: <code>${esc(tierKey)}</code>
        </div>
      </details>
    </div>
    <div class="filter-bar">
      <input id="overview-search" type="search" aria-label="Search scholarly databases" placeholder="Search databases by name or access type..." value="${esc(overviewQuery)}" />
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
  const trimmedVal = val.trim();
  const savedEmail = (state.shared_email || "").trim();
  const canApply = trimmedVal.length > 0 && trimmedVal !== savedEmail;
  const confirmingClear = Boolean(savedEmail) && pendingClearVar === "__SHARED_EMAIL__";
  const clearControls = savedEmail
    ? confirmingClear
      ? `<button type="button" class="btn danger" id="btn-confirm-clear-email" ${busy ? "disabled" : ""}>Confirm Clear</button>
         <button type="button" class="btn" id="btn-cancel-clear-email" ${busy ? "disabled" : ""}>Cancel</button>`
      : `<button type="button" class="btn" id="btn-request-clear-email" ${busy ? "disabled" : ""}>Clear</button>`
    : "";

  return `
    <div class="card">
      <div class="key-head">
        <h2>Step 1: Add Your Email (Recommended)</h2>
        <div>
          ${savedEmail ? `<span class="pill ok">Saved: ${esc(savedEmail)}</span>` : `<span class="pill warn">Not set</span>`}
        </div>
      </div>
      <p class="guide-note">
        15 free databases already work without any setup. Adding one active email activates
        Unpaywall, Crossref, and PubMed so 18 free databases are ready to search.
      </p>
      <div class="field-group mt-2">
        <label for="input-shared-email" class="field-label">Your Email Address</label>
        <div class="row">
          <input id="input-shared-email" type="email" placeholder="name@university.edu" value="${esc(val)}" data-draft-var="__SHARED_EMAIL__" />
          <button type="button" class="btn primary" id="btn-save-email" ${busy || !canApply ? "disabled" : ""}>Save Email</button>
          ${clearControls}
        </div>
      </div>
      ${confirmingClear ? `<div class="muted mt-1">Click Confirm Clear to remove your saved email.</div>` : ""}
      <details class="tech-details">
        <summary>Technical details</summary>
        <div class="tech-details-body">
          Applies your email to: ${state.shared_email_vars.map((v) => `<code>${esc(v)}</code>`).join(", ")}.
        </div>
      </details>
    </div>
  `;
}

const BRANCH_MODE_KEYS = [
  "CROSSREF_MODE",
  "SEMANTIC_SCHOLAR_MODE",
  "SPRINGER_API_MODE",
  "CORE_API_ENDPOINT",
  "WOS_API_MODE",
  "WOS_DATABASE_ID",
  "NASA_ADS_BASE_URL",
] as const;

function hasBranchModeChanges(): boolean {
  if (!state) return false;
  const savedWosDb = (state.vars["WOS_DATABASE_ID"]?.display || "").trim();
  for (const k of BRANCH_MODE_KEYS) {
    if (draftValues[k] === undefined) continue;
    const nextVal = draftValues[k].trim();
    if (k === "WOS_DATABASE_ID") {
      if (nextVal !== savedWosDb) return true;
    } else if (nextVal !== (state.modes[k] ?? "").trim()) {
      return true;
    }
  }
  return false;
}

function getStageConfiguredKeys(tab: "stage2" | "stage3"): string[] {
  if (!state) return [];
  const candidates: string[] = [];
  if (tab === "stage2") {
    const provById = Object.fromEntries(state.providers.map((p) => [p.id, p]));
    const ids = [
      ...state.packages.free_key,
      ...state.packages.freemium,
      ...state.packages.institutional,
      ...state.packages.paid,
    ];
    for (const pid of ids) {
      const p = provById[pid];
      if (p) candidates.push(...p.env_vars);
    }
  } else {
    candidates.push(
      "OPENALEX_API_KEY",
      "CROSSREF_PLUS_API_KEY",
      "SCOPUS_INSTTOKEN",
      "OPENAIRE_REFRESH_TOKEN",
      "OPENAIRE_CLIENT_ID",
      ...state.packages.optional_upgrades.map((u) => u.var),
    );
    if (!state.vars["OPENAIRE_CLIENT_ID"]?.configured) {
      candidates.push("OPENAIRE_CLIENT_SECRET");
    }
  }
  const seen = new Set<string>();
  return candidates.filter((v) => {
    if (seen.has(v)) return false;
    seen.add(v);
    return Boolean(state?.vars[v]?.configured);
  });
}

function renderStage2(): string {
  if (!state) return "";
  const savedTier = state.modes.SITAKA_TIER_MODE || "balanced";
  const tier = draftValues["SITAKA_TIER_MODE"] ?? savedTier;
  const tierChanged = tier !== savedTier;
  const configuredKeys = getStageConfiguredKeys("stage2");
  const testAllLabel = bulkTestProgress
    ? `Testing (${bulkTestProgress})...`
    : `Test All Saved (${configuredKeys.length})`;
  const provById = Object.fromEntries(state.providers.map((p) => [p.id, p]));
  const sections: Array<{ title: string; subtitle: string; bandClass: string; ids: string[] }> = [
    {
      title: "Free Personal Key",
      subtitle: "Free registration, no payment required. Works in Balanced and Full access levels.",
      bandClass: "band-ok",
      ids: state.packages.free_key,
    },
    {
      title: "Freemium",
      subtitle: "Free daily or monthly quota. Switch Access Level to Full to include these.",
      bandClass: "band-info",
      ids: state.packages.freemium,
    },
    {
      title: "Institutional Email Required",
      subtitle: "Requires or prioritizes a university or research organization email.",
      bandClass: "band-warn",
      ids: state.packages.institutional,
    },
    {
      title: "Paid Only",
      subtitle: "Requires a licensed institutional subscription (or free Starter trial).",
      bandClass: "band-err",
      ids: state.packages.paid,
    },
  ];

  const techPairs: Array<{ name: string; vars: string[] }> = [];
  const groupedHtml = sections
    .map((sec) => {
      const cards = sec.ids
        .map((pid) => {
          const p = provById[pid];
          if (!p) return "";
          if (p.env_vars.length) techPairs.push({ name: p.name, vars: p.env_vars });
          return p.env_vars.map((v) => renderKeyCard(v, p.name, p.signup_url)).join("");
        })
        .join("");
      if (!cards) return "";
      return `
        <section class="stage-group">
          <div class="section-band ${sec.bandClass}">
            <h3>${esc(sec.title)}</h3>
            <div class="band-sub">${esc(sec.subtitle)}</div>
          </div>
          ${cards}
        </section>
      `;
    })
    .join("");

  return `
    <div class="card">
      <div class="section-toolbar">
        <div>
          <h2>Step 2: Add API Keys (Optional)</h2>
          <p class="guide-note">Skip this step if 18 free databases are enough. Add keys below to include more databases.</p>
        </div>
        <button type="button" class="btn" id="btn-test-all-saved" ${busy || configuredKeys.length === 0 ? "disabled" : ""}>${esc(testAllLabel)}</button>
      </div>
      <div class="field-group mt-2">
        <label for="sel-tier-mode" class="field-label">Database Access Level</label>
        <div class="row">
          <select id="sel-tier-mode">
            <option value="free" ${tier === "free" ? "selected" : ""}>Free only (18 databases, no keys needed)</option>
            <option value="balanced" ${tier === "balanced" ? "selected" : ""}>Balanced: Free + Free Personal Keys (Recommended)</option>
            <option value="full" ${tier === "full" ? "selected" : ""}>Full: All 25 databases (includes Freemium, Institutional, and Paid)</option>
          </select>
          <button type="button" class="btn primary" id="btn-save-tier" ${busy || !tierChanged ? "disabled" : ""}>Save Access Level</button>
        </div>
      </div>
    </div>
    ${groupedHtml}
    <details class="tech-details mt-3">
      <summary>Technical details (environment variables)</summary>
      <div class="tech-details-body">
        <div>Access level variable: <code>SITAKA_TIER_MODE</code></div>
        <ul class="tech-list">
          ${techPairs.map((tp) => `<li>${esc(tp.name)}: ${tp.vars.map((v) => `<code>${esc(v)}</code>`).join(", ")}</li>`).join("")}
        </ul>
      </div>
    </details>
  `;
}

const OPENAIRE_MODE_LABELS: Record<string, string> = {
  free: "Free",
  refresh_token: "Refresh Token",
  access_token: "Access Token",
  registered_basic: "Registered Service (Basic)",
};

function renderStage3(): string {
  if (!state) return "";
  const m = state.modes;
  const modeVal = (k: string): string | undefined => draftValues[k] ?? m[k];
  const wosDbVal = draftValues["WOS_DATABASE_ID"] ?? state.vars["WOS_DATABASE_ID"]?.display ?? "";
  const wosDefaultDb = modeVal("WOS_API_MODE") === "starter" ? "WOS" : "WOK";
  const branchesChanged = hasBranchModeChanges();
  const configuredKeys = getStageConfiguredKeys("stage3");
  const testAllLabel = bulkTestProgress
    ? `Testing (${bulkTestProgress})...`
    : `Test All Saved (${configuredKeys.length})`;
  const openaireModeLabel = OPENAIRE_MODE_LABELS[m.OPENAIRE_MODE || "free"] || (m.OPENAIRE_MODE || "Free");
  const provById = Object.fromEntries(state.providers.map((p) => [p.id, p]));
  const upgradeCards = state.packages.optional_upgrades
    .map((u) => renderKeyCard(u.var, provById[u.provider_id]?.name || u.provider_id, provById[u.provider_id]?.signup_url || ""))
    .join("");

  return `
    <div class="card">
      <h2>Step 3: Advanced Settings (Optional)</h2>
      <p class="guide-note">Default settings work well for most researchers. Change these only if you have a paid plan or want higher free speed limits.</p>
      <div class="grid-2 mt-2">
        <div class="field-group">
          <label for="mode-CROSSREF_MODE" class="field-label">Crossref Access</label>
          <select id="mode-CROSSREF_MODE" data-mode-key="CROSSREF_MODE">
            <option value="auto" ${modeVal("CROSSREF_MODE") === "auto" ? "selected" : ""}>Automatic (uses Metadata Plus if saved, else free)</option>
            <option value="polite" ${modeVal("CROSSREF_MODE") === "polite" ? "selected" : ""}>Free email pool only</option>
            <option value="plus" ${modeVal("CROSSREF_MODE") === "plus" ? "selected" : ""}>Paid Metadata Plus only</option>
          </select>
        </div>
        <div class="field-group">
          <label for="mode-SEMANTIC_SCHOLAR_MODE" class="field-label">Semantic Scholar Access</label>
          <select id="mode-SEMANTIC_SCHOLAR_MODE" data-mode-key="SEMANTIC_SCHOLAR_MODE">
            <option value="auto" ${modeVal("SEMANTIC_SCHOLAR_MODE") === "auto" ? "selected" : ""}>Automatic (uses key if saved, else free public)</option>
            <option value="public" ${modeVal("SEMANTIC_SCHOLAR_MODE") === "public" ? "selected" : ""}>Free public access only</option>
            <option value="key" ${modeVal("SEMANTIC_SCHOLAR_MODE") === "key" ? "selected" : ""}>Require personal API key</option>
          </select>
        </div>
        <div class="field-group">
          <label for="mode-SPRINGER_API_MODE" class="field-label">Springer Nature Content</label>
          <select id="mode-SPRINGER_API_MODE" data-mode-key="SPRINGER_API_MODE">
            <option value="meta" ${modeVal("SPRINGER_API_MODE") === "meta" ? "selected" : ""}>Article metadata (all journals)</option>
            <option value="openaccess" ${modeVal("SPRINGER_API_MODE") === "openaccess" ? "selected" : ""}>Open-access articles and PDF links</option>
          </select>
        </div>
        <div class="field-group">
          <label for="mode-CORE_API_ENDPOINT" class="field-label">CORE Search Scope</label>
          <select id="mode-CORE_API_ENDPOINT" data-mode-key="CORE_API_ENDPOINT">
            <option value="works" ${modeVal("CORE_API_ENDPOINT") === "works" ? "selected" : ""}>Published works (recommended)</option>
            <option value="outputs" ${modeVal("CORE_API_ENDPOINT") === "outputs" ? "selected" : ""}>Repository outputs</option>
          </select>
        </div>
        <div class="field-group">
          <label for="mode-WOS_API_MODE" class="field-label">Web of Science Plan</label>
          <select id="mode-WOS_API_MODE" data-mode-key="WOS_API_MODE">
            <option value="expanded" ${modeVal("WOS_API_MODE") === "expanded" ? "selected" : ""}>Paid Expanded subscription</option>
            <option value="starter" ${modeVal("WOS_API_MODE") === "starter" ? "selected" : ""}>Free Starter trial (50 searches/day)</option>
          </select>
        </div>
        <div class="field-group">
          <label for="mode-WOS_DATABASE_ID" class="field-label">Web of Science Collection</label>
          <input id="mode-WOS_DATABASE_ID" type="text" data-mode-key="WOS_DATABASE_ID" placeholder="Default (${esc(wosDefaultDb)}) e.g. WOS, MEDLINE, BIOSIS" value="${esc(wosDbVal)}" />
        </div>
        <div class="field-group">
          <label for="mode-NASA_ADS_BASE_URL" class="field-label">NASA ADS / SciX Server</label>
          <select id="mode-NASA_ADS_BASE_URL" data-mode-key="NASA_ADS_BASE_URL">
            <option value="https://api.scixplorer.org/v1/search/query" ${modeVal("NASA_ADS_BASE_URL") !== "adsabs" ? "selected" : ""}>SciXplorer (recommended)</option>
            <option value="adsabs" ${modeVal("NASA_ADS_BASE_URL") === "adsabs" ? "selected" : ""}>Legacy ADS mirror</option>
          </select>
        </div>
      </div>
      <div class="mt-2">
        <button type="button" class="btn primary" id="btn-save-branches" ${busy || !branchesChanged ? "disabled" : ""}>Save Advanced Settings</button>
      </div>
      <details class="tech-details">
        <summary>Technical details (settings variables)</summary>
        <div class="tech-details-body">
          Variables: <code>CROSSREF_MODE</code>, <code>SEMANTIC_SCHOLAR_MODE</code>, <code>SPRINGER_API_MODE</code>, <code>CORE_API_ENDPOINT</code>, <code>WOS_API_MODE</code>, <code>WOS_DATABASE_ID</code>, <code>NASA_ADS_BASE_URL</code>.
        </div>
      </details>
    </div>
    <section class="stage-group">
      <div class="section-band band-ok section-toolbar">
        <div>
          <h3>Optional Free Rate-Limit Upgrades</h3>
          <div class="band-sub">Free accounts that raise daily limits and results per page.</div>
        </div>
        <button type="button" class="btn" id="btn-test-all-saved" ${busy || configuredKeys.length === 0 ? "disabled" : ""}>${esc(testAllLabel)}</button>
      </div>
      ${renderKeyCard("OPENALEX_API_KEY", "OpenAlex", "https://openalex.org/settings/api-key")}
      ${upgradeCards}
    </section>
    <section class="stage-group">
      <div class="section-band band-warn">
        <h3>Paid Branches &amp; Institutional Access</h3>
        <div class="band-sub">Only needed if your university or lab provides paid tokens. OpenAIRE status: <strong>${esc(openaireModeLabel)}</strong>.</div>
      </div>
      ${renderKeyCard("CROSSREF_PLUS_API_KEY", "Crossref Metadata Plus", "https://manage.crossref.org/keys")}
      ${renderKeyCard("SCOPUS_INSTTOKEN", "Scopus Institutional Token", "https://dev.elsevier.com/")}
      ${renderKeyCard("OPENAIRE_REFRESH_TOKEN", "OpenAIRE Refresh Token", "https://develop.openaire.eu/personal-token")}
      ${renderKeyCard("OPENAIRE_CLIENT_ID", "OpenAIRE Registered Service Client ID", "https://develop.openaire.eu/apis")}
      ${renderKeyCard("OPENAIRE_CLIENT_SECRET", "OpenAIRE Registered Service Client Secret", "https://develop.openaire.eu/apis")}
    </section>
    <details class="tech-details mt-3">
      <summary>Technical details (upgrade &amp; token variables)</summary>
      <div class="tech-details-body">
        Variables: <code>OPENALEX_API_KEY</code>, <code>NCBI_API_KEY</code>, <code>ZENODO_ACCESS_TOKEN</code>, <code>DOAJ_API_KEY</code>, <code>OPENCITATIONS_ACCESS_TOKEN</code>, <code>CROSSREF_PLUS_API_KEY</code>, <code>SCOPUS_INSTTOKEN</code>, <code>OPENAIRE_REFRESH_TOKEN</code>, <code>OPENAIRE_CLIENT_ID</code>, <code>OPENAIRE_CLIENT_SECRET</code>.
      </div>
    </details>
  `;
}

function renderWarnings(warnings?: string[]): string {
  if (!warnings || warnings.length === 0) return "";
  return `
    <div class="banner warn mt-2">
      <strong>Warnings:</strong>
      <ul>${warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
    </div>
  `;
}

const MANUAL_CLI_HOSTS = new Set(["hermes", "codex"]);

async function copyText(text: string): Promise<boolean> {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fallback for sandboxed iframes where clipboard API is restricted.
    }
  }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.style.position = "fixed";
  ta.style.opacity = "0";
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  document.body.removeChild(ta);
  return ok;
}

function renderStage4(): string {
  if (!state) return "";
  const pre = state.mcp_prereqs;
  const missingTools: string[] = [];
  if (!pre.uv || !pre.uvx) missingTools.push("uv/uvx (needed for arXiv and Paper Search)");
  if (!pre.git) missingTools.push("git (needed for PubMed PDF tool)");
  if (!pre.npx) missingTools.push("Node.js / npx (needed for NASA ADS SciX tool)");

  const mcpChecks = state.mcp_catalog
    .map((m) => {
      const isChecked = selectedMcps.has(m.id);
      const desc = ACADEMIC_MCP_DESCRIPTIONS[m.id] || m.description;
      return `
      <label class="check-item ${isChecked ? "checked" : ""}">
        <input type="checkbox" data-mcp-id="${esc(m.id)}" ${isChecked ? "checked" : ""} />
        <div>
          <strong>${esc(m.id)}</strong>
          <div class="muted">${esc(desc)}</div>
        </div>
      </label>
    `;
    })
    .join("");

  const hostChecks = state.host_catalog
    .map((h) => {
      const isChecked = selectedHosts.has(h.id);
      const displayName = HOST_DISPLAY_NAMES[h.id] || h.id;
      const modeHint = MANUAL_CLI_HOSTS.has(h.id) ? "Setup via terminal command" : "Automatic setup";
      return `
      <label class="check-item ${isChecked ? "checked" : ""}">
        <input type="checkbox" data-host-id="${esc(h.id)}" ${isChecked ? "checked" : ""} />
        <div>
          <strong>${esc(displayName)}</strong>
          <div class="muted">${esc(modeHint)}</div>
        </div>
      </label>
    `;
    })
    .join("");

  const hasSelection = selectedMcps.size > 0 && selectedHosts.size > 0;
  const previewCurrent = hasSelection && stage4Preview?.ok && previewKey === currentSelectionKey();

  const manualPreviewCmds: Array<{ host: string; command: string }> = [];
  if (stage4Preview?.ok && stage4Preview.preview) {
    for (const [host, entry] of Object.entries(stage4Preview.preview)) {
      if (entry && typeof entry === "object" && (entry as Record<string, unknown>).mode === "manual_cli") {
        const cmd = (entry as Record<string, unknown>).command;
        if (typeof cmd === "string" && cmd.trim()) {
          manualPreviewCmds.push({ host, command: cmd.trim() });
        }
      }
    }
  }

  const previewHtml = stage4Preview
    ? stage4Preview.ok
      ? `
        <div class="card" id="stage4-preview">
          <div class="section-toolbar">
            <div>
              <h3>Setup Preview (Nothing Changed Yet)</h3>
              <p class="guide-note">
                Ready to connect <strong>${(stage4Preview.mcps || []).length}</strong> tool(s) to
                <strong>${(stage4Preview.hosts || []).map((h) => esc(HOST_DISPLAY_NAMES[h.host] || h.host)).join(", ")}</strong>.
                API keys are hidden in this preview.
              </p>
            </div>
            <div class="row">
              ${manualPreviewCmds
                .map(
                  (c) =>
                    `<button type="button" class="btn" data-copy-text="${esc(c.command)}" data-copy-label="${esc(HOST_DISPLAY_NAMES[c.host] || c.host)} terminal command">Copy ${esc(HOST_DISPLAY_NAMES[c.host] || c.host)} Command</button>`,
                )
                .join("")}
              <button type="button" class="btn" id="btn-copy-preview">Copy Preview JSON</button>
            </div>
          </div>
          ${renderWarnings(stage4Preview.warnings)}
          <details class="tech-details">
            <summary>Show technical JSON preview &amp; file paths</summary>
            <div class="tech-details-body">
              <div class="mb-1">Target files: ${(stage4Preview.hosts || []).map((h) => `<code>${esc(h.host)} -> ${esc(h.target)}</code>`).join(" · ")}</div>
              <pre class="code">${esc(JSON.stringify(stage4Preview.preview || {}, null, 2))}</pre>
            </div>
          </details>
        </div>
      `
      : `<div class="banner err" id="stage4-preview" role="alert">${esc(stage4Preview.error || "Preview failed")}</div>${renderWarnings(stage4Preview.warnings)}`
    : "";

  const applyHtml = stage4ApplyResult
    ? `
      <div class="card" id="stage4-receipt">
        <h3>Setup Results</h3>
        ${renderWarnings(stage4ApplyResult.warnings)}
        ${(stage4ApplyResult.results || [])
          .map((r) => {
            const cmdMatch = r.status === "manual_cli" ? r.message.match(/'(sitaka-research [^']+)'/) : null;
            const hostName = HOST_DISPLAY_NAMES[r.host] || r.host;
            const copyBtn = cmdMatch
              ? `<button type="button" class="btn" data-copy-text="${esc(cmdMatch[1])}" data-copy-label="${esc(hostName)} terminal command">Copy Command</button>`
              : "";
            return `
            <div class="row mt-1">
              ${statusPill(r.status)}
              <strong>${esc(hostName)}</strong>
              <span class="muted">${esc(r.message)}${r.backup_path ? ` (backup saved)` : ""}</span>
              ${copyBtn}
            </div>
          `;
          })
          .join("")}
      </div>
    `
    : "";

  return `
    <div class="card">
      <h2>Step 4: Connect to Your AI App</h2>
      <p class="guide-note">Choose which research tools to install and which AI apps you use. Click Preview Setup first, then click Apply Setup.</p>
      ${
        missingTools.length > 0
          ? `<div class="banner warn mt-2"><strong>Optional helper tools not found:</strong><ul>${missingTools.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>`
          : ""
      }
      <section class="stage-group">
        <div class="section-band band-info section-toolbar">
          <div>
            <h3>Select MCP Server(s)</h3>
            <div class="band-sub">Pick the research tools you want available in your AI assistant.</div>
          </div>
          <div class="row">
            <button type="button" class="btn ghost" id="btn-mcp-select-all" ${busy ? "disabled" : ""}>Select All</button>
            <button type="button" class="btn ghost" id="btn-mcp-reset" ${busy ? "disabled" : ""}>Reset</button>
          </div>
        </div>
        <div class="check-list">${mcpChecks}</div>
      </section>
      <section class="stage-group">
        <div class="section-band band-info section-toolbar">
          <div>
            <h3>Select Target AI Agent Host(s)</h3>
            <div class="band-sub">Pick the AI app(s) where Sitaka should be registered.</div>
          </div>
          <div class="row">
            <button type="button" class="btn ghost" id="btn-host-select-all" ${busy ? "disabled" : ""}>Select All</button>
            <button type="button" class="btn ghost" id="btn-host-reset" ${busy ? "disabled" : ""}>Reset</button>
          </div>
        </div>
        <div class="check-list">${hostChecks}</div>
      </section>
      <div class="row mt-3">
        <button type="button" class="btn" id="btn-preview-mcp" ${busy || !hasSelection ? "disabled" : ""}>Preview Setup</button>
        <button type="button" class="btn primary" id="btn-apply-mcp" ${busy || !previewCurrent ? "disabled" : ""}>Apply Setup</button>
        ${
          !hasSelection
            ? `<span class="muted">Select at least 1 tool and 1 AI app.</span>`
            : !previewCurrent
              ? `<span class="muted">Click Preview Setup first to enable Apply Setup.</span>`
              : ""
        }
      </div>
      <details class="tech-details">
        <summary>Technical details (system check &amp; config file paths)</summary>
        <div class="tech-details-body">
          <div class="row mb-1">
            <span class="pill ${pre.uv && pre.uvx ? "ok" : "warn"}">uv/uvx: ${pre.uv && pre.uvx ? "OK" : "Missing"}</span>
            <span class="pill ${pre.git ? "ok" : "warn"}">git: ${pre.git ? "OK" : "Missing"}</span>
            <span class="pill ${pre.npx ? "ok" : "warn"}">npx: ${pre.npx ? "OK" : "Missing"}</span>
          </div>
          <ul class="tech-list">
            ${state.host_catalog.map((h) => `<li>${esc(HOST_DISPLAY_NAMES[h.id] || h.id)}: <code>${esc(h.target)}</code></li>`).join("")}
          </ul>
        </div>
      </details>
    </div>
    ${previewHtml}
    ${applyHtml}
  `;
}

function renderStepFooter(): string {
  const navMap: Record<TabId, { prev?: { id: TabId; label: string }; next?: { id: TabId; label: string } }> = {
    overview: { next: { id: "stage1", label: "Start Setup: Step 1 (Email)" } },
    stage1: {
      prev: { id: "overview", label: "Back to Overview" },
      next: { id: "stage2", label: "Next: API Keys (Optional)" },
    },
    stage2: {
      prev: { id: "stage1", label: "Previous: Email" },
      next: { id: "stage3", label: "Next: Advanced (Optional)" },
    },
    stage3: {
      prev: { id: "stage2", label: "Previous: API Keys" },
      next: { id: "stage4", label: "Next: Connect AI App" },
    },
    stage4: {
      prev: { id: "stage3", label: "Previous: Advanced" },
      next: { id: "overview", label: "Finish: View Overview" },
    },
  };
  const cfg = navMap[activeTab];
  return `
    <nav class="step-footer" aria-label="Step navigation">
      <div>
        ${cfg.prev ? `<button type="button" class="btn" data-nav-tab="${cfg.prev.id}">${esc(cfg.prev.label)}</button>` : ""}
      </div>
      <div>
        ${cfg.next ? `<button type="button" class="btn primary" data-nav-tab="${cfg.next.id}">${esc(cfg.next.label)}</button>` : ""}
      </div>
    </nav>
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
          <div class="banner err" role="alert">${esc(banner.text)}</div>
          <div class="row">
            <button type="button" class="btn primary" id="btn-retry-init" ${busy ? "disabled" : ""}>Retry Connection</button>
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
    { id: "stage2", label: "2. API Keys" },
    { id: "stage3", label: "3. Advanced" },
    { id: "stage4", label: "4. Connect AI" },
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
        <h1>Sitaka Setup Wizard</h1>
        <p class="subtitle">Connect 25 scholarly databases and AI research tools in 4 simple steps.</p>
      </div>
      <div class="header-actions">
        <span class="pill ok">${state.ready_count}/${state.total_providers} Ready</span>
        <button type="button" class="btn" id="btn-refresh" ${busy ? "disabled" : ""}>Refresh</button>
      </div>
    </div>
    <div class="tabs" role="tablist" aria-label="Setup Wizard Stages">
      ${tabs
        .map(
          (t) =>
            `<button type="button" class="tab-btn ${activeTab === t.id ? "active" : ""}" id="tab-${t.id}" role="tab" aria-selected="${activeTab === t.id ? "true" : "false"}" aria-controls="wizard-tabpanel" tabindex="${activeTab === t.id ? "0" : "-1"}" data-tab="${t.id}">${esc(t.label)}</button>`,
        )
        .join("")}
    </div>
    ${banner ? `<div class="banner ${banner.kind}" role="${banner.kind === "err" ? "alert" : "status"}" aria-live="${banner.kind === "err" ? "assertive" : "polite"}">${esc(banner.text)}</div>` : ""}
    <div id="wizard-tabpanel" role="tabpanel" aria-labelledby="tab-${activeTab}">
      ${body}
      ${renderStepFooter()}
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

async function runBulkTestSaved(vars: string[]): Promise<void> {
  if (vars.length === 0) return;
  busyRestoreFocus = captureFocusSnapshot();
  busy = true;
  let validCount = 0;
  let invalidCount = 0;
  let unverifiedCount = 0;
  let errorCount = 0;
  try {
    for (let i = 0; i < vars.length; i += 1) {
      const varName = vars[i];
      bulkTestProgress = `${i + 1}/${vars.length}: ${varName}`;
      render();
      try {
        const res = await app.callServerTool({
          name: "setup_wizard_test_key",
          arguments: { var: varName, use_saved: true },
        });
        const payload = parseToolPayload(res as { structuredContent?: unknown; content?: Array<{ type: string; text?: string }> });
        if (payload.status) {
          const st = payload.status as PingResult["status"];
          pingResults[varName] = { status: st, message: String(payload.message || "") };
          pingTestedValues[varName] = "__SAVED__";
          if (st === "valid") validCount += 1;
          else if (st === "invalid") invalidCount += 1;
          else unverifiedCount += 1;
        } else {
          errorCount += 1;
        }
      } catch {
        errorCount += 1;
      }
    }
    const parts = [`${validCount} valid`, `${invalidCount} invalid`, `${unverifiedCount} unverified`];
    if (errorCount > 0) parts.push(`${errorCount} failed`);
    banner = {
      kind: invalidCount > 0 || errorCount > 0 ? "warn" : "ok",
      text: `Tested ${vars.length} saved key(s): ${parts.join(", ")}.`,
    };
  } finally {
    busy = false;
    bulkTestProgress = null;
    render();
    if (!captureFocusSnapshot() && busyRestoreFocus) {
      restoreFocusSnapshot(busyRestoreFocus);
    }
    busyRestoreFocus = null;
  }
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

  root.querySelectorAll<HTMLButtonElement>("[data-nav-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetTab = btn.dataset.navTab as TabId | undefined;
      if (!targetTab) return;
      activeTab = targetTab;
      banner = null;
      pendingClearVar = null;
      render();
      window.scrollTo({ top: 0, behavior: "smooth" });
      root.querySelector<HTMLButtonElement>(`#tab-${activeTab}`)?.focus({ preventScroll: true });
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
      const trimmed = inp.value.trim();
      const hasVal = trimmed.length > 0;
      if (k === "__SHARED_EMAIL__") {
        const emailBtn = root.querySelector<HTMLButtonElement>("#btn-save-email");
        const savedEmail = (state?.shared_email || "").trim();
        if (emailBtn) {
          emailBtn.disabled = busy || !hasVal || trimmed === savedEmail;
        }
        return;
      }
      const escapedK = CSS.escape(k);
      const visBtn = root.querySelector<HTMLButtonElement>(`[data-toggle-vis="${escapedK}"]`);
      if (!hasVal && revealedVars.has(k)) {
        revealedVars.delete(k);
        inp.type = "password";
        if (visBtn) {
          visBtn.textContent = "Show";
          visBtn.setAttribute("aria-pressed", "false");
        }
      }
      if (visBtn) {
        visBtn.disabled = busy || !hasVal;
      }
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

    inp.addEventListener("keydown", (e: KeyboardEvent) => {
      if (e.key !== "Enter") return;
      const k = inp.dataset.draftVar;
      if (!k) return;
      e.preventDefault();
      if (k === "__SHARED_EMAIL__") {
        const emailBtn = root.querySelector<HTMLButtonElement>("#btn-save-email");
        if (emailBtn && !emailBtn.disabled) emailBtn.click();
        return;
      }
      const saveBtn = root.querySelector<HTMLButtonElement>(`[data-save-var="${CSS.escape(k)}"]`);
      if (saveBtn && !saveBtn.disabled) saveBtn.click();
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
      draftValues["__SHARED_EMAIL__"] = state.shared_email || email;
      pendingClearVar = null;
      banner = { kind: "ok", text: String(res.message || "Email saved.") };
    } else {
      banner = { kind: "err", text: String(res.error || "Failed to save email.") };
    }
    render();
  });

  root.querySelector("#btn-request-clear-email")?.addEventListener("click", () => {
    pendingClearVar = "__SHARED_EMAIL__";
    render();
    root.querySelector<HTMLButtonElement>("#btn-cancel-clear-email")?.focus({ preventScroll: true });
  });

  root.querySelector("#btn-cancel-clear-email")?.addEventListener("click", () => {
    pendingClearVar = null;
    render();
    root.querySelector<HTMLButtonElement>("#btn-request-clear-email")?.focus({ preventScroll: true });
  });

  root.querySelector("#btn-confirm-clear-email")?.addEventListener("click", async () => {
    if (!state) return;
    const updates: Record<string, string> = {};
    state.shared_email_vars.forEach((v) => {
      updates[v] = "";
    });
    const res = await callAppTool("setup_wizard_save_env", { updates });
    if (res.ok && res.state) {
      state = res.state as WizardState;
      draftValues["__SHARED_EMAIL__"] = "";
      pendingClearVar = null;
      banner = { kind: "ok", text: `Cleared ${state.shared_email_vars.join(", ")} from .env.` };
    } else {
      banner = { kind: "err", text: String(res.error || "Failed to clear shared email.") };
    }
    render();
    root.querySelector<HTMLInputElement>("#input-shared-email")?.focus({ preventScroll: true });
  });

  root.querySelector<HTMLSelectElement>("#sel-tier-mode")?.addEventListener("change", (e) => {
    const sel = e.currentTarget as HTMLSelectElement;
    draftValues["SITAKA_TIER_MODE"] = sel.value;
    const tierBtn = root.querySelector<HTMLButtonElement>("#btn-save-tier");
    if (tierBtn && state) {
      tierBtn.disabled = busy || sel.value === (state.modes.SITAKA_TIER_MODE || "balanced");
    }
  });

  root.querySelector("#btn-test-all-saved")?.addEventListener("click", () => {
    if (activeTab !== "stage2" && activeTab !== "stage3") return;
    const vars = getStageConfiguredKeys(activeTab);
    void runBulkTestSaved(vars);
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
      } else if (varName === "OPENAIRE_CLIENT_SECRET") {
        const idDraft = (draftValues["OPENAIRE_CLIENT_ID"] || "").trim();
        if (idDraft) args.secondary_value = idDraft;
      }
      const res = await callAppTool("setup_wizard_test_key", args);
      if (res.status) {
        pingResults[varName] = {
          status: res.status as PingResult["status"],
          message: String(res.message || ""),
        };
        pingTestedValues[varName] = val || "__SAVED__";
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
        revealedVars.delete(varName);
        pendingClearVar = null;
        if (pingTestedValues[varName] !== val) {
          delete pingResults[varName];
          delete pingTestedValues[varName];
        }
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
        revealedVars.delete(varName);
        delete pingResults[varName];
        delete pingTestedValues[varName];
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
      if (k === "WOS_API_MODE") {
        const wosDbInput = root.querySelector<HTMLInputElement>("#mode-WOS_DATABASE_ID");
        if (wosDbInput) {
          const nextDefault = el.value === "starter" ? "WOS" : "WOK";
          wosDbInput.placeholder = `Default (${nextDefault}) e.g. WOS, MEDLINE, BIOSIS`;
        }
      }
      const saveBranchesBtn = root.querySelector<HTMLButtonElement>("#btn-save-branches");
      if (saveBranchesBtn) {
        saveBranchesBtn.disabled = busy || !hasBranchModeChanges();
      }
    };
    el.addEventListener("change", handler);
    if (el instanceof HTMLInputElement) {
      el.addEventListener("input", handler);
      el.addEventListener("keydown", (e: KeyboardEvent) => {
        if (e.key !== "Enter") return;
        e.preventDefault();
        const saveBranchesBtn = root.querySelector<HTMLButtonElement>("#btn-save-branches");
        if (saveBranchesBtn && !saveBranchesBtn.disabled) saveBranchesBtn.click();
      });
    }
  });

  root.querySelector("#btn-save-branches")?.addEventListener("click", async () => {
    const updates: Record<string, string> = {};
    const savedWosDb = (state?.vars["WOS_DATABASE_ID"]?.display || "").trim();
    root.querySelectorAll<HTMLInputElement | HTMLSelectElement>("[data-mode-key]").forEach((el) => {
      const k = el.dataset.modeKey;
      if (!k) return;
      const nextVal = (draftValues[k] ?? el.value).trim();
      if (k === "WOS_DATABASE_ID") {
        if (nextVal !== savedWosDb) {
          updates[k] = nextVal;
        }
        return;
      }
      const savedMode = (state?.modes[k] ?? "").trim();
      if (nextVal !== savedMode) {
        updates[k] = nextVal;
      }
    });
    if (Object.keys(updates).length === 0) {
      banner = { kind: "warn", text: "No branch mode changes to save." };
      render();
      return;
    }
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

  root.querySelector("#btn-mcp-select-all")?.addEventListener("click", () => {
    if (!state) return;
    state.mcp_catalog.forEach((m) => selectedMcps.add(m.id));
    stage4ApplyResult = null;
    render();
  });

  root.querySelector("#btn-mcp-reset")?.addEventListener("click", () => {
    selectedMcps.clear();
    selectedMcps.add("sitaka-mcp");
    stage4ApplyResult = null;
    render();
  });

  root.querySelector("#btn-host-select-all")?.addEventListener("click", () => {
    if (!state) return;
    state.host_catalog.forEach((h) => selectedHosts.add(h.id));
    stage4ApplyResult = null;
    render();
  });

  root.querySelector("#btn-host-reset")?.addEventListener("click", () => {
    selectedHosts.clear();
    selectedHosts.add("antigravity");
    stage4ApplyResult = null;
    render();
  });

  root.querySelector("#btn-copy-preview")?.addEventListener("click", async () => {
    if (!stage4Preview?.preview) return;
    const ok = await copyText(JSON.stringify(stage4Preview.preview, null, 2));
    banner = ok
      ? { kind: "ok", text: "Preview JSON copied to clipboard." }
      : { kind: "warn", text: "Clipboard copy blocked by host; select and copy manually." };
    render();
  });

  root.querySelectorAll<HTMLButtonElement>("[data-copy-text]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const text = btn.dataset.copyText || "";
      const label = btn.dataset.copyLabel || "Command";
      if (!text) return;
      const ok = await copyText(text);
      banner = ok
        ? { kind: "ok", text: `${label} copied to clipboard.` }
        : { kind: "warn", text: "Clipboard copy blocked by host; select and copy manually." };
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
    root.querySelector<HTMLElement>("#stage4-preview")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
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
    root.querySelector<HTMLElement>("#stage4-receipt")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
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
