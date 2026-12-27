/**
 * AgentDeck Liquid Glass UI Mod for Herdr Desktop (Apache-2.0).
 * Adapted for Herdr's GPUI layout architecture (inspired by Herdr's `board` layout).
 */
import { View, div, svg, image } from "gpui-kit";
import { h_flex, v_flex, Input, InputState } from "gpui-base";
import {
  agents,
  spaces,
  panes,
  terminals,
  focused,
  props,
  run,
  exec,
  home,
  pickFolder,
  openOverlay,
  closeOverlay,
  notify,
  shared,
  setShared,
  setAgentOrder,
  window,
  checking,
} from "herdr";

const ICONS = "mods/agentdeck-liquid-glass/icons";
const ORCH_KEY = "ad.orch_status";
const MEM_KEY = "ad.mem_cache";
const TL_KEY = "ad.timeline_cache";

const G = {
  glass: "#ffffff10",
  glassHover: "#ffffff1c",
  glassActive: "#ffffff26",
  pillBg: "#0a112472",
  popover: "#0d152ce8",
  card: "#121c387a",
  cardHover: "#1b2a529e",
  cardFocused: "#1a2d5ab0",
  border: "#ffffff18",
  borderStrong: "#ffffff2c",
  focusBorder: "#60a5fa5c",
  ink: "#f4f7ff",
  secondary: "#c4d0e8",
  muted: "#8f9fc2",
  dim: "#627399",
  accent: "#70b5ff",
  accentSoft: "#60a5fa26",
  accentBorder: "#70b5ff58",
  warn: "#fbbf24",
  warnSoft: "#f59e0b26",
  ok: "#34d399",
  okSoft: "#34d39924",
  danger: "#f87171",
  dangerSoft: "#ef444428",
  violet: "#c4b5fd",
  violetSoft: "#a78bfa28",
};

const AGENT_STATES = [
  { key: "blocked", label: "Needs you", color: "#fbbf24", wash: "#f59e0b26", border: "#fbbf244d" },
  { key: "working", label: "Working", color: "#60a5fa", wash: "#60a5fa26", border: "#60a5fa52" },
  { key: "done", label: "Done", color: "#34d399", wash: "#34d39926", border: "#34d3994d" },
  { key: "idle", label: "Idle", color: "#94a3b8", wash: "#94a3b822", border: "#94a3b83d" },
];

const TASK_COLUMNS = [
  { key: "pending", label: "Pending", match: ["pending", "ready"], color: "#94a3b8", wash: "#94a3b822" },
  { key: "running", label: "Running", match: ["running", "testing"], color: "#60a5fa", wash: "#60a5fa26" },
  { key: "reviewing", label: "Reviewing", match: ["reviewing"], color: "#c4b5fd", wash: "#a78bfa26" },
  { key: "blocked", label: "Blocked", match: ["blocked", "waiting", "interrupted"], color: "#fbbf24", wash: "#f59e0b26" },
  { key: "completed", label: "Completed", match: ["completed"], color: "#34d399", wash: "#34d39926" },
  { key: "failed", label: "Failed", match: ["failed", "cancelled"], color: "#f87171", wash: "#ef444426" },
];

const PROFILES = [
  { key: "eco", label: "Eco", short: "Eco", desc: "Chỉ Leader tự xử lý, không tạo Worker." },
  { key: "balanced", label: "Balanced", short: "Balanced", desc: "Mặc định. Tối đa 1 Worker khi thực sự cần." },
  { key: "performance", label: "Performance", short: "Perf", desc: "Tối đa 2 Worker độc lập song song." },
  { key: "deep-review", label: "Deep Review", short: "Deep", desc: "Tối đa 4 Agent (khi yêu cầu rõ; tuân thủ trần hệ thống)." },
];

const DELEGATION_MODES = [
  { key: "auto", label: "Auto", desc: "Leader tự quyết định khi nào cần Worker." },
  { key: "leader-only", label: "Leader Only", desc: "Leader tự thực hiện toàn bộ, chặn Worker." },
  { key: "delegate-first", label: "Delegate First", desc: "Ưu tiên Worker code; Leader lập kế hoạch, review & nghiệm thu." },
  { key: "review-only", label: "Review Only", desc: "Leader chỉ điều phối/review/test; mọi thay đổi code giao Worker." },
];

const IMPL_PROVIDERS = [
  { key: "auto", label: "Auto" },
  { key: "codex", label: "Codex" },
  { key: "antigravity", label: "Antigravity" },
];

const ROLE_CHOICES = [
  "auto", "leader", "architect", "backend-developer", "frontend-developer",
  "ml-engineer", "code-reviewer", "tester", "devops-engineer",
];

const stateMeta = (key) => AGENT_STATES.find((s) => s.key === key) ?? AGENT_STATES[3];
const profileMeta = (key) => PROFILES.find((p) => p.key === key) ?? PROFILES[1];
const orchBin = () => `${home()}/.local/bin/agentdeck`;

const lineIcon = (name, size = 14, color = G.secondary) =>
  svg(`${ICONS}/${name}.svg`).size(size).text_color(color).flex_none();

const programIcon = (program, size = 15, fallbackColor = G.accent) =>
  program?.icon
    ? (program.tint ? svg(program.icon).text_color(G.ink) : image(program.icon)).size(size).flex_none()
    : lineIcon("terminal", size, fallbackColor);

const dot = (color, size = 7) => div().size(size).rounded(size).bg(color).flex_none();
const specularLine = (opacity = "#ffffff2e") =>
  h_flex().w_full().px(20).flex_none().child(div().h(1).flex_1().bg(opacity));

function stopDrag(el) {
  return el.on_mouse_down("left", (_e, cx) => cx.stop_propagation());
}

function extractModel(term) {
  if (!term) return null;
  if (typeof term.report?.model === "string" && term.report.model.trim()) return term.report.model.trim();
  const argv = Array.isArray(term.argv) ? term.argv : [];
  for (let i = 0; i < argv.length; i++) {
    const arg = String(argv[i] ?? "");
    if ((arg === "--model" || arg === "-m") && argv[i + 1]) return String(argv[i + 1]).trim();
    if (arg.startsWith("--model=")) {
      const v = arg.slice("--model=".length).trim();
      if (v) return v;
    }
  }
  return null;
}

function formatElapsed(sinceMs) {
  if (!sinceMs || sinceMs <= 0) return "<1m";
  const diffSec = Math.max(0, Math.floor((Date.now() - sinceMs) / 1000));
  if (diffSec < 60) return "<1m";
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins}m`;
  const hrs = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem ? `${hrs}h ${rem}m` : `${hrs}h`;
}

function formatTtl(expiresMs) {
  if (!expiresMs) return "N/A";
  const remSec = Math.floor((expiresMs - Date.now()) / 1000);
  if (remSec <= 0) return "expired";
  return remSec < 60 ? `${remSec}s` : `${Math.ceil(remSec / 60)}m`;
}

async function runOrch(args) {
  const res = await exec(orchBin(), args, { timeout: 20000 });
  const raw = (res.stdout || "").trim();
  let parsed = null;
  if (raw) {
    try { parsed = JSON.parse(raw); } catch { parsed = null; }
  }
  return { code: res.code, data: parsed, stdout: raw, stderr: (res.stderr || "").trim() };
}

async function refreshOrchStatus() {
  try {
    const res = await runOrch(["status"]);
    if (res.data?.ok) {
      setShared(ORCH_KEY, res.data);
      return res.data;
    }
  } catch (err) {
    console.log("herdr-orch status error:", String(err));
  }
  return shared(ORCH_KEY) ?? null;
}

async function refreshProjectMemory(projectName) {
  if (!projectName) return null;
  try {
    const res = await runOrch(["memory", "show", projectName]);
    if (res.data?.ok) {
      setShared(MEM_KEY, { project: projectName, ...res.data });
      return res.data;
    }
  } catch { /* ignore */ }
  return null;
}

async function refreshTimeline(projectName = null) {
  try {
    const args = ["timeline", "--limit", "25"];
    if (projectName) args.push("--project", projectName);
    const res = await runOrch(args);
    if (res.data?.ok) {
      setShared(TL_KEY, res.data.events ?? []);
      return res.data.events ?? [];
    }
  } catch { /* ignore */ }
  return [];
}

function getOrchStatus() {
  return shared(ORCH_KEY) ?? null;
}

function findActiveProject(orch) {
  const activeSpace = spaces().find((s) => s.active);
  const projs = orch?.projects ?? [];
  if (!activeSpace) return projs[0] ?? null;
  return (
    projs.find((p) => p.name === activeSpace.name || p.space_name === activeSpace.name || p.path === activeSpace.folder) ??
    projs[0] ??
    null
  );
}

function collectLiveAgents(orch) {
  const paneAgents = agents();
  const allTerms = terminals();
  const allSpaces = spaces();
  const activeSpace = allSpaces.find((s) => s.active) ?? allSpaces[0];
  const spaceById = new Map(allSpaces.map((s) => [s.id, s]));
  const termByAddr = new Map(allTerms.map((t) => [t.address, t]));
  const orchByAddr = new Map((orch?.agents ?? []).map((a) => [a.address, a]));
  const agentByAddr = new Map();

  const merged = paneAgents.map((a) => {
    const term = termByAddr.get(a.address);
    const o = orchByAddr.get(a.address);
    const sp = spaceById.get(a.space);
    const roleName = term?.name || a.pane_name || o?.role || a.program?.name || a.app || a.address;
    const item = {
      address: a.address,
      pane: a.pane ?? null,
      parent: term?.parent ?? o?.parent ?? null,
      status: a.status,
      since: a.since ?? null,
      roleName,
      program: a.program,
      programName: a.program?.name ?? a.app ?? "Agent",
      model: extractModel(term),
      spaceId: a.space,
      spaceName: a.space_name,
      project: o?.project ?? a.space_name,
      branch: sp?.branch ?? null,
      tabName: a.tab_name,
      focused: Boolean(a.focused),
      isSubAgent: false,
      role: o?.role ?? term?.labels?.["herdr.orch.role"] ?? null,
      provider: o?.provider ?? term?.labels?.["herdr.orch.provider"] ?? a.program?.name ?? a.app ?? null,
      managed: Boolean(o?.managed || term?.labels?.["herdr.orch.managed"] === "1"),
      mcpVerified: Boolean(o?.mcp_verified),
      taskId: o?.task_id ?? term?.labels?.["herdr.orch.task_id"] ?? null,
      rssMb: o?.rss_mb ?? null,
      pssMb: o?.pss_mb ?? null,
      cpuPercent: o?.cpu_percent ?? null,
      processCount: o?.process_count ?? null,
      title: a.title || "",
    };
    agentByAddr.set(a.address, item);
    return item;
  });

  for (const t of allTerms) {
    if (agentByAddr.has(t.address) || t.state !== "live") continue;
    const rawSt = typeof t.status === "string" ? t.status : t.status?.state;
    const isManaged = Boolean(orchByAddr.get(t.address)?.managed || t.labels?.["herdr.orch.managed"] === "1");
    const st = AGENT_STATES.some((s) => s.key === rawSt) ? rawSt : (isManaged ? "blocked" : null);
    if (!st) continue;
    const o = orchByAddr.get(t.address);
    const parentAgent = t.parent ? agentByAddr.get(t.parent) : null;
    const roleName = t.name || o?.role || t.program?.name || t.address;
    merged.push({
      address: t.address,
      pane: null,
      parent: t.parent ?? o?.parent ?? null,
      status: st,
      since: t.status_ms ?? t.created_ms ?? null,
      roleName,
      program: t.program,
      programName: t.program?.name ?? t.report?.app ?? "Agent",
      model: extractModel(t),
      spaceId: parentAgent?.spaceId ?? activeSpace?.id ?? null,
      spaceName: parentAgent?.spaceName ?? o?.project ?? activeSpace?.name ?? "~",
      project: o?.project ?? parentAgent?.project ?? activeSpace?.name ?? "~",
      branch: parentAgent?.branch ?? activeSpace?.branch ?? null,
      tabName: t.parent ? `sub of ${t.parent}` : "background",
      focused: focused()?.terminal === t.address,
      isSubAgent: true,
      role: o?.role ?? t.labels?.["herdr.orch.role"] ?? null,
      provider: o?.provider ?? t.labels?.["herdr.orch.provider"] ?? t.program?.name ?? t.report?.app ?? null,
      managed: Boolean(o?.managed || t.labels?.["herdr.orch.managed"] === "1"),
      mcpVerified: Boolean(o?.mcp_verified),
      taskId: o?.task_id ?? t.labels?.["herdr.orch.task_id"] ?? null,
      rssMb: o?.rss_mb ?? null,
      pssMb: o?.pss_mb ?? null,
      cpuPercent: o?.cpu_percent ?? null,
      processCount: o?.process_count ?? null,
      title: t.title || "",
    });
  }
  return merged;
}

export default class AgentDeckLiquidGlass extends View {
  init(p, cx) {
    this.observed = {};
    this.width = 240;
    this.stageHeight = 228;
    this.lastLiveCount = -1;
    this.errorMsg = null;

    const rp = p && typeof p === "object" && p.role ? p : (props() ?? {});
    const role = rp?.role;

    if (role === "add-project-dialog") {
      this.pathInput = InputState.new({ placeholder: "/home/user/my-project" });
      this.nameInput = InputState.new({ placeholder: "Tên project (tùy chọn)" });
      this.selectedProfile = "balanced";
    } else if (role === "new-task-dialog") {
      this.taskInput = InputState.new({ placeholder: "Nhập yêu cầu tiếng Việt (vd: Review thay đổi hôm nay)..." });
      this.selectedProject = rp?.project || null;
      this.selectedProfile = rp?.profile || "balanced";
      this.selectedRole = "auto";
      this.selectedProvider = "auto";
      this.wantReview = true;
      this.wantTest = true;
    } else if (role === "worker-task-dialog") {
      this.taskInput = InputState.new({ placeholder: "Mô tả ngắn gọn nhiệm vụ..." });
      this.taskIdInput = InputState.new({ placeholder: `task-${Math.floor(Date.now() / 1000)}` });
      this.selectedProfile = rp?.profile || "balanced";
    } else if (role === "rename-dialog") {
      this.renameInput = InputState.new({ placeholder: "Tên pane mới", value: rp?.currentName || "" });
    } else if (role === "settings-dialog") {
      const orch = getOrchStatus();
      this.sProfile = orch?.default_profile ?? "balanced";
      this.sMaxAgents = orch?.limits?.max_active_agents ?? 4;
      this.sMaxProjects = orch?.limits?.max_active_projects ?? 2;
      this.sMaxRetries = orch?.limits?.max_retry_rounds ?? 2;
      this.sMinRam = orch?.memory_guard?.min_available_ram_mb ?? 2048;
    } else if (role === "project-settings-dialog") {
      const orch = getOrchStatus();
      const proj = (orch?.projects ?? []).find((x) => x.name === rp?.projectName);
      const gp = proj?.git_policy ?? orch?.git_policy ?? {};
      this.psProfile = proj?.profile ?? rp?.profile ?? "balanced";
      this.psDelegationMode = proj?.delegation_mode ?? orch?.default_delegation_mode ?? "auto";
      this.psImplProvider = proj?.implementation_provider ?? orch?.default_implementation_provider ?? "auto";
      this.psAutoCommit = Boolean(gp.auto_commit ?? false);
      this.psAutoPush = Boolean(gp.auto_push ?? false);
      this.psConvention = gp.commit_convention ?? "conventional";
      this.psReviewBeforeCommit = gp.review_before_commit !== undefined ? Boolean(gp.review_before_commit) : true;
      this.psTestBeforeCommit = gp.test_before_commit !== undefined ? Boolean(gp.test_before_commit) : true;
    }

    if (!checking() && role === "sidebar") {
      cx.spawn(async (cx) => {
        const st = await refreshOrchStatus();
        const ap = findActiveProject(st);
        if (ap) await refreshProjectMemory(ap.name);
        await refreshTimeline();
        cx.notify();
      });
      cx.timer.every(15000, (cx) => {
        if (window()?.visible === false) return;
        cx.spawn(async (cx) => {
          await refreshOrchStatus();
          cx.notify();
        });
      });
    }
  }

  maybeSyncOnTerminalChange(cx) {
    if (checking()) return;
    const liveCount = terminals().filter((t) => t.state === "live").length;
    if (this.lastLiveCount === -1) {
      this.lastLiveCount = liveCount;
      return;
    }
    if (liveCount !== this.lastLiveCount) {
      const dropped = liveCount < this.lastLiveCount;
      this.lastLiveCount = liveCount;
      cx.spawn(async (cx) => {
        if (dropped) await runOrch(["sync"]);
        await refreshOrchStatus();
        await refreshTimeline();
        cx.notify();
      });
    }
  }

  focusAgent(item) {
    if (item.isSubAgent || !item.pane) {
      run("terminal.peek", { terminal: item.address });
    } else {
      run("agent.focus", { terminal: item.address });
    }
  }

  setWorkspaceMode(mode) {
    setShared("lg4.mode", mode);
    if (mode === "focus") {
      setShared("lg4.sidebar_collapsed", true);
      setShared("lg4.board_collapsed", true);
      run("layout.resize", { id: "lg4-sidebar", px: 56 });
      run("layout.resize", { id: "lg4-stage", px: 46 });
      run("layout.hide", { id: "lg4-right-panel" });
      setShared("lg4.right_open", false);
    } else if (mode === "split") {
      setShared("lg4.board_collapsed", true);
      run("layout.resize", { id: "lg4-stage", px: 46 });
      const activePanes = panes().filter((p) => p.tab === focused()?.tab);
      if (activePanes.length < 2) run("pane.split", { direction: "right" });
    } else {
      setShared("lg4.sidebar_collapsed", false);
      setShared("lg4.board_collapsed", false);
      run("layout.show", { id: "lg4-stage" });
      run("layout.resize", { id: "lg4-sidebar", px: 240 });
      run("layout.resize", { id: "lg4-stage", px: 228 });
    }
  }

  toggleSidebar() {
    const next = !Boolean(shared("lg4.sidebar_collapsed"));
    setShared("lg4.sidebar_collapsed", next);
    run("layout.resize", { id: "lg4-sidebar", px: next ? 56 : 240 });
  }

  toggleBoardCollapsed() {
    const next = !Boolean(shared("lg4.board_collapsed"));
    setShared("lg4.board_collapsed", next);
    run("layout.resize", { id: "lg4-stage", px: next ? 46 : 228 });
  }

  toggleRightPanel(tab) {
    const open = Boolean(shared("lg4.right_open"));
    const cur = shared("lg4.right_tab") ?? "lg4-files";
    if (open && cur === tab) {
      setShared("lg4.right_open", false);
      run("layout.hide", { id: "lg4-right-panel" });
    } else {
      setShared("lg4.right_open", true);
      setShared("lg4.right_tab", tab);
      run("layout.show", { id: "lg4-right-panel" });
      run("layout.select", { stack: "lg4-right-stack", child: tab });
    }
  }

  elapsedFor(item) {
    if (item.since) return formatElapsed(item.since);
    const prev = this.observed[item.address];
    if (!prev || prev.status !== item.status) {
      this.observed[item.address] = { status: item.status, at: Date.now() };
    }
    return formatElapsed(this.observed[item.address].at);
  }

  // ==================== 1. TOP FLOATING NAVIGATION ====================
  renderTopbar(allAgents, orch) {
    const activeSpace = spaces().find((s) => s.active);
    const activeProj = findActiveProject(orch);
    const activeProfile = profileMeta(activeProj?.profile ?? orch?.default_profile ?? "balanced");
    const view = shared("lg4.view") ?? "board";
    const mode = shared("lg4.mode") ?? "dashboard";
    const rightOpen = Boolean(shared("lg4.right_open"));
    const rightTab = shared("lg4.right_tab") ?? "lg4-files";
    const queueCount = orch?.queued_tasks ?? 0;
    const taskCount = (orch?.tasks ?? []).filter((t) => !["completed", "cancelled"].includes(t.status)).length;
    const win = window();

    const navItem = (id, label, iconName, badge = 0) => {
      const selected = view === id;
      return stopDrag(
        h_flex()
          .id(`v4-nav-${id}`)
          .h(28)
          .px(10)
          .gap(5)
          .items_center()
          .rounded(999)
          .cursor_pointer()
          .bg(selected ? G.glassActive : "#00000000")
          .border(1)
          .border_color(selected ? G.borderStrong : "#00000000")
          .hover((s) => s.bg(selected ? G.glassActive : G.glass))
          .on_click((_e, cx) => {
            setShared("lg4.view", id);
            if (shared("lg4.board_collapsed")) {
              setShared("lg4.board_collapsed", false);
              run("layout.resize", { id: "lg4-stage", px: 228 });
            }
            if (id === "memory" && activeProj) {
              cx.spawn(async (cx) => { await refreshProjectMemory(activeProj.name); cx.notify(); });
            } else if (id === "timeline") {
              cx.spawn(async (cx) => { await refreshTimeline(); cx.notify(); });
            }
          })
          .child(lineIcon(iconName, 12, selected ? G.ink : G.muted))
          .child(div().text_size(11).font_medium().text_color(selected ? G.ink : G.secondary).child(label))
          .when(badge > 0, (el) =>
            el.child(div().px(5).py(0.5).rounded(999).bg(G.accentSoft).text_size(9).font_semibold().text_color(G.accent).child(String(badge)))
          )
      );
    };

    const modeBtn = (id, label) => {
      const active = mode === id;
      return stopDrag(
        h_flex()
          .id(`v4-mode-${id}`)
          .h(22)
          .px(7)
          .items_center()
          .rounded(999)
          .cursor_pointer()
          .bg(active ? G.accentSoft : "#00000000")
          .hover((s) => s.bg(active ? G.accentSoft : G.glass))
          .on_click(() => this.setWorkspaceMode(id))
          .child(div().text_size(10).font_medium().text_color(active ? G.accent : G.muted).child(label))
      );
    };

    const iconBtn = (id, iconName, onClick, active = false) =>
      stopDrag(
        h_flex()
          .id(id)
          .size(28)
          .items_center()
          .justify_center()
          .rounded(999)
          .cursor_pointer()
          .bg(active ? G.accentSoft : G.pillBg)
          .border(1)
          .border_color(active ? G.accentBorder : G.border)
          .hover((s) => s.bg(active ? G.accentSoft : G.glassHover))
          .on_click(onClick)
          .child(lineIcon(iconName, 12.5, active ? G.accent : G.secondary))
      );

    const winBtn = (id, iconName, cmd, danger = false) =>
      stopDrag(
        h_flex()
          .id(id)
          .size(26)
          .items_center()
          .justify_center()
          .rounded(999)
          .cursor_pointer()
          .hover((s) => s.bg(danger ? "#ef444444" : G.glassHover))
          .on_click(() => run(cmd))
          .child(lineIcon(iconName, 11, G.secondary))
      );

    return h_flex()
      .size_full()
      .px(4)
      .items_center()
      .justify_between()
      .gap(8)
      // Left: sidebar + active space + workspace modes
      .child(
        h_flex()
          .flex_1()
          .items_center()
          .gap(7)
          .min_w(0)
          .child(iconBtn("v4-sb-btn", "sidebar", () => this.toggleSidebar()))
          .child(
            h_flex()
              .h(28)
              .px(10)
              .gap(5)
              .items_center()
              .rounded(999)
              .bg(G.pillBg)
              .border(1)
              .border_color(G.border)
              .child(lineIcon("sparkles", 11.5, G.accent))
              .child(div().text_size(11.5).font_semibold().text_color(G.ink).truncate().child(activeSpace?.name ?? "Herdr"))
          )
          .child(
            h_flex()
              .p(2)
              .gap(1)
              .items_center()
              .rounded(999)
              .bg(G.pillBg)
              .border(1)
              .border_color(G.border)
              .child(modeBtn("dashboard", "Dash"))
              .child(modeBtn("focus", "Focus"))
              .child(modeBtn("split", "Split"))
          )
      )
      // Center: Floating Pill Navigation
      .child(
        h_flex()
          .px(4)
          .py(3)
          .gap(2)
          .items_center()
          .rounded(999)
          .bg(G.pillBg)
          .border(1)
          .border_color(G.borderStrong)
          .shadow_md()
          .child(navItem("board", "Agents", "board", allAgents.length))
          .child(navItem("tasks", "Tasks", "tasks", taskCount))
          .child(navItem("memory", "Memory", "memory"))
          .child(navItem("timeline", "Timeline", "timeline"))
          .child(navItem("queue", "Queue", "queue", queueCount))
      )
      // Right: New Task + Profile + New Agent + Files/Changes + Settings + Window Controls
      .child(
        h_flex()
          .flex_1()
          .justify_end()
          .items_center()
          .gap(5)
          .child(
            stopDrag(
              h_flex()
                .id("v4-new-task")
                .h(28)
                .px(10)
                .gap(5)
                .items_center()
                .rounded(999)
                .cursor_pointer()
                .bg("#60a5fa38")
                .border(1)
                .border_color("#93c5fd66")
                .hover((s) => s.bg("#60a5fa50"))
                .on_click(() =>
                  openOverlay({
                    mod: "agentdeck-liquid-glass",
                    kind: "dialog",
                    width: 520,
                    height: 410,
                    props: { role: "new-task-dialog", project: activeProj?.name ?? null, profile: activeProfile.key },
                  })
                )
                .child(lineIcon("plus", 11.5, G.ink))
                .child(div().text_size(11).font_semibold().text_color(G.ink).child("New Task"))
            )
          )
          .child(
            stopDrag(
              h_flex()
                .id("v4-prof-btn")
                .h(28)
                .px(9)
                .gap(4)
                .items_center()
                .rounded(999)
                .cursor_pointer()
                .bg(G.pillBg)
                .border(1)
                .border_color(G.borderStrong)
                .hover((s) => s.bg(G.glassHover))
                .on_click(() =>
                  openOverlay({
                    mod: "agentdeck-liquid-glass",
                    kind: "popup",
                    width: 280,
                    height: 236,
                    props: { role: "profile-menu", project: activeProj?.name ?? null, current: activeProfile.key },
                  })
                )
                .child(lineIcon("sliders", 11, G.accent))
                .child(div().text_size(10.5).font_medium().text_color(G.ink).child(activeProfile.short))
            )
          )
          .child(
            iconBtn("v4-new-agent", "agents", () =>
              openOverlay({
                mod: "agentdeck-liquid-glass",
                kind: "popup",
                width: 264,
                height: 214,
                props: { role: "new-agent-menu", project: activeProj?.name ?? null, profile: activeProfile.key },
              })
            )
          )
          .child(iconBtn("v4-files", "files", () => this.toggleRightPanel("lg4-files"), rightOpen && rightTab === "lg4-files"))
          .child(iconBtn("v4-changes", "changes", () => this.toggleRightPanel("lg4-changes"), rightOpen && rightTab === "lg4-changes"))
          .child(
            iconBtn("v4-settings", "settings", () =>
              openOverlay({ mod: "agentdeck-liquid-glass", kind: "dialog", width: 460, height: 340, props: { role: "settings-dialog" } })
            )
          )
          .when(Boolean(win?.buttons), (el) =>
            el.child(
              h_flex()
                .ml(2)
                .pl(4)
                .gap(1)
                .items_center()
                .border_l(1)
                .border_color(G.border)
                .child(winBtn("v4-wmin", "minimize", "window.minimize"))
                .child(winBtn("v4-wmax", win?.maximized ? "restore" : "maximize", "window.maximize"))
                .child(winBtn("v4-wcls", "close", "window.close", true))
            )
          )
      );
  }

  // ==================== 2. PROJECT SIDEBAR + RESOURCE MONITOR ====================
  renderSidebar(allAgents, orch, cx) {
    this.maybeSyncOnTerminalChange(cx);
    const spaceList = spaces();
    const regProjects = orch?.projects ?? [];
    const regByName = new Map(regProjects.map((p) => [p.name, p]));
    const collapsed = Boolean(shared("lg4.sidebar_collapsed")) || this.width < 110;

    if (collapsed) {
      return v_flex()
        .id("lg4-sidebar-root")
        .size_full()
        .items_center()
        .on_size_change((size, cx) => {
          if (Math.abs(size.width - this.width) > 4) { this.width = size.width; cx.notify(); }
        })
        .child(specularLine("#ffffff28"))
        .child(
          v_flex()
            .flex_1()
            .min_h(0)
            .w_full()
            .py(10)
            .px(8)
            .gap(10)
            .items_center()
            .child(
              h_flex().id("v4-rail-exp").size(34).items_center().justify_center().rounded(12).cursor_pointer().bg(G.glass).hover((s) => s.bg(G.glassHover)).on_click(() => this.toggleSidebar()).child(lineIcon("chevron-right", 14, G.secondary))
            )
            .child(div().w(24).h(1).bg(G.border))
            .child(
              v_flex()
                .flex_1()
                .min_h(0)
                .w_full()
                .items_center()
                .gap(8)
                .overflow_y_scrollbar()
                .children(
                  spaceList.map((sp) => {
                    const spAgents = allAgents.filter((a) => a.spaceId === sp.id);
                    const st = sp.status ? stateMeta(sp.status) : null;
                    const letter = (sp.name || "~").replace(/^~/, "H").slice(0, 1).toUpperCase();
                    return v_flex()
                      .id(`v4-rail-${sp.id}`)
                      .size(38)
                      .items_center()
                      .justify_center()
                      .rounded(14)
                      .cursor_pointer()
                      .bg(sp.active ? G.accentSoft : G.glass)
                      .border(1)
                      .border_color(sp.active ? G.accentBorder : "#00000000")
                      .hover((s) => s.bg(G.glassHover))
                      .on_click(() => run("space.select", { id: sp.id }))
                      .child(div().text_size(13).font_semibold().text_color(sp.active ? G.ink : G.secondary).child(letter))
                      .when(spAgents.length > 0 || Boolean(st), (el) =>
                        el.child(h_flex().gap(3).items_center().mt(1).child(dot(st?.color ?? G.dim, 5)).when(spAgents.length > 0, (e2) => e2.child(div().text_size(9).text_color(G.muted).child(String(spAgents.length)))))
                      );
                  })
                )
            )
            .child(
              h_flex().id("v4-rail-add").size(34).items_center().justify_center().rounded(12).cursor_pointer().bg(G.glass).hover((s) => s.bg(G.glassHover)).on_click(() => openOverlay({ mod: "agentdeck-liquid-glass", kind: "dialog", width: 460, height: 310, props: { role: "add-project-dialog" } })).child(lineIcon("plus", 14, G.secondary))
            )
        );
    }

    const rows = [];
    const seenNames = new Set();
    for (const sp of spaceList) {
      const reg = regByName.get(sp.name) ?? regProjects.find((p) => p.path === sp.folder);
      seenNames.add(reg?.name ?? sp.name);
      rows.push({
        key: sp.id,
        space: sp,
        project: reg ?? null,
        name: sp.name,
        branch: sp.branch,
        active: sp.active,
        pinned: Boolean(reg?.pinned),
        stack: (reg?.stack ?? []).filter((s) => s && s !== "unknown").slice(0, 2),
        profile: reg?.profile ?? null,
        agents: allAgents.filter((a) => a.spaceId === sp.id || (reg && a.project === reg.name)),
      });
    }
    for (const reg of regProjects) {
      if (seenNames.has(reg.name)) continue;
      rows.push({
        key: `reg-${reg.name}`,
        space: null,
        project: reg,
        name: reg.name,
        branch: reg.git_root ? "git" : null,
        active: false,
        pinned: Boolean(reg.pinned),
        stack: (reg.stack ?? []).filter((s) => s && s !== "unknown").slice(0, 2),
        profile: reg.profile ?? "balanced",
        agents: allAgents.filter((a) => a.project === reg.name),
      });
    }
    rows.sort((a, b) => Number(b.pinned) - Number(a.pinned));

    const mem = orch?.memory;
    const limits = orch?.limits;
    const ramUsedGb = mem ? (mem.mem_used_mb / 1024).toFixed(1) : null;
    const ramTotalGb = mem ? (mem.mem_total_mb / 1024).toFixed(1) : null;
    const ramAvailGb = mem ? (mem.mem_available_mb / 1024).toFixed(1) : null;
    const cpuText = typeof orch?.cpu_percent === "number" ? `${orch.cpu_percent}%` : "N/A";
    const agentSlots = limits ? `${orch.live_agents_count ?? allAgents.length}/${limits.max_active_agents}` : "N/A";
    const projSlots = limits ? `${orch.active_projects_count ?? spaceList.length}/${limits.max_active_projects}` : "N/A";
    const queueCount = typeof orch?.queued_tasks === "number" ? String(orch.queued_tasks) : "N/A";
    const pressure = Boolean(mem?.pressure);

    const openProjMenu = (row) =>
      openOverlay({
        mod: "agentdeck-liquid-glass",
        kind: "popup",
        width: 234,
        height: 348,
        props: {
          role: "project-menu",
          projectName: row.project?.name ?? row.name,
          projectPath: row.project?.path ?? row.space?.folder ?? "",
          spaceId: row.space?.id ?? null,
          registered: Boolean(row.project),
          pinned: row.pinned,
          profile: row.profile ?? "balanced",
        },
      });

    return v_flex()
      .id("lg4-sidebar-root")
      .size_full()
      .on_size_change((size, cx) => {
        if (Math.abs(size.width - this.width) > 4) { this.width = size.width; cx.notify(); }
      })
      .child(specularLine("#ffffff28"))
      .child(
        v_flex()
          .flex_1()
          .min_h(0)
          .p(12)
          .gap(9)
          .child(
            h_flex()
              .items_center()
              .justify_between()
              .px(4)
              .child(div().text_size(10.5).font_semibold().text_color(G.muted).child("PROJECTS"))
              .child(
                h_flex()
                  .gap(4)
                  .items_center()
                  .child(
                    h_flex().id("v4-sb-add").size(24).items_center().justify_center().rounded(8).cursor_pointer().hover((s) => s.bg(G.glassHover)).on_click(() => openOverlay({ mod: "agentdeck-liquid-glass", kind: "dialog", width: 460, height: 310, props: { role: "add-project-dialog" } })).child(lineIcon("plus", 13, G.ink))
                  )
                  .child(
                    h_flex().id("v4-sb-col").size(24).items_center().justify_center().rounded(8).cursor_pointer().hover((s) => s.bg(G.glassHover)).on_click(() => this.toggleSidebar()).child(lineIcon("chevron-left", 13, G.secondary))
                  )
              )
          )
          .child(
            v_flex()
              .flex_1()
              .min_h(0)
              .gap(8)
              .overflow_y_scrollbar()
              .children(
                rows.map((row) => {
                  const urgent = row.agents.some((a) => a.status === "blocked")
                    ? stateMeta("blocked")
                    : row.agents.some((a) => a.status === "working")
                    ? stateMeta("working")
                    : row.agents.some((a) => a.status === "done")
                    ? stateMeta("done")
                    : row.space?.status
                    ? stateMeta(row.space.status)
                    : null;
                  const pMeta = row.profile ? profileMeta(row.profile) : null;

                  return v_flex()
                    .id(`v4-sb-${row.key}`)
                    .w_full()
                    .px(10)
                    .py(8)
                    .gap(4)
                    .rounded(15)
                    .cursor_pointer()
                    .bg(row.active ? G.glassActive : G.glass)
                    .border(1)
                    .border_color(row.active ? G.borderStrong : "#00000000")
                    .hover((s) => s.bg(row.active ? G.glassActive : G.glassHover))
                    .on_mouse_down("right", (_e, cx) => { cx.stop_propagation(); openProjMenu(row); })
                    .on_click(() => {
                      if (row.space) run("space.select", { id: row.space.id });
                      else if (row.project) run("space.new", { name: row.project.space_name, folder: row.project.path });
                    })
                    .child(
                      h_flex()
                        .items_center()
                        .gap(6)
                        .child(dot(urgent?.color ?? G.dim, 6))
                        .when(row.pinned, (el) => el.child(lineIcon("pin", 10, G.accent)))
                        .child(div().flex_1().min_w(0).truncate().text_size(12).font_semibold().text_color(row.active ? G.ink : G.secondary).child(row.name))
                        .child(div().px(6).py(1).rounded(999).bg(urgent ? urgent.wash : "#ffffff12").text_size(9.5).font_medium().text_color(urgent ? urgent.color : G.muted).child(String(row.agents.length)))
                        .child(
                          h_flex()
                            .id(`v4-sbm-${row.key}`)
                            .size(18)
                            .items_center()
                            .justify_center()
                            .rounded(5)
                            .cursor_pointer()
                            .hover((s) => s.bg(G.glassActive))
                            .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
                            .on_click((_e, cx) => { cx.stop_propagation(); openProjMenu(row); })
                            .child(lineIcon("dots", 10.5, G.muted))
                        )
                    )
                    .child(
                      h_flex()
                        .items_center()
                        .justify_between()
                        .gap(5)
                        .child(
                          h_flex()
                            .items_center()
                            .gap(4)
                            .min_w(0)
                            .child(lineIcon("branch", 10, G.dim))
                            .child(div().truncate().text_size(10).text_color(G.muted).child(row.branch || "no git"))
                            .when(row.stack.length > 0, (el) => el.child(div().truncate().text_size(9.5).text_color(G.dim).child(`· ${row.stack[0]}`)))
                        )
                        .when(Boolean(pMeta), (el) =>
                          el.child(div().px(5.5).py(0.5).rounded(999).bg("#ffffff10").text_size(9).text_color(G.accent).child(pMeta.short))
                        )
                    );
                })
              )
          )
          .child(
            v_flex()
              .pt(9)
              .gap(5)
              .border_t(1)
              .border_color(G.border)
              .child(
                h_flex()
                  .items_center()
                  .justify_between()
                  .px(2)
                  .child(h_flex().gap(5).items_center().child(lineIcon("cpu", 11, G.muted)).child(div().text_size(10).font_semibold().text_color(G.muted).child("RESOURCES")))
                  .child(div().px(6).py(1).rounded(999).bg(pressure ? G.warnSoft : G.okSoft).text_size(9).font_medium().text_color(pressure ? G.warn : G.ok).child(pressure ? "Pressure" : "Healthy"))
              )
              .child(
                v_flex()
                  .gap(3.5)
                  .px(2)
                  .text_size(10.5)
                  .child(h_flex().justify_between().child(div().text_color(G.dim).child("RAM")).child(div().text_color(G.secondary).child(ramUsedGb ? `${ramUsedGb}/${ramTotalGb}G (${ramAvailGb}G free)` : "N/A")))
                  .child(h_flex().justify_between().child(div().text_color(G.dim).child("CPU")).child(div().text_color(G.secondary).child(cpuText)))
                  .child(h_flex().justify_between().child(div().text_color(G.dim).child("Agents / Proj")).child(div().text_color(G.secondary).child(`${agentSlots} · ${projSlots}`)))
                  .child(h_flex().justify_between().child(div().text_color(G.dim).child("Queued")).child(div().text_color(Number(queueCount) > 0 ? G.warn : G.secondary).child(queueCount)))
              )
          )
      );
  }

  // ==================== 3. AGENT CARD ====================
  renderAgentCard(item, st) {
    const elapsed = this.elapsedFor(item);
    const showSubProgram = item.roleName.toLowerCase() !== item.programName.toLowerCase();
    const openAgentMenu = () =>
      openOverlay({ mod: "agentdeck-liquid-glass", kind: "popup", width: 210, height: 214, props: { role: "agent-menu", agent: item } });

    return v_flex()
      .id(`v4-card-${item.address}`)
      .w_full()
      .flex_none()
      .rounded(18)
      .overflow_hidden()
      .cursor_pointer()
      .bg(item.focused ? G.cardFocused : G.card)
      .border(1)
      .border_color(item.focused ? G.focusBorder : item.status === "blocked" ? st.border : G.border)
      .shadow_sm()
      .hover((s) => s.bg(G.cardHover).border_color(st.border))
      .on_mouse_down("right", (_e, cx) => { cx.stop_propagation(); openAgentMenu(); })
      .on_click(() => this.focusAgent(item))
      .child(div().h(1).w_full().bg(item.focused ? "#93c5fd44" : "#ffffff24"))
      .child(
        v_flex()
          .p(11)
          .gap(6)
          .child(
            h_flex()
              .items_center()
              .gap(7)
              .child(programIcon(item.program, 15, st.color))
              .child(div().flex_1().min_w(0).truncate().text_size(12.5).font_semibold().text_color(G.ink).child(item.roleName))
              .child(div().px(6).py(1).rounded(999).bg("#ffffff12").text_size(9.5).text_color(G.muted).child(item.address))
              .child(
                h_flex().id(`v4-am-${item.address}`).size(20).items_center().justify_center().rounded(6).cursor_pointer().hover((s) => s.bg(G.glassActive)).on_mouse_down("left", (_e, cx) => cx.stop_propagation()).on_click((_e, cx) => { cx.stop_propagation(); openAgentMenu(); }).child(lineIcon("dots", 11, G.muted))
              )
          )
          .child(
            h_flex()
              .items_center()
              .gap(5)
              .flex_wrap()
              .when(showSubProgram, (el) => el.child(div().px(7).py(1).rounded(999).bg("#ffffff12").text_size(9.5).text_color(G.secondary).child(item.programName)))
              .when(Boolean(item.model), (el) => el.child(div().px(7).py(1).rounded(999).bg(G.accentSoft).text_size(9.5).text_color(G.accent).child(item.model)))
              .when(Boolean(item.parent), (el) => el.child(div().px(7).py(1).rounded(999).bg(G.violetSoft).text_size(9.5).text_color(G.violet).child(`← ${item.parent}`)))
              .when(item.mcpVerified, (el) => el.child(h_flex().px(6).py(1).gap(3).items_center().rounded(999).bg(G.okSoft).child(lineIcon("shield", 9, G.ok)).child(div().text_size(9).text_color(G.ok).child("MCP"))))
              .when(item.isSubAgent, (el) =>
                el.child(
                  h_flex().id(`v4-kt-${item.address}`).px(6).py(1).gap(3).items_center().rounded(999).cursor_pointer().bg(G.glass).border(1).border_color(G.border).hover((s) => s.bg(G.accentSoft)).on_mouse_down("left", (_e, cx) => cx.stop_propagation()).on_click((_e, cx) => { cx.stop_propagation(); run("terminal.keep", { terminal: item.address, place: "tab" }); }).child(lineIcon("plus", 9, G.secondary)).child(div().text_size(9).text_color(G.secondary).child("Tab"))
                )
              )
          )
          .child(
            h_flex()
              .items_center()
              .justify_between()
              .gap(8)
              .pt(2)
              .child(h_flex().items_center().gap(4).min_w(0).child(lineIcon("files", 10, G.dim)).child(div().truncate().text_size(10).text_color(G.muted).child(item.project)))
              .child(
                h_flex()
                  .items_center()
                  .gap(6)
                  .flex_none()
                  .child(div().text_size(10).text_color(G.dim).child(elapsed))
                  .child(h_flex().px(7).py(1).gap(4).items_center().rounded(999).bg(st.wash).child(dot(st.color, 5)).child(div().text_size(9.5).font_medium().text_color(st.color).child(st.label)))
              )
          )
      );
  }

  // ==================== 4. STAGE (AGENTS / TASKS / MEMORY / TIMELINE / QUEUE) ====================
  renderStage(allAgents, orch) {
    const view = shared("lg4.view") ?? "board";
    const boardCollapsed = Boolean(shared("lg4.board_collapsed")) || this.stageHeight < 86;

    setAgentOrder(AGENT_STATES.flatMap((st) => allAgents.filter((a) => a.status === st.key).map((a) => a.address)));

    if (boardCollapsed && view === "board") {
      return v_flex()
        .id("lg4-stage-root")
        .size_full()
        .on_size_change((size, cx) => { if (Math.abs(size.height - this.stageHeight) > 4) { this.stageHeight = size.height; cx.notify(); } })
        .child(specularLine("#ffffff28"))
        .child(
          h_flex()
            .flex_1()
            .px(16)
            .items_center()
            .justify_between()
            .child(
              h_flex()
                .items_center()
                .gap(10)
                .child(lineIcon("board", 13, G.accent))
                .child(div().text_size(12).font_semibold().text_color(G.ink).child("Agent Board"))
                .child(div().w(1).h(14).bg(G.border))
                .children(
                  AGENT_STATES.map((st) => {
                    const n = allAgents.filter((a) => a.status === st.key).length;
                    return h_flex().px(9).py(3).gap(6).items_center().rounded(999).bg(n > 0 ? st.wash : "#ffffff0c").child(dot(st.color, 6)).child(div().text_size(11).font_medium().text_color(n > 0 ? G.ink : G.dim).child(`${st.label} ${n}`));
                  })
                )
            )
            .child(
              h_flex().id("v4-b-exp").h(26).px(10).gap(5).items_center().rounded(999).cursor_pointer().bg(G.glass).border(1).border_color(G.border).hover((s) => s.bg(G.glassHover)).on_click(() => this.toggleBoardCollapsed()).child(div().text_size(11).text_color(G.secondary).child("Expand")).child(lineIcon("chevron-down", 12, G.secondary))
            )
        );
    }

    // TASK BOARD (Separate from Agent Board)
    if (view === "tasks") {
      const tasks = orch?.tasks ?? [];
      return v_flex()
        .id("lg4-stage-root")
        .size_full()
        .on_size_change((size, cx) => { if (Math.abs(size.height - this.stageHeight) > 4) { this.stageHeight = size.height; cx.notify(); } })
        .child(specularLine("#ffffff28"))
        .child(
          v_flex()
            .flex_1()
            .min_h(0)
            .px(14)
            .pt(9)
            .pb(10)
            .gap(8)
            .child(
              h_flex()
                .h(22)
                .items_center()
                .justify_between()
                .child(div().text_size(10.5).font_semibold().text_color(G.muted).child(`TASK BOARD · ${tasks.length} tasks`))
                .child(
                  h_flex().id("v4-t-ref").h(22).px(9).gap(4).items_center().rounded(999).cursor_pointer().bg(G.glass).hover((s) => s.bg(G.glassHover)).on_click((_e, cx) => { cx.spawn(async (cx) => { await refreshOrchStatus(); cx.notify(); }); }).child(lineIcon("refresh", 10.5, G.muted)).child(div().text_size(10).text_color(G.muted).child("Refresh"))
                )
            )
            .child(
              h_flex()
                .flex_1()
                .min_h(0)
                .gap(10)
                .children(
                  TASK_COLUMNS.map((col) => {
                    const colTasks = tasks.filter((t) => col.match.includes(t.status));
                    return v_flex()
                      .flex_1()
                      .min_w(0)
                      .h_full()
                      .gap(7)
                      .child(
                        h_flex()
                          .h(20)
                          .px(3)
                          .items_center()
                          .gap(6)
                          .child(dot(col.color, 6.5))
                          .child(div().text_size(11.5).font_semibold().text_color(G.ink).child(col.label))
                          .child(div().px(5.5).py(0.5).rounded(999).bg(colTasks.length > 0 ? col.wash : "#ffffff10").text_size(9.5).text_color(colTasks.length > 0 ? col.color : G.dim).child(String(colTasks.length)))
                      )
                      .child(
                        v_flex()
                          .flex_1()
                          .min_h(0)
                          .gap(7)
                          .overflow_y_scrollbar()
                          .children(
                            colTasks.map((t) =>
                              v_flex()
                                .id(`v4-tc-${t.task_id}`)
                                .p(9)
                                .gap(4)
                                .rounded(14)
                                .cursor_pointer()
                                .bg(G.card)
                                .border(1)
                                .border_color(G.border)
                                .hover((s) => s.bg(G.cardHover).border_color(col.color))
                                .on_click(() =>
                                  openOverlay({ mod: "agentdeck-liquid-glass", kind: "dialog", width: 450, height: 300, props: { role: "details-dialog", title: `Task: ${t.title}`, details: t } })
                                )
                                .child(div().text_size(11.5).font_semibold().text_color(G.ink).truncate().child(t.title))
                                .child(
                                  h_flex()
                                    .gap(4)
                                    .flex_wrap()
                                    .child(div().px(6).py(1).rounded(999).bg("#ffffff10").text_size(9).text_color(G.secondary).child(t.assigned_role || "leader"))
                                    .child(div().px(6).py(1).rounded(999).bg(col.wash).text_size(9).text_color(col.color).child(t.complexity || "medium"))
                                )
                                .child(
                                  h_flex()
                                    .justify_between()
                                    .text_size(9.5)
                                    .text_color(G.dim)
                                    .child(div().truncate().child(t.project_id || ""))
                                    .child(div().child(`retry ${t.retry_count ?? 0} · ${t.test_status ?? "not_run"}`))
                                )
                            )
                          )
                          .when(colTasks.length === 0, (el) =>
                            el.child(h_flex().h(36).items_center().justify_center().rounded(12).bg("#ffffff06").text_size(10).text_color(G.dim).child("—"))
                          )
                      );
                  })
                )
            )
        );
    }

    // PROJECT MEMORY PANEL
    if (view === "memory") {
      const activeProj = findActiveProject(orch);
      const mem = shared(MEM_KEY);
      const stale = Boolean(mem?.status?.stale);
      const lc = mem?.last_commit ?? activeProj?.last_commit ?? null;
      return v_flex()
        .id("lg4-stage-root")
        .size_full()
        .on_size_change((size, cx) => { if (Math.abs(size.height - this.stageHeight) > 4) { this.stageHeight = size.height; cx.notify(); } })
        .child(specularLine("#ffffff28"))
        .child(
          v_flex()
            .flex_1()
            .min_h(0)
            .p(14)
            .gap(10)
            .child(
              h_flex()
                .items_center()
                .justify_between()
                .child(
                  h_flex()
                    .gap(8)
                    .items_center()
                    .child(lineIcon("memory", 13, G.accent))
                    .child(div().text_size(12.5).font_semibold().text_color(G.ink).child(`Project Memory: ${mem?.project ?? activeProj?.name ?? "None"}`))
                    .when(stale, (el) => el.child(div().px(7).py(1).rounded(999).bg(G.warnSoft).text_size(9.5).text_color(G.warn).child("Stale vs Git")))
                )
                .child(
                  h_flex()
                    .gap(6)
                    .child(
                      h_flex().id("v4-m-ref").h(24).px(9).gap(4).items_center().rounded(999).cursor_pointer().bg(G.glass).hover((s) => s.bg(G.glassHover)).on_click((_e, cx) => {
                        if (!activeProj) return;
                        cx.spawn(async (cx) => { await runOrch(["memory", "refresh", activeProj.name]); await refreshProjectMemory(activeProj.name); cx.notify(); });
                      }).child(lineIcon("refresh", 10.5, G.secondary)).child(div().text_size(10.5).text_color(G.secondary).child("Refresh"))
                    )
                    .child(
                      h_flex().id("v4-m-cont").h(24).px(10).items_center().rounded(999).cursor_pointer().bg(G.accentSoft).border(1).border_color(G.accentBorder).on_click((_e, cx) => {
                        if (!activeProj) return;
                        cx.spawn(async () => {
                          const r = await runOrch(["project", "continue", activeProj.name]);
                          notify({ title: r.data?.ok ? "Continued Session" : "Cannot Continue", body: r.data?.ok ? `Sent memory summary to ${r.data.leader}` : r.data?.error || r.stderr, level: r.data?.ok ? "success" : "warning" });
                        });
                      }).child(div().text_size(10.5).font_medium().text_color(G.ink).child("Continue Last Session"))
                    )
                )
            )
            .child(
              h_flex()
                .flex_1()
                .min_h(0)
                .gap(10)
                .child(
                  v_flex().flex_1().min_w(0).p(10).gap(6).rounded(14).bg(G.card).overflow_y_scrollbar()
                    .child(div().text_size(10.5).font_semibold().text_color(G.accent).child("LAST SESSION & PROGRESS"))
                    .when(Boolean(lc?.commit_hash), (el) =>
                      el.child(
                        h_flex().px(8).py(4).gap(6).items_center().rounded(10).bg(G.okSoft)
                          .child(lineIcon("branch", 10.5, G.ok))
                          .child(div().text_size(10).font_semibold().text_color(G.ok).child(`${lc.commit_hash} (${lc.branch || "git"})`))
                          .child(div().flex_1().min_w(0).truncate().text_size(10).text_color(G.ink).child(lc.commit_message || ""))
                      )
                    )
                    .child(div().text_size(11).text_color(G.secondary).child((mem?.last_session || "No memory loaded yet.").trim()))
                    .child(div().text_size(11).text_color(G.muted).child((mem?.progress || "").trim()))
                )
                .child(
                  v_flex().flex_1().min_w(0).p(10).gap(6).rounded(14).bg(G.card).overflow_y_scrollbar()
                    .child(div().text_size(10.5).font_semibold().text_color(G.violet).child("DECISIONS & CONTEXT"))
                    .child(div().text_size(11).text_color(G.secondary).child((mem?.decisions || "No decisions recorded.").trim()))
                    .child(div().text_size(11).text_color(G.muted).child((mem?.context || "").trim()))
                )
            )
        );
    }

    // ACTIVITY TIMELINE PANEL
    if (view === "timeline") {
      const events = shared(TL_KEY) ?? [];
      return v_flex()
        .id("lg4-stage-root")
        .size_full()
        .on_size_change((size, cx) => { if (Math.abs(size.height - this.stageHeight) > 4) { this.stageHeight = size.height; cx.notify(); } })
        .child(specularLine("#ffffff28"))
        .child(
          v_flex()
            .flex_1()
            .min_h(0)
            .p(14)
            .gap(8)
            .child(
              h_flex()
                .items_center()
                .justify_between()
                .child(h_flex().gap(7).items_center().child(lineIcon("timeline", 13, G.accent)).child(div().text_size(12.5).font_semibold().text_color(G.ink).child(`Activity Timeline (${events.length})`)))
                .child(h_flex().id("v4-tl-ref").h(24).px(9).gap(4).items_center().rounded(999).cursor_pointer().bg(G.glass).hover((s) => s.bg(G.glassHover)).on_click((_e, cx) => { cx.spawn(async (cx) => { await refreshTimeline(); cx.notify(); }); }).child(lineIcon("refresh", 10.5, G.secondary)).child(div().text_size(10.5).text_color(G.secondary).child("Refresh")))
            )
            .child(
              v_flex()
                .flex_1()
                .min_h(0)
                .gap(6)
                .overflow_y_scrollbar()
                .children(
                  events.map((ev, idx) =>
                    h_flex()
                      .id(`v4-ev-${idx}`)
                      .px(10)
                      .py(6)
                      .gap(10)
                      .items_center()
                      .rounded(12)
                      .bg(G.card)
                      .child(dot(G.accent, 6))
                      .child(div().w(140).truncate().text_size(11).font_semibold().text_color(G.ink).child(ev.event || "event"))
                      .child(div().w(130).truncate().text_size(10.5).text_color(G.secondary).child(ev.project || "global"))
                      .child(div().flex_1().min_w(0).truncate().text_size(10.5).text_color(G.muted).child(
                        ev.commit_hash ? `${ev.commit_hash}: ${ev.commit_message || ""}` : (ev.task_id || ev.terminal || ev.worker || ev.reason || "")
                      ))
                      .child(div().text_size(10).text_color(G.dim).child(formatElapsed(ev.timestamp_ms)))
                  )
                )
            )
        );
    }

    // QUEUE PANEL
    if (view === "queue") {
      const queue = orch?.queue ?? [];
      return v_flex()
        .id("lg4-stage-root")
        .size_full()
        .on_size_change((size, cx) => { if (Math.abs(size.height - this.stageHeight) > 4) { this.stageHeight = size.height; cx.notify(); } })
        .child(specularLine("#ffffff28"))
        .child(
          v_flex()
            .flex_1()
            .min_h(0)
            .p(14)
            .gap(8)
            .child(
              h_flex()
                .items_center()
                .justify_between()
                .child(h_flex().gap(7).items_center().child(lineIcon("queue", 13, G.accent)).child(div().text_size(12.5).font_semibold().text_color(G.ink).child(`Task Queue (${queue.length})`)))
                .child(
                  h_flex()
                    .gap(6)
                    .child(h_flex().id("v4-q-ref").h(24).px(9).gap(4).items_center().rounded(999).cursor_pointer().bg(G.glass).on_click((_e, cx) => { cx.spawn(async (cx) => { await runOrch(["sync"]); await refreshOrchStatus(); cx.notify(); }); }).child(lineIcon("refresh", 10.5, G.secondary)).child(div().text_size(10.5).text_color(G.secondary).child("Sync")))
                    .child(h_flex().id("v4-q-disp").h(24).px(10).items_center().rounded(999).cursor_pointer().bg(G.accentSoft).border(1).border_color(G.accentBorder).on_click((_e, cx) => { cx.spawn(async (cx) => { const r = await runOrch(["queue", "dispatch"]); await refreshOrchStatus(); notify({ title: "Queue Dispatch", body: `Dispatched ${r.data?.dispatched?.length ?? 0} task(s).`, level: "info" }); cx.notify(); }); }).child(div().text_size(10.5).font_medium().text_color(G.ink).child("Dispatch")))
                )
            )
            .child(
              v_flex()
                .flex_1()
                .min_h(0)
                .gap(7)
                .overflow_y_scrollbar()
                .children(
                  queue.map((q) =>
                    h_flex()
                      .id(`v4-q-${q.queue_id}`)
                      .px(11)
                      .py(8)
                      .gap(10)
                      .items_center()
                      .rounded(14)
                      .bg(G.card)
                      .child(div().w(120).truncate().text_size(11.5).font_semibold().text_color(G.ink).child(q.project || "N/A"))
                      .child(div().w(90).truncate().text_size(10.5).text_color(G.accent).child(q.task_id || "N/A"))
                      .child(div().flex_1().min_w(0).truncate().text_size(11).text_color(G.secondary).child(q.task || ""))
                      .child(div().text_size(10).text_color(G.dim).child(`TTL ${formatTtl(q.expires_ms)}`))
                      .child(div().w(120).truncate().text_size(10).text_color(G.warn).child(q.reason || "queued"))
                      .child(h_flex().id(`v4-qc-${q.queue_id}`).px(8).py(2).rounded(999).cursor_pointer().bg(G.dangerSoft).on_click((_e, cx) => { cx.spawn(async (cx) => { await runOrch(["queue", "cancel", "--id", q.queue_id]); await refreshOrchStatus(); cx.notify(); }); }).child(div().text_size(10).text_color(G.danger).child("Cancel")))
                  )
                )
                .when(queue.length === 0, (el) => el.child(h_flex().h(52).items_center().justify_center().rounded(14).bg("#ffffff06").text_size(11).text_color(G.dim).child("No queued tasks.")))
            )
        );
    }

    // DEFAULT: AGENT BOARD (4 columns)
    return v_flex()
      .id("lg4-stage-root")
      .size_full()
      .on_size_change((size, cx) => { if (Math.abs(size.height - this.stageHeight) > 4) { this.stageHeight = size.height; cx.notify(); } })
      .child(specularLine("#ffffff28"))
      .child(
        v_flex()
          .flex_1()
          .min_h(0)
          .px(14)
          .pt(9)
          .pb(10)
          .gap(8)
          .child(
            h_flex()
              .h(22)
              .items_center()
              .justify_between()
              .child(h_flex().gap(8).items_center().child(div().text_size(10.5).font_semibold().text_color(G.muted).child("AGENT BOARD")).child(div().text_size(10.5).text_color(G.dim).child(`${allAgents.length} live`)))
              .child(h_flex().id("v4-b-col").h(22).px(9).gap(5).items_center().rounded(999).cursor_pointer().bg(G.glass).hover((s) => s.bg(G.glassHover)).on_click(() => this.toggleBoardCollapsed()).child(div().text_size(10.5).text_color(G.muted).child("Collapse")).child(lineIcon("chevron-up", 11, G.muted)))
          )
          .child(
            h_flex()
              .flex_1()
              .min_h(0)
              .gap(14)
              .children(
                AGENT_STATES.map((st) => {
                  const cards = allAgents.filter((a) => a.status === st.key);
                  return v_flex()
                    .flex_1()
                    .min_w(0)
                    .h_full()
                    .gap(8)
                    .child(
                      h_flex()
                        .h(22)
                        .px(4)
                        .flex_none()
                        .items_center()
                        .gap(7)
                        .child(dot(st.color, 7))
                        .child(div().text_size(12).font_semibold().text_color(G.ink).child(st.label))
                        .child(div().px(6).py(1).rounded(999).bg(cards.length > 0 ? st.wash : "#ffffff10").text_size(10).font_medium().text_color(cards.length > 0 ? st.color : G.dim).child(String(cards.length)))
                    )
                    .child(
                      v_flex()
                        .flex_1()
                        .min_h(0)
                        .gap(8)
                        .overflow_y_scrollbar()
                        .children(cards.map((item) => this.renderAgentCard(item, st)))
                        .when(cards.length === 0, (el) => el.child(h_flex().h(42).items_center().justify_center().rounded(15).bg("#ffffff06").text_size(10.5).text_color(G.dim).child("No agents")))
                    );
                })
              )
          )
      );
  }

  // ==================== 5. TERMINAL BAR, PANE HEADER, RIGHT PANEL HEADER ====================
  renderTermbar() {
    const activeSpace = spaces().find((s) => s.active);
    const tabs = activeSpace?.tabs ?? [];
    const mode = shared("lg4.mode") ?? "dashboard";
    const actionBtn = (id, iconName, onClick, active = false) =>
      h_flex().id(id).size(26).items_center().justify_center().rounded(8).cursor_pointer().bg(active ? G.accentSoft : "#00000000").hover((s) => s.bg(G.glassHover)).on_click(onClick).child(lineIcon(iconName, 13, active ? G.accent : G.secondary));

    return v_flex()
      .size_full()
      .child(specularLine("#ffffff24"))
      .child(
        h_flex()
          .flex_1()
          .px(14)
          .items_center()
          .gap(10)
          .child(lineIcon("terminal", 14, G.accent))
          .child(div().text_size(12).font_semibold().text_color(G.ink).child("AgentDeck Workspace"))
          .child(
            h_flex()
              .gap(4)
              .items_center()
              .children(
                tabs.map((tab) =>
                  h_flex().id(`v4-tb-${tab.id}`).h(24).px(10).gap(6).items_center().rounded(999).cursor_pointer().bg(tab.active ? G.glassActive : G.glass).hover((s) => s.bg(G.glassHover)).on_click(() => run("tab.select", { id: tab.id })).when(Boolean(tab.status), (el) => el.child(dot(stateMeta(tab.status).color, 6))).child(div().text_size(11).font_medium().text_color(tab.active ? G.ink : G.muted).child(tab.name))
                )
              )
          )
          .child(h_flex().id("v4-tb-new").size(22).items_center().justify_center().rounded(999).cursor_pointer().hover((s) => s.bg(G.glassHover)).on_click(() => run("tab.new")).child(lineIcon("plus", 12, G.muted)))
          .child(div().flex_1())
          .when(Boolean(activeSpace?.branch), (el) => el.child(h_flex().gap(5).items_center().px(8).py(2).rounded(999).bg("#ffffff0c").child(lineIcon("branch", 11, G.muted)).child(div().text_size(10.5).text_color(G.muted).child(activeSpace.branch))))
          .child(
            h_flex()
              .gap(4)
              .items_center()
              .child(actionBtn("v4-sp-r", "split-h", () => run("pane.split", { direction: "right" })))
              .child(actionBtn("v4-sp-d", "split-v", () => run("pane.split", { direction: "down" })))
              .child(actionBtn("v4-f-tog", mode === "focus" ? "restore" : "maximize", () => this.setWorkspaceMode(mode === "focus" ? "dashboard" : "focus"), mode === "focus"))
          )
      );
  }

  renderPaneHeader() {
    const paneId = props()?.pane;
    const p = panes().find((item) => item.pane === paneId);
    const term = p?.terminal ? terminals().find((t) => t.address === p.terminal) : null;
    const label = term?.name || p?.name || p?.program?.name || "Terminal";
    const st = p?.status ? stateMeta(p.status) : null;
    const btn = (id, iconName, cmd, args) =>
      h_flex().id(id).size(22).items_center().justify_center().rounded(6).cursor_pointer().hover((s) => s.bg(G.glassHover)).on_click(() => run(cmd, args)).child(lineIcon(iconName, 11.5, G.muted));

    return h_flex()
      .size_full()
      .px(12)
      .items_center()
      .gap(8)
      .bg(p?.focused ? "#121b33c8" : "#0b1122b8")
      .border_b(1)
      .border_color(p?.focused ? "#60a5fa28" : "#ffffff10")
      .child(programIcon(p?.program, 14, st?.color ?? G.accent))
      .child(div().text_size(11.5).font_semibold().text_color(p?.focused ? G.ink : G.secondary).truncate().child(label))
      .when(Boolean(p?.terminal), (el) => el.child(div().text_size(10).text_color(G.dim).child(p.terminal)))
      .when(Boolean(p?.branch), (el) => el.child(h_flex().gap(4).items_center().child(lineIcon("branch", 10.5, G.dim)).child(div().text_size(10.5).text_color(G.muted).child(p.branch))))
      .child(div().flex_1())
      .when(Boolean(st), (el) => el.child(h_flex().px(6).py(1).gap(4).items_center().rounded(999).bg(st.wash).child(dot(st.color, 5)).child(div().text_size(9.5).text_color(st.color).child(st.label))))
      .when(Boolean(paneId), (el) =>
        el.child(
          h_flex().gap(2).items_center()
            .child(btn(`v4-ps-${paneId}`, "split-h", "pane.split", { pane: paneId, direction: "right" }))
            .child(btn(`v4-pz-${paneId}`, p?.zoomed ? "restore" : "maximize", "pane.zoom", { pane: paneId }))
            .child(btn(`v4-pc-${paneId}`, "close", "pane.close", { pane: paneId }))
        )
      );
  }

  renderRightHeader() {
    const activeTab = shared("lg4.right_tab") ?? "lg4-files";
    const seg = (id, label, iconName) => {
      const sel = activeTab === id;
      return h_flex().id(`v4-rp-${id}`).h(26).px(11).gap(6).items_center().rounded(999).cursor_pointer().bg(sel ? G.glassActive : "#00000000").hover((s) => s.bg(sel ? G.glassActive : G.glass)).on_click(() => { setShared("lg4.right_tab", id); run("layout.select", { stack: "lg4-right-stack", child: id }); }).child(lineIcon(iconName, 12, sel ? G.ink : G.muted)).child(div().text_size(11.5).font_medium().text_color(sel ? G.ink : G.secondary).child(label));
    };
    return v_flex()
      .size_full()
      .child(specularLine("#ffffff28"))
      .child(
        h_flex().flex_1().px(12).items_center().justify_between()
          .child(h_flex().p(3).gap(2).rounded(999).bg("#080e2070").child(seg("lg4-files", "Files", "files")).child(seg("lg4-changes", "Changes", "changes")))
          .child(h_flex().id("v4-rp-x").size(24).items_center().justify_center().rounded(999).cursor_pointer().hover((s) => s.bg(G.glassHover)).on_click(() => { setShared("lg4.right_open", false); run("layout.hide", { id: "lg4-right-panel" }); }).child(lineIcon("close", 12, G.muted)))
      );
  }

  // ==================== 6. OVERLAYS & DIALOGS ====================
  renderNewTaskDialog(p) {
    const orch = getOrchStatus();
    const projs = orch?.projects ?? [];
    const chosenProj = this.selectedProject || projs[0]?.name || null;

    return v_flex()
      .size_full()
      .p(16)
      .gap(10)
      .bg(G.popover)
      .child(div().text_size(14).font_semibold().text_color(G.ink).child("New Task (Giao việc cho Leader)"))
      .child(div().h(36).px(8).rounded(8).bg(G.glass).border(1).border_color(G.borderStrong).child(Input.new(this.taskInput)))
      .child(
        v_flex()
          .gap(4)
          .child(div().text_size(10.5).text_color(G.muted).child("Project"))
          .child(
            h_flex()
              .gap(5)
              .flex_wrap()
              .children(
                projs.map((pr) =>
                  h_flex().id(`v4-nt-p-${pr.name}`).px(9).py(4).rounded(999).cursor_pointer().bg(chosenProj === pr.name ? G.accentSoft : G.glass).border(1).border_color(chosenProj === pr.name ? G.accentBorder : G.border).on_click((_e, cx) => { this.selectedProject = pr.name; cx.notify(); }).child(div().text_size(10.5).text_color(chosenProj === pr.name ? G.accent : G.secondary).child(pr.name))
                )
              )
          )
      )
      .child(
        v_flex()
          .gap(4)
          .child(div().text_size(10.5).text_color(G.muted).child("Execution Profile"))
          .child(
            h_flex()
              .gap(5)
              .children(
                PROFILES.map((pr) =>
                  h_flex().id(`v4-nt-pr-${pr.key}`).px(9).py(4).rounded(999).cursor_pointer().bg(this.selectedProfile === pr.key ? G.accentSoft : G.glass).border(1).border_color(this.selectedProfile === pr.key ? G.accentBorder : G.border).on_click((_e, cx) => { this.selectedProfile = pr.key; cx.notify(); }).child(div().text_size(10.5).text_color(this.selectedProfile === pr.key ? G.accent : G.secondary).child(pr.label))
                )
              )
          )
      )
      .child(
        v_flex()
          .gap(4)
          .child(div().text_size(10.5).text_color(G.muted).child("Role Assignment (Auto / Manual)"))
          .child(
            h_flex()
              .gap(4)
              .flex_wrap()
              .children(
                ROLE_CHOICES.slice(0, 6).map((rk) =>
                  h_flex().id(`v4-nt-r-${rk}`).px(8).py(3).rounded(999).cursor_pointer().bg(this.selectedRole === rk ? G.violetSoft : G.glass).on_click((_e, cx) => { this.selectedRole = rk; cx.notify(); }).child(div().text_size(10).text_color(this.selectedRole === rk ? G.violet : G.secondary).child(rk))
                )
              )
          )
      )
      .child(
        h_flex()
          .gap(12)
          .items_center()
          .child(
            h_flex()
              .gap(4)
              .items_center()
              .child(div().text_size(10.5).text_color(G.muted).child("Provider:"))
              .children(
                ["auto", "antigravity", "codex"].map((pv) =>
                  h_flex().id(`v4-nt-pv-${pv}`).px(8).py(3).rounded(999).cursor_pointer().bg(this.selectedProvider === pv ? G.accentSoft : G.glass).on_click((_e, cx) => { this.selectedProvider = pv; cx.notify(); }).child(div().text_size(10).text_color(this.selectedProvider === pv ? G.accent : G.secondary).child(pv))
                )
              )
          )
          .child(
            h_flex()
              .gap(5)
              .items_center()
              .child(h_flex().id("v4-nt-rev").px(8).py(3).rounded(999).cursor_pointer().bg(this.wantReview ? G.okSoft : G.glass).on_click((_e, cx) => { this.wantReview = !this.wantReview; cx.notify(); }).child(div().text_size(10).text_color(this.wantReview ? G.ok : G.muted).child(`Review: ${this.wantReview ? "On" : "Off"}`)))
              .child(h_flex().id("v4-nt-tst").px(8).py(3).rounded(999).cursor_pointer().bg(this.wantTest ? G.okSoft : G.glass).on_click((_e, cx) => { this.wantTest = !this.wantTest; cx.notify(); }).child(div().text_size(10).text_color(this.wantTest ? G.ok : G.muted).child(`Test: ${this.wantTest ? "On" : "Off"}`)))
          )
      )
      .when(Boolean(this.errorMsg), (el) => el.child(div().text_size(11).text_color(G.danger).child(this.errorMsg)))
      .child(div().flex_1())
      .child(
        h_flex()
          .justify_end()
          .gap(8)
          .child(h_flex().id("v4-nt-c").h(30).px(14).items_center().rounded(999).cursor_pointer().bg(G.glass).on_click(() => closeOverlay(p.overlay)).child(div().text_size(11.5).text_color(G.secondary).child("Cancel")))
          .child(
            h_flex()
              .id("v4-nt-go")
              .h(30)
              .px(16)
              .items_center()
              .rounded(999)
              .cursor_pointer()
              .bg("#60a5fa44")
              .border(1)
              .border_color(G.accentBorder)
              .on_click((_e, cx) => {
                const text = (this.taskInput.value() || "").trim();
                if (!text || /[\x00-\x1f]/.test(text)) { this.errorMsg = "Nhập yêu cầu hợp lệ (không ký tự điều khiển)."; cx.notify(); return; }
                if (!chosenProj) { this.errorMsg = "Hãy đăng ký ít nhất 1 project trước."; cx.notify(); return; }
                cx.spawn(async () => {
                  const args = [
                    "task", "create", "--dispatch",
                    "--project", chosenProj,
                    "--profile", this.selectedProfile,
                    "--title", text.slice(0, 80),
                    "--description", text,
                  ];
                  if (this.selectedRole !== "auto") args.push("--role", this.selectedRole);
                  if (this.selectedProvider !== "auto") args.push("--provider", this.selectedProvider);
                  if (!this.wantReview) args.push("--no-review");
                  if (!this.wantTest) args.push("--no-test");
                  const created = await runOrch(args);
                  await refreshOrchStatus();
                  await refreshTimeline();
                  closeOverlay(p.overlay);
                  const disp = created.data?.dispatch;
                  const body = created.data?.ok
                    ? (disp?.dispatched
                        ? `${created.data.task.task_id} → dispatched to Leader ${disp.leader}`
                        : `${created.data.task.task_id} created (dispatch: ${disp?.error || "pending"})`)
                    : (created.data?.error || created.stderr);
                  notify({
                    title: created.data?.ok ? (disp?.dispatched ? "Task Dispatched to Leader" : "Task Created") : "Task Rejected",
                    body,
                    level: created.data?.ok ? (disp?.dispatched ? "success" : "warning") : "warning",
                  });
                });
              })
              .child(div().text_size(11.5).font_semibold().text_color(G.ink).child("Send to Leader"))
          )
      );
  }

  renderSettingsDialog(p) {
    const stepper = (id, label, value, onDec, onInc) =>
      h_flex()
        .items_center()
        .justify_between()
        .py(4)
        .child(div().text_size(12).text_color(G.secondary).child(label))
        .child(
          h_flex()
            .gap(8)
            .items_center()
            .child(h_flex().id(`${id}-d`).size(24).items_center().justify_center().rounded(8).cursor_pointer().bg(G.glass).hover((s) => s.bg(G.glassHover)).on_click(onDec).child(div().text_size(13).text_color(G.ink).child("-")))
            .child(div().w(52).text_size(12).font_semibold().text_color(G.ink).child(String(value)))
            .child(h_flex().id(`${id}-i`).size(24).items_center().justify_center().rounded(8).cursor_pointer().bg(G.glass).hover((s) => s.bg(G.glassHover)).on_click(onInc).child(div().text_size(13).text_color(G.ink).child("+")))
        );

    return v_flex()
      .size_full()
      .p(16)
      .gap(10)
      .bg(G.popover)
      .child(div().text_size(14).font_semibold().text_color(G.ink).child("AgentDeck Settings"))
      .child(div().text_size(10.5).text_color(G.muted).child("Chỉ thay đổi giới hạn tài nguyên tập trung; không đụng cấu hình bảo mật toàn cục."))
      .child(
        h_flex()
          .gap(6)
          .children(
            PROFILES.map((pr) =>
              h_flex().id(`v4-st-p-${pr.key}`).px(10).py(4).rounded(999).cursor_pointer().bg(this.sProfile === pr.key ? G.accentSoft : G.glass).border(1).border_color(this.sProfile === pr.key ? G.accentBorder : G.border).on_click((_e, cx) => { this.sProfile = pr.key; cx.notify(); }).child(div().text_size(11).text_color(this.sProfile === pr.key ? G.accent : G.secondary).child(pr.label))
            )
          )
      )
      .child(stepper("v4-sa", "Max Active Agents", this.sMaxAgents, (_e, cx) => { this.sMaxAgents = Math.max(1, this.sMaxAgents - 1); cx.notify(); }, (_e, cx) => { this.sMaxAgents = Math.min(8, this.sMaxAgents + 1); cx.notify(); }))
      .child(stepper("v4-sp", "Max Active Projects", this.sMaxProjects, (_e, cx) => { this.sMaxProjects = Math.max(1, this.sMaxProjects - 1); cx.notify(); }, (_e, cx) => { this.sMaxProjects = Math.min(6, this.sMaxProjects + 1); cx.notify(); }))
      .child(stepper("v4-sr", "Max Retry Rounds", this.sMaxRetries, (_e, cx) => { this.sMaxRetries = Math.max(0, this.sMaxRetries - 1); cx.notify(); }, (_e, cx) => { this.sMaxRetries = Math.min(5, this.sMaxRetries + 1); cx.notify(); }))
      .child(stepper("v4-sm", "Min Available RAM (MiB)", this.sMinRam, (_e, cx) => { this.sMinRam = Math.max(512, this.sMinRam - 256); cx.notify(); }, (_e, cx) => { this.sMinRam = Math.min(8192, this.sMinRam + 256); cx.notify(); }))
      .child(div().flex_1())
      .child(
        h_flex()
          .justify_end()
          .gap(8)
          .child(h_flex().id("v4-st-c").h(30).px(14).items_center().rounded(999).cursor_pointer().bg(G.glass).on_click(() => closeOverlay(p.overlay)).child(div().text_size(11.5).text_color(G.secondary).child("Cancel")))
          .child(
            h_flex()
              .id("v4-st-s")
              .h(30)
              .px(16)
              .items_center()
              .rounded(999)
              .cursor_pointer()
              .bg("#60a5fa44")
              .border(1)
              .border_color(G.accentBorder)
              .on_click((_e, cx) => {
                cx.spawn(async () => {
                  const res = await runOrch([
                    "settings", "set",
                    "--default-profile", this.sProfile,
                    "--max-active-agents", String(this.sMaxAgents),
                    "--max-active-projects", String(this.sMaxProjects),
                    "--max-retry-rounds", String(this.sMaxRetries),
                    "--min-available-ram-mb", String(this.sMinRam),
                  ]);
                  await refreshOrchStatus();
                  closeOverlay(p.overlay);
                  notify({ title: res.data?.ok ? "Settings Saved" : "Save Failed", body: res.data?.ok ? "Orchestrator settings updated." : res.data?.error || res.stderr, level: res.data?.ok ? "success" : "error" });
                });
              })
              .child(div().text_size(11.5).font_semibold().text_color(G.ink).child("Save"))
          )
      );
  }

  renderProfileMenu(p) {
    const projName = p.project;
    const current = p.current ?? "balanced";
    return v_flex()
      .size_full()
      .p(10)
      .gap(6)
      .bg(G.popover)
      .child(div().px(6).pb(4).text_size(11).font_semibold().text_color(G.muted).child(projName ? `Profile for ${projName}` : "Execution Profile"))
      .children(
        PROFILES.map((pr) => {
          const sel = pr.key === current;
          return v_flex()
            .id(`v4-pf-${pr.key}`)
            .px(10)
            .py(7)
            .gap(2)
            .rounded(10)
            .cursor_pointer()
            .bg(sel ? G.accentSoft : G.glass)
            .border(1)
            .border_color(sel ? G.accentBorder : "#00000000")
            .hover((s) => s.bg(sel ? G.accentSoft : G.glassHover))
            .on_click((_e, cx) => {
              closeOverlay(p.overlay);
              if (!projName) { notify({ title: "Register Project First", body: "Add project via + in sidebar.", level: "warning" }); return; }
              cx.spawn(async () => {
                const res = await runOrch(["project", "set-profile", projName, pr.key]);
                await refreshOrchStatus();
                notify({ title: res.data?.ok ? `Profile: ${pr.label}` : "Error", body: res.data?.ok ? `Saved for ${projName}.` : res.data?.error || res.stderr, level: res.data?.ok ? "success" : "error" });
              });
            })
            .child(div().text_size(12).font_semibold().text_color(sel ? G.accent : G.ink).child(pr.label))
            .child(div().text_size(10).text_color(G.muted).child(pr.desc));
        })
      );
  }

  renderNewAgentMenu(p) {
    const orch = getOrchStatus();
    const projName = p.project ?? findActiveProject(orch)?.name ?? null;
    const prof = p.profile ?? "balanced";
    const row = (id, label, sub, onClick) =>
      v_flex().id(id).px(10).py(7).gap(1).rounded(10).cursor_pointer().hover((s) => s.bg(G.glassHover)).on_click(onClick).child(div().text_size(12).font_semibold().text_color(G.ink).child(label)).child(div().text_size(10).text_color(G.muted).child(sub));
    const openW = (role, title) => {
      closeOverlay(p.overlay);
      if (!projName) { notify({ title: "Register Project First", body: "Use + in sidebar.", level: "warning" }); return; }
      openOverlay({ mod: "agentdeck-liquid-glass", kind: "dialog", width: 460, height: 290, props: { role: "worker-task-dialog", workerRole: role, title, project: projName, profile: prof } });
    };
    return v_flex()
      .size_full()
      .p(8)
      .gap(4)
      .bg(G.popover)
      .child(row("v4-na-l", "Antigravity Leader", "Start or reuse Leader via herdr-orch", (_e, cx) => {
        closeOverlay(p.overlay);
        if (!projName) return;
        cx.spawn(async () => {
          const r = await runOrch(["leader", "start", projName]);
          await refreshOrchStatus();
          if (r.data?.ok && r.data?.leader) run("agent.focus", { terminal: r.data.leader });
          notify({ title: r.data?.reused ? "Leader Focused" : r.data?.ok ? "Leader Started" : "Blocked", body: r.data?.leader ? `${projName} → ${r.data.leader}` : r.data?.reason || r.data?.error || r.stderr, level: r.data?.ok ? "success" : "warning" });
        });
      }))
      .child(row("v4-na-aw", "Antigravity Worker", "--no-server + scoped MCP", () => openW("agy-worker", "Launch Antigravity Worker")))
      .child(row("v4-na-cw", "Codex Worker", "--no-daemon + sandbox + scoped MCP", () => openW("codex-worker", "Launch Codex Worker")))
      .child(row("v4-na-cr", "Codex Reviewer", "Read-only Git diff reviewer", () => openW("codex-reviewer", "Launch Codex Reviewer")))
      .child(div().h(1).my(2).bg(G.border))
      .child(row("v4-na-t", "Custom Terminal", "Plain interactive shell tab", () => { closeOverlay(p.overlay); run("tab.new"); }));
  }

  renderProjectMenu(p) {
    const item = (id, label, onClick, danger = false) =>
      h_flex().id(id).h(28).px(10).items_center().rounded(8).cursor_pointer().hover((s) => s.bg(danger ? G.dangerSoft : G.glassHover)).on_click(onClick).child(div().text_size(11.5).text_color(danger ? G.danger : G.ink).child(label));

    return v_flex()
      .size_full()
      .p(8)
      .gap(2)
      .bg(G.popover)
      .child(item("v4-pm-open", "Open Project", () => { closeOverlay(p.overlay); if (p.spaceId) run("space.select", { id: p.spaceId }); else if (p.projectPath) run("space.new", { name: p.projectName, folder: p.projectPath }); }))
      .child(item("v4-pm-lead", "Start Leader", (_e, cx) => { closeOverlay(p.overlay); cx.spawn(async () => { const r = await runOrch(["leader", "start", p.projectName]); await refreshOrchStatus(); if (r.data?.ok && r.data?.leader) run("agent.focus", { terminal: r.data.leader }); notify({ title: r.data?.reused ? "Leader Focused" : r.data?.ok ? "Leader Started" : "Start Leader Failed", body: r.data?.leader ? `${p.projectName} → ${r.data.leader}${r.data.reused_space ? " (reused space)" : ""}` : r.data?.reason || r.data?.error || r.stderr, level: r.data?.ok ? "success" : "warning" }); }); }))
      .child(item("v4-pm-foc", "Focus Leader", () => { closeOverlay(p.overlay); const l = (getOrchStatus()?.agents ?? []).find((a) => !a.parent && a.role === "leader" && a.project === p.projectName); if (l) run("agent.focus", { terminal: l.address }); else notify({ title: "No Active Leader", body: `No managed Leader running for ${p.projectName}.`, level: "info" }); }))
      .child(item("v4-pm-cont", "Continue Last Session", (_e, cx) => { closeOverlay(p.overlay); cx.spawn(async () => { const r = await runOrch(["project", "continue", p.projectName]); notify({ title: r.data?.ok ? "Session Continued" : "Cannot Continue", body: r.data?.ok ? `Sent memory to ${r.data.leader}` : r.data?.error || r.stderr, level: r.data?.ok ? "success" : "warning" }); }); }))
      .child(item("v4-pm-mem", "Project Memory", (_e, cx) => { closeOverlay(p.overlay); setShared("lg4.view", "memory"); cx.spawn(async (cx) => { await refreshProjectMemory(p.projectName); cx.notify(); }); }))
      .child(item("v4-pm-set", "Project Settings", () => { closeOverlay(p.overlay); openOverlay({ mod: "agentdeck-liquid-glass", kind: "dialog", width: 500, height: 450, props: { role: "project-settings-dialog", projectName: p.projectName, profile: p.profile } }); }))
      .child(item("v4-pm-prof", "Change Profile", () => { closeOverlay(p.overlay); openOverlay({ mod: "agentdeck-liquid-glass", kind: "popup", width: 280, height: 236, props: { role: "profile-menu", project: p.projectName, current: p.profile } }); }))
      .child(item("v4-pm-pin", p.pinned ? "Unpin Project" : "Pin Project", (_e, cx) => { closeOverlay(p.overlay); cx.spawn(async () => { const args = ["project", "pin", p.projectName]; if (p.pinned) args.push("--unpin"); await runOrch(args); await refreshOrchStatus(); }); }))
      .child(item("v4-pm-term", "Open Terminal", () => { closeOverlay(p.overlay); run("tab.new", { space: p.spaceId ?? undefined, folder: p.projectPath || undefined }); }))
      .when(Boolean(p.registered), (el) =>
        el.child(div().h(1).my(2).bg(G.border)).child(item("v4-pm-rm", "Remove from registry", (_e, cx) => { closeOverlay(p.overlay); cx.spawn(async () => { await runOrch(["project", "remove", p.projectName]); await refreshOrchStatus(); notify({ title: "Removed", body: `${p.projectName} removed (source files untouched).`, level: "info" }); }); }, true))
      );
  }

  renderAgentMenu(p) {
    const a = p.agent;
    const item = (id, label, onClick, danger = false) =>
      h_flex().id(id).h(28).px(10).items_center().rounded(8).cursor_pointer().hover((s) => s.bg(danger ? G.dangerSoft : G.glassHover)).on_click(onClick).child(div().text_size(11.5).text_color(danger ? G.danger : G.ink).child(label));
    return v_flex()
      .size_full()
      .p(8)
      .gap(2)
      .bg(G.popover)
      .child(item("v4-am-f", "Focus", () => { closeOverlay(p.overlay); this.focusAgent(a); }))
      .child(item("v4-am-p", "Peek", () => { closeOverlay(p.overlay); run("terminal.peek", { terminal: a.address }); }))
      .child(item("v4-am-k", "Keep as Tab", () => { closeOverlay(p.overlay); run("terminal.keep", { terminal: a.address, place: "tab" }); }))
      .child(item("v4-am-r", "Rename", () => { closeOverlay(p.overlay); if (a.pane) openOverlay({ mod: "agentdeck-liquid-glass", kind: "dialog", width: 380, height: 150, props: { role: "rename-dialog", pane: a.pane, currentName: a.roleName } }); }))
      .child(item("v4-am-d", "View Details", () => { closeOverlay(p.overlay); openOverlay({ mod: "agentdeck-liquid-glass", kind: "dialog", width: 440, height: 290, props: { role: "details-dialog", title: `Agent ${a.address}`, details: a } }); }))
      .child(div().h(1).my(2).bg(G.border))
      .child(item("v4-am-rel", "Release Worker", (_e, cx) => { closeOverlay(p.overlay); cx.spawn(async () => { const r = await runOrch(["worker", "release", a.address, "--accepted"]); await refreshOrchStatus(); notify({ title: r.data?.ok ? "Released" : "Refused", body: r.data?.ok ? `${a.address} released.` : r.data?.error || r.stderr, level: r.data?.ok ? "success" : "warning" }); }); }, true));
  }

  renderAddProjectDialog(p) {
    return v_flex()
      .size_full()
      .p(16)
      .gap(12)
      .bg(G.popover)
      .child(div().text_size(14).font_semibold().text_color(G.ink).child("Add Project (Auto Discovery)"))
      .child(
        h_flex().gap(8).items_center()
          .child(div().flex_1().h(32).px(8).rounded(8).bg(G.glass).border(1).border_color(G.borderStrong).child(Input.new(this.pathInput)))
          .child(h_flex().id("v4-ap-br").h(32).px(12).items_center().rounded(8).cursor_pointer().bg(G.accentSoft).on_click((_e, cx) => { cx.spawn(async (cx) => { const picked = await pickFolder({ prompt: "Select project folder" }); if (picked) { this.pathInput.set_value(picked); cx.notify(); } }); }).child(div().text_size(11.5).text_color(G.ink).child("Browse")))
      )
      .child(div().h(32).px(8).rounded(8).bg(G.glass).border(1).border_color(G.borderStrong).child(Input.new(this.nameInput)))
      .child(h_flex().gap(6).children(PROFILES.map((pr) => h_flex().id(`v4-ap-p-${pr.key}`).px(10).py(5).rounded(999).cursor_pointer().bg(this.selectedProfile === pr.key ? G.accentSoft : G.glass).on_click((_e, cx) => { this.selectedProfile = pr.key; cx.notify(); }).child(div().text_size(11).text_color(this.selectedProfile === pr.key ? G.accent : G.secondary).child(pr.label)))))
      .when(Boolean(this.errorMsg), (el) => el.child(div().text_size(11).text_color(G.danger).child(this.errorMsg)))
      .child(div().flex_1())
      .child(
        h_flex().justify_end().gap(8)
          .child(h_flex().id("v4-ap-c").h(30).px(14).items_center().rounded(999).cursor_pointer().bg(G.glass).on_click(() => closeOverlay(p.overlay)).child(div().text_size(11.5).text_color(G.secondary).child("Cancel")))
          .child(h_flex().id("v4-ap-ok").h(30).px(16).items_center().rounded(999).cursor_pointer().bg("#60a5fa44").on_click((_e, cx) => {
            const rawPath = (this.pathInput.value() || "").trim();
            const rawName = (this.nameInput.value() || "").trim();
            if (!rawPath || /[\x00-\x1f]/.test(rawPath)) { this.errorMsg = "Đường dẫn không hợp lệ."; cx.notify(); return; }
            const args = ["project", "register", rawPath, "--profile", this.selectedProfile];
            if (rawName) args.push("--name", rawName);
            cx.spawn(async (cx) => {
              const res = await runOrch(args);
              if (!res.data?.ok) { this.errorMsg = res.data?.error || res.stderr; cx.notify(); return; }
              const proj = res.data.project;
              await refreshOrchStatus();
              closeOverlay(p.overlay);
              const existingSpace = spaces().find((s) => s.name === proj.space_name || s.folder === proj.path);
              if (existingSpace) run("space.select", { id: existingSpace.id });
              else run("space.new", { name: proj.space_name, folder: proj.path });
              notify({ title: "Project Registered", body: `${proj.name} (${(proj.stack || []).join(", ") || "ready"})`, level: "success" });
            });
          }).child(div().text_size(11.5).font_semibold().text_color(G.ink).child("Register & Open")))
      );
  }

  renderWorkerTaskDialog(p) {
    return v_flex()
      .size_full()
      .p(16)
      .gap(12)
      .bg(G.popover)
      .child(div().text_size(14).font_semibold().text_color(G.ink).child(`${p.title} (${p.project})`))
      .child(div().h(34).px(8).rounded(8).bg(G.glass).border(1).border_color(G.borderStrong).child(Input.new(this.taskInput)))
      .child(div().h(32).px(8).rounded(8).bg(G.glass).border(1).border_color(G.borderStrong).child(Input.new(this.taskIdInput)))
      .when(Boolean(this.errorMsg), (el) => el.child(div().text_size(11).text_color(G.danger).child(this.errorMsg)))
      .child(div().flex_1())
      .child(
        h_flex().justify_end().gap(8)
          .child(h_flex().id("v4-wt-c").h(30).px(14).items_center().rounded(999).cursor_pointer().bg(G.glass).on_click(() => closeOverlay(p.overlay)).child(div().text_size(11.5).text_color(G.secondary).child("Cancel")))
          .child(h_flex().id("v4-wt-go").h(30).px(16).items_center().rounded(999).cursor_pointer().bg("#60a5fa44").on_click((_e, cx) => {
            const task = (this.taskInput.value() || "").trim();
            const tid = (this.taskIdInput.value() || "").trim();
            if (!task || /[\x00-\x1f]/.test(task)) { this.errorMsg = "Nhập task hợp lệ."; cx.notify(); return; }
            const leader = (getOrchStatus()?.agents ?? []).find((a) => !a.parent && a.project === p.project) ?? (getOrchStatus()?.agents ?? []).find((a) => !a.parent);
            if (!leader) { this.errorMsg = "Chưa có Leader đang chạy."; cx.notify(); return; }
            const args = ["worker", "start", p.project, "--role", p.workerRole, "--parent", leader.address, "--profile", this.selectedProfile, "--task", task];
            if (tid) args.push("--task-id", tid);
            cx.spawn(async () => {
              const res = await runOrch(args);
              await refreshOrchStatus();
              closeOverlay(p.overlay);
              notify({ title: res.data?.queued ? "Queued" : res.data?.ok ? "Worker Launched" : "Rejected", body: res.data?.queued ? res.data.reason : res.data?.worker?.address || res.data?.error || res.stderr, level: res.data?.ok ? "success" : "warning" });
            });
          }).child(div().text_size(11.5).font_semibold().text_color(G.ink).child("Launch")))
      );
  }

  renderRenameDialog(p) {
    return v_flex().size_full().p(16).gap(12).bg(G.popover)
      .child(div().text_size(13.5).font_semibold().text_color(G.ink).child("Rename Pane"))
      .child(div().h(32).px(8).rounded(8).bg(G.glass).border(1).border_color(G.borderStrong).child(Input.new(this.renameInput)))
      .child(h_flex().justify_end().gap(8)
        .child(h_flex().id("v4-rn-c").h(28).px(12).items_center().rounded(999).cursor_pointer().bg(G.glass).on_click(() => closeOverlay(p.overlay)).child(div().text_size(11).text_color(G.secondary).child("Cancel")))
        .child(h_flex().id("v4-rn-ok").h(28).px(14).items_center().rounded(999).cursor_pointer().bg(G.accentSoft).on_click(() => { run("pane.rename", { pane: p.pane, name: (this.renameInput.value() || "").trim() }); closeOverlay(p.overlay); }).child(div().text_size(11).font_semibold().text_color(G.ink).child("Save"))));
  }

  renderProjectSettingsDialog(p) {
    const toggleRow = (id, label, sub, val, onToggle, warnWhenOn = false) =>
      h_flex()
        .items_center()
        .justify_between()
        .py(3)
        .child(
          v_flex().gap(1)
            .child(div().text_size(12).text_color(G.ink).child(label))
            .child(div().text_size(10).text_color(G.muted).child(sub))
        )
        .child(
          h_flex()
            .id(id)
            .px(11)
            .py(4)
            .rounded(999)
            .cursor_pointer()
            .bg(val ? (warnWhenOn ? G.warnSoft : G.okSoft) : G.glass)
            .border(1)
            .border_color(val ? (warnWhenOn ? G.warn : G.ok) : G.border)
            .on_click(onToggle)
            .child(div().text_size(10.5).font_semibold().text_color(val ? (warnWhenOn ? G.warn : G.ok) : G.muted).child(val ? "ON" : "OFF"))
        );

    return v_flex()
      .size_full()
      .p(16)
      .gap(8)
      .bg(G.popover)
      .child(div().text_size(14).font_semibold().text_color(G.ink).child(`Project Settings · ${p.projectName}`))
      .child(
        h_flex().gap(5).items_center()
          .child(div().text_size(11).text_color(G.muted).child("Profile:"))
          .children(
            PROFILES.map((pr) =>
              h_flex().id(`v4-ps-p-${pr.key}`).px(9).py(3).rounded(999).cursor_pointer().bg(this.psProfile === pr.key ? G.accentSoft : G.glass).border(1).border_color(this.psProfile === pr.key ? G.accentBorder : G.border).on_click((_e, cx) => { this.psProfile = pr.key; cx.notify(); }).child(div().text_size(10.5).text_color(this.psProfile === pr.key ? G.accent : G.secondary).child(pr.label))
            )
          )
      )
      .child(
        v_flex().gap(4)
          .child(div().text_size(11).text_color(G.muted).child("Delegation Mode:"))
          .child(
            h_flex().gap(5).flex_wrap()
              .children(
                DELEGATION_MODES.map((dm) =>
                  h_flex().id(`v4-ps-dm-${dm.key}`).px(9).py(3).rounded(999).cursor_pointer().bg(this.psDelegationMode === dm.key ? G.violetSoft : G.glass).border(1).border_color(this.psDelegationMode === dm.key ? G.accentBorder : G.border).on_click((_e, cx) => { this.psDelegationMode = dm.key; cx.notify(); }).child(div().text_size(10.5).text_color(this.psDelegationMode === dm.key ? G.violet : G.secondary).child(dm.label))
                )
              )
          )
      )
      .child(
        h_flex().gap(5).items_center()
          .child(div().text_size(11).text_color(G.muted).child("Impl Provider:"))
          .children(
            IMPL_PROVIDERS.map((ip) =>
              h_flex().id(`v4-ps-ip-${ip.key}`).px(9).py(3).rounded(999).cursor_pointer().bg(this.psImplProvider === ip.key ? G.accentSoft : G.glass).border(1).border_color(this.psImplProvider === ip.key ? G.accentBorder : G.border).on_click((_e, cx) => { this.psImplProvider = ip.key; cx.notify(); }).child(div().text_size(10.5).text_color(this.psImplProvider === ip.key ? G.accent : G.secondary).child(ip.label))
            )
          )
      )
      .child(toggleRow("v4-ps-ac", "Auto Local Commit", "Leader tự commit local thay đổi thuộc task (mặc định OFF)", this.psAutoCommit, (_e, cx) => { this.psAutoCommit = !this.psAutoCommit; cx.notify(); }))
      .child(toggleRow("v4-ps-ap", "Auto Push", "Luôn OFF trừ khi bạn chủ động bật (Manual Push)", this.psAutoPush, (_e, cx) => { this.psAutoPush = !this.psAutoPush; cx.notify(); }, true))
      .child(toggleRow("v4-ps-rc", "Review Before Commit", "Bắt buộc kiểm tra Git diff trước khi commit", this.psReviewBeforeCommit, (_e, cx) => { this.psReviewBeforeCommit = !this.psReviewBeforeCommit; cx.notify(); }))
      .child(toggleRow("v4-ps-tc", "Test Before Commit", "Bắt buộc test PASS (hoặc N/A) trước khi commit", this.psTestBeforeCommit, (_e, cx) => { this.psTestBeforeCommit = !this.psTestBeforeCommit; cx.notify(); }))
      .child(
        h_flex().items_center().justify_between().py(2)
          .child(div().text_size(11.5).text_color(G.secondary).child("Commit Message Convention"))
          .child(
            h_flex().gap(5)
              .children(
                ["conventional", "free"].map((cv) =>
                  h_flex().id(`v4-ps-cv-${cv}`).px(9).py(3).rounded(999).cursor_pointer().bg(this.psConvention === cv ? G.violetSoft : G.glass).on_click((_e, cx) => { this.psConvention = cv; cx.notify(); }).child(div().text_size(10.5).text_color(this.psConvention === cv ? G.violet : G.secondary).child(cv === "conventional" ? "Conventional Commits" : "Free"))
                )
              )
          )
      )
      .child(div().flex_1())
      .child(
        h_flex().justify_end().gap(8)
          .child(h_flex().id("v4-ps-c").h(30).px(14).items_center().rounded(999).cursor_pointer().bg(G.glass).on_click(() => closeOverlay(p.overlay)).child(div().text_size(11.5).text_color(G.secondary).child("Cancel")))
          .child(
            h_flex().id("v4-ps-s").h(30).px(16).items_center().rounded(999).cursor_pointer().bg("#60a5fa44").border(1).border_color(G.accentBorder).on_click((_e, cx) => {
              cx.spawn(async () => {
                await runOrch(["project", "set-profile", p.projectName, this.psProfile]);
                await runOrch([
                  "project", "set-delegation", p.projectName, this.psDelegationMode,
                  "--implementation-provider", this.psImplProvider,
                ]);
                const res = await runOrch([
                  "project", "set-git-policy", p.projectName,
                  "--auto-commit", String(this.psAutoCommit),
                  "--auto-push", String(this.psAutoPush),
                  "--convention", this.psConvention,
                  "--review-before-commit", String(this.psReviewBeforeCommit),
                  "--test-before-commit", String(this.psTestBeforeCommit),
                ]);
                await refreshOrchStatus();
                closeOverlay(p.overlay);
                notify({ title: res.data?.ok ? "Project Settings Saved" : "Save Failed", body: res.data?.ok ? `${p.projectName}: delegation=${this.psDelegationMode}, impl=${this.psImplProvider}, auto_commit=${this.psAutoCommit ? "ON" : "OFF"}` : res.data?.error || res.stderr, level: res.data?.ok ? "success" : "error" });
              });
            }).child(div().text_size(11.5).font_semibold().text_color(G.ink).child("Save"))
          )
      );
  }

  renderDetailsDialog(p) {
    const entries = Object.entries(p.details || {}).filter(([k]) => k !== "program");
    return v_flex().size_full().p(16).gap(10).bg(G.popover)
      .child(h_flex().justify_between().items_center().child(div().text_size(13.5).font_semibold().text_color(G.ink).child(p.title || "Details")).child(h_flex().id("v4-det-x").size(24).items_center().justify_center().rounded(999).cursor_pointer().hover((s) => s.bg(G.glassHover)).on_click(() => closeOverlay(p.overlay)).child(lineIcon("close", 12, G.muted))))
      .child(v_flex().flex_1().min_h(0).gap(5).overflow_y_scrollbar().children(entries.map(([k, v]) => h_flex().gap(8).text_size(11).child(div().w(120).flex_none().text_color(G.muted).child(k)).child(div().flex_1().min_w(0).text_color(G.ink).child(v === null || v === undefined ? "N/A" : Array.isArray(v) ? v.join(", ") : String(v))))));
  }

  render(cx) {
    const p = props() ?? {};
    const role = p.role;
    if (role === "pane") return this.renderPaneHeader();
    if (role === "termbar") return this.renderTermbar();
    if (role === "rightbar") return this.renderRightHeader();
    if (role === "new-task-dialog") return this.renderNewTaskDialog(p);
    if (role === "settings-dialog") return this.renderSettingsDialog(p);
    if (role === "project-settings-dialog") return this.renderProjectSettingsDialog(p);
    if (role === "profile-menu") return this.renderProfileMenu(p);
    if (role === "new-agent-menu") return this.renderNewAgentMenu(p);
    if (role === "project-menu") return this.renderProjectMenu(p);
    if (role === "agent-menu") return this.renderAgentMenu(p);
    if (role === "add-project-dialog") return this.renderAddProjectDialog(p);
    if (role === "worker-task-dialog") return this.renderWorkerTaskDialog(p);
    if (role === "rename-dialog") return this.renderRenameDialog(p);
    if (role === "details-dialog") return this.renderDetailsDialog(p);

    const orch = getOrchStatus();
    const allAgents = collectLiveAgents(orch);
    if (role === "topbar") return this.renderTopbar(allAgents, orch);
    if (role === "sidebar") return this.renderSidebar(allAgents, orch, cx);
    return this.renderStage(allAgents, orch);
  }
}
