const icons = {
  grid: "<rect x='3' y='3' width='7' height='7' rx='1.5'/><rect x='14' y='3' width='7' height='7' rx='1.5'/><rect x='3' y='14' width='7' height='7' rx='1.5'/><rect x='14' y='14' width='7' height='7' rx='1.5'/>",
  box: "<path d='m12 3 9 5-9 5-9-5 9-5Z'/><path d='M3 8v9l9 5 9-5V8M12 13v9M7.5 5.5l9 5'/>",
  list: "<rect x='5' y='4' width='15' height='17' rx='2'/><path d='M9 2h7v4H9zM9 11h7M9 16h5'/>",
  book: "<path d='M12 6c-3-3-7-3-10-2v15c3-1 7-1 10 2 3-3 7-3 10-2V4c-3-1-7-1-10 2ZM12 6v15'/>",
  chart: "<path d='M4 3v17h17M8 15v-4M13 15V6M18 15v-7'/>",
  plus: "<path d='M12 5v14M5 12h14'/>",
  check: "<path d='m5 12 4 4L19 6'/>",
  shield:
    "<path d='m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6l8-3Z'/><path d='m8 12 3 3 5-6'/>",
  clock: "<circle cx='12' cy='12' r='9'/><path d='M12 7v5l3 2'/>",
  mic: "<rect x='9' y='2' width='6' height='12' rx='3'/><path d='M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M8 22h8'/>",
  speaker:
    "<rect x='5' y='2' width='14' height='20' rx='2'/><circle cx='12' cy='8' r='2'/><circle cx='12' cy='16' r='4'/>",
  mixer:
    "<rect x='3' y='4' width='18' height='16' rx='2'/><path d='M7 7v10M12 7v10M17 7v10M5 10h4M10 14h4M15 9h4'/>",
  chip: "<rect x='6' y='6' width='12' height='12' rx='2'/><path d='M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4'/><rect x='9' y='9' width='6' height='6'/>",
  file: "<path d='M14 2H5v20h14V7l-5-5ZM14 2v6h5M8 12h8M8 16h6'/>",
  upload: "<path d='M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6'/>",
  exit: "<path d='M9 5H4v14h5M10 12h11m-4-4 4 4-4 4'/>",
  menu: "<path d='M4 6h16M4 12h16M4 18h16'/>",
};
const icon = (name) =>
  "<svg viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>" +
  (icons[name] || icons.box) +
  "</svg>";
const e = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const human = (value) =>
  String(value || "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
const state = {
  token: localStorage.getItem("labops-token"),
  user: null,
  labs: [],
  lab: null,
  page: "overview",
  assets: [],
  requests: [],
  documents: [],
  filter: "all",
  health: null,
};
const app = document.querySelector("#app");
const dialog = document.querySelector("#request-dialog");
const detail = document.querySelector("#detail-dialog");
function date(value) {
  return new Date(value).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}
function localInput(value) {
  const d = new Date(value);
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}
function initials(name) {
  return (name || "L")
    .split(" ")
    .map((s) => s[0])
    .slice(0, 2)
    .join("");
}
function status(value) {
  return (
    "<span class='status " +
    e(value) +
    "'>" +
    e(value === "proposed" ? "Awaiting review" : human(value)) +
    "</span>"
  );
}
function manager() {
  return state.lab && ["manager", "admin"].includes(state.lab.role);
}
function categoryIcon(category) {
  return category === "microphone"
    ? "mic"
    : category === "speaker"
      ? "speaker"
      : category === "mixer"
        ? "mixer"
        : "chip";
}
function toast(message) {
  const element = document.querySelector("#toast");
  element.textContent = message;
  element.style.display = "block";
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (element.style.display = "none"), 4500);
}
async function api(path, options = {}) {
  const headers = {
    ...(state.token ? { Authorization: "Bearer " + state.token } : {}),
    ...options.headers,
  };
  if (options.body && !(options.body instanceof FormData))
    headers["Content-Type"] = "application/json";
  const response = await fetch("/api" + path, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && !path.includes("/auth/")) {
      state.token = null;
      localStorage.removeItem("labops-token");
      renderLogin();
    }
    const message = Array.isArray(data.detail)
      ? data.detail.map((x) => x.msg).join("; ")
      : data.detail;
    throw new Error(
      typeof message === "string"
        ? message
        : "The request could not be completed.",
    );
  }
  return data;
}
async function boot() {
  state.health = await api("/health");
  if (!state.token) {
    renderLogin();
    return;
  }
  try {
    state.user = await api("/me");
    await loadLabs();
  } catch {
    renderLogin();
  }
}
function renderLogin() {
  app.innerHTML = `<main class="login">
    <section class="login-story">
      <div class="brand"><span class="brandmark">L/</span>LabOps<span class="brand-edition">EQUIPMENT DESK</span></div>
      <div class="login-intro"><div class="eyebrow">A SHARED SPACE. A BETTER SYSTEM.</div>
        <h1>Good equipment.<br>In the right hands.</h1>
        <p>A working desk for the things your lab shares. Request equipment, check the guidance, and keep every handover on record.</p>
        <div class="desk-ticket"><div class="ticket-top"><span>THE BORROWING ROUTE</span><span>01 — 04</span></div>
          <ol><li><b>01</b>Tell us what you need</li><li><b>02</b>Check equipment &amp; guidance</li><li><b>03</b>Get the manager’s approval</li><li><b>04</b>Collect, make, return</li></ol>
          <div class="ticket-bottom">LESS CHASING. MORE MAKING.<span>↗</span></div>
        </div>
      </div><footer>LABOPS / SHARED EQUIPMENT, ACCOUNTED FOR.</footer>
    </section>
    <section class="login-form-wrap"><form class="login-form" id="login-form">
      <div class="eyebrow">YOUR WORKSPACE</div><h2>Back at the desk.</h2><p>Sign in to your lab’s equipment register.</p>
      <div class="form-field"><label for="email">Email address</label><input id="email" type="email" name="email" autocomplete="username" required placeholder="you@your-college.edu"></div>
      <div class="form-field"><label for="password">Password</label><input id="password" type="password" name="password" autocomplete="current-password" required></div>
      <div id="login-error"></div><button class="primary" type="submit">Open workspace <span aria-hidden="true">↗</span></button>
      ${state.health.demo ? `<div class="demo-login"><p>TAKE A LOOK AROUND</p><button class="secondary" type="button" data-action="demo-student">Student desk <span>Aarav ↗</span></button><button class="secondary" type="button" data-action="demo-manager">Manager desk <span>Meera ↗</span></button><small>Synthetic inventory &amp; guidance · ${state.health.mode === "offline" ? "Offline baseline" : "Live " + (state.health.mode === "groq" ? "Groq" : "Gemini")}</small></div>` : ""}
    </form></section></main>`;
  document.querySelector("#login-form").onsubmit = async (event) => {
    event.preventDefault();
    const form = new FormData(event.target);
    await login(form.get("email"), form.get("password"));
  };
}
async function login(email, password) {
  try {
    const result = await api("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    state.token = result.token;
    state.user = result.user;
    localStorage.setItem("labops-token", state.token);
    await loadLabs();
  } catch (error) {
    document.querySelector("#login-error").innerHTML =
      "<div class='error-message'>" + e(error.message) + "</div>";
  }
}
async function loadLabs() {
  state.labs = await api("/labs");
  const previous = localStorage.getItem("labops-lab");
  state.lab = state.labs.find((l) => l.id === previous) || state.labs[0];
  await refresh();
}
async function refresh() {
  const ownerToken = state.token,
    labId = state.lab?.id;
  if (state.lab) {
    const results = await Promise.all([
      api("/labs/" + state.lab.id + "/assets"),
      api("/labs/" + state.lab.id + "/requests"),
      api("/labs/" + state.lab.id + "/documents"),
    ]);
    if (state.token !== ownerToken || state.lab?.id !== labId) return;
    [state.assets, state.requests, state.documents] = results;
  } else {
    state.assets = [];
    state.requests = [];
    state.documents = [];
  }
  await render();
}
function navItem(page, label, symbol) {
  const number = {
    overview: "01",
    inventory: "02",
    requests: "03",
    evidence: "04",
    updates: "05",
    insights: "06",
    onboarding: "07",
    members: "08",
  }[page];
  return `<button class="nav-item ${state.page === page ? "active" : ""}" data-page="${page}" ${state.page === page ? 'aria-current="page"' : ""}><span class="nav-number">${number}</span>${icon(symbol)}<span>${label}</span>${page === "requests" && state.requests.some((r) => r.status === "proposed") ? '<span class="nav-dot" aria-label="Requests awaiting review"></span>' : ""}</button>`;
}
async function render() {
  app.innerHTML =
    "<div class='shell'><aside class='sidebar' id='sidebar' aria-label='Workspace navigation'><div class='brand'><span class='brandmark'>L/</span>LabOps <small>DESK</small></div><div class='sidebar-label'>Workspace</div>" +
    navItem("overview", "Equipment desk", "grid") +
    navItem("inventory", "Equipment", "box") +
    navItem("requests", "Requests", "list") +
    navItem("evidence", "Evidence library", "book") +
    navItem("updates", "Updates", "clock") +
    (manager() ? navItem("insights", "Insights", "chart") : "") +
    (state.user.is_admin
      ? "<div class='sidebar-label'>Administration</div>" +
        navItem("onboarding", "Add a lab", "plus") +
        navItem("members", "Members", "list")
      : "") +
    "<div class='sidebar-bottom'><div class='lab-tip'><strong>Check. Approve. Hand over.</strong>Guidance stays with the request. Equipment stays accounted for.</div><div class='profile'><div class='avatar'>" +
    e(initials(state.user.name)) +
    "</div><div><strong>" +
    e(state.user.name) +
    "</strong><small>" +
    e(manager() ? "Lab manager" : "Student member") +
    "</small></div><button class='logout' data-action='logout' aria-label='Sign out'>" +
    icon("exit") +
    "</button></div></div></aside><main class='main'><header class='topbar'><div class='topbar-left'><button class='mobile-menu' data-action='menu' aria-label='Open navigation' aria-controls='sidebar' aria-expanded='false'>" +
    icon("menu") +
    "</button><span class='lab-icon'>" +
    icon("box") +
    "</span><label class='sr-only' for='lab-selector'>Current lab</label><select class='lab-select' id='lab-selector'>" +
    state.labs
      .map(
        (l) =>
          "<option value='" +
          e(l.id) +
          "' " +
          (l.id === state.lab?.id ? "selected" : "") +
          ">" +
          e(l.name) +
          "</option>",
      )
      .join("") +
    "</select></div><div class='topbar-right'><span class='topbar-note'>SHARED EQUIPMENT / LABOPS</span><span class='mode-label " +
    (state.health.mode !== "offline" ? "live-label" : "") +
    "'>" +
    (state.health.mode === "offline"
      ? "OFFLINE DEMO"
      : state.health.mode === "groq"
        ? "GROQ LIVE"
        : "GEMINI LIVE") +
    "</span><div class='avatar'>" +
    e(initials(state.user.name)) +
    "</div></div></header><div class='content' id='content'></div></main></div>";
  const selector = document.querySelector("#lab-selector");
  selector.onchange = async () => {
    state.lab = state.labs.find((l) => l.id === selector.value);
    localStorage.setItem("labops-lab", state.lab.id);
    state.filter = "all";
    if (state.page === "insights" && !manager()) state.page = "overview";
    await refresh();
  };
  const content = document.querySelector("#content");
  if (!state.lab && state.page !== "onboarding") {
    content.innerHTML =
      "<div class='empty'><h1>Your workspace starts here</h1><p>Add a lab with its configuration, inventory, and guidance.</p>" +
      (state.user.is_admin
        ? "<button class='primary' data-page='onboarding'>Add your first lab</button>"
        : "<p>Ask your administrator for lab membership.</p>") +
      "</div>";
    return;
  }
  if (state.page === "overview") content.innerHTML = overview();
  if (state.page === "inventory") content.innerHTML = inventory();
  if (state.page === "requests") content.innerHTML = requests();
  if (state.page === "evidence") content.innerHTML = evidence();
  if (state.page === "onboarding") {
    content.innerHTML = onboarding();
    bindOnboarding();
  }
  if (state.page === "members") {
    content.innerHTML = "<div class='empty'>Loading members…</div>";
    await membersPage(content);
  }
  if (state.page === "insights") {
    content.innerHTML = "<div class='empty'>Loading workspace insights…</div>";
    await insights(content);
  }
  if (state.page === "updates") {
    content.innerHTML = heading("Loan updates", "Recent activity for this workspace.", false);
    try {
      const updates = await api("/labs/" + state.lab.id + "/updates");
      content.insertAdjacentHTML("beforeend", "<div class='panel'>" + (updates.map((item) =>
        `<div class='request-row'><button class='request-link' data-request='${e(item.request_id)}'><strong>${e(item.title)}</strong><small>${e(date(item.created_at))}</small></button></div>`).join("") ||
        "<div class='empty'>No updates yet.</div>") + "</div>");
    } catch (error) {
      content.insertAdjacentHTML("beforeend", "<p class='error-message'>" + e(error.message) + "</p>");
    }
  }
  const search = document.querySelector("#inventory-search");
  if (search)
    search.oninput = () => {
      document.querySelector("#inventory-cards").innerHTML = inventoryCards(
        search.value,
      );
    };
  const upload = document.querySelector("#upload-evidence");
  if (upload)
    upload.onchange = async () => {
      if (!upload.files[0]) return;
      const body = new FormData();
      body.append("file", upload.files[0]);
      try {
        const result = await api("/labs/" + state.lab.id + "/documents", {
          method: "POST",
          body,
        });
        toast(result.pending_review ? "Scan processed. Review the text against the original before publishing." :
          "Guidance updated. Existing proposals need a fresh check.");
        await refresh();
      } catch (error) {
        toast(error.message);
      }
    };
}
function heading(title, subtitle, action = true) {
  return (
    "<div class='heading-row'><div><div class='eyebrow'>" +
    e(state.lab?.name || "YOUR WORKSPACE") +
    "</div><h1>" +
    title +
    "</h1><p class='subtitle'>" +
    subtitle +
    "</p></div>" +
    (action
      ? "<button class='primary' data-action='new-request'>" +
        icon("plus") +
        "Request equipment <span aria-hidden='true'>↗</span></button>"
      : "") +
    "</div>"
  );
}
function stat(title, value, foot, symbol, color = "") {
  return (
    "<div class='stat'><div><div class='stat-title'>" +
    title +
    "</div><div class='stat-value'>" +
    value +
    "</div><div class='stat-foot'>" +
    foot +
    "</div></div><div class='stat-icon " +
    color +
    "'>" +
    icon(symbol) +
    "</div></div>"
  );
}
function overview() {
  const ready = state.assets.filter((a) => a.status === "available").length;
  const pending = state.requests.filter((r) => r.status === "proposed").length;
  const active = state.requests.filter((r) =>
    ["approved", "collected"].includes(r.status),
  ).length;
  const queue = [...state.requests].sort(
    (a, b) => Number(b.status === "proposed") - Number(a.status === "proposed"),
  );
  return (
    heading(
      "Equipment desk",
      manager()
        ? "The review queue, the register, and the next handover."
        : "Find your equipment. Get it checked. Make something.",
    ) +
    `<div class="stats">${stat("Ready units", ready, "of " + state.assets.length + " in the register", "box")}${stat("Awaiting review", pending, "Proposals to be reviewed", "clock")}${stat("Active loans", active, "Approved or collected", "list")}${stat("Source documents", state.documents.filter((d) => !d.pending_review).length, "Policies & manuals", "book")}</div>
    <div class="desk-grid"><section class="panel queue-panel"><div class="panel-head"><div><div class="section-index">01 / REQUESTS</div><h2>${manager() ? "At the review desk" : "Your request queue"} <span class="subtle-count">${pending} awaiting review</span></h2></div><button class="text-button" data-page="requests">All requests ↗</button></div>${requestRows(queue.slice(0, 4))}</section>
    <aside class="desk-note" aria-label="Borrowing guidance"><div class="section-index">BEFORE THE HANDOVER</div><h2>A request with<br>the details checked.</h2><p>Tell us the event, the dates, and the conditions. We’ll check the lab guidance and prepare a proposal for review.</p><div class="desk-route"><span>Request</span><span>Evidence</span><span>Review</span></div><button class="text-button" data-page="evidence">Open lab guidance ↗</button><div class="desk-note-footer">${e(state.lab.name)}<br><span>${e(state.lab.config.description)}</span></div></aside></div>
    <section class="panel register-panel"><div class="panel-head"><div><div class="section-index">02 / EQUIPMENT REGISTER</div><h2>On the shelves</h2></div><button class="text-button" data-page="inventory">Full register ↗</button></div><div class="register-head" aria-hidden="true"><span>Equipment / model</span><span>Unit ID</span><span>Condition</span><span>Next step</span></div>${equipmentRows(state.assets.slice(0, 5), false)}</section>
    <p class="footnote">${state.health.demo ? "DEMO WORKSPACE · Synthetic inventory, policies, and manuals." : "LABOPS · Shared equipment register."} ${state.health.mode === "offline" ? "Offline baseline. No live model calls." : (state.health.mode === "groq" ? "Groq" : "Gemini") + " planning · Manager approval required before reservation."}</p>`
  );
}
function requestRows(rows) {
  if (!rows.length)
    return (
      "<div class='empty'>" +
      icon("list") +
      "The desk is clear.<br>Request equipment to start your first borrowing plan.</div>"
    );
  return rows
    .map(
      (r) =>
        "<div class='request-row'><div class='request-symbol'>" +
        icon("box") +
        "</div><button class='request-info request-open' data-request='" +
        e(r.id) +
        "'><strong>" +
        e(r.payload.message) +
        "</strong><small>" +
        e(date(r.payload.starts_at)) +
        " · " +
        e(manager() ? r.user_name : "You") +
        "</small></button>" +
        status(r.status) +
        "</div>",
    )
    .join("");
}
function requests() {
  return (
    heading(
      manager() ? "Review queue" : "Your borrowing requests",
      manager()
        ? "Review evidence, approve equipment, and manage active loans."
        : "Track proposals, approvals, and your equipment loans.",
    ) +
    "<div class='filter-row'>" +
    [
      "all",
      "proposed",
      "needs_clarification",
      "approved",
      "collected",
      "returned",
    ]
      .map(
        (s) =>
          "<button class='filter " +
          (state.filter === s ? "active" : "") +
          "' data-request-filter='" +
          s +
          "'>" +
          (s === "all"
            ? "All requests"
            : s === "proposed"
              ? "Awaiting review"
              : human(s)) +
          "</button>",
      )
      .join("") +
    "</div><div class='panel'>" +
    requestRows(
      state.requests.filter(
        (r) => state.filter === "all" || r.status === state.filter,
      ),
    ) +
    "</div>"
  );
}
function equipmentRows(rows, controls = true) {
  if (!rows.length)
    return '<div class="empty">No equipment matches this filter.</div>';
  return rows
    .map(
      (a) =>
        `<article class="equipment-row"><div class="equipment-identity"><span class="equipment-symbol">${icon(categoryIcon(a.category))}</span><div><h3>${e(a.name)}</h3><small>${e(a.model)} · ${e(human(a.category))}</small></div></div><code class="unit-id">${e(a.unit_id)}</code><div class="equipment-condition">${status(a.status)}</div><div class="equipment-actions"><button class="text-button" data-borrow-category="${e(a.category)}" ${a.status !== "available" ? "disabled" : ""}>Request ↗</button>${controls && manager() ? `<button class="maintenance-button" data-asset-status="${e(a.id)}" data-next-status="${a.status === "available" ? "under_maintenance" : "available"}">${a.status === "available" ? "Set maintenance" : "Mark available"}</button>` : ""}</div></article>`,
    )
    .join("");
}
function inventoryCards(query = "") {
  const rows = state.assets.filter(
    (a) =>
      (state.filter === "all" || a.category === state.filter) &&
      (a.name + " " + a.model + " " + a.unit_id)
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  return equipmentRows(rows);
}
function inventory() {
  return (
    heading(
      "The equipment register",
      "One row per physical unit. Availability for your dates is checked with your request.",
    ) +
    "<div class='filter-row'>" +
    ["all", ...state.lab.config.categories]
      .map(
        (c) =>
          "<button class='filter " +
          (state.filter === c ? "active" : "") +
          "' data-inventory-filter='" +
          e(c) +
          "'>" +
          (c === "all" ? "All equipment" : e(human(c))) +
          "</button>",
      )
      .join("") +
    "<label class='sr-only' for='inventory-search'>Search equipment</label><input class='search-input' id='inventory-search' placeholder='Search equipment or unit ID'></div><div class='panel equipment-register'><div class='register-head' aria-hidden='true'><span>Equipment / model</span><span>Unit ID</span><span>Condition</span><span>Next step</span></div><div id='inventory-cards'>" +
    inventoryCards() +
    "</div></div>"
  );
}
function evidence() {
  return (
    heading(
      "The guidance shelf",
      "Current policies and manuals used to check equipment proposals.",
      false,
    ) +
    "<div class='documents'>" +
    state.documents
      .map(
        (d) =>
          "<article class='document'><div class='doc-icon'>" +
          icon("file") +
          "</div><h3>" +
          e(d.name) +
          "</h3><div class='doc-meta'>Version " +
          d.version +
          " · " +
          e(human(d.kind)) +
          " · " +
          d.constraints +
          " explicit constraints" +
          (d.pending_review ? " · Awaiting OCR review (pages " + d.ocr_pages.join(", ") + ")" : "") +
          "</div><details><summary>" + (d.pending_review ? "Review recognized text" : "Read source document") + "</summary><pre>" +
          e(d.content) +
          "</pre></details>" +
          (d.has_original ? `<button class='text-button' data-original='${e(d.id)}'>Download original</button>` : "") +
          (d.pending_review ? `<button class='secondary' data-activate-source='${e(d.id)}'>Publish reviewed scan</button>` : "") +
          "</article>",
      )
      .join("") +
    "</div>" +
    (manager()
      ? "<div class='upload-inline'><label class='secondary' for='upload-evidence'>" +
        icon("upload") +
        "Add or update guidance</label><input class='sr-only' id='upload-evidence' type='file' accept='.pdf,.md,.txt'><span class='muted'>PDF, Markdown, or text. Scans require review before publication.</span></div>"
      : "") +
    "<p class='footnote'>Proposals retain source versions. Updating guidance requires pending proposals to be checked again.</p>"
  );
}
async function insights(target) {
  try {
    const data = await api("/labs/" + state.lab.id + "/insights");
    target.innerHTML =
      heading(
        "Planning & run history",
        "Inspect actual workflow timings, model usage, and investigation steps.",
        false,
      ) +
      (data.mode === "offline"
        ? "<div class='mode-notice'>Offline baseline. These are measured application timings; no live model calls were made. Token usage, generation throughput, and model cost are not available.</div>"
        : "") +
      "<div class='insight-grid'>" +
      stat(
        "Measured plans",
        data.workflow_count,
        "Recent workflow runs",
        "list",
      ) +
      stat(
        "p95 planning time",
        data.p95_ms === null ? "—" : Math.round(data.p95_ms) + " ms",
        "Wall-clock workflow latency",
        "clock",
      ) +
      stat(
        "Known model cost",
        data.estimated_model_cost_usd === null
          ? "—"
          : "$" + data.estimated_model_cost_usd.toFixed(5),
        data.priced_model_calls +
          " of " +
          data.model_calls +
          " calls priced · USD estimate",
        "chart",
      ) +
      "</div><div class='panel'><div class='panel-head'><div><h2>Workflow traces</h2><p>" +
      data.input_tokens +
      " input tokens · " +
      data.output_tokens +
      " output tokens · " +
      e(data.routing) +
      " model routing</p></div></div>" +
      (data.spans.length
        ? "<table class='trace-table'><thead><tr><th>Operation</th><th>Duration</th><th>Trace</th><th>Details</th></tr></thead><tbody>" +
          data.spans
            .slice(0, 60)
            .map(
              (s) =>
                "<tr><td><code>" +
                e(s.name) +
                "</code></td><td>" +
                s.duration_ms.toFixed(1) +
                " ms</td><td>" +
                e(s.trace_id.slice(0, 8)) +
                "</td><td><details><summary>Inspect</summary><pre>" +
                e(JSON.stringify(s.attributes, null, 2)) +
                "</pre></details></td></tr>",
            )
            .join("") +
          "</tbody></table>"
        : "<div class='empty'>Plan a request to collect your first trace.</div>") +
      "</div>";
  } catch (error) {
    target.innerHTML =
      "<div class='error-message'>" + e(error.message) + "</div>";
  }
}
function onboarding() {
  return (
    heading(
      "Set up another desk",
      "Upload a configuration, individual inventory units, and source guidance.",
      false,
    ) +
    "<div class='onboard-grid'><div class='panel'><div class='panel-head'><div><h2>Onboard a lab</h2><p>Uses the existing borrowing workflow and supported rule schema.</p></div></div><form id='onboard-form' class='onboard-form'><div class='form-field'><label for='config-file'>Lab configuration</label><input id='config-file' type='file' name='config_yaml' accept='.yaml,.yml' required><small>Unique lab ID, categories, approval rules, and borrowing limits.</small></div><div class='form-field'><label for='inventory-file'>Inventory CSV</label><input id='inventory-file' type='file' name='inventory_csv' accept='.csv' required><small>One row per physical unit, with status and capability metadata.</small></div><div class='form-field'><label for='document-files'>Policies and equipment manuals</label><input id='document-files' type='file' name='documents' multiple accept='.pdf,.md,.txt' required><small>Searchable PDFs and scans are supported. Review scans before publishing.</small></div><div id='onboard-message'></div><button class='primary' type='submit'>" +
    icon("plus") +
    "Create lab workspace</button></form></div><aside><div class='panel'><div class='panel-head'><div><h2>Start from a working example</h2><p>Change the lab ID before uploading.</p></div></div><div class='template-list'>" +
    ["lab.yaml", "inventory.csv", "policy.md", "manual-sensor.md"]
      .map(
        (f) =>
          "<a href='/api/templates/robotics/" +
          f +
          "' download>" +
          e(f) +
          "<span>Robotics template</span></a>",
      )
      .join("") +
    "</div><div class='context-band'>Configuration supports existing capabilities. New approval integrations or equipment-specific tools require application changes.</div></div></aside></div>"
  );
}
async function membersPage(target) {
  try {
    const members = await api("/admin/members");
    target.innerHTML =
      heading(
        "The people behind the projects.",
        "Create an account or assign an existing member to a lab.",
        false,
      ) +
      "<div class='onboard-grid'><div class='panel'><div class='panel-head'><h2>Workspace members</h2></div><table class='trace-table'><thead><tr><th>Member</th><th>Lab</th><th>Role</th></tr></thead><tbody>" +
      members
        .map(
          (m) =>
            "<tr><td>" +
            e(m.name) +
            "<br><small class='muted'>" +
            e(m.email) +
            "</small></td><td>" +
            e(m.lab) +
            "</td><td>" +
            e(human(m.role)) +
            "</td></tr>",
        )
        .join("") +
      "</tbody></table></div><div class='panel'><div class='panel-head'><h2>Add lab membership</h2></div><form class='onboard-form' id='member-form'><div class='form-field'><label for='member-name'>Full name</label><input id='member-name' name='name' required minlength='2'></div><div class='form-field'><label for='member-email'>Email</label><input id='member-email' type='email' name='email' required></div><div class='form-field'><label for='member-password'>Password for a new account</label><input id='member-password' type='password' name='password' minlength='14' autocomplete='new-password'><small>Leave blank for an existing account. New accounts require at least 14 characters.</small></div><div class='form-field'><label for='member-lab'>Lab</label><select id='member-lab' name='lab_id'>" +
      state.labs
        .map(
          (l) => "<option value='" + e(l.id) + "'>" + e(l.name) + "</option>",
        )
        .join("") +
      "</select></div><div class='form-field'><label for='member-role'>Role</label><select id='member-role' name='role'><option value='student'>Student</option><option value='manager'>Manager</option></select></div><div id='member-error'></div><button class='primary' type='submit'>Save membership</button></form></div></div>";
    document.querySelector("#member-form").onsubmit = async (event) => {
      event.preventDefault();
      const form = event.target;
      const button = form.querySelector("button[type=submit]");
      button.disabled = true;
      try {
        await api("/admin/members", {
          method: "POST",
          body: JSON.stringify(Object.fromEntries(new FormData(form))),
        });
        toast("Membership saved.");
        await membersPage(target);
      } catch (error) {
        document.querySelector("#member-error").innerHTML =
          "<div class='error-message'>" + e(error.message) + "</div>";
        button.disabled = false;
      }
    };
  } catch (error) {
    target.innerHTML =
      "<div class='error-message'>" + e(error.message) + "</div>";
  }
}
function bindOnboarding() {
  document.querySelector("#onboard-form").onsubmit = async (event) => {
    event.preventDefault();
    const button = event.target.querySelector("button[type=submit]");
    button.disabled = true;
    try {
      const result = await api("/admin/labs", {
        method: "POST",
        body: new FormData(event.target),
      });
      toast(result.name + " is ready: " + result.units + " units imported." +
        (result.pending_review ? " Review scanned sources on the guidance shelf." : ""));
      state.labs = await api("/labs");
      state.lab = state.labs.find((l) => l.id === result.id);
      state.page = "overview";
      await refresh();
    } catch (error) {
      document.querySelector("#onboard-message").innerHTML =
        "<div class='error-message'>" + e(error.message) + "</div>";
      button.disabled = false;
    }
  };
}
function requestForm(category = null, existing = null) {
  state.editing = existing;
  state.activeSubmission = null;
  dialog.classList.remove("with-activity");
  const payload = existing?.payload || {};
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  tomorrow.setHours(10, 0, 0, 0);
  const start = payload.starts_at || tomorrow;
  const end = payload.ends_at || new Date(new Date(start).getTime() + 7200000);
  const selected = payload.items?.[0]?.category || category || "";
  const options = (values, current) =>
    values
      .map(
        ([value, label]) =>
          "<option value='" +
          value +
          "' " +
          (value === current ? "selected" : "") +
          ">" +
          label +
          "</option>",
      )
      .join("");
  dialog.innerHTML =
    "<div class='dialog-header'><div><h2 id='request-title'>" +
    (existing ? "Update your request" : "Request equipment") +
    "</h2><p>We’ll check the equipment and relevant guidance.</p></div><button class='close' data-close='request-dialog' aria-label='Close request form'>×</button></div><form class='dialog-body' id='borrow-form'><div class='request-inputs'><div class='form-field'><label for='event-message'>Describe your event or project</label><textarea id='event-message' name='message' required placeholder='Two microphones for our outdoor club performance…'>" +
    e(payload.message || "") +
    "</textarea></div><div class='form-row'><div class='form-field'><label for='equipment-category'>Equipment</label><select id='equipment-category' name='category'><option value=''>Detect from my description</option>" +
    state.lab.config.categories
      .map(
        (c) =>
          "<option value='" +
          e(c) +
          "' " +
          (c === selected ? "selected" : "") +
          ">" +
          e(human(c)) +
          "</option>",
      )
      .join("") +
    "</select></div><div class='form-field'><label for='quantity'>Quantity</label><input id='quantity' name='quantity' type='number' min='1' max='10' value='" +
    (payload.items?.[0]?.quantity || 2) +
    "'></div></div><div class='form-row'><div class='form-field'><label for='starts-at'>Borrow from</label><input id='starts-at' name='starts_at' type='datetime-local' value='" +
    localInput(start) +
    "' required></div><div class='form-field'><label for='ends-at'>Return by</label><input id='ends-at' name='ends_at' type='datetime-local' value='" +
    localInput(end) +
    "' required></div></div><div class='form-row'><div class='form-field'><label for='environment'>Event location</label><select id='environment' name='environment'>" +
    options(
      [
        ["unknown", "Not decided"],
        ["indoor", "Indoors"],
        ["outdoor", "Outdoors"],
      ],
      payload.environment || "unknown",
    ) +
    "</select></div><div class='form-field'><label for='weather'>Outdoor conditions</label><select id='weather' name='weather'>" +
    options(
      [
        ["unknown", "Not confirmed"],
        ["dry_sheltered", "Dry and sheltered"],
        ["wet", "Exposed to rain / wet"],
      ],
      payload.weather || "unknown",
    ) +
    "</select></div></div><div class='form-field'><label for='phantom'>48 V phantom-power input</label><select id='phantom' name='phantom_power'>" +
    options(
      [
        ["unknown", "Not sure"],
        ["available", "Available and compatible"],
        ["unavailable", "Unavailable"],
      ],
      payload.phantom_power || "unknown",
    ) +
    "</select><small>Some microphones require a compatible powered input. The source manual is checked.</small></div><label class='check-field'><input type='checkbox' name='faculty' " +
    (payload.faculty_approved ? "checked" : "") +
    "><span>I have faculty approval if this loan runs overnight. The lab manager will review it.</span></label>" +
    (Object.keys(state.lab.config.training_required).length
      ? "<label class='check-field'><input type='checkbox' name='training' " +
        (payload.training?.length ? "checked" : "") +
        "><span>I have completed " +
        e(Object.values(state.lab.config.training_required).join(", ")) +
        " training. The manager will verify this.</span></label>"
      : "") +
    "</div><div id='plan-progress'></div><div id='plan-error'></div><div class='form-actions'><button type='button' class='secondary' data-close='request-dialog'>Cancel</button><button class='primary' type='submit'>" +
    icon("shield") +
    "Check and prepare request</button></div></form>";
  dialog.showModal();
  document.querySelector("#borrow-form").onsubmit = submitPlan;
}
async function submitPlan(event) {
  event.preventDefault();
  const form = event.target;
  const data = new FormData(form);
  const payload = {
    message: data.get("message"),
    starts_at: new Date(data.get("starts_at")).toISOString(),
    ends_at: new Date(data.get("ends_at")).toISOString(),
    items: data.get("category")
      ? [
          {
            category: data.get("category"),
            quantity: Number(data.get("quantity")),
          },
        ]
      : [],
    environment: data.get("environment"),
    weather: data.get("weather"),
    phantom_power: data.get("phantom_power"),
    faculty_approved: data.has("faculty"),
    training: data.has("training")
      ? Object.values(state.lab.config.training_required)
      : [],
  };

  const button = form.querySelector("button[type=submit]");
  const cancel = form.querySelector("[data-close]");
  const inputs = form.querySelector(".request-inputs");
  const progress = form.querySelector("#plan-progress");
  const originalLabel = button.innerHTML;
  const ownerToken = state.token,
    labId = state.lab.id;
  const submission = crypto.randomUUID();
  state.activeSubmission = submission;
  let requestId = form.dataset.requestId || state.editing?.id;
  button.disabled = true;
  cancel.textContent = "Close · check continues";
  for (const field of inputs.querySelectorAll("input,select,textarea"))
    field.disabled = true;
  inputs.hidden = true;
  form.querySelector(".request-run-summary")?.remove();
  const summary = document.createElement("div");
  summary.className = "request-run-summary";
  for (const [tag, text] of [
    ["div", "YOUR REQUEST"],
    ["h3", payload.message],
    ["p", date(payload.starts_at) + " — " + date(payload.ends_at)],
    ["p", human(payload.environment) + " · " + human(payload.weather)],
    ["p", "Phantom power: " + human(payload.phantom_power)],
  ]) {
    const row = document.createElement(tag);
    row.textContent = text;
    if (tag === "div") row.className = "eyebrow";
    summary.append(row);
  }
  inputs.after(summary);
  form.classList.add("checking-layout");
  dialog.classList.add("with-activity");
  form.querySelector("#plan-error").textContent = "";
  const activity = LabOpsActivity.createPanel(progress, {
    mode: state.health.mode,
  });
  activity.panel.scrollIntoView({ block: "nearest" });
  const serialized = JSON.stringify(payload);
  if (form.dataset.lastPayload !== serialized) {
    form.dataset.key = crypto.randomUUID();
    form.dataset.lastPayload = serialized;
  }
  try {
    const path =
      "/api/labs/" +
      labId +
      "/requests" +
      (requestId ? "/" + requestId : "") +
      "/stream";
    const result = await LabOpsActivity.submit(
      path,
      {
        method: requestId ? "PUT" : "POST",
        body: serialized,
        headers: {
          Authorization: "Bearer " + ownerToken,
          "Content-Type": "application/json",
          "Idempotency-Key": form.dataset.key,
        },
      },
      (event, attempt) => {
        if (event.type === "run.started") {
          requestId = event.data.request_id;
          form.dataset.requestId = requestId;
        }
        activity.receive(event, attempt);
      },
      { rejoin: (id) => analysisEvents(labId, id), onReconnect: activity.reconnecting },
    );
    activity.finish(result.status);
    if (state.token !== ownerToken || state.lab?.id !== labId) return;
    const showResult =
      state.activeSubmission === submission && dialog.open && form.isConnected;
    if (showResult) dialog.close();
    await refresh();
    if (
      showResult &&
      state.activeSubmission === submission &&
      state.token === ownerToken &&
      state.lab?.id === labId &&
      !dialog.open
    )
      openDetail(result, true);
    else toast("Your check finished. Open Requests to review it.");
  } catch (error) {
    activity.finish(
      error.interrupted ? "interrupted" : "failed",
      error.message,
    );
    if (state.token !== ownerToken || !form.isConnected) return;
    if (error.httpStatus === 401) {
      dialog.close();
      state.token = null;
      state.user = null;
      localStorage.removeItem("labops-token");
      renderLogin();
      return;
    }
    const errorBox = form.querySelector("#plan-error");
    const message = document.createElement("div");
    message.className = "error-message";
    message.textContent = error.message;
    errorBox.replaceChildren(message);
    cancel.textContent = "Close";
    if (error.interrupted) {
      button.textContent = "Status unknown";
      const open = document.createElement("button");
      open.type = "button";
      open.className = "secondary";
      open.textContent = "Open Requests";
      open.onclick = async () => {
        dialog.close();
        state.activeSubmission = null;
        state.page = "requests";
        await refresh();
      };
      errorBox.append(open);
    } else {
      if (error.terminal) delete form.dataset.lastPayload;
      inputs.hidden = false;
      summary.remove();
      for (const field of inputs.querySelectorAll("input,select,textarea"))
        field.disabled = false;
      button.innerHTML = originalLabel;
      button.disabled = false;
    }
  }
}

function citation(c) {
  return (
    "<div class='citation'>“" +
    e(c.quote) +
    "”<small>" +
    e(c.source) +
    " · version " +
    e(c.version) +
    " · page " +
    e(c.page) +
    "</small></div>"
  );
}
function analysisEvents(labId, jobId) {
  return "/api/labs/" + encodeURIComponent(labId) + "/analysis/" + encodeURIComponent(jobId) + "/events";
}

async function rejoinCheck(request) {
  const labId = state.lab.id;
  const token = state.token;
  const holder = detail.querySelector("[data-activity-history]");
  const activity = LabOpsActivity.createPanel(holder, { mode: state.health.mode });
  activity.panel.scrollIntoView({ block: "nearest" });
  try {
    const result = await LabOpsActivity.submit(analysisEvents(labId, request.active_check_id),
      { headers: { Authorization: "Bearer " + token } }, activity.receive,
      { rejoin: (id) => analysisEvents(labId, id), onReconnect: activity.reconnecting, jobId: request.active_check_id });
    if (!holder.isConnected || !detail.open || state.token !== token || state.lab?.id !== labId) return;
    await refresh();
    if (holder.isConnected && detail.open) openDetail(result, true);
  } catch (error) {
    activity.finish(error.interrupted ? "interrupted" : "failed", error.message);
  }
}

function openDetail(request, showActivity = false) {
  const plan = request.plan || {};
  detail.innerHTML =
    "<div class='dialog-header'><div><h2 id='detail-title'>Request details</h2><p>" +
    e(request.id.slice(0, 8)) +
    " · " +
    e(request.user_name || "You") +
    "</p></div><button class='close' data-close='detail-dialog' aria-label='Close request details'>×</button></div><div class='dialog-body'><div class='heading-row'><h3>" +
    e(request.payload.message) +
    "</h3>" +
    status(request.status) +
    "</div><div class='request-detail-meta'>" +
    e(date(request.payload.starts_at)) +
    " — " +
    e(date(request.payload.ends_at)) +
    "<br>" +
    e(human(plan.payload?.environment || request.payload.environment)) +
    " · " +
    e(state.lab.name) +
    "</div><div class='plan-summary'>" +
    e(
      (request.active_check_id ? "A check is in progress. Follow it here." : plan.summary) ||
        "Analysis has not completed. Update the request to retry.",
    ) +
    "</div>" +
    (plan.issues?.length
      ? "<ul class='issue-list'>" +
        plan.issues.map((i) => "<li>" + e(i.message) + "</li>").join("") +
        "</ul>"
      : "") +
    "<div class='mini-heading'>Proposed equipment</div>" +
    (plan.selected_assets
      ?.map(
        (a) =>
          "<div class='selected-unit'>" +
          icon(categoryIcon(a.category)) +
          "<div>" +
          e(a.name) +
          "<small>" +
          e(a.model) +
          " · " +
          e(a.unit_id) +
          "</small></div></div>",
      )
      .join("") || "<p class='muted'>No allocation is ready yet.</p>") +
    (plan.history?.length
      ? "<div class='verification-history'><strong>Proposal improved after verification</strong>" +
        plan.history
          .map(
            (h) =>
              "<p>" +
              h.reasons.map(e).join("<br>") +
              "</p>" +
              h.citations.map(citation).join(""),
          )
          .join("") +
        "</div>"
      : "") +
    "<div class='mini-heading'>Supporting evidence</div>" +
    (plan.citations?.map(citation).join("") ||
      plan.evidence?.slice(0, 2).map(citation).join("") ||
      "<p class='muted'>No supporting passages available.</p>") +
    "<div data-activity-history></div><div id='decision-error'></div><div class='form-actions'>" +
    (["approved", "collected"].includes(request.status)
      ? `<button class='secondary' data-loan-calendar='${e(request.id)}'>Download calendar event</button>` : "") +
    (!request.active_check_id && request.user_id === state.user.id &&
    ["proposed", "blocked", "needs_clarification", "analysis_failed", "analyzing"].includes(
      request.status,
    )
      ? "<button class='secondary' data-edit='" +
        e(request.id) +
        "'>Update and recheck</button>"
      : "") +
    (manager() && request.status === "proposed"
      ? "<button class='danger' data-decision='reject' data-id='" +
        e(request.id) +
        "'>Reject request</button><button class='primary' data-decision='approve' data-id='" +
        e(request.id) +
        "'>Approve reservation</button>"
      : "") +
    (manager() && request.status === "approved"
      ? "<button class='primary' data-transition='collect' data-id='" +
        e(request.id) +
        "'>Record collection</button>"
      : "") +
    (manager() && request.status === "collected"
      ? "<button class='primary' data-transition='return' data-id='" +
        e(request.id) +
        "'>Record return</button>"
      : "") +
    "</div><p class='footnote'>" +
    (plan.mode === "offline" ? "Offline verification baseline · " : "") +
    "A proposal holds no equipment until an authorized manager approves it.</p></div>";

  const holder = detail.querySelector("[data-activity-history]");
  const histories = [];
  if (plan.activity?.length)
    histories.push({
      events: plan.activity,
      failed: request.status === "analysis_failed",
      label: "Agent activity history",
    });
  if (plan.last_attempt?.activity?.length)
    histories.push({
      events: plan.last_attempt.activity,
      failed: true,
      label: "Latest check · failed attempt",
    });
  for (const run of histories) {
    const disclosure = document.createElement("details");
    disclosure.className = "activity-history";
    disclosure.open = showActivity;
    const title = document.createElement("summary");
    title.textContent = run.label;
    const target = document.createElement("div");
    disclosure.append(title, target);
    holder.append(disclosure);
    LabOpsActivity.history(target, run.events, {
      mode: plan.mode,
      failed: run.failed,
    });
  }
  if (!detail.open) detail.showModal();
  if (request.active_check_id) void rejoinCheck(request);
}
document.addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.close) {
    if (button.dataset.close === "request-dialog")
      state.activeSubmission = null;
    document.getElementById(button.dataset.close).close();
    return;
  }
  if (button.dataset.page) {
    state.page = button.dataset.page;
    state.filter = "all";
    await refresh();
    return;
  }
  if (button.dataset.requestFilter) {
    state.filter = button.dataset.requestFilter;
    await render();
    return;
  }
  if (button.dataset.inventoryFilter) {
    state.filter = button.dataset.inventoryFilter;
    await render();
    return;
  }
  if (button.dataset.borrowCategory) {
    requestForm(button.dataset.borrowCategory);
    return;
  }
  if (button.dataset.request) {
    const request = state.requests.find((r) => r.id === button.dataset.request);
    if (request) openDetail(request);
    return;
  }
  if (button.dataset.loanCalendar) {
    try {
      await downloadFile("/api/labs/" + state.lab.id + "/requests/" + encodeURIComponent(button.dataset.loanCalendar) + "/calendar", "labops-loan.ics");
    } catch (error) {
      toast(error.message);
    }
    return;
  }
  if (button.dataset.original || button.dataset.activateSource) {
    const source = state.documents.find((d) => d.id === (button.dataset.original || button.dataset.activateSource));
    if (!source) return;
    const path = "/labs/" + state.lab.id + "/documents/" + encodeURIComponent(source.id);
    if (button.dataset.activateSource && !window.confirm("Have you compared the recognized text with the original, including model names and restrictions? Publishing makes this the active source.")) return;
    button.disabled = true;
    try {
      if (button.dataset.original) {
        await downloadFile("/api" + path + "/original", source.name);
      } else {
        await api(path + "/activate", { method: "POST" });
        toast("Reviewed scan published.");
        await refresh();
      }
    } catch (error) {
      toast(error.message);
    } finally {
      button.disabled = false;
    }
    return;
  }
  if (button.dataset.assetStatus) {
    try {
      await api(
        "/labs/" +
          state.lab.id +
          "/assets/" +
          encodeURIComponent(button.dataset.assetStatus),
        {
          method: "PATCH",
          body: JSON.stringify({ status: button.dataset.nextStatus }),
        },
      );
      toast("Equipment status updated.");
      state.labs = await api("/labs");
      state.lab = state.labs.find((l) => l.id === state.lab.id);
      await refresh();
    } catch (error) {
      toast(error.message);
    }
    return;
  }
  if (button.dataset.edit) {
    const request = state.requests.find((r) => r.id === button.dataset.edit);
    detail.close();
    requestForm(null, request);
    return;
  }
  if (button.dataset.decision || button.dataset.transition) {
    button.disabled = true;
    try {
      const endpoint =
        "/labs/" +
        state.lab.id +
        "/requests/" +
        button.dataset.id +
        "/" +
        (button.dataset.decision ? "decision" : button.dataset.transition);
      const options = { method: "POST" };
      if (button.dataset.decision)
        options.body = JSON.stringify({
          decision: button.dataset.decision,
          note: "",
        });
      const result = await api(endpoint, options);
      await refresh();
      openDetail(result);
      toast("Request updated.");
    } catch (error) {
      document.querySelector("#decision-error").innerHTML =
        "<div class='error-message'>" + e(error.message) + "</div>";
      button.disabled = false;
    }
    return;
  }
  if (button.dataset.action === "new-request") requestForm();
  if (button.dataset.action === "logout") {
    state.token = null;
    state.user = null;
    localStorage.removeItem("labops-token");
    renderLogin();
  }
  if (button.dataset.action === "menu") {
    const open = document.querySelector("#sidebar").classList.toggle("open");
    button.setAttribute("aria-expanded", String(open));
    button.setAttribute(
      "aria-label",
      open ? "Close navigation" : "Open navigation",
    );
  }
  if (button.dataset.action === "demo-student")
    await login("aarav@labops.demo", "labops-demo");
  if (button.dataset.action === "demo-manager")
    await login("meera@labops.demo", "labops-demo");
});
async function downloadFile(path, name) {
  const response = await fetch(path, { headers: { Authorization: "Bearer " + state.token } });
  if (!response.ok) throw new Error("This download is unavailable.");
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.download = name;
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
dialog.addEventListener("cancel", () => {
  state.activeSubmission = null;
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && document.querySelector("#sidebar.open")) {
    document.querySelector("#sidebar").classList.remove("open");
    const trigger = document.querySelector(".mobile-menu");
    trigger.setAttribute("aria-expanded", "false");
    trigger.setAttribute("aria-label", "Open navigation");
    trigger.focus();
  }
});
boot().catch((error) => {
  app.innerHTML =
    "<div class='empty'><h1>Workspace unavailable</h1><p>" +
    e(error.message) +
    "</p></div>";
});
