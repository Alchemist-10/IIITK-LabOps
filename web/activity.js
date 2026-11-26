(function (root) {
  "use strict";

  async function consumeEvents(body, receive) {
    const reader = body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    function drain(final = false) {
      let match;
      while ((match = /\r?\n\r?\n/.exec(buffer))) {
        const block = buffer.slice(0, match.index);
        buffer = buffer.slice(match.index + match[0].length);
        let kind = "message";
        let sequence = 0;
        const data = [];
        for (const line of block.split(/\r?\n/)) {
          if (line.startsWith("event:")) kind = line.slice(6).trim();
          if (line.startsWith("id:")) sequence = Number(line.slice(3).trim()) || 0;
          if (line.startsWith("data:"))
            data.push(line.slice(5).replace(/^ /, ""));
        }
        if (data.length) receive(kind, JSON.parse(data.join("\n")), sequence);
      }
      if (final && buffer.trim() && !buffer.trim().startsWith(":"))
        throw new Error(
          "The activity connection ended in an incomplete event.",
        );
    }
    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        if (buffer.length > 2000000)
          throw new Error("Activity event exceeded the supported size.");
        drain();
      }
      buffer += decoder.decode();
      drain(true);
    } finally {
      reader.releaseLock();
    }
  }

  async function submit(url, options, receive, { rejoin, onReconnect, jobId } = {}) {
    let cursor = 0;
    for (let attempt = 0; ; attempt++) {
      try {
        return await follow(url, options, (kind, data, sequence) => {
          if (kind === "connected" && data.job_id) jobId = data.job_id;
          if (kind === "activity") {
            if (sequence && sequence <= cursor) return;
            receive(data, Math.floor(sequence / 1000));
            if (sequence) cursor = sequence;
          }
        });
      } catch (error) {
        if (!error.interrupted || !jobId || !rejoin || attempt >= 4 || options.signal?.aborted)
          throw error;
        onReconnect?.();
        await new Promise((resolve) => setTimeout(resolve, 500 * 2 ** attempt));
        url = rejoin(jobId) + "?after=" + cursor;
        options = { headers: { Authorization: options.headers.Authorization }, signal: options.signal };
      }
    }
  }

  async function follow(url, options, receive) {
    let response;
    try {
      response = await fetch(url, options);
    } catch {
      throw Object.assign(
        new Error(
          "Connection interrupted. The check may still be running. Open Requests before retrying.",
        ),
        { interrupted: true },
      );
    }
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      const detail = Array.isArray(data.detail)
        ? data.detail.map((x) => x.msg).join("; ")
        : data.detail;
      throw Object.assign(
        new Error(
          typeof detail === "string" ? detail : "The check could not start.",
        ),
        { httpStatus: response.status },
      );
    }
    let result,
      failure,
      terminal = false;
    try {
      await consumeEvents(response.body, (kind, data, sequence) => {
        receive(kind, data, sequence);
        if (kind === "result") {
          result = data;
          terminal = true;
        }
        if (kind === "error") {
          failure = data;
          terminal = true;
        }
      });
    } catch (error) {
      if (!terminal)
        throw Object.assign(
          new Error(
            "Connection interrupted. The check may still be running. Open Requests before retrying.",
          ),
          { interrupted: true },
        );
    }
    if (failure) throw Object.assign(new Error(failure.message), { httpStatus: failure.status, terminal: true });
    if (!terminal)
      throw Object.assign(
        new Error(
          "Activity connection ended before the result. Open Requests to check its status.",
        ),
        { interrupted: true },
      );
    return result;
  }

  const labels = {
    "agent.coordinator": "Coordinator · Understand request",
    "agent.policy": "Policy agent · Research guidance",
    "agent.operations": "Operations agent · Check equipment",
    "agent.verifier": "Verifier · Check compatibility",
    "workflow.replan": "Replanning · Find replacements",
    "workflow.proposal": "Proposal · Prepare the result",
  };
  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = String(text);
    return node;
  }
  const duration = (ms) =>
    ms < 1000 ? ms.toFixed(1) + " ms" : (ms / 1000).toFixed(1) + " s";

  function createPanel(target, { mode = "gemini", recorded = false } = {}) {
    const panel = element("section", "activity-panel");
    panel.setAttribute(
      "aria-label",
      recorded ? "Recorded agent activity" : "Live agent activity",
    );
    const header = element("div", "activity-header");
    const title = element(
      "h3",
      "",
      recorded ? "Agent activity" : "Live agent activity",
    );
    const badge = element(
      "span",
      "activity-badge",
      recorded ? "RECORDED" : mode !== "offline" ? "LIVE" : "OFFLINE BASELINE",
    );
    header.append(title, badge);
    const headline = element(
      "p",
      "activity-current",
      recorded ? "Recorded execution" : "Connecting to your check…",
    );
    headline.setAttribute("role", "status");
    headline.setAttribute("aria-live", "polite");
    const subtext = element(
      "p",
      "activity-subtext",
      "Agent steps and source passages appear as they finish.",
    );
    const timeline = element("ol", "activity-timeline");
    timeline.setAttribute("aria-busy", String(!recorded));
    const equipment = element("div", "activity-equipment");
    const findings = element("div", "activity-findings");
    const sources = element("details", "activity-sources");
    sources.open = true;
    const sourcesHeading = element(
      "summary",
      "",
      "Retrieved guidance · waiting for search",
    );
    const sourceList = element("div", "activity-source-list");
    sources.append(sourcesHeading, sourceList);
    const metrics = element("div", "activity-metrics");
    const note = element(
      "p",
      "activity-footnote",
      recorded
        ? "Saved activity from this check."
        : "You may close this panel. The check continues; equipment still needs manager approval.",
    );
    panel.append(
      header,
      headline,
      subtext,
      timeline,
      equipment,
      findings,
      sources,
      metrics,
      note,
    );
    target.replaceChildren(panel);
    const operations = new Map(),
      running = new Map(),
      passages = new Set();
    let input = 0,
      output = 0,
      calls = 0;

    function citationCard(c, kind = "Retrieved passage") {
      const card = element("article", "activity-citation");
      card.dataset.source = c.document_id || c.source;
      card.append(
        element(
          "div",
          "activity-source-name",
          c.source + " · v" + c.version + " · p" + c.page,
        ),
      );
      const quote = String(c.quote || "");
      card.append(
        element(
          "blockquote",
          "",
          quote.length > 220 ? quote.slice(0, 220) + "…" : quote,
        ),
      );
      if (quote.length > 220) {
        const full = element("details", "activity-full-passage");
        full.append(
          element("summary", "", "Read full passage"),
          element("p", "", quote),
        );
        card.append(full);
      }
      card.append(
        element(
          "small",
          "",
          kind +
            (typeof c.score === "number"
              ? " · retrieval score " + c.score.toFixed(3)
              : ""),
        ),
      );
      return card;
    }

    let previousAttempt = 0;
    function receive(event, attempt = 0) {
      const d = event.data || {};
      panel.dataset.lastEvent = event.type;
      if (attempt > previousAttempt && attempt > 1) {
        for (const operation of operations.values()) {
          if (!operation.row.classList.contains("running")) continue;
          operation.row.className = "activity-step unrecorded";
          operation.marker.textContent = "–";
          operation.state.textContent = "Worker stopped";
        }
        running.clear();
        passages.clear();
        sourceList.replaceChildren();
        sourcesHeading.textContent = "Retrieved guidance · waiting for search";
        equipment.replaceChildren();
        findings.replaceChildren();
        timeline.append(element("li", "activity-step", "Recovered check · attempt " + attempt));
        headline.textContent = "A worker picked up your saved request";
      }
      previousAttempt = Math.max(previousAttempt, attempt);
      if (event.type === "provider.retry") {
        const row = element(
          "li",
          "activity-step",
          (d.provider || "Model") +
            " retry · " +
            d.stage +
            " · attempt " +
            d.attempt +
            "/" +
            d.max_attempts,
        );
        timeline.append(row);
        headline.textContent =
          (d.provider || "Model") +
          " is taking longer than expected · retrying";
        subtext.textContent = d.message;
      }
      if (event.type === "run.started") {
        panel.dataset.requestId = d.request_id;
        panel.dataset.traceId = event.trace_id;
        badge.textContent = recorded
          ? "RECORDED"
          : d.mode !== "offline"
            ? "LIVE"
            : "OFFLINE BASELINE";
      }
      if (event.type === "operation.started") {
        if (labels[d.name]) {
          const row = element("li", "activity-step running");
          row.dataset.operation = d.name;
          const marker = element("span", "activity-step-marker", "●");
          marker.setAttribute("aria-hidden", "true");
          const name = element("span", "", labels[d.name]);
          const state = element("small", "", "Running");
          row.append(marker, name, state);
          timeline.append(row);
          operations.set(d.operation_id, { row, marker, state });
          running.set(d.operation_id, labels[d.name]);
          headline.textContent = labels[d.name];
        }
        if (d.name.startsWith("model."))
          subtext.textContent =
            "Model call · " + (d.model || "configured model");
        if (d.name === "retrieval.hybrid")
          subtext.textContent =
            "Searching this lab’s policy and manual passages…";
        if (d.name === "tool.check_inventory")
          subtext.textContent =
            "Checking individual units and borrowing dates…";
      }
      if (["operation.completed", "operation.failed"].includes(event.type)) {
        const operation = operations.get(d.operation_id);
        if (operation) {
          const failed = event.type === "operation.failed";
          operation.row.className =
            "activity-step " + (failed ? "failed" : "completed");
          operation.marker.textContent = failed ? "!" : "✓";
          operation.state.textContent =
            (failed ? "Failed · " : "Done · ") + duration(d.duration_ms);
          running.delete(d.operation_id);
        }
        if (d.name.startsWith("model.")) {
          calls += 1;
          input += d.metrics?.["gen_ai.usage.input_tokens"] || 0;
          output += d.metrics?.["gen_ai.usage.output_tokens"] || 0;
          metrics.textContent =
            calls +
            " model call(s) finished · " +
            input +
            " input / " +
            output +
            " output tokens recorded";
        }
      }
      if (event.type === "retrieval.results") {
        for (const c of d.sources || []) {
          const key = [c.document_id, c.page, c.quote].join(":");
          if (passages.has(key)) continue;
          passages.add(key);
          sourceList.append(citationCard(c));
        }
        sourcesHeading.textContent =
          "Retrieved guidance · " + passages.size + " passage(s)";
        sources.dataset.provider = d.provider;
      }
      if (event.type === "allocation.proposed") {
        equipment.replaceChildren(
          element("h4", "", "Candidate equipment · pass " + d.pass_number),
        );
        const list = element("ul", "");
        for (const unit of d.units || [])
          list.append(element("li", "", unit.unit_id + " · " + unit.model));
        if (!d.units?.length)
          list.append(element("li", "", "No suitable units selected."));
        equipment.append(list);
      }
      if (
        event.type === "verification.findings" &&
        d.issues?.some((x) => x.severity !== "replan")
      ) {
        const finding = element("div", "activity-finding");
        finding.append(
          element(
            "h4",
            "",
            "Checks needing clarification · pass " + d.pass_number,
          ),
        );
        for (const issue of d.issues.filter((x) => x.severity !== "replan"))
          finding.append(
            element(
              "p",
              "",
              (issue.code === "model_uncertainty" ? "Model review: " : "") +
                issue.message,
            ),
          );
        findings.append(finding);
      }
      if (event.type === "verification.findings" && !d.issues?.length) {
        const cleared = element("div", "activity-finding activity-cleared");
        cleared.append(
          element("h4", "", "Compatibility checked · pass " + d.pass_number),
          element(
            "p",
            "",
            "No remaining compatibility or clarification issues were found in this pass.",
          ),
        );
        findings.append(cleared);
      }
      if (event.type === "replan.started") {
        const replan = element("div", "activity-finding activity-replan");
        replan.dataset.replan = "true";
        replan.append(element("h4", "", "Replanning · pass " + d.pass_number));
        if (d.excluded?.length)
          replan.append(
            element(
              "p",
              "",
              "Excluded: " +
                d.excluded.map((x) => x.unit_id + " · " + x.model).join(", "),
            ),
          );
        for (const reason of d.reasons || [])
          replan.append(element("p", "", reason));
        for (const c of d.citations || [])
          replan.append(citationCard(c, "Source-backed exclusion"));
        findings.append(replan);
      }
      if (event.type === "run.failed") {
        const failure = element("div", "activity-finding");
        failure.append(
          element("h4", "", "Check could not finish"),
          element("p", "", d.message),
        );
        findings.append(failure);
        finish("failed", d.message);
      }
      if (event.type === "activity.truncated") note.textContent = d.message;
    }

    function finish(status, message) {
      timeline.setAttribute("aria-busy", "false");
      panel.dataset.status = status;
      const failed = status === "failed" || status === "interrupted";
      badge.textContent = recorded
        ? "RECORDED"
        : failed
          ? "CHECK INTERRUPTED"
          : "CHECK FINISHED";
      headline.textContent =
        message ||
        (status === "analyzing"
          ? "This request is already being checked. Open Requests for its status."
          : "Checks finished · " + String(status).replaceAll("_", " "));
      subtext.textContent = failed
        ? "The activity above is preserved. No automatic resubmission was started."
        : "Review the result and its source passages before manager approval.";
      for (const operation of operations.values()) {
        if (operation.row.classList.contains("running")) {
          operation.row.className =
            "activity-step " + (failed ? "failed" : "unrecorded");
          operation.marker.textContent = "?";
          operation.state.textContent =
            status === "interrupted"
              ? "Status unknown"
              : failed
                ? "Run stopped"
                : "End not recorded";
        }
      }
      note.textContent = recorded
        ? "Recorded activity from this check; source versions are retained."
        : "Open the request details to review the full proposal and activity history.";
    }
    function reconnecting() {
      headline.textContent = "Reconnecting to your saved check…";
      subtext.textContent = "The worker can keep running while this panel reconnects.";
    }
    return { receive, finish, panel, reconnecting };
  }

  function history(target, events, options = {}) {
    const view = createPanel(target, { ...options, recorded: true });
    for (const event of events || []) view.receive(event);
    view.finish(
      options.failed ? "failed" : "complete",
      options.failed
        ? "This check did not finish successfully."
        : "Recorded check · " +
            ((events || []).at(-1)?.elapsed_ms / 1000 || 0).toFixed(1) +
            " s",
    );
    return view;
  }
  root.LabOpsActivity = { consumeEvents, submit, createPanel, history };
})(globalThis);
