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
  app.innerHTML =
    "<main class='login'><section class='login-story'><div class='brand'><span class='brandmark'>L</span>LabOps</div><div><div class='eyebrow'>MORE MAKING. LESS MANAGING.</div><h1>Your lab.<br>Ready for<br>what’s next.</h1><p>Find the right equipment, check the details, and bring your next idea to life.</p><div class='story-tags'><span>Evidence-backed planning</span><span>Shared equipment</span><span>One workspace</span></div></div><footer>BUILT FOR THE PEOPLE WHO MAKE THINGS HAPPEN.</footer></section><section class='login-form-wrap'><form class='login-form' id='login-form'><h2>Welcome to LabOps</h2><p>Your equipment, requests, and lab guidance in one place.</p><div class='form-field'><label for='email'>Email address</label><input id='email' type='email' name='email' autocomplete='username' required placeholder='you@your-college.edu'></div><div class='form-field'><label for='password'>Password</label><input id='password' type='password' name='password' autocomplete='current-password' required></div><div id='login-error'></div><button class='primary' type='submit'>Sign in to your workspace</button>" +
    (state.health.demo
      ? "<div class='demo-login'><p>EXPLORE THE DEMO WORKSPACE</p><button class='secondary' type='button' data-action='demo-student'>Continue as a student <span>Aarav</span></button><button class='secondary' type='button' data-action='demo-manager'>Continue as a lab manager <span>Meera</span></button><small>Sample inventory and policies · " +
        e(
          state.health.mode === "offline"
            ? "Offline baseline; no live model calls"
            : "Live Gemini mode",
        ) +
        "</small></div>"
      : "") +
    "</form></section></main>";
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
  if (state.lab) {
    const results = await Promise.all([
      api("/labs/" + state.lab.id + "/assets"),
      api("/labs/" + state.lab.id + "/requests"),
      api("/labs/" + state.lab.id + "/documents"),
    ]);
    [state.assets, state.requests, state.documents] = results;
  } else {
    state.assets = [];
    state.requests = [];
    state.documents = [];
  }
  await render();
}
function navItem(page, label, symbol) {
  return (
    "<button class='nav-item " +
    (state.page === page ? "active" : "") +
    "' data-page='" +
    page +
    "'>" +
    icon(symbol) +
    "<span>" +
    label +
    "</span></button>"
  );
}
async function render() {
  app.innerHTML =
    "<div class='shell'><aside class='sidebar' id='sidebar'><div class='brand'><span class='brandmark'>L</span>LabOps <small>WORKSPACE</small></div><div class='sidebar-label'>Workspace</div>" +
    navItem("overview", "Overview", "grid") +
    navItem("inventory", "Equipment", "box") +
    navItem("requests", "Requests", "list") +
    navItem("evidence", "Evidence library", "book") +
    (manager() ? navItem("insights", "Insights", "chart") : "") +
    (state.user.is_admin
      ? "<div class='sidebar-label'>Administration</div>" +
        navItem("onboarding", "Add a lab", "plus") +
        navItem("members", "Members", "list")
      : "") +
    "<div class='sidebar-bottom'><div class='lab-tip'><strong>Good plans start with evidence.</strong>Every proposal checks lab guidance and equipment compatibility.</div><div class='profile'><div class='avatar'>" +
    e(initials(state.user.name)) +
    "</div><div><strong>" +
    e(state.user.name) +
    "</strong><small>" +
    e(manager() ? "Lab manager" : "Student member") +
    "</small></div><button class='logout' data-action='logout' aria-label='Sign out'>" +
    icon("exit") +
    "</button></div></div></aside><main class='main'><header class='topbar'><div class='topbar-left'><button class='mobile-menu' data-action='menu' aria-label='Open navigation'>" +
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
    "</select></div><div class='topbar-right'><span class='topbar-note'>A little less admin. A lot more possibility.</span><span class='mode-label " +
    (state.health.mode === "gemini" ? "live-label" : "") +
    "'>" +
    (state.health.mode === "offline" ? "OFFLINE DEMO" : "GEMINI LIVE") +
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
        await api("/labs/" + state.lab.id + "/documents", {
          method: "POST",
          body,
        });
        toast("Guidance updated. Existing proposals need a fresh check.");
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
        "New request</button>"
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
  const available = state.assets.filter((a) => a.status === "available").length;
  const pending = state.requests.filter((r) => r.status === "proposed").length;
  const active = state.requests.filter((r) =>
    ["approved", "collected"].includes(r.status),
  ).length;
  return (
    heading(
      "Your lab, in sync.",
      "Everything you need to keep good ideas moving.",
    ) +
    "<div class='stats'>" +
    stat(
      "Equipment available",
      available,
      "of " + state.assets.length + " registered units",
      "box",
    ) +
    stat("Awaiting review", pending, "Verified proposals", "clock", "orange") +
    stat("Active loans", active, "Approved or collected", "list", "blue") +
    stat(
      "Evidence sources",
      state.documents.length,
      "Current documents",
      "shield",
    ) +
    "</div><div class='overview-grid'><section><div class='hero-card'><div><div class='eyebrow'>FROM IDEA TO EQUIPMENT</div><h2>Tell us what you’re planning.<br>We’ll help with the details.</h2><p>Find suitable equipment, check the rules, and prepare a request your lab manager can review.</p><button class='primary' data-action='new-request'>" +
    icon("plus") +
    "Plan a borrowing request</button></div><div class='hero-art'><div class='tile'>" +
    icon("mic") +
    "</div><div class='tile small'>" +
    icon("check") +
    "</div></div></div><div class='panel'><div class='panel-head'><div><h2>Recent requests</h2><p>Your plans and their next steps.</p></div><button class='text-button' data-page='requests'>View all</button></div>" +
    requestRows(state.requests.slice(0, 4)) +
    "</div></section><aside><div class='panel'><div class='panel-head'><div><h2>Checked before you borrow</h2><p>Useful guidance, built into every plan.</p></div></div><div class='evidence-note'>" +
    icon("book") +
    "<div><strong>Grounded in your lab’s guidance</strong><p>Relevant policies and manuals are attached as evidence.</p></div></div><div class='evidence-note'>" +
    icon("shield") +
    "<div><strong>Compatibility comes first</strong><p>Equipment requirements are checked against your event conditions.</p></div></div><div class='evidence-note'>" +
    icon("clock") +
    "<div><strong>Approval before reservation</strong><p>Availability is checked again when your manager approves.</p></div></div><div class='context-band'>" +
    e(state.lab.config.description) +
    "</div></div><div class='panel section-space'><div class='panel-head'><h2>Ready to make something?</h2><button class='text-button' data-page='inventory'>Browse</button></div><div class='inventory-mini'>" +
    Array.from(new Set(state.assets.map((a) => a.category)))
      .slice(0, 3)
      .map(
        (c) =>
          "<div class='mini-asset'>" +
          icon(categoryIcon(c)) +
          "<strong>" +
          e(human(c)) +
          "</strong><small>" +
          state.assets.filter(
            (a) => a.category === c && a.status === "available",
          ).length +
          " available</small></div>",
      )
      .join("") +
    "</div></div></aside></div><div class='footnote'>" +
    (state.health.demo
      ? "Demonstration workspace · Inventory, manuals, and policies are synthetic examples."
      : "") +
    " " +
    (state.health.mode === "offline"
      ? "Offline planning uses deterministic checks and lexical retrieval; live model performance has not been measured."
      : "") +
    "</div>"
  );
}
function requestRows(rows) {
  if (!rows.length)
    return (
      "<div class='empty'>" +
      icon("list") +
      "No requests yet.<br>Your next project starts with a plan.</div>"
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
      manager() ? "Requests to keep moving" : "Your borrowing requests",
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
function inventoryCards(query = "") {
  const rows = state.assets.filter(
    (a) =>
      (state.filter === "all" || a.category === state.filter) &&
      (a.name + " " + a.model + " " + a.unit_id)
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  return rows.length
    ? rows
        .map(
          (a) =>
            "<article class='asset-card'><div class='asset-visual'>" +
            icon(categoryIcon(a.category)) +
            status(a.status) +
            "</div><div class='asset-body'><h3>" +
            e(a.name) +
            "</h3><div class='asset-meta'>" +
            e(a.model) +
            " · " +
            e(a.unit_id) +
            "</div><div class='asset-footer'><span>" +
            e(human(a.category)) +
            "</span><button class='text-button' data-borrow-category='" +
            e(a.category) +
            "' " +
            (a.status !== "available" ? "disabled" : "") +
            ">Plan request</button></div>" +
            (manager()
              ? "<button class='text-button' data-asset-status='" +
                e(a.id) +
                "' data-next-status='" +
                (a.status === "available" ? "under_maintenance" : "available") +
                "'>" +
                (a.status === "available"
                  ? "Mark under maintenance"
                  : "Mark available") +
                "</button>"
              : "") +
            "</div></article>",
        )
        .join("")
    : "<div class='empty'>No equipment matches this filter.</div>";
}
function inventory() {
  return (
    heading(
      "A space full of possibilities.",
      "Browse equipment. Availability for your dates is checked when you plan.",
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
    "<label class='sr-only' for='inventory-search'>Search equipment</label><input class='search-input' id='inventory-search' placeholder='Search equipment or unit ID'></div><div class='inventory-grid' id='inventory-cards'>" +
    inventoryCards() +
    "</div>"
  );
}
function evidence() {
  return (
    heading(
      "Evidence, not guesswork.",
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
          " explicit constraints</div><details><summary>Read source document</summary><pre>" +
          e(d.content) +
          "</pre></details></article>",
      )
      .join("") +
    "</div>" +
    (manager()
      ? "<div class='upload-inline'><label class='secondary' for='upload-evidence'>" +
        icon("upload") +
        "Add or update guidance</label><input class='sr-only' id='upload-evidence' type='file' accept='.pdf,.md,.txt'><span class='muted'>PDF, Markdown, or text. Same-name uploads replace the active version.</span></div>"
      : "") +
    "<p class='footnote'>Proposals retain source versions. Updating guidance requires pending proposals to be checked again.</p>"
  );
}
async function insights(target) {
  try {
    const data = await api("/labs/" + state.lab.id + "/insights");
    target.innerHTML =
      heading(
        "See how your workspace works.",
        "Inspect actual workflow timings, model usage, and investigation steps.",
        false,
      ) +
      (data.mode === "offline"
        ? "<div class='mode-notice'>Offline baseline. These are measured application timings; no Gemini calls were made. Token usage, generation throughput, and model cost are not available.</div>"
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
        "Estimated model cost",
        data.estimated_model_cost_usd === null
          ? "—"
          : "$" + data.estimated_model_cost_usd.toFixed(5),
        "Configured token rates · USD",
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
      "One more lab. Same workspace.",
      "Upload a configuration, individual inventory units, and source guidance.",
      false,
    ) +
    "<div class='onboard-grid'><div class='panel'><div class='panel-head'><div><h2>Onboard a lab</h2><p>Uses the existing borrowing workflow and supported rule schema.</p></div></div><form id='onboard-form' class='onboard-form'><div class='form-field'><label for='config-file'>Lab configuration</label><input id='config-file' type='file' name='config_yaml' accept='.yaml,.yml' required><small>Unique lab ID, categories, approval rules, and borrowing limits.</small></div><div class='form-field'><label for='inventory-file'>Inventory CSV</label><input id='inventory-file' type='file' name='inventory_csv' accept='.csv' required><small>One row per physical unit, with status and capability metadata.</small></div><div class='form-field'><label for='document-files'>Policies and equipment manuals</label><input id='document-files' type='file' name='documents' multiple accept='.pdf,.md,.txt' required><small>PDFs must have extractable text. Sources remain isolated to this lab.</small></div><div id='onboard-message'></div><button class='primary' type='submit'>" +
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
      toast(result.name + " is ready: " + result.units + " units imported.");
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
    (existing ? "Update your request" : "What are you planning?") +
    "</h2><p>We’ll check the equipment and relevant guidance.</p></div><button class='close' data-close='request-dialog' aria-label='Close request form'>×</button></div><form class='dialog-body' id='borrow-form'><div class='form-field'><label for='event-message'>Describe your event or project</label><textarea id='event-message' name='message' required placeholder='Two microphones for our outdoor club performance…'>" +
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
    "<div id='plan-progress'></div><div id='plan-error'></div><div class='form-actions'><button type='button' class='secondary' data-close='request-dialog'>Cancel</button><button class='primary' type='submit'>" +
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
  button.disabled = true;
  document.querySelector("#plan-error").textContent = "";
  document.querySelector("#plan-progress").innerHTML =
    "<div class='planner-progress'><span class='spinner'></span>Checking guidance, availability, and equipment compatibility…</div>";
  const serialized = JSON.stringify(payload);
  if (form.dataset.lastPayload !== serialized) {
    form.dataset.key = crypto.randomUUID();
    form.dataset.lastPayload = serialized;
  }
  try {
    const path =
      "/labs/" +
      state.lab.id +
      "/requests" +
      (state.editing ? "/" + state.editing.id : "");
    const result = await api(path, {
      method: state.editing ? "PUT" : "POST",
      body: serialized,
      headers: { "Idempotency-Key": form.dataset.key },
    });
    dialog.close();
    await refresh();
    openDetail(result);
  } catch (error) {
    document.querySelector("#plan-progress").textContent = "";
    document.querySelector("#plan-error").innerHTML =
      "<div class='error-message'>" + e(error.message) + "</div>";
    button.disabled = false;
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
function openDetail(request) {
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
    "</div><div class='pipeline'><span>Request understood</span><span>Guidance retrieved</span><span>Availability checked</span><span>Compatibility verified</span></div><div class='plan-summary'>" +
    e(
      plan.summary ||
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
    "<div id='decision-error'></div><div class='form-actions'>" +
    (request.user_id === state.user.id &&
    ["proposed", "blocked", "needs_clarification", "analysis_failed"].includes(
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
  if (!detail.open) detail.showModal();
}
document.addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.close) {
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
  if (button.dataset.action === "menu")
    document.querySelector("#sidebar").classList.toggle("open");
  if (button.dataset.action === "demo-student")
    await login("aarav@labops.demo", "labops-demo");
  if (button.dataset.action === "demo-manager")
    await login("meera@labops.demo", "labops-demo");
});
boot().catch((error) => {
  app.innerHTML =
    "<div class='empty'><h1>Workspace unavailable</h1><p>" +
    e(error.message) +
    "</p></div>";
});
