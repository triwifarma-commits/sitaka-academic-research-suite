import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

type TabId = "overview" | "stage1" | "stage2" | "stage3" | "stage4" | "stage5";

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
  env_configured?: boolean;
  env_display?: string;
  signup_url: string;
  hint: string;
}

interface McpInfo {
  id: string;
  template: string;
  description: string;
  status: "ready" | "needs_key" | "needs_login" | "needs_tool";
  missing: Array<{ kind: "tool" | "key" | "login"; name: string }>;
  note: string;
  installed_hosts: string[];
  venv_installed: boolean;
  antigravity_transport?: "bridge" | "direct" | null;
  bridge_authenticated?: boolean;
}

interface UninstallResult {
  ok: boolean;
  dry_run?: boolean;
  results?: Array<{ host: string; status: string; message: string; commands: string[]; backup_path?: string | null }>;
  venvs?: Array<{ mcp: string; path: string; status: string; message: string }>;
  mendeley_logout_command?: string;
  warnings?: string[];
  error?: string;
}

interface MendeleyLogin {
  ok?: boolean;
  status?: "idle" | "installed" | "waiting" | "success" | "failed";
  message?: string;
  auth_url?: string;
  error?: string;
}

interface UpdateInfo {
  current_version: string;
  latest_version: string;
  update_available: boolean;
  release_url: string;
  published_at?: string;
  upgrade_command: string;
  source?: string;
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
  mendeley_login_command?: string;
  mendeley_auth_path?: string;
  mendeley_auth_rel_home?: string | null;
  mendeley_auth_tool?: boolean;
  host_os?: "windows" | "posix";
  global_cli_available?: boolean;
  detected_hosts?: string[];
  current_version?: string;
  update?: UpdateInfo | null;
  skills_source_available?: boolean;
  skills_installed_hosts?: string[];
  shared_skills_target?: string;
  mendeley_duplicates?: Record<string, { name: string; both: boolean }>;
  mcp_catalog: McpInfo[];
  host_catalog: Array<{ id: string; target: string }>;
}

interface PingResult {
  status: "valid" | "invalid" | "unverified";
  message: string;
}

interface SkillPreviewItem {
  host: string;
  dest: string;
  skills_root: string;
  top_level_skills: number;
  status: string;
}

interface SkillApplyItem {
  host: string;
  status: string;
  dest: string;
  skills_root?: string;
  top_level_skills?: number;
  message: string;
}

interface Stage4Preview {
  ok: boolean;
  mcps?: string[];
  hosts?: Array<{ host: string; target: string }>;
  preview?: Record<string, unknown>;
  skills_preview?: SkillPreviewItem[];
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
  skills_results?: SkillApplyItem[];
  warnings?: string[];
  error?: string;
}

interface QuickCheckResult {
  ok: boolean;
  doiStatus: string;
  title?: string;
  year?: number | string | null;
  venue?: string;
  oaPdf?: boolean;
  readyCount?: number;
  totalProviders?: number;
  tierMode?: string;
  error?: string;
}

interface ShortcutResult {
  ok: boolean;
  path?: string;
  message?: string;
  error?: string;
}

interface StandaloneConfig {
  token: string;
  initialStage?: TabId;
  initialPlatforms?: string[];
  initialMcps?: string[];
  autoShutdown?: boolean;
}

interface WizardTransport {
  readonly mode: "mcp" | "standalone";
  connect(): Promise<{ canOpenLinks: boolean }>;
  callTool(name: string, args: Record<string, unknown>): Promise<Record<string, unknown>>;
  openLink(url: string): Promise<void>;
  shutdown?(): Promise<void>;
}

declare global {
  interface Window {
    __SITAKA_STANDALONE__?: StandaloneConfig;
  }
}

const root = document.getElementById("app") as HTMLElement;
let transport: WizardTransport;

const TAB_IDS: readonly TabId[] = ["overview", "stage1", "stage2", "stage3", "stage4", "stage5"];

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
  "data-details-key",
  "data-uninstall-mcp",
  "data-uninstall-host",
  "data-uninstall-venv",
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
let dismissedUpdateVersion: string | null = null;
let updateCopied = false;

function readDismissedUpdateVersion(): string | null {
  if (dismissedUpdateVersion) return dismissedUpdateVersion;
  try {
    const saved = /(?:^|; )sitaka_dismissed_update=([^;]*)/.exec(document.cookie);
    if (saved) return saved[1];
    return window.localStorage.getItem("sitaka_dismissed_update");
  } catch {
    return null;
  }
}

function saveDismissedUpdateVersion(version: string): void {
  dismissedUpdateVersion = version;
  try {
    // The standalone wizard gets a new port each run: cookies are shared across ports, localStorage is not.
    document.cookie = `sitaka_dismissed_update=${version}; Max-Age=31536000; Path=/; SameSite=Strict`;
    window.localStorage.setItem("sitaka_dismissed_update", version);
  } catch {
    // Ignore storage restrictions inside sandboxed iframes.
  }
}

function renderUpdateBanner(): string {
  const info = state?.update;
  if (!info || !info.update_available) return "";
  if (readDismissedUpdateVersion() === info.latest_version) return "";
  const safeUrl = info.release_url.startsWith("https://github.com/triwifarma-commits/sitaka-academic-research-suite/releases/")
    ? info.release_url
    : "";
  const notesLink = safeUrl && canOpenLinks
    ? `<button type="button" class="btn ghost" data-open-url="${esc(safeUrl)}">Release Notes</button>`
    : "";
  return `
    <div class="update-banner" role="status" aria-live="polite">
      <div class="update-banner-body">
        <strong>Update available: Sitaka v${esc(info.latest_version)}</strong>
        <div class="update-banner-versions">
          <span>Installed: <code>v${esc(info.current_version)}</code></span>
          <span>Will install: <code>v${esc(info.latest_version)}</code></span>
        </div>
        <div class="update-banner-cmd">
          <code>${esc(info.upgrade_command)}</code>
        </div>
        <div class="muted">Close AI apps that use sitaka-mcp before you upgrade. A running server can block it.</div>
      </div>
      <div class="update-banner-actions">
        <button type="button" class="btn" id="btn-copy-upgrade-cmd">${updateCopied ? "Copied" : "Copy upgrade"}</button>
        ${notesLink}
        <button type="button" class="btn ghost" id="btn-dismiss-update" aria-label="Dismiss update notice">&times;</button>
      </div>
    </div>
  `;
}
let bulkTestProgress: string | null = null;
let wizardClosed = false;
const revealedVars = new Set<string>();
const openDetails = new Set<string>();
const mendeleyDraft = { id: "", secret: "" };
let mendeleyShell: "cmd" | "powershell" = "powershell";
let mendeleyInstalling = false;
let mendeleyNotice: { kind: "ok" | "warn" | "err"; text: string } | null = null;
const uninstallMcps = new Set<string>();
const uninstallSkipHosts = new Set<string>();
let uninstallRemoveVenv = false;
let uninstallResult: UninstallResult | null = null;
let uninstallPreviewKey = "";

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
let explicitHostsFromCli = false;
let hostsAutoDetected = false;
let installSkillsEnabled = true;
let includeSharedSkills = false;
let stage4Preview: Stage4Preview | null = null;
let stage4ApplyResult: Stage4ApplyResult | null = null;
let previewKey = "";
let quickCheckResult: QuickCheckResult | null = null;
let shortcutResult: ShortcutResult | null = null;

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
  installed: "Installed",
  VERIFIED: "Verified",
  PARTIAL: "Partial",
  UNVERIFIED: "Unverified",
  manual_cli: "Terminal",
  would_remove: "Will remove",
  removed: "Removed",
  not_found: "Not found",
  skipped: "Kept",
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
  const kind = ["READY", "valid", "merged", "installed", "removed", "VERIFIED"].includes(status)
    ? "ok"
    : ["NEEDS_EMAIL", "NEEDS_API_KEY", "unverified", "manual_cli", "would_remove", "PARTIAL", "UNVERIFIED"].includes(status)
      ? "warn"
      : ["not_found", "skipped"].includes(status)
        ? ""
        : "err";
  return `<span class="pill ${kind}">${esc(label)}</span>`;
}

function currentSelectionKey(): string {
  return `${[...selectedMcps].sort().join(",")}|${[...selectedHosts].sort().join(",")}|${installSkillsEnabled ? "1" : "0"}|${includeSharedSkills ? "1" : "0"}`;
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
    return await transport.callTool(name, args);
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

function applyStateDefaults(nextState: WizardState): void {
  state = nextState;
  if (draftValues["__SHARED_EMAIL__"] === undefined || !draftValues["__SHARED_EMAIL__"]) {
    draftValues["__SHARED_EMAIL__"] = state.shared_email || "";
  }
  if (!hostsAutoDetected) {
    hostsAutoDetected = true;
    installSkillsEnabled = state.skills_source_available !== false;
    if (!explicitHostsFromCli && Array.isArray(state.detected_hosts) && state.detected_hosts.length > 0) {
      selectedHosts.clear();
      state.detected_hosts.forEach((h) => selectedHosts.add(h));
    }
  }
}

async function refreshState(): Promise<void> {
  pendingClearVar = null;
  stage4Preview = null;
  stage4ApplyResult = null;
  previewKey = "";
  const payload = await callAppTool("setup_wizard_get_state", {});
  if (payload.providers) {
    applyStateDefaults(payload as unknown as WizardState);
    draftValues["__SHARED_EMAIL__"] = state!.shared_email || "";
    banner = null;
  } else if (payload.error) {
    banner = { kind: "err", text: String(payload.error) };
  } else {
    banner = { kind: "err", text: "Failed to load setup wizard state." };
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
  "mendeley-mcp": "Your personal Mendeley library.",
};

const HOST_DISPLAY_NAMES: Record<string, string> = {
  antigravity: "Antigravity",
  hermes: "Hermes",
  claude: "Claude Code",
  codex: "Codex",
  shared: "Shared Agents",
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

function getEffectiveTheme(): "light" | "dark" {
  const attr = document.documentElement.dataset.theme;
  if (attr === "light" || attr === "dark") return attr;
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function initStandaloneTheme(): void {
  try {
    const saved = window.localStorage?.getItem("sitaka-wizard-theme");
    if (saved === "light" || saved === "dark") {
      document.documentElement.dataset.theme = saved;
    }
  } catch {
    // Ignore storage restrictions.
  }
}

function toggleStandaloneTheme(): void {
  const next = getEffectiveTheme() === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try {
    window.localStorage?.setItem("sitaka-wizard-theme", next);
  } catch {
    // Ignore storage restrictions.
  }
  render();
}

/** Native <details> whose open state survives the innerHTML re-render. */
function disclosure(key: string, summaryHtml: string, bodyHtml: string, cls = "tech-details"): string {
  return `
    <details class="${cls}" ${openDetails.has(key) ? "open" : ""}>
      <summary data-details-key="${esc(key)}">${summaryHtml}</summary>
      <div class="details-body">${bodyHtml}</div>
    </details>
  `;
}

function sectionHead(title: string, sub: string, actionsHtml = ""): string {
  return `
    <div class="section-head">
      <div>
        <h3>${title}</h3>
        ${sub ? `<p class="section-sub">${sub}</p>` : ""}
      </div>
      ${actionsHtml ? `<div class="row">${actionsHtml}</div>` : ""}
    </div>
  `;
}

function renderKeyCard(varName: string, title: string, signupFallback: string): string {
  if (!state) return "";
  const info = state.vars[varName] || { configured: false, display: "", env_configured: false, env_display: "", signup_url: "", hint: "" };
  const hasSaved = Boolean(info.configured || info.env_configured);
  const signup = info.signup_url || signupFallback;
  const ping = pingResults[varName];
  const draft = draftValues[varName] ?? "";
  const hasDraft = draft.trim().length > 0;
  const canTest = hasDraft || hasSaved;
  const testLabel = !hasDraft && hasSaved ? "Test Saved" : "Test Key";
  const isRevealed = revealedVars.has(varName);
  const confirmingClear = info.configured && pendingClearVar === varName;
  const hintText = ACADEMIC_KEY_HINTS[varName] || info.hint;

  const statusBadge = info.configured
    ? `<span class="pill ok">Saved: ${esc(info.display)}</span>`
    : info.env_configured
      ? `<span class="pill ok">Active (env): ${esc(info.env_display || "set")}</span>`
      : `<span class="pill">Not set</span>`;

  const clearControls = info.configured
    ? confirmingClear
      ? `<button type="button" class="btn danger" data-confirm-clear="${esc(varName)}" ${busy ? "disabled" : ""}>Confirm Clear</button>
         <button type="button" class="btn" data-cancel-clear="${esc(varName)}" ${busy ? "disabled" : ""}>Cancel</button>`
      : `<button type="button" class="btn ghost" data-request-clear="${esc(varName)}" ${busy ? "disabled" : ""}>Clear</button>`
    : "";

  return disclosure(
    `key:${varName}`,
    `<span class="key-title">${esc(title)}</span>
     <span class="key-badges">${ping ? statusPill(ping.status) : ""}${statusBadge}</span>`,
    `
      ${hintText ? `<p class="muted">${esc(hintText)}</p>` : ""}
      <div class="row">
        <input type="${isRevealed ? "text" : "password"}" autocomplete="off" aria-label="${esc(title)} API key" placeholder="Paste your key here..." value="${esc(draft)}" data-draft-var="${esc(varName)}" />
        <button type="button" class="btn" data-toggle-vis="${esc(varName)}" aria-pressed="${isRevealed ? "true" : "false"}" ${busy || !hasDraft ? "disabled" : ""}>${isRevealed ? "Hide" : "Show"}</button>
        <button type="button" class="btn" data-test-var="${esc(varName)}" ${busy || !canTest ? "disabled" : ""}>${testLabel}</button>
        <button type="button" class="btn primary" data-save-var="${esc(varName)}" ${busy || !hasDraft ? "disabled" : ""}>Save</button>
      </div>
      <div class="row">
        ${signup && canOpenLinks ? `<button type="button" class="btn ghost" data-open-url="${esc(signup)}">Get Key</button>` : ""}
        ${clearControls}
        <span class="muted">Variable: <code>${esc(varName)}</code></span>
      </div>
      ${ping ? `<p class="muted">${esc(ping.message)}</p>` : ""}
    `,
    "key-row",
  );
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
        <p class="muted">No databases match${overviewQuery.trim() ? ` "${esc(overviewQuery.trim())}"` : " this filter"}.</p>
        <button type="button" class="btn" id="btn-reset-overview-filter">Reset Filters</button>
      </div>
    `;
  }

  const rowsHtml = filtered
    .map((p) => {
      const action = resolveProviderAction(p);
      const actionHtml = action
        ? `<button type="button" class="btn ghost" aria-label="${action.label} ${esc(p.name)}" data-jump-tab="${action.tab}" data-jump-var="${esc(action.targetVar || "")}">${action.label}</button>`
        : "";
      return `
      <tr>
        <td><strong>${esc(p.name)}</strong></td>
        <td class="muted">${esc(formatAccessModel(p))}</td>
        <td>${statusPill(p.status)}</td>
        <td class="col-action">${actionHtml}</td>
      </tr>
    `;
    })
    .join("");

  return `
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>Database</th><th>Access</th><th>Status</th><th class="col-action"><span class="sr-only">Action</span></th></tr>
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
  const readyPct = Math.round((state.ready_count / Math.max(1, state.total_providers)) * 100);
  const tierKey = state.modes.SITAKA_TIER_MODE || "balanced";
  const chip = (id: OverviewFilter, label: string): string =>
    `<button type="button" class="chip ${overviewFilter === id ? "active" : ""}" data-overview-filter="${id}" aria-pressed="${overviewFilter === id ? "true" : "false"}">${label}</button>`;
  const hint = !state.shared_email
    ? "Add your email in Step 1 to activate 18 free databases. Everything else is optional."
    : needsCount > 0
      ? "Add API keys in Step 2 to unlock the rest. All keys are optional."
      : "Every database is set up. Connect your AI app in Step 4.";

  return `
    <section class="card">
      <h2>${state.ready_count} of ${state.total_providers} databases ready</h2>
      <p class="guide-note">${hint}</p>
      <div class="progress-track" role="progressbar" aria-label="Configured scholarly databases" aria-valuenow="${state.ready_count}" aria-valuemin="0" aria-valuemax="${state.total_providers}">
        <div class="progress-fill" style="width: ${readyPct}%"></div>
      </div>
      ${disclosure(
        "overview-tech",
        "Technical details",
        `<ul class="tech-list">
          <li>Access level: ${esc(TIER_LABELS[tierKey] || tierKey)}</li>
          <li>No key: ${b.free_no_key ?? 0} · Free key: ${b.free_personal_key ?? 0} · Freemium: ${b.freemium_key ?? 0} · Institutional email: ${b.institutional_email_key ?? 0} · Paid: ${b.paid_only ?? 0}</li>
          <li>Settings file: <code>${esc(state.env_path)}</code></li>
        </ul>`,
      )}
    </section>
    <div class="filter-bar">
      <input id="overview-search" type="search" aria-label="Search scholarly databases" placeholder="Search databases..." value="${esc(overviewQuery)}" />
      <div class="chips" role="group" aria-label="Filter by status">
        ${chip("all", `All ${state.total_providers}`)}
        ${chip("needs_setup", `Needs setup ${needsCount}`)}
        ${chip("ready", `Ready ${state.ready_count}`)}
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
      : `<button type="button" class="btn ghost" id="btn-request-clear-email" ${busy ? "disabled" : ""}>Clear</button>`
    : "";

  return `
    <section class="card">
      <div class="card-head">
        <h2>Add your email</h2>
        ${savedEmail ? `<span class="pill ok">Saved</span>` : `<span class="pill">Recommended</span>`}
      </div>
      <p class="guide-note">Fifteen databases work without setup. One email also activates Unpaywall, Crossref, and PubMed.</p>
      <div class="field-group mt-2">
        <label for="input-shared-email" class="field-label">Email address</label>
        <div class="row">
          <input id="input-shared-email" type="email" autocomplete="email" placeholder="name@university.edu" value="${esc(val)}" data-draft-var="__SHARED_EMAIL__" />
          <button type="button" class="btn primary" id="btn-save-email" ${busy || !canApply ? "disabled" : ""}>Save Email</button>
          ${clearControls}
        </div>
      </div>
      ${disclosure(
        "email-tech",
        "Technical details",
        `Saved to <code>${esc(state.env_path)}</code> as ${state.shared_email_vars.map((v) => `<code>${esc(v)}</code>`).join(", ")}.`,
      )}
    </section>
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
    return Boolean(state?.vars[v]?.configured || state?.vars[v]?.env_configured);
  });
}

function renderStage2(): string {
  if (!state) return "";
  const savedTier = state.modes.SITAKA_TIER_MODE || "balanced";
  const tier = draftValues["SITAKA_TIER_MODE"] ?? savedTier;
  const tierChanged = tier !== savedTier;
  const provById = Object.fromEntries(state.providers.map((p) => [p.id, p]));
  const sections: Array<{ title: string; sub: string; ids: string[] }> = [
    { title: "Free key", sub: "Free registration. Works with Balanced and Full access.", ids: state.packages.free_key },
    { title: "Freemium", sub: "Free monthly or daily quota. Needs Full access.", ids: state.packages.freemium },
    { title: "Institutional email", sub: "Asks for, or prefers, a university or research email.", ids: state.packages.institutional },
    { title: "Licensed", sub: "Needs an institutional subscription or a free Starter trial.", ids: state.packages.paid },
  ];

  const groupedHtml = sections
    .map((sec) => {
      const rows = sec.ids
        .map((pid) => {
          const p = provById[pid];
          return p ? p.env_vars.map((v) => renderKeyCard(v, p.name, p.signup_url)).join("") : "";
        })
        .join("");
      return rows ? `<section class="stage-group">${sectionHead(esc(sec.title), esc(sec.sub))}<div class="key-list">${rows}</div></section>` : "";
    })
    .join("");

  return `
    <section class="card">
      <div class="card-head">
        <h2>Add API keys</h2>
        <span class="pill">Optional</span>
      </div>
      <p class="guide-note">Skip this step if 18 free databases are enough.</p>
      <div class="field-group mt-2">
        <label for="sel-tier-mode" class="field-label">Database access level</label>
        <div class="row">
          <select id="sel-tier-mode">
            <option value="free" ${tier === "free" ? "selected" : ""}>Free only (18 databases, no keys needed)</option>
            <option value="balanced" ${tier === "balanced" ? "selected" : ""}>Balanced: free and free-key databases (recommended)</option>
            <option value="full" ${tier === "full" ? "selected" : ""}>Full: all 25 databases</option>
          </select>
          <button type="button" class="btn primary" id="btn-save-tier" ${busy || !tierChanged ? "disabled" : ""}>Save Access Level</button>
          ${renderTestAllButton("stage2")}
        </div>
      </div>
    </section>
    ${groupedHtml}
  `;
}

function renderTestAllButton(tab: "stage2" | "stage3"): string {
  const count = getStageConfiguredKeys(tab).length;
  const label = bulkTestProgress ? `Testing ${bulkTestProgress}` : `Test Saved Keys (${count})`;
  return `<button type="button" class="btn" id="btn-test-all-saved" ${busy || count === 0 ? "disabled" : ""}>${esc(label)}</button>`;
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
  const openaireModeLabel = OPENAIRE_MODE_LABELS[m.OPENAIRE_MODE || "free"] || (m.OPENAIRE_MODE || "Free");
  const provById = Object.fromEntries(state.providers.map((p) => [p.id, p]));
  const upgradeCards = state.packages.optional_upgrades
    .map((u) => renderKeyCard(u.var, provById[u.provider_id]?.name || u.provider_id, provById[u.provider_id]?.signup_url || ""))
    .join("");

  return `
    <section class="card">
      <div class="card-head">
        <h2>Advanced settings</h2>
        <span class="pill">Optional</span>
      </div>
      <p class="guide-note">The defaults suit most researchers. Change them only for a paid plan or higher limits.</p>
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
        <div class="field-group grid-span-full">
          <label for="mode-NASA_ADS_BASE_URL" class="field-label">NASA ADS / SciX Server</label>
          <select id="mode-NASA_ADS_BASE_URL" data-mode-key="NASA_ADS_BASE_URL">
            <option value="https://api.scixplorer.org/v1/search/query" ${modeVal("NASA_ADS_BASE_URL") !== "adsabs" ? "selected" : ""}>SciXplorer (recommended)</option>
            <option value="adsabs" ${modeVal("NASA_ADS_BASE_URL") === "adsabs" ? "selected" : ""}>Legacy ADS mirror</option>
          </select>
        </div>
      </div>
      <div class="row mt-2">
        <button type="button" class="btn primary" id="btn-save-branches" ${busy || !branchesChanged ? "disabled" : ""}>Save Advanced Settings</button>
        ${renderTestAllButton("stage3")}
      </div>
      ${disclosure("branches-tech", "Technical details", `Variables: ${BRANCH_MODE_KEYS.map((k) => `<code>${k}</code>`).join(", ")}.`)}
    </section>
    <section class="stage-group">
      ${sectionHead("Higher free limits", "Free accounts that raise daily limits or results per page.")}
      <div class="key-list">
        ${renderKeyCard("OPENALEX_API_KEY", "OpenAlex", "https://openalex.org/settings/api-key")}
        ${upgradeCards}
      </div>
    </section>
    <section class="stage-group">
      ${sectionHead("Institutional access", `Only if your university or lab gave you a token. OpenAIRE now uses: ${esc(openaireModeLabel)}.`)}
      <div class="key-list">
        ${renderKeyCard("CROSSREF_PLUS_API_KEY", "Crossref Metadata Plus", "https://manage.crossref.org/keys")}
        ${renderKeyCard("SCOPUS_INSTTOKEN", "Scopus Institutional Token", "https://dev.elsevier.com/")}
        ${renderKeyCard("OPENAIRE_REFRESH_TOKEN", "OpenAIRE Refresh Token", "https://develop.openaire.eu/personal-token")}
        ${renderKeyCard("OPENAIRE_CLIENT_ID", "OpenAIRE Client ID", "https://develop.openaire.eu/apis")}
        ${renderKeyCard("OPENAIRE_CLIENT_SECRET", "OpenAIRE Client Secret", "https://develop.openaire.eu/apis")}
      </div>
    </section>
  `;
}

function renderWarnings(warnings?: string[]): string {
  if (!warnings || warnings.length === 0) return "";
  return `
    <div class="banner warn mt-2">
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

const hostName = (id: string): string => HOST_DISPLAY_NAMES[id] || id;

const MCP_GROUPS: Array<{ status: McpInfo["status"]; title: string; badge: string }> = [
  { status: "ready", title: "Ready to Setup", badge: "ok" },
  { status: "needs_key", title: "Needs API Key", badge: "warn" },
  { status: "needs_login", title: "Needs Login / Auth", badge: "warn" },
  { status: "needs_tool", title: "Needs Helper Tool", badge: "warn" },
];

const AUTH_MCP_IDS = new Set(["openalex-mcp", "mendeley-mcp"]);

function mcpDisplayGroup(m: McpInfo): McpInfo["status"] {
  if (m.status === "needs_tool" || m.status === "needs_key") return m.status;
  if (AUTH_MCP_IDS.has(m.id) || m.status === "needs_login") return "needs_login";
  return "ready";
}

const HELPER_TOOLS: Record<string, { label: string; url: string }> = {
  uvx: { label: "uv", url: "https://docs.astral.sh/uv/getting-started/installation/" },
  git: { label: "Git", url: "https://git-scm.com/downloads" },
  npx: { label: "Node.js", url: "https://nodejs.org/" },
};

// Where each app keeps its own sign-in button for remote MCP servers.
const MCP_SIGN_IN: Record<string, string> = {
  antigravity: "run <code>sitaka-research openalex-bridge login</code> in a terminal (Sitaka configures a local POST-only bridge for Antigravity to work around an upstream OpenAlex SSE bug), then restart <code>openalex-mcp</code> from <strong>Plugins</strong>.",
  claude: "type <code>/mcp</code>, choose openalex-mcp, then <strong>Authenticate</strong>.",
  codex: "run <code>codex mcp login openalex-mcp</code> in a terminal.",
  gemini: "type <code>/mcp auth openalex-mcp</code>.",
  opencode: "run <code>opencode mcp auth openalex-mcp</code> in a terminal.",
};

function renderOpenAlexGuide(m: McpInfo): string {
  const hosts = [...new Set([...m.installed_hosts, ...selectedHosts])];
  const known = hosts.filter((h) => MCP_SIGN_IN[h]);
  const others = hosts.filter((h) => !MCP_SIGN_IN[h]);
  const agLegacyDirect = m.antigravity_transport === "direct";
  const step1 = agLegacyDirect
    ? "Antigravity currently uses the legacy direct OpenAlex URL. Select <strong>openalex-mcp</strong>, click <strong>Apply Setup</strong> to switch Antigravity to the local bridge, then restart Antigravity"
    : m.installed_hosts.length
      ? "Restart your AI app"
      : "Select openalex-mcp, apply setup, then restart your AI app";
  const renderHostStep = (h: string): string => {
    if (h === "antigravity" && m.bridge_authenticated) {
      return agLegacyDirect
        ? "bridge token is already saved. After re-applying setup above, restart <code>openalex-mcp</code> from <strong>Plugins</strong>."
        : "bridge token is already saved. Restart <code>openalex-mcp</code> from <strong>Plugins</strong> if needed.";
    }
    return MCP_SIGN_IN[h];
  };
  return `
    <ol class="tech-list">
      <li>${step1}.</li>
      <li>Start the sign-in in each app:
        <ul class="tech-list">
          ${known.map((h) => `<li>${esc(hostName(h))}: ${renderHostStep(h)}</li>`).join("")}
          ${others.length || !hosts.length ? `<li>${esc(others.map(hostName).join(", ") || "Your app")}: open its MCP settings and choose the sign-in button next to openalex-mcp.</li>` : ""}
        </ul>
      </li>
      <li>In the browser, sign in to a free OpenAlex account and approve access.${canOpenLinks ? ` <button type="button" class="link" data-open-url="https://openalex.org/settings/api-key">Open OpenAlex account page</button>` : ""}</li>
      <li>Test it. Ask your AI app: <em>Use openalex-mcp to find 3 papers about microplastics.</em></li>
    </ol>
    <p>This server uses a sign-in, not an API key. Your OpenAlex API key from Step 3 works in sitaka-mcp only.</p>
    <p>Optional: sitaka-mcp already searches OpenAlex without this sign-in. This list stays here because Sitaka cannot see sign-ins kept by your AI app.</p>
  `;
}

function renderMissing(m: McpInfo, need: McpInfo["missing"][number]): string {
  if (need.kind === "tool") {
    const tool = HELPER_TOOLS[need.name] || { label: need.name, url: "" };
    return `<div class="need">Needs ${esc(tool.label)}, not found on this computer.${
      tool.url && canOpenLinks ? ` <button type="button" class="link" data-open-url="${esc(tool.url)}">Get ${esc(tool.label)}</button>` : ""
    }</div>`;
  }
  if (need.kind === "key") {
    const tab = STAGE2_VARS.has(need.name) ? "stage2" : "stage3";
    return `<div class="need">Needs <code>${esc(need.name)}</code>. <button type="button" class="link" data-jump-tab="${tab}" data-jump-var="${esc(need.name)}">Add key in Step ${tab === "stage2" ? 2 : 3}</button></div>`;
  }
  return `<div class="need">${esc(need.name)}</div>`;
}

function renderOpenAlexInline(m: McpInfo): string {
  const hasDirectSelectedHost = [...selectedHosts].some((h) => h !== "antigravity");
  const hasAntigravity = selectedHosts.has("antigravity") || m.installed_hosts.includes("antigravity");
  const isLegacyDirect = m.antigravity_transport === "direct";
  const bridgeAuth = Boolean(m.bridge_authenticated) && !isLegacyDirect;
  const statusPillHtml = isLegacyDirect
    ? `<span class="pill warn">Switch to bridge</span>`
    : bridgeAuth && !hasDirectSelectedHost
      ? `<span class="pill ok">Bridge login saved</span>`
      : bridgeAuth && hasAntigravity && hasDirectSelectedHost
        ? `<span class="pill ok">Antigravity bridge saved</span> <span class="pill warn">Other apps: sign in</span>`
        : `<span class="pill warn">Sign-in required</span>`;
  const noteHtml = isLegacyDirect
    ? `<p class="guide-note">Antigravity uses the legacy direct OpenAlex URL. Re-apply setup to switch to the local bridge.</p>`
    : "";
  return `
    <div class="auth-inline">
      <div class="auth-inline-status">
        <span class="muted">Account</span>
        ${statusPillHtml}
      </div>
      ${noteHtml}
      ${disclosure("openalex-guide", "How to sign in", renderOpenAlexGuide(m))}
    </div>
  `;
}

function renderMcpOption(m: McpInfo): string {
  const isChecked = selectedMcps.has(m.id);
  const installed = m.installed_hosts.map(hostName).join(", ");
  const isMendeley = m.id === "mendeley-mcp";
  const isOpenAlex = m.id === "openalex-mcp";
  const missingItems =
    isMendeley || isOpenAlex
      ? m.missing.filter((need) => need.kind !== "login")
      : m.missing;
  return `
    <div class="option ${isChecked ? "checked" : ""}">
      <label>
        <input type="checkbox" data-mcp-id="${esc(m.id)}" ${isChecked ? "checked" : ""} />
        <span>
          <strong>${esc(m.id)}</strong>
          <span class="muted">${esc(ACADEMIC_MCP_DESCRIPTIONS[m.id] || m.description)}${m.note ? ` ${esc(m.note)}` : ""}</span>
        </span>
      </label>
      ${missingItems.map((need) => renderMissing(m, need)).join("")}
      ${installed ? `<div class="installed">Installed in ${esc(installed)}</div>` : ""}
      ${isOpenAlex ? renderOpenAlexInline(m) : ""}
      ${isMendeley ? renderMendeleyInline() : ""}
    </div>
  `;
}

const copyRow = (cmd: string, label: string): string =>
  `<div class="cmd-row"><code>${esc(cmd)}</code><button type="button" class="btn" data-copy-text="${esc(cmd)}" data-copy-label="${label}">Copy</button></div>`;

const MENDELEY_REDIRECT = "http://localhost:8585/callback";

function isWindowsHost(): boolean {
  if (state?.host_os) return state.host_os === "windows";
  return /^[A-Za-z]:\\/.test(state?.mendeley_auth_path || state?.mendeley_login_command || "");
}

function buildMendeleyCommand(): { cmd: string; ready: boolean; validationErr: string } {
  const id = mendeleyDraft.id.trim();
  const secret = mendeleyDraft.secret.trim();
  const idValid = /^[0-9]{1,20}$/.test(id);
  const secretValid = /^[!-~]{1,256}$/.test(secret);
  let validationErr = "";
  if (id && !idValid) {
    validationErr = "Client ID must be the number shown on the Mendeley My Apps page, not your email.";
  } else if (secret && !secretValid) {
    validationErr = "Client Secret cannot contain spaces or non-ASCII characters. Copy it again from the My Apps page.";
  }
  const ready = idValid && secretValid;
  const displayId = id || "<CLIENT_ID>";
  const displaySecret = secret || "<CLIENT_SECRET>";
  const relHome = (state?.mendeley_auth_rel_home || "").trim();
  const fallbackPath = (state?.mendeley_auth_path || "mendeley-auth").replace(/"/g, '\\"');
  if (isWindowsHost()) {
    const winRel = relHome.replace(/\//g, "\\");
    if (mendeleyShell === "powershell") {
      const psExe = relHome ? `$env:USERPROFILE\\${winRel}` : fallbackPath;
      const psSecret = `'${displaySecret.replace(/'/g, "''")}'`;
      return {
        cmd: `$env:MENDELEY_CLIENT_ID='${displayId}'; $env:MENDELEY_CLIENT_SECRET=${psSecret}; & "${psExe}" login`,
        ready,
        validationErr,
      };
    }
    const cmdExe = relHome ? `%USERPROFILE%\\${winRel}` : fallbackPath;
    return {
      cmd: `set "MENDELEY_CLIENT_ID=${displayId}" && set "MENDELEY_CLIENT_SECRET=${displaySecret.replace(/"/g, "")}" && "${cmdExe}" login`,
      ready,
      validationErr,
    };
  }
  const shExe = relHome ? `$HOME/${relHome}` : fallbackPath;
  const shSecret = `'${displaySecret.replace(/'/g, "'\\''")}'`;
  return {
    cmd: `MENDELEY_CLIENT_ID='${displayId}' MENDELEY_CLIENT_SECRET=${shSecret} "${shExe}" login`,
    ready,
    validationErr,
  };
}

function renderMendeleyLoginForm(): string {
  const win = isWindowsHost();
  const hasTool = Boolean(state?.mendeley_auth_tool);
  const { cmd, ready, validationErr } = buildMendeleyCommand();
  const installLabel = mendeleyInstalling ? "Installing mendeley-mcp..." : "Install mendeley-mcp";
  const shellToggleHtml = win
    ? `<div class="row mt-2" role="group" aria-label="Windows shell format">
        <span class="muted">Shell:</span>
        <button type="button" class="btn ${mendeleyShell === "powershell" ? "primary" : "ghost"}" data-mendeley-shell="powershell" ${busy ? "disabled" : ""}>PowerShell</button>
        <button type="button" class="btn ${mendeleyShell === "cmd" ? "primary" : "ghost"}" data-mendeley-shell="cmd" ${busy ? "disabled" : ""}>CMD</button>
      </div>`
    : "";
  return `
    <ol class="tech-list">
      <li>Open the Mendeley My Apps page and sign in.${canOpenLinks ? ` <button type="button" class="link" data-open-url="https://dev.mendeley.com/myapps.html">Open My Apps</button>` : " Address: dev.mendeley.com/myapps.html"}</li>
      <li>Register a new app. Name and description are up to you. Set the redirect URL to exactly this, and choose <strong>Authorization code</strong> as the flow:
        ${copyRow(MENDELEY_REDIRECT, "Redirect URL")}</li>
      <li>Generate the secret, submit, then paste the app's ID and secret below to build your one-line terminal command:</li>
    </ol>
    <div class="grid-2 mt-2">
      <div class="field-group">
        <label class="field-label" for="mendeley-client-id">Client ID (a number)</label>
        <input id="mendeley-client-id" type="text" inputmode="numeric" autocomplete="off" placeholder="12345" value="${esc(mendeleyDraft.id)}" ${busy ? "disabled" : ""} />
      </div>
      <div class="field-group">
        <label class="field-label" for="mendeley-client-secret">Client Secret (not your Mendeley password)</label>
        <input id="mendeley-client-secret" type="password" autocomplete="off" value="${esc(mendeleyDraft.secret)}" ${busy ? "disabled" : ""} />
      </div>
    </div>
    <div id="mendeley-validation-err" class="banner err mt-2" role="alert" ${validationErr ? "" : "hidden"}>${esc(validationErr)}</div>
    ${
      hasTool
        ? `${shellToggleHtml}
           <div class="cmd-row mt-2">
             <code id="mendeley-cmd-code">${esc(cmd)}</code>
             <button type="button" class="btn primary" id="btn-mendeley-copy" data-copy-text="${esc(cmd)}" data-copy-label="Mendeley login command" ${busy || !ready ? "disabled" : ""}>Copy</button>
           </div>
           <p class="guide-note">Run this command in your ${win ? (mendeleyShell === "cmd" ? "Command Prompt (CMD)" : "PowerShell") : "terminal"}. It opens your regular browser so Mendeley accepts the sign-in, then saves tokens in your system credential manager. Sitaka does not save your secret; note that terminal commands may be kept in your shell history.</p>
           <div class="row mt-2">
             <button type="button" class="btn" id="btn-mendeley-check" ${busy ? "disabled" : ""}>Check Login Status</button>
             <span class="muted">After approving in your browser, click to refresh status.</span>
           </div>`
        : `<div class="row mt-2">
             <button type="button" class="btn primary" id="btn-mendeley-install" ${busy ? "disabled" : ""}>${installLabel}</button>
             <span class="muted">Install mendeley-mcp first to generate the ready-to-run login command.</span>
           </div>`
    }
    ${mendeleyNotice ? `<div class="banner ${mendeleyNotice.kind} mt-2" role="status">${esc(mendeleyNotice.text)}</div>` : ""}`;
}

function renderMendeleyInline(): string {
  if (!state) return "";
  const pre = state.mcp_prereqs;
  const duplicates = Object.entries(state.mendeley_duplicates || {});
  const single = duplicates.filter(([, d]) => !d.both);
  const both = duplicates.filter(([, d]) => d.both);
  const activeFlow = mendeleyInstalling || mendeleyNotice !== null;
  const summaryLabel = pre.mendeley_auth ? "Log in again or switch account" : "Log in to Mendeley";
  const formBody = `${pre.mendeley_auth ? "<p>A new login replaces the saved one.</p>" : ""}${renderMendeleyLoginForm()}`;
  return `
    <div class="auth-inline" id="mendeley-login-card">
      <div class="auth-inline-status">
        <span class="muted">Account</span>
        ${pre.mendeley_auth ? `<span class="pill ok">Login saved</span>` : `<span class="pill warn">Not logged in</span>`}
      </div>
      ${single
        .map(([h, d]) => `<p class="guide-note">${esc(hostName(h))} already runs Mendeley as <code>${esc(d.name)}</code>, so setup skips mendeley-mcp there.</p>`)
        .join("")}
      ${
        both.length
          ? `<div class="banner warn">${both.map(([h, d]) => `${esc(hostName(h))} runs Mendeley twice: <code>${esc(d.name)}</code> and <code>mendeley-mcp</code>.`).join(" ")} Keep one. Your Mendeley login stays.</div>
             <div class="row mt-1"><button type="button" class="btn" id="btn-remove-duplicate" ${busy ? "disabled" : ""}>Preview Removing mendeley-mcp</button></div>`
          : ""
      }
      ${activeFlow ? formBody : disclosure("mendeley-guide", summaryLabel, formBody)}
    </div>
  `;
}

function installedMcps(): McpInfo[] {
  return (state?.mcp_catalog || []).filter((m) => m.installed_hosts.length > 0 || m.venv_installed);
}

function uninstallHosts(): string[] {
  const used = new Set(installedMcps().filter((m) => uninstallMcps.has(m.id)).flatMap((m) => m.installed_hosts));
  return [...used].filter((h) => !uninstallSkipHosts.has(h));
}

function uninstallKey(): string {
  return `${[...uninstallMcps].sort().join(",")}|${uninstallHosts().sort().join(",")}|${uninstallRemoveVenv}`;
}

function renderUninstallReport(res: UninstallResult): string {
  if (!res.results) return `<div class="banner err" role="alert">${esc(res.error || "Uninstall failed.")}</div>`;
  return `
    <div id="uninstall-report" class="report" tabindex="-1">
      <strong>${res.dry_run ? "Preview. Nothing has changed yet." : "Uninstall results"}</strong>
      ${res.results
        .map(
          (r) => `
        <div class="report-row">
          ${statusPill(r.status)}
          <div>
            <strong>${esc(hostName(r.host))}</strong> <span class="muted">${esc(r.message)}</span>
            ${r.commands.map((c) => copyRow(c, "Uninstall command")).join("")}
            ${r.backup_path ? `<div class="muted">Backup: <code>${esc(r.backup_path)}</code></div>` : ""}
          </div>
        </div>`,
        )
        .join("")}
      ${(res.venvs || [])
        .map(
          (v) => `
        <div class="report-row">
          ${statusPill(v.status)}
          <div><strong>${esc(v.mcp)} environment</strong> <span class="muted">${esc(v.message)}</span><div class="muted"><code>${esc(v.path)}</code></div></div>
        </div>`,
        )
        .join("")}
      ${renderWarnings(res.warnings)}
      ${res.mendeley_logout_command ? copyRow(res.mendeley_logout_command, "Mendeley logout command") : ""}
    </div>
  `;
}

function renderUninstall(): string {
  const items = installedMcps();
  if (items.length === 0 && !uninstallResult) return "";
  const chosen = items.filter((m) => uninstallMcps.has(m.id));
  const hosts = [...new Set(chosen.flatMap((m) => m.installed_hosts))];
  const hasVenv = chosen.some((m) => m.venv_installed);
  const canPreview = chosen.length > 0 && (uninstallHosts().length > 0 || (hasVenv && uninstallRemoveVenv));
  const preview = uninstallResult?.dry_run && uninstallPreviewKey === uninstallKey() ? uninstallResult : null;
  const willRemove = Boolean(
    preview?.ok && [...(preview.results || []), ...(preview.venvs || [])].some((r) => r.status === "would_remove"),
  );
  const check = (attr: string, id: string, label: string, on: boolean, sub = ""): string => `
    <div class="option ${on ? "checked" : ""}"><label>
      <input type="checkbox" ${attr}="${esc(id)}" ${on ? "checked" : ""} />
      <span><strong>${esc(label)}</strong>${sub ? `<span class="muted">${esc(sub)}</span>` : ""}</span>
    </label></div>`;

  return `
    <section class="card" id="uninstall-card">
      ${disclosure(
        "uninstall",
        `Uninstall MCP servers <span class="muted">${items.length} installed</span>`,
        `
        <p class="muted">Removes the selected entries from your AI app and backs up the config file first. Skills, API keys, and saved logins stay.</p>
        <div class="option-grid">
          ${items.map((m) => check("data-uninstall-mcp", m.id, m.id, uninstallMcps.has(m.id), m.installed_hosts.map(hostName).join(", ") || "Environment only")).join("")}
        </div>
        ${
          hosts.length > 0
            ? `<p class="field-label mt-2">Remove from</p>
               <div class="option-grid compact mt-1">${hosts.map((h) => check("data-uninstall-host", h, hostName(h), !uninstallSkipHosts.has(h))).join("")}</div>`
            : ""
        }
        ${
          hasVenv
            ? `<div class="mt-2">${check("data-uninstall-venv", "1", "Also delete the isolated environment", uninstallRemoveVenv, "Frees disk space. Setup downloads it again if you reinstall.")}</div>`
            : ""
        }
        <div class="row mt-2">
          <button type="button" class="btn" id="btn-preview-uninstall" ${busy || !canPreview ? "disabled" : ""}>Preview Removal</button>
          <button type="button" class="btn danger" id="btn-apply-uninstall" ${busy || !willRemove ? "disabled" : ""}>Remove</button>
          <span class="muted">${!canPreview ? "Select at least one server." : !preview ? "Preview first to enable Remove." : ""}</span>
        </div>
        ${uninstallResult && (preview || !uninstallResult.dry_run) ? renderUninstallReport(uninstallResult) : ""}
      `,
        "plain-details",
      )}
    </section>
  `;
}

function renderStage4(): string {
  if (!state) return "";
  const pre = state.mcp_prereqs;
  const installedSkillSet = new Set(state.skills_installed_hosts || []);
  const skillsAvailable = state.skills_source_available !== false;

  const detectedHostSet = new Set(state.detected_hosts || []);

  const hostChecks = state.host_catalog
    .map((h) => {
      const isChecked = selectedHosts.has(h.id);
      const notes = [
        detectedHostSet.has(h.id) ? "Detected" : "",
        MANUAL_CLI_HOSTS.has(h.id) ? "Terminal command" : "",
        installedSkillSet.has(h.id) ? "Skills installed" : "",
      ].filter(Boolean);
      return `
      <div class="option ${isChecked ? "checked" : ""}"><label>
        <input type="checkbox" data-host-id="${esc(h.id)}" ${isChecked ? "checked" : ""} />
        <span><strong>${esc(hostName(h.id))}</strong>${notes.length ? `<span class="muted">${notes.join(" · ")}</span>` : ""}</span>
      </label></div>`;
    })
    .join("");

  const mcpGroups = MCP_GROUPS.map((g) => {
    const items = state!.mcp_catalog.filter((m) => mcpDisplayGroup(m) === g.status);
    return items.length === 0
      ? ""
      : `<div class="mcp-group" data-mcp-group="${g.status}">
          <h4>${g.title} <span class="pill ${g.badge}">${items.length}</span></h4>
          <div class="option-grid">${items.map(renderMcpOption).join("")}</div>
        </div>`;
  }).join("");

  const effectiveSkills = skillsAvailable && installSkillsEnabled;
  const hasSelection =
    (selectedMcps.size > 0 && selectedHosts.size > 0) ||
    (effectiveSkills && (selectedHosts.size > 0 || includeSharedSkills));
  const previewCurrent = hasSelection && stage4Preview?.ok && previewKey === currentSelectionKey();

  const skillsSectionHtml = skillsAvailable
    ? `
      <section class="stage-group">
        ${sectionHead("Sitaka skills", "12 slash-command skills and the GSD workflows.")}
        <div class="option-grid">
          <div class="option ${installSkillsEnabled ? "checked" : ""}"><label>
            <input type="checkbox" id="cb-install-skills" ${installSkillsEnabled ? "checked" : ""} />
            <span><strong>Install to selected apps</strong><span class="muted">Replaces the installed copy with this version.</span></span>
          </label></div>
          <div class="option ${installSkillsEnabled && includeSharedSkills ? "checked" : ""}"><label>
            <input type="checkbox" id="cb-include-shared" ${includeSharedSkills ? "checked" : ""} ${installSkillsEnabled ? "" : "disabled"} />
            <span><strong>Also install to Shared Agents</strong><span class="muted">For apps that read <code>~/.agents/skills</code>.</span></span>
          </label></div>
        </div>
      </section>
    `
    : "";

  const actionHint = !hasSelection
    ? "Select at least one app, then skills or an MCP server."
    : !previewCurrent
      ? "Preview first to enable Apply Setup."
      : "";

  return `
    <section class="card">
      <h2>Connect your AI app</h2>
      <p class="guide-note">Pick your apps and tools, preview the change, then apply it.</p>
      <section class="stage-group">
        ${sectionHead(
          "AI apps",
          `${selectedHosts.size} of ${state.host_catalog.length} selected`,
          `<button type="button" class="btn ghost" id="btn-host-select-all" ${busy ? "disabled" : ""}>Select All</button>
           <button type="button" class="btn ghost" id="btn-host-reset" ${busy ? "disabled" : ""}>Reset</button>`,
        )}
        <div class="option-grid compact">${hostChecks}</div>
      </section>
      ${skillsSectionHtml}
      <section class="stage-group">
        ${sectionHead(
          "MCP servers",
          `${selectedMcps.size} of ${state.mcp_catalog.length} selected`,
          `<button type="button" class="btn ghost" id="btn-mcp-select-ready" ${busy ? "disabled" : ""}>Select All Ready</button>
           <button type="button" class="btn ghost" id="btn-mcp-select-all" ${busy ? "disabled" : ""}>Select All</button>
           <button type="button" class="btn ghost" id="btn-mcp-reset" ${busy ? "disabled" : ""}>Reset</button>`,
        )}
        ${mcpGroups}
      </section>
      <div class="action-bar">
        <button type="button" class="btn" id="btn-preview-mcp" ${busy || !hasSelection ? "disabled" : ""}>Preview Setup</button>
        <button type="button" class="btn primary" id="btn-apply-mcp" ${busy || !previewCurrent ? "disabled" : ""}>Apply Setup</button>
        <span class="muted">${actionHint}</span>
      </div>
      ${disclosure(
        "stage4-tech",
        "Technical details",
        `<p>Helper tools: uv ${pre.uv && pre.uvx ? "found" : "missing"} · Git ${pre.git ? "found" : "missing"} · Node.js ${pre.npx ? "found" : "missing"}</p>
         <ul class="tech-list">
           ${state.host_catalog.map((h) => `<li>${esc(hostName(h.id))}: <code>${esc(h.target)}</code></li>`).join("")}
         </ul>`,
      )}
    </section>
    ${renderSetupPreview()}
    ${renderSetupReceipt()}
    ${renderUninstall()}
  `;
}

function renderSetupPreview(): string {
  if (!stage4Preview) return "";
  if (!stage4Preview.ok) {
    return `<div class="banner err" id="stage4-preview" role="alert">${esc(stage4Preview.error || "Preview failed")}</div>${renderWarnings(stage4Preview.warnings)}`;
  }
  const manualCmds: Array<{ host: string; command: string }> = [];
  for (const [host, entry] of Object.entries(stage4Preview.preview || {})) {
    const row = entry as Record<string, unknown> | null;
    if (row && typeof row === "object" && row.mode === "manual_cli" && typeof row.command === "string" && row.command.trim()) {
      manualCmds.push({ host, command: row.command.trim() });
    }
  }
  const mcps = stage4Preview.mcps || [];
  const skills = stage4Preview.skills_preview || [];
  const lines: string[] = [];
  if (mcps.length > 0) {
    // A host that is skipped has an empty server list in its preview.
    const targets = (stage4Preview.hosts || []).filter((h) =>
      Object.values((stage4Preview?.preview?.[h.host] || {}) as Record<string, unknown>).some((v) => typeof v === "string" || Object.keys(v || {}).length > 0),
    );
    lines.push(`${mcps.length} MCP server(s) to ${targets.map((h) => esc(hostName(h.host))).join(", ")}`);
  }
  if (skills.length > 0) lines.push(`12 Sitaka skills to ${skills.map((s) => esc(hostName(s.host))).join(", ")}`);

  return `
    <section class="card" id="stage4-preview">
      <h3>Setup preview</h3>
      <p class="guide-note">${lines.length ? "Nothing has changed yet. Sitaka will add:" : "Nothing to add. Your selection is already set up."}</p>
      <ul class="plain-list">${lines.map((l) => `<li>${l}</li>`).join("")}</ul>
      ${renderWarnings(stage4Preview.warnings)}
      ${manualCmds
        .map(
          (c) =>
            `<div class="cmd-row"><span class="muted">${esc(hostName(c.host))}</span><code>${esc(c.command)}</code><button type="button" class="btn" data-copy-text="${esc(c.command)}" data-copy-label="${esc(hostName(c.host))} terminal command">Copy</button></div>`,
        )
        .join("")}
      ${disclosure(
        "preview-tech",
        "Files and JSON",
        `<ul class="tech-list">
          ${skills.map((s) => `<li>${esc(hostName(s.host))} skills: <code>${esc(s.dest)}</code></li>`).join("")}
          ${mcps.length > 0 ? (stage4Preview.hosts || []).map((h) => `<li>${esc(hostName(h.host))} MCP: <code>${esc(h.target)}</code></li>`).join("") : ""}
        </ul>
        ${
          mcps.length > 0
            ? `<p class="mt-1">API keys are hidden here. <button type="button" class="link" id="btn-copy-preview">Copy JSON</button></p>
               <pre class="code" tabindex="0" aria-label="Setup preview JSON">${esc(JSON.stringify(stage4Preview.preview || {}, null, 2))}</pre>`
            : ""
        }`,
      )}
    </section>
  `;
}

function renderSetupReceipt(): string {
  if (!stage4ApplyResult) return "";
  const row = (status: string, title: string, message: string, extra = ""): string =>
    `<div class="report-row">${statusPill(status)}<div><strong>${esc(title)}</strong> <span class="muted">${esc(message)}</span>${extra}</div></div>`;
  return `
    <section class="card" id="stage4-receipt">
      <h3>Setup results</h3>
      ${renderWarnings(stage4ApplyResult.warnings)}
      ${(stage4ApplyResult.skills_results || []).map((r) => row(r.status, `${hostName(r.host)} skills`, r.message)).join("")}
      ${(stage4ApplyResult.results || [])
        .map((r) => {
          const cmd = r.status === "manual_cli" ? r.message.match(/'(sitaka-research [^']+)'/)?.[1] : undefined;
          return row(
            r.status,
            `${hostName(r.host)} MCP`,
            `${r.message}${r.backup_path ? " (backup saved)" : ""}`,
            cmd ? ` <button type="button" class="btn" data-copy-text="${esc(cmd)}" data-copy-label="${esc(hostName(r.host))} terminal command">Copy Command</button>` : "",
          );
        })
        .join("")}
    </section>
  `;
}

function renderStage5(): string {
  if (!state) return "";
  const tierKey = state.modes.SITAKA_TIER_MODE || "balanced";
  const syncedHosts = (state.skills_installed_hosts || []).map(hostName);
  const connected = state.mcp_catalog.filter((m) => m.installed_hosts.length > 0).length;

  const quickCheckHtml = !quickCheckResult
    ? ""
    : quickCheckResult.ok
      ? `
        <div class="report" id="quick-check-result">
          <div class="report-row">
            ${statusPill(quickCheckResult.doiStatus)}
            <div>
              <strong>${esc(quickCheckResult.title || "DOI 10.1038/nature12373")}</strong>
              <div class="muted">${[quickCheckResult.venue, quickCheckResult.year, quickCheckResult.oaPdf ? "Open-access PDF available" : ""].filter(Boolean).map(esc).join(" · ")}</div>
            </div>
          </div>
        </div>
      `
      : `<div class="banner err" id="quick-check-result" role="alert">${esc(quickCheckResult.error || "Quick check failed.")}</div>`;

  const shortcutHtml =
    transport.mode === "standalone"
      ? `
        <div class="row mt-2">
          <button type="button" class="btn" id="btn-create-shortcut" ${busy ? "disabled" : ""}>Create Desktop Shortcut</button>
          <span class="muted">Reopens this wizard.</span>
        </div>
        ${
          shortcutResult
            ? `<div class="banner ${shortcutResult.ok ? "ok" : "err"}" id="shortcut-result" ${shortcutResult.ok ? "" : 'role="alert"'}>${esc(shortcutResult.ok ? shortcutResult.message || "Desktop shortcut created." : shortcutResult.error || "Could not create shortcut.")}</div>`
            : ""
        }
      `
      : "";

  const command = (label: string, text: string): string => `
    <div class="cmd-row">
      <span class="muted">${label}</span>
      <code>${esc(text)}</code>
      <button type="button" class="btn" data-copy-text="${esc(text)}" data-copy-label="${label} command">Copy</button>
    </div>`;

  return `
    <section class="card">
      <h2>Finish and verify</h2>
      <dl class="facts">
        <div><dt>Databases</dt><dd>${state.ready_count} of ${state.total_providers} ready <span class="muted">${esc(TIER_LABELS[tierKey] || tierKey)}</span></dd></div>
        <div><dt>Email</dt><dd>${state.shared_email ? esc(state.shared_email) : "Not set"}</dd></div>
        <div><dt>Skills</dt><dd>${syncedHosts.length > 0 ? `12 Sitaka skills in ${esc(syncedHosts.join(", "))}` : "Not installed. Use Step 4."}</dd></div>
        <div><dt>MCP servers</dt><dd>${connected > 0 ? `${connected} installed` : "None installed. Use Step 4."}</dd></div>
      </dl>
      ${disclosure(
        "finish-tech",
        "Technical details",
        `<ul class="tech-list">
          <li>Settings file: <code>${esc(state.env_path)}</code>${state.env_exists ? "" : " (created on first save)"}</li>
          <li>Command line: ${state.global_cli_available ? "sitaka-research is on your PATH" : "use the project .venv"}</li>
        </ul>`,
      )}
    </section>

    <section class="card">
      <div class="card-head">
        <h3>Connection check</h3>
        <button type="button" class="btn primary" id="btn-run-quick-check" ${busy ? "disabled" : ""}>Run Quick Check</button>
      </div>
      <p class="guide-note">Looks up one real DOI in Crossref and OpenAlex. Changes nothing.</p>
      ${quickCheckHtml}
    </section>

    <section class="card">
      <h3>Start researching</h3>
      <p class="guide-note">Restart your AI app first so it loads the new skills and MCP servers.</p>
      ${command("AI chat", "/sitaka-research retrieval augmented generation in academic writing")}
      ${command("Terminal", 'sitaka-research search "retrieval augmented generation" --limit 5')}
      ${command("This wizard", "sitaka-research setup --gui")}
      ${shortcutHtml}
    </section>
  `;
}

function renderStepFooter(): string {
  const navMap: Record<TabId, { prev?: { id: TabId; label: string }; next?: { id: TabId; label: string } }> = {
    overview: { next: { id: "stage1", label: "Start Setup" } },
    stage1: {
      prev: { id: "overview", label: "Back" },
      next: { id: "stage2", label: "Next: API Keys" },
    },
    stage2: {
      prev: { id: "stage1", label: "Back" },
      next: { id: "stage3", label: "Next: Advanced" },
    },
    stage3: {
      prev: { id: "stage2", label: "Back" },
      next: { id: "stage4", label: "Next: Connect AI" },
    },
    stage4: {
      prev: { id: "stage3", label: "Back" },
      next: { id: "stage5", label: "Next: Finish" },
    },
    stage5: {
      prev: { id: "stage4", label: "Back" },
      next: { id: "overview", label: "Back to Overview" },
    },
  };
  const cfg = navMap[activeTab];
  const rightAction =
    activeTab === "stage5" && transport.mode === "standalone"
      ? `<button type="button" class="btn primary" id="btn-finish-close" ${busy ? "disabled" : ""}>Finish &amp; Close</button>`
      : cfg.next
        ? `<button type="button" class="btn primary" data-nav-tab="${cfg.next.id}">${esc(cfg.next.label)}</button>`
        : "";
  return `
    <nav class="step-footer" aria-label="Step navigation">
      <div>
        ${cfg.prev ? `<button type="button" class="btn" data-nav-tab="${cfg.prev.id}">${esc(cfg.prev.label)}</button>` : ""}
      </div>
      <div>
        ${rightAction}
      </div>
    </nav>
  `;
}

function render(): void {
  const focusSnap = captureFocusSnapshot();
  const prevScrollY = window.scrollY;
  const prevShellScroll = root.scrollTop;

  if (wizardClosed) {
    root.innerHTML = `
      <div class="card">
        <h2>Sitaka Setup Wizard Closed</h2>
        <p class="guide-note">The local setup server has stopped cleanly. You may close this window or tab now.</p>
      </div>
    `;
    return;
  }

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

  const s2Count = getStageConfiguredKeys("stage2").length;
  const s3Count = getStageConfiguredKeys("stage3").length;
  const syncedSkillsCount = (state.skills_installed_hosts || []).length;
  const tabs: Array<{ id: TabId; label: string; meta?: string; done?: boolean }> = [
    { id: "overview", label: "Overview" },
    { id: "stage1", label: "1. Email", meta: state.shared_email ? "Set" : undefined, done: Boolean(state.shared_email) },
    { id: "stage2", label: "2. API Keys", meta: s2Count > 0 ? String(s2Count) : undefined },
    { id: "stage3", label: "3. Advanced", meta: s3Count > 0 ? String(s3Count) : undefined },
    { id: "stage4", label: "4. Connect AI", meta: syncedSkillsCount > 0 ? String(syncedSkillsCount) : undefined, done: syncedSkillsCount > 0 },
    { id: "stage5", label: "5. Finish" },
  ];

  const themeBtnLabel = getEffectiveTheme() === "dark" ? "Light Mode" : "Dark Mode";

  const body =
    activeTab === "overview"
      ? renderOverview()
      : activeTab === "stage1"
        ? renderStage1()
        : activeTab === "stage2"
          ? renderStage2()
          : activeTab === "stage3"
            ? renderStage3()
            : activeTab === "stage4"
              ? renderStage4()
              : renderStage5();

  root.innerHTML = `
    <div class="header">
      <div class="title-block">
        <h1>Sitaka Setup</h1>
        ${state.current_version ? `<span class="version-tag">v${esc(state.current_version)}</span>` : ""}
      </div>
      <div class="header-actions">
        ${transport.mode === "standalone" ? `<button type="button" class="btn ghost" id="btn-toggle-theme" ${busy ? "disabled" : ""}>${themeBtnLabel}</button>` : ""}
        <button type="button" class="btn ghost" id="btn-refresh" ${busy ? "disabled" : ""}>Refresh</button>
        ${transport.mode === "standalone" ? `<button type="button" class="btn ghost" id="btn-close-wizard" ${busy ? "disabled" : ""}>Close</button>` : ""}
      </div>
    </div>
    <div class="tabs" role="tablist" aria-label="Setup Wizard Stages">
      ${tabs
        .map(
          (t) =>
            `<button type="button" class="tab-btn ${activeTab === t.id ? "active" : ""}" id="tab-${t.id}" role="tab" aria-selected="${activeTab === t.id ? "true" : "false"}" aria-controls="wizard-tabpanel" tabindex="${activeTab === t.id ? "0" : "-1"}" data-tab="${t.id}"><span>${esc(t.label)}</span>${t.meta ? `<span class="tab-meta ${t.done ? "done" : ""}">${esc(t.meta)}</span>` : ""}</button>`,
        )
        .join("")}
    </div>
    ${renderUpdateBanner()}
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
  root.querySelector("#btn-copy-upgrade-cmd")?.addEventListener("click", async () => {
    const cmd = state?.update?.upgrade_command;
    if (!cmd) return;
    const ok = await copyText(cmd);
    if (ok) {
      updateCopied = true;
      banner = { kind: "ok", text: "Upgrade command copied to clipboard." };
    } else {
      banner = { kind: "warn", text: "Clipboard copy blocked by host; select and copy manually." };
    }
    render();
  });

  root.querySelector("#btn-dismiss-update")?.addEventListener("click", () => {
    const latest = state?.update?.latest_version;
    if (!latest) return;
    saveDismissedUpdateVersion(latest);
    render();
  });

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
      if (targetVar) openDetails.add(`key:${targetVar}`);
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
        const payload = await transport.callTool("setup_wizard_test_key", {
          var: varName,
          use_saved: true,
        });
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

async function reloadState(): Promise<void> {
  const payload = await callAppTool("setup_wizard_get_state", {});
  if (payload.providers) state = payload as unknown as WizardState;
}

function syncMendeleyCommandPreview(): void {
  const { cmd, ready, validationErr } = buildMendeleyCommand();
  const codeEl = root.querySelector<HTMLElement>("#mendeley-cmd-code");
  if (codeEl) codeEl.textContent = cmd;
  const copyBtn = root.querySelector<HTMLButtonElement>("#btn-mendeley-copy");
  if (copyBtn) {
    copyBtn.dataset.copyText = cmd;
    copyBtn.disabled = busy || !ready;
  }
  const errEl = root.querySelector<HTMLElement>("#mendeley-validation-err");
  if (errEl) {
    errEl.textContent = validationErr;
    errEl.hidden = !validationErr;
  }
}

async function installMendeleyTool(): Promise<void> {
  mendeleyInstalling = true;
  mendeleyNotice = null;
  banner = null;
  const res = (await callAppTool("setup_wizard_mendeley_login", { action: "install" })) as MendeleyLogin;
  mendeleyInstalling = false;
  if (res.ok) {
    await reloadState();
    mendeleyNotice = { kind: "ok", text: "mendeley-mcp installed. Paste your Client ID and Client Secret to copy the command." };
  } else {
    mendeleyNotice = { kind: "err", text: String(res.message || res.error || "Could not install mendeley-mcp.") };
  }
  render();
}

async function checkMendeleyStatus(): Promise<void> {
  mendeleyNotice = null;
  banner = null;
  await reloadState();
  if (state?.mcp_prereqs?.mendeley_auth) {
    mendeleyDraft.id = "";
    mendeleyDraft.secret = "";
    openDetails.delete("mendeley-guide");
    mendeleyNotice = null;
    banner = { kind: "ok", text: "Mendeley login saved. Restart your AI app to use it." };
  } else {
    mendeleyNotice = {
      kind: "warn",
      text: "Not logged in yet. Run the command in your terminal, approve in your browser, then click Check Login Status again.",
    };
  }
  render();
}

function bindMendeleyLogin(): void {
  const bindInput = (id: string, key: "id" | "secret"): void => {
    const input = root.querySelector<HTMLInputElement>(id);
    input?.addEventListener("input", () => {
      mendeleyDraft[key] = input.value;
      syncMendeleyCommandPreview();
    });
  };
  bindInput("#mendeley-client-id", "id");
  bindInput("#mendeley-client-secret", "secret");

  root.querySelectorAll<HTMLButtonElement>("[data-mendeley-shell]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = btn.dataset.mendeleyShell;
      if (next === "cmd" || next === "powershell") {
        mendeleyShell = next;
        render();
      }
    });
  });
  root.querySelector("#btn-mendeley-install")?.addEventListener("click", () => void installMendeleyTool());
  root.querySelector("#btn-mendeley-check")?.addEventListener("click", () => void checkMendeleyStatus());
}

async function runUninstall(dryRun: boolean): Promise<void> {
  const key = uninstallKey();
  const res = (await callAppTool("setup_wizard_uninstall_mcp", {
    mcps: [...uninstallMcps],
    hosts: uninstallHosts(),
    dry_run: dryRun,
    remove_venv: uninstallRemoveVenv,
  })) as unknown as UninstallResult;
  if (!dryRun) {
    uninstallMcps.clear();
    uninstallSkipHosts.clear();
    uninstallRemoveVenv = false;
    await reloadState();
  }
  uninstallResult = res;
  uninstallPreviewKey = dryRun ? key : "";
  banner = !res.ok
    ? { kind: "err", text: String(res.error || "Uninstall failed.") }
    : dryRun
      ? null
      : { kind: "ok", text: "Uninstall finished. Restart your AI app." };
  render();
  const report = root.querySelector<HTMLElement>("#uninstall-report");
  report?.focus({ preventScroll: true });
  report?.scrollIntoView({ block: "nearest" });
}

function bindUninstall(): void {
  const bindSet = (attr: string, apply: (id: string, on: boolean) => void): void => {
    root.querySelectorAll<HTMLInputElement>(`[${attr}]`).forEach((cb) => {
      cb.addEventListener("change", () => {
        apply(cb.getAttribute(attr) || "", cb.checked);
        uninstallResult = null;
        render();
      });
    });
  };
  bindSet("data-uninstall-mcp", (id, on) => {
    if (on) uninstallMcps.add(id);
    else uninstallMcps.delete(id);
    // Its checkbox disappears with the last server that has one, so never keep the choice hidden.
    if (!installedMcps().some((m) => uninstallMcps.has(m.id) && m.venv_installed)) uninstallRemoveVenv = false;
  });
  bindSet("data-uninstall-host", (id, on) => {
    if (on) uninstallSkipHosts.delete(id);
    else uninstallSkipHosts.add(id);
  });
  bindSet("data-uninstall-venv", (_id, on) => {
    uninstallRemoveVenv = on;
  });
  root.querySelector("#btn-remove-duplicate")?.addEventListener("click", () => {
    const twice = state?.mendeley_duplicates || {};
    uninstallMcps.clear();
    uninstallMcps.add("mendeley-mcp");
    uninstallSkipHosts.clear();
    installedMcps()
      .filter((m) => m.id === "mendeley-mcp")
      .flatMap((m) => m.installed_hosts)
      .filter((h) => !twice[h]?.both)
      .forEach((h) => uninstallSkipHosts.add(h));
    uninstallRemoveVenv = false;
    openDetails.add("uninstall");
    void runUninstall(true);
  });
  root.querySelector("#btn-preview-uninstall")?.addEventListener("click", () => void runUninstall(true));
  root.querySelector("#btn-apply-uninstall")?.addEventListener("click", () => void runUninstall(false));
}

function bindEvents(): void {
  root.querySelectorAll<HTMLElement>("[data-details-key]").forEach((summary) => {
    const details = summary.parentElement as HTMLDetailsElement;
    details.addEventListener("toggle", () => {
      const key = summary.dataset.detailsKey || "";
      if (details.open) openDetails.add(key);
      else openDetails.delete(key);
    });
  });
  bindUninstall();
  bindMendeleyLogin();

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

  root.querySelector("#btn-toggle-theme")?.addEventListener("click", () => {
    toggleStandaloneTheme();
  });

  const closeWizard = async (): Promise<void> => {
    if (!transport.shutdown) return;
    busy = true;
    render();
    try {
      await transport.shutdown();
    } finally {
      busy = false;
      wizardClosed = true;
      render();
      try {
        window.close();
      } catch {
        // Fallback browser tabs may ignore window.close(); closed card remains visible.
      }
    }
  };

  root.querySelector("#btn-close-wizard")?.addEventListener("click", () => {
    void closeWizard();
  });

  root.querySelector("#btn-finish-close")?.addEventListener("click", () => {
    void closeWizard();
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
        const isConfigured = Boolean(state.vars[k]?.configured || state.vars[k]?.env_configured);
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
        void transport.openLink(url);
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
      const isConfigured = Boolean(state?.vars[varName]?.configured || state?.vars[varName]?.env_configured);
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

  root.querySelector("#btn-mcp-select-ready")?.addEventListener("click", () => {
    if (!state) return;
    selectedMcps.clear();
    state.mcp_catalog.filter((m) => mcpDisplayGroup(m) === "ready").forEach((m) => selectedMcps.add(m.id));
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
    if (state?.detected_hosts && state.detected_hosts.length > 0) {
      state.detected_hosts.forEach((h) => selectedHosts.add(h));
    } else {
      selectedHosts.add("antigravity");
    }
    stage4ApplyResult = null;
    render();
  });

  root.querySelector<HTMLInputElement>("#cb-install-skills")?.addEventListener("change", (e) => {
    installSkillsEnabled = (e.currentTarget as HTMLInputElement).checked;
    stage4ApplyResult = null;
    render();
  });

  root.querySelector<HTMLInputElement>("#cb-include-shared")?.addEventListener("change", (e) => {
    includeSharedSkills = (e.currentTarget as HTMLInputElement).checked;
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
    const skillsActive = state?.skills_source_available !== false && installSkillsEnabled;
    const res = await callAppTool("setup_wizard_preview_mcp", {
      mcps: [...selectedMcps],
      hosts: [...selectedHosts],
      install_skills: skillsActive,
      include_shared_skills: skillsActive && includeSharedSkills,
    });
    stage4Preview = res as unknown as Stage4Preview;
    stage4ApplyResult = null;
    if (stage4Preview.ok) {
      previewKey = currentSelectionKey();
      banner = { kind: "ok", text: "Preview ready below. Nothing has changed yet." };
    } else {
      banner = { kind: "err", text: String(stage4Preview.error || "Preview failed.") };
    }
    render();
    root.querySelector<HTMLElement>("#stage4-preview")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  });

  root.querySelector("#btn-apply-mcp")?.addEventListener("click", async () => {
    const skillsActive = state?.skills_source_available !== false && installSkillsEnabled;
    const res = await callAppTool("setup_wizard_apply_mcp", {
      mcps: [...selectedMcps],
      hosts: [...selectedHosts],
      install_skills: skillsActive,
      include_shared_skills: skillsActive && includeSharedSkills,
    });
    stage4ApplyResult = res as unknown as Stage4ApplyResult;
    if (stage4ApplyResult.ok) {
      stage4Preview = null;
      previewKey = "";
      await reloadState();
      banner = { kind: "ok", text: "Setup applied. Restart your AI app to load it." };
    } else {
      banner = { kind: "err", text: String(stage4ApplyResult.error || "Some host configurations failed.") };
    }
    render();
    root.querySelector<HTMLElement>("#stage4-receipt")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  });

  root.querySelector("#btn-run-quick-check")?.addEventListener("click", async () => {
    const docRes = await callAppTool("doctor", {});
    const doiRes = await callAppTool("verify_doi", {
      doi: "10.1038/nature12373",
      include_citations: false,
    });
    if (doiRes.status) {
      const paper = (doiRes.paper as Record<string, unknown> | undefined) || {};
      const integrity = (doiRes.integrity as Record<string, unknown> | undefined) || {};
      const modes = (docRes.modes as Record<string, string> | undefined) || {};
      quickCheckResult = {
        ok: true,
        doiStatus: String(doiRes.status),
        title: typeof paper.title === "string" ? paper.title : undefined,
        year: (paper.year as number | string | null | undefined) ?? null,
        venue: typeof paper.venue === "string" ? paper.venue : undefined,
        oaPdf: Boolean(integrity.oa_pdf_url || paper.pdf_url),
        readyCount: typeof docRes.ready_count === "number" ? docRes.ready_count : state?.ready_count,
        totalProviders: typeof docRes.total_providers === "number" ? docRes.total_providers : state?.total_providers,
        tierMode: modes.SITAKA_TIER_MODE || state?.modes.SITAKA_TIER_MODE,
      };
      banner = { kind: "ok", text: `Live verification succeeded (${quickCheckResult.doiStatus}).` };
    } else {
      quickCheckResult = {
        ok: false,
        doiStatus: "ERROR",
        error: String(doiRes.error || docRes.error || "Could not verify live connection."),
      };
      banner = { kind: "err", text: quickCheckResult.error || "Quick check failed." };
    }
    render();
  });

  root.querySelector("#btn-create-shortcut")?.addEventListener("click", async () => {
    const res = await callAppTool("setup_wizard_create_shortcut", {});
    shortcutResult = {
      ok: Boolean(res.ok),
      path: typeof res.path === "string" ? res.path : undefined,
      message: typeof res.message === "string" ? res.message : undefined,
      error: typeof res.error === "string" ? res.error : undefined,
    };
    banner = shortcutResult.ok
      ? { kind: "ok", text: shortcutResult.message || "Desktop shortcut created." }
      : { kind: "err", text: shortcutResult.error || "Failed to create Desktop shortcut." };
    render();
  });
}

function createMcpTransport(): WizardTransport {
  const app = new App({ name: "Sitaka Setup Wizard", version: "1.0.0" }, {});

  // Register handlers BEFORE connect() so no initial notification is missed.
  app.ontoolinput = ({ arguments: args }) => {
    const stage = (args as Record<string, unknown> | undefined)?.initial_stage;
    if (
      stage === "overview" ||
      stage === "stage1" ||
      stage === "stage2" ||
      stage === "stage3" ||
      stage === "stage4" ||
      stage === "stage5"
    ) {
      activeTab = stage;
    }
    render();
  };

  app.ontoolresult = (result) => {
    const payload = parseToolPayload(
      result as { structuredContent?: unknown; content?: Array<{ type: string; text?: string }> },
    );
    if (payload.providers) {
      applyStateDefaults(payload as unknown as WizardState);
      render();
    }
  };

  app.onhostcontextchanged = (ctx) => {
    if (ctx.theme) applyDocumentTheme(ctx.theme);
    if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
  };

  return {
    mode: "mcp",
    async connect() {
      await app.connect();
      const caps = app.getHostCapabilities() as Record<string, unknown> | undefined;
      const ctx = app.getHostContext();
      if (ctx?.theme) applyDocumentTheme(ctx.theme);
      if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
      return { canOpenLinks: Boolean(caps?.openLinks) };
    },
    async callTool(name, args) {
      const slowTools = name === "setup_wizard_apply_mcp" || name === "setup_wizard_mendeley_login";
      const res = await app.callServerTool(
        { name, arguments: args },
        slowTools ? { timeout: 180_000 } : undefined,
      );
      return parseToolPayload(
        res as { structuredContent?: unknown; content?: Array<{ type: string; text?: string }> },
      );
    },
    async openLink(url) {
      await app.openLink({ url });
    },
  };
}

function createStandaloneTransport(cfg: StandaloneConfig): WizardTransport {
  let closed = false;
  let eventsAbort: AbortController | null = null;

  const startEventsStream = (): void => {
    const loop = async (): Promise<void> => {
      while (!closed) {
        const ac = new AbortController();
        eventsAbort = ac;
        try {
          const resp = await fetch("/api/events", {
            method: "GET",
            headers: { "X-Sitaka-Token": cfg.token },
            signal: ac.signal,
            cache: "no-store",
          });
          if (!resp.ok || !resp.body) {
            if (resp.status === 403) return;
          } else {
            const reader = resp.body.getReader();
            while (!closed) {
              const { done } = await reader.read();
              if (done) break;
            }
          }
        } catch {
          if (closed) return;
        }
        if (!closed) {
          await new Promise((resolve) => window.setTimeout(resolve, 1000));
        }
      }
    };
    void loop();
  };

  return {
    mode: "standalone",
    async connect() {
      initStandaloneTheme();
      if (
        cfg.initialStage &&
        (cfg.initialStage === "overview" ||
          cfg.initialStage === "stage1" ||
          cfg.initialStage === "stage2" ||
          cfg.initialStage === "stage3" ||
          cfg.initialStage === "stage4" ||
          cfg.initialStage === "stage5")
      ) {
        activeTab = cfg.initialStage;
      }
      if (Array.isArray(cfg.initialPlatforms) && cfg.initialPlatforms.length > 0) {
        explicitHostsFromCli = true;
        selectedHosts.clear();
        cfg.initialPlatforms.forEach((h) => selectedHosts.add(h));
      }
      if (Array.isArray(cfg.initialMcps) && cfg.initialMcps.length > 0) {
        selectedMcps.clear();
        cfg.initialMcps.forEach((m) => selectedMcps.add(m));
      }

      startEventsStream();

      window.addEventListener("pagehide", () => {
        if (closed) return;
        try {
          const payload = new Blob([JSON.stringify({ token: cfg.token })], { type: "application/json" });
          navigator.sendBeacon("/api/closing", payload);
        } catch {
          // /api/events disconnect already drives grace-period shutdown.
        }
      });

      return { canOpenLinks: true };
    },
    async callTool(name, args) {
      const resp = await fetch("/api/tool", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Sitaka-Token": cfg.token,
        },
        body: JSON.stringify({ name, arguments: args }),
        cache: "no-store",
      });
      let data: Record<string, unknown> = {};
      try {
        data = (await resp.json()) as Record<string, unknown>;
      } catch {
        data = { ok: false, error: `HTTP ${resp.status}` };
      }
      if (!resp.ok && !data.error) {
        return { ok: false, error: `HTTP ${resp.status}` };
      }
      return data;
    },
    async openLink(url) {
      try {
        const resp = await fetch("/api/open-url", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Sitaka-Token": cfg.token,
          },
          body: JSON.stringify({ url }),
          cache: "no-store",
        });
        if (resp.ok) {
          const data = (await resp.json()) as { opened?: boolean };
          if (data.opened) return;
        }
      } catch {
        // Fall through to window.open fallback.
      }
      window.open(url, "_blank", "noopener,noreferrer");
    },
    async shutdown() {
      closed = true;
      eventsAbort?.abort();
      eventsAbort = null;
      try {
        await fetch("/api/shutdown", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Sitaka-Token": cfg.token,
          },
          body: "{}",
          cache: "no-store",
        });
      } catch {
        // Server may close socket immediately after acknowledging shutdown.
      }
    },
  };
}

transport = window.__SITAKA_STANDALONE__
  ? createStandaloneTransport(window.__SITAKA_STANDALONE__)
  : createMcpTransport();

async function init(): Promise<void> {
  const { canOpenLinks: linksAllowed } = await transport.connect();
  canOpenLinks = linksAllowed;
  if (!state) {
    await refreshState();
  }
}

void init();
