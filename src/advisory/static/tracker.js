(() => {
  const pageSize = 10;
  const statuses = ["interested", "applied", "interviewing", "offer", "closed"];
  const labels = { interested: "Interested", applied: "Applied", interviewing: "Interviewing", offer: "Offer", closed: "Closed" };
  const state = { totals: {}, cvs: [], archives: [], filter: "all" };
  let authToken = "";
  const board = document.querySelector("[data-board]");
  const empty = document.querySelector("[data-empty]");
  const appDialog = document.querySelector("[data-application-dialog]");
  const cvDialog = document.querySelector("[data-cv-dialog]");
  const archiveDialog = document.querySelector("[data-archive-dialog]");
  const historyDialog = document.querySelector("[data-history-dialog]");

  async function api(url, options = {}) {
    options.headers = { ...(options.headers || {}), ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}) };
    const response = await fetch(url, options);
    if (response.status === 401 && authToken) {
      authToken = "";
      throw new Error("Your sign-in expired. Reload the page and sign in again.");
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      const detail = payload.detail;
      const message = Array.isArray(detail) ? detail.map(item => item.msg).join(" ") : detail?.message || detail;
      throw new Error(message || "Something went wrong. Try again.");
    }
    return response.status === 204 ? null : response.json();
  }

  function cvLabel(id) {
    return state.cvs.find((item) => item.id === id)?.label || "";
  }

  function renderCard(application) {
    const card = document.querySelector("#application-card-template").content.firstElementChild.cloneNode(true);
    const pageUrl = `/applications/${encodeURIComponent(application.id)}`;
    card.dataset.id = application.id;
    const open = card.querySelector(".card-open");
    open.textContent = application.role; open.href = pageUrl;
    card.querySelector(".company-name").textContent = application.company;
    card.querySelector(".company-mark").textContent = application.company.slice(0, 2).toUpperCase();
    card.querySelector(".card-date").textContent = new Date(application.updated_at).toLocaleDateString(undefined, { month: "short", day: "numeric" });
    const fit = card.querySelector(".card-fit");
    if (application.has_board_review && application.fit_score !== null && application.fit_score !== undefined) { fit.textContent = `Fit ${application.fit_score}`; fit.hidden = false; }
    card.querySelector(".next-action").textContent = application.next_action ? `Next · ${application.next_action}` : "";
    const due = card.querySelector(".card-due");
    if (application.next_action_due && application.status !== "closed") {
      const dueDate = new Date(`${application.next_action_due}T00:00:00`);
      const today = new Date(); today.setHours(0, 0, 0, 0);
      const overdue = dueDate < today;
      due.textContent = `${overdue ? "Overdue" : "Due"} · ${dueDate.toLocaleDateString(undefined, { month: "short", day: "numeric" })}`;
      due.classList.toggle("overdue", overdue);
      due.hidden = false;
    }
    const attachment = card.querySelector(".cv-attachment");
    const versionLabel = cvLabel(application.cv_version_id);
    attachment.textContent = versionLabel ? `CV · ${versionLabel}` : "No CV attached";
    attachment.classList.toggle("empty", !versionLabel);
    const step = window.AdvisoryReport.nextStep(application);
    const nextButton = card.querySelector(".card-next-button");
    nextButton.hidden = !step;
    if (step) {
      nextButton.textContent = step.label; nextButton.href = step.href;
      nextButton.setAttribute("aria-label", `${step.label}: ${application.role} at ${application.company}`);
    }
    // The whole card opens the application page; its own controls keep working.
    card.addEventListener("click", (event) => {
      if (event.target.closest("a, button, select, label")) return;
      location.href = pageUrl;
    });
    const select = card.querySelector("select");
    select.setAttribute("aria-label", `Move ${application.role} at ${application.company}`);
    statuses.forEach((status) => select.add(new Option(labels[status], status, false, status === application.status)));
    select.addEventListener("change", () => moveApplication(card, select.value));
    card.addEventListener("dragstart", () => { card.classList.add("dragging"); card.dataset.dragging = "true"; });
    card.addEventListener("dragend", () => { card.classList.remove("dragging"); delete card.dataset.dragging; });
    return card;
  }

  const stages = new Map();
  const savedBoard = history.state?.board;
  const savedCursors = savedBoard?.pageSize === pageSize ? savedBoard.cursors : null;
  state.filter = statuses.includes(savedBoard?.filter) ? savedBoard.filter : "all";

  function rememberBoard() {
    const cursors = Object.fromEntries(statuses.map(status => [status, stages.get(status).cursors]));
    history.replaceState({ ...history.state, board: { filter: state.filter, pageSize, cursors } }, "");
  }

  function boardMessage(text, retry = false) {
    document.querySelector("[data-board-message]").textContent = text;
    document.querySelector("[data-board-retry]").hidden = !retry;
    document.querySelector("[data-board-feedback]").hidden = !text;
  }

  function renderBoard() {
    document.querySelector(".pipeline-summary").hidden = false;
    const stagePicker = document.querySelector("[data-mobile-filter]");
    stagePicker.disabled = false;
    const total = Object.values(state.totals).reduce((sum, n) => sum + n, 0);
    empty.hidden = total !== 0;
    board.hidden = total === 0;
    board.classList.toggle("focused-stage", state.filter !== "all");
    statuses.forEach(status => {
      const stage = stages.get(status);
      const visible = state.filter === "all" || status === state.filter;
      stage.column.hidden = !visible;
      stage.column.querySelector("[data-stage-total]").textContent = state.totals[status];
      document.querySelector(`[data-count="${status}"]`).textContent = state.totals[status];
      const filter = document.querySelector(`[data-filter="${status}"]`);
      filter.classList.toggle("active", state.filter === status);
      filter.setAttribute("aria-pressed", String(state.filter === status));
    });
    for (const option of stagePicker.options) {
      option.text = option.value === "all"
        ? `All stages (${total})`
        : `${labels[option.value]} (${state.totals[option.value]})`;
    }
    stagePicker.value = state.filter;
    document.querySelector("[data-clear-filter]").hidden = state.filter === "all";
  }

  async function loadStage(status, cursors, focus = false) {
    const stage = stages.get(status);
    const request = ++stage.request;
    const column = stage.column;
    const message = column.querySelector(".stage-message");
    const retry = column.querySelector("[data-stage-retry]");
    const cards = column.querySelector(".column-cards");
    const pager = column.querySelector(".stage-pager");
    cards.setAttribute("aria-busy", "true");
    message.textContent = "Loading applications…";
    pager.hidden = true;
    retry.hidden = true;
    try {
      const params = new URLSearchParams({ status, limit: String(pageSize) });
      if (cursors.at(-1)) params.set("cursor", cursors.at(-1));
      const page = state.totals[status] === 0
        ? { items: [], next_cursor: null }
        : await api(`/api/applications/page?${params}`);
      if (stage.request !== request) return;
      if (!page.items.length && cursors.length > 1) {
        await loadStage(status, cursors.slice(0, -1), focus);
        return;
      }
      stage.cursors = cursors;
      stage.next = page.next_cursor;
      cards.replaceChildren(...page.items.map(renderCard));
      message.textContent = page.items.length ? "" : `No applications in ${labels[status]}.`;
      pager.hidden = cursors.length === 1 && !stage.next;
      column.querySelector("[data-previous]").disabled = cursors.length === 1;
      column.querySelector("[data-next]").disabled = !stage.next;
      column.querySelector("[data-page-number]").textContent = `Page ${cursors.length}`;
      rememberBoard();
      if (focus && !column.hidden) column.querySelector("h3").focus();
    } catch (error) {
      if (stage.request !== request) return;
      message.textContent = `Could not load ${labels[status]}. ${error.message}`;
      retry.hidden = false;
      retry.onclick = () => loadStage(status, cursors, true);
      if (focus) retry.focus();
    } finally {
      if (stage.request === request) cards.setAttribute("aria-busy", "false");
    }
  }

  function setupStage(status) {
    const column = document.querySelector("#stage-template").content.firstElementChild.cloneNode(true);
    column.dataset.status = status;
    column.querySelector("h3").textContent = labels[status];
    column.setAttribute("aria-label", labels[status]);
    const stage = { column, next: null, request: 0, cursors: savedCursors?.[status] || [null] };
    stages.set(status, stage);
    column.querySelector("[data-previous]").onclick = () => loadStage(status, stage.cursors.slice(0, -1), true);
    column.querySelector("[data-next]").onclick = () => loadStage(status, [...stage.cursors, stage.next], true);
    column.addEventListener("dragover", event => { event.preventDefault(); column.classList.add("drag-over"); });
    column.addEventListener("dragleave", () => column.classList.remove("drag-over"));
    column.addEventListener("drop", event => {
      event.preventDefault();
      column.classList.remove("drag-over");
      const card = document.querySelector("[data-dragging]");
      if (card) moveApplication(card, status);
    });
    board.append(column);
  }
  statuses.forEach(setupStage);

  async function moveApplication(card, status) {
    const previous = card.closest("[data-status]").dataset.status;
    const select = card.querySelector("select");
    if (status === previous || select.disabled) return;
    select.disabled = true;
    try {
      await api(`/api/applications/${card.dataset.id}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status })
      });
      stages.get(status).cursors = [null];
      await refreshWorkspace([previous, status]);
      const destination = stages.get(state.filter === "all" || state.filter === status ? status : previous);
      destination.column.querySelector("h3").focus();
    } catch (error) {
      select.value = previous;
      boardMessage(`Could not move application. ${error.message}`);
      select.disabled = false;
      select.focus();
    } finally {
      select.disabled = false;
    }
  }

  function renderCvLibrary() {
    const container = document.querySelector("[data-cv-library]");
    container.replaceChildren();
    state.cvs.forEach((version) => {
      const row = document.createElement("article");
      row.innerHTML = `<div><strong></strong><br><small></small></div><a class="text-action">Download</a>`;
      row.querySelector("strong").textContent = version.label;
      row.querySelector("small").textContent = `${version.filename} · ${Math.ceil(version.byte_count / 1024)} KB`;
      const download = row.querySelector("a");
      download.href = `/api/cv-versions/${version.id}/download`;
      if (authToken) download.addEventListener("click", async (event) => {
        event.preventDefault();
        const response = await fetch(download.href, { headers: { Authorization: `Bearer ${authToken}` } });
        if (!response.ok) return;
        const objectUrl = URL.createObjectURL(await response.blob());
        const link = document.createElement("a"); link.href = objectUrl; link.download = version.filename; link.click();
        URL.revokeObjectURL(objectUrl);
      });
      container.append(row);
    });
    document.querySelectorAll("[data-cv-select]").forEach((select) => {
      const selected = select.value; select.replaceChildren(new Option("Not attached yet", ""));
      state.cvs.forEach((version) => select.add(new Option(version.label, version.id)));
      select.value = selected;
    });
  }

  function renderHistory() {
    const list = historyDialog.querySelector("[data-history-list]");
    const emptyHistory = historyDialog.querySelector("[data-history-empty]");
    historyDialog.querySelector("[data-history-index]").hidden = false;
    historyDialog.querySelector("[data-history-detail]").hidden = true;
    list.replaceChildren();
    emptyHistory.hidden = state.archives.length > 0;
    state.archives.forEach((archive) => {
      const row = document.createElement("article");
      const created = new Date(archive.created_at).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
      row.innerHTML = `<div><strong></strong><span></span><small></small></div><button class="button button-secondary button-small" type="button"></button>`;
      row.querySelector("strong").textContent = archive.label;
      row.querySelector("span").textContent = `${archive.application_count} applications · ${archive.cv_version_count} CV versions`;
      row.querySelector("small").textContent = `Archived ${created}`;
      const view = row.querySelector("button");
      view.textContent = "View";
      view.addEventListener("click", async () => {
        view.disabled = true; view.textContent = "Opening…";
        historyDialog.querySelector("[data-history-error]").textContent = "";
        try { renderHistoryDetail(await api(`/api/workspace-archives/${archive.id}`)); }
        catch (error) { historyDialog.querySelector("[data-history-error]").textContent = error.message; }
        finally { view.disabled = false; view.textContent = "View"; }
      });
      list.append(row);
    });
  }

  function addArchivedDownload(link, version, archiveId) {
    link.href = `/api/workspace-archives/${archiveId}/cv-versions/${version.id}/download`;
    if (!authToken) return;
    link.addEventListener("click", async (event) => {
      event.preventDefault();
      const response = await fetch(link.href, { headers: { Authorization: `Bearer ${authToken}` } });
      if (!response.ok) return;
      const objectUrl = URL.createObjectURL(await response.blob());
      const download = document.createElement("a");
      download.href = objectUrl; download.download = version.filename; download.click();
      URL.revokeObjectURL(objectUrl);
    });
  }

  function renderHistoryDetail(detail) {
    const archive = detail.archive;
    const index = historyDialog.querySelector("[data-history-index]");
    const panel = historyDialog.querySelector("[data-history-detail]");
    const applications = panel.querySelector("[data-history-applications]");
    const cvs = panel.querySelector("[data-history-cvs]");
    const cvNames = new Map(detail.cv_versions.map((version) => [version.id, version.label]));
    index.hidden = true; panel.hidden = false;
    panel.querySelector("[data-history-title]").textContent = archive.label;
    panel.querySelector("[data-history-meta]").textContent = `Archived ${new Date(archive.created_at).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" })}`;
    applications.replaceChildren();
    detail.applications.forEach((application) => {
      const row = document.createElement("article");
      row.innerHTML = `<div><strong></strong><span></span><small></small></div><span class="history-status"></span>`;
      row.querySelector("strong").textContent = application.role;
      row.querySelector("div span").textContent = application.company;
      const attachedCv = cvNames.get(application.cv_version_id);
      row.querySelector("small").textContent = attachedCv ? `CV · ${attachedCv}` : "No CV attached";
      row.querySelector(".history-status").textContent = labels[application.status] || application.status;
      applications.append(row);
    });
    if (!detail.applications.length) applications.textContent = "No applications in this archive.";
    cvs.replaceChildren();
    detail.cv_versions.forEach((version) => {
      const row = document.createElement("article");
      row.innerHTML = `<div><strong></strong><span></span></div><a class="text-action">Download</a>`;
      row.querySelector("strong").textContent = version.label;
      row.querySelector("span").textContent = `${version.filename} · ${Math.ceil(version.byte_count / 1024)} KB`;
      addArchivedDownload(row.querySelector("a"), version, archive.id);
      cvs.append(row);
    });
    if (!detail.cv_versions.length) cvs.textContent = "No CV versions in this archive.";
  }

  async function openHistory(event) {
    event?.preventDefault();
    historyDialog.querySelector("[data-history-error]").textContent = "";
    const status = historyDialog.querySelector("[data-history-status]");
    const retry = historyDialog.querySelector("[data-history-retry]");
    if (!historyDialog.open) historyDialog.showModal();
    state.archives = [];
    renderHistory();
    historyDialog.querySelector("[data-history-empty]").hidden = true;
    status.textContent = "Loading history…";
    retry.hidden = true;
    try {
      state.archives = await api("/api/workspace-archives");
      renderHistory();
      status.textContent = "";
    } catch (error) {
      status.textContent = error.message;
      retry.hidden = false;
      retry.onclick = () => openHistory();
    }
    if (!historyDialog.open) return;
    history.replaceState(history.state, "", "#history");
  }

  const applicationFields = ["company", "role", "status", "cv_version_id", "job_url", "applied_date", "next_action_due", "next_action", "notes"];
  function openApplicationDialog(application = null) {
    const form = appDialog.querySelector("[data-application-form]");
    form.reset();
    form.elements.application_id.value = application?.id || "";
    applicationFields.forEach((name) => { if (application) form.elements[name].value = application[name] ?? ""; });
    appDialog.querySelector("[data-application-overline]").textContent = application ? "Edit opportunity" : "New opportunity";
    appDialog.querySelector("[data-application-heading]").textContent = application ? `${application.role} at ${application.company}` : "Add an application";
    appDialog.querySelector("[data-application-submit]").textContent = application ? "Save changes" : "Add application";
    appDialog.querySelector("[data-application-optional]").open = Boolean(application);
    renderJobFile(application);
    renderNewCv();
    document.querySelector("[data-application-error]").textContent = "";
    appDialog.showModal();
  }
  // A CV uploaded from the application form is named after the company and today's date.
  function newCvLabel(company) {
    const date = new Date().toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
    return `${(company.trim() || "New").slice(0, 80)} CV · ${date}`;
  }
  function renderNewCv() {
    const form = appDialog.querySelector("[data-application-form]");
    const chosen = Boolean(form.elements.new_cv_file.files?.length);
    form.elements.cv_version_id.disabled = chosen;
    appDialog.querySelector("[data-new-cv-note]").hidden = !chosen;
    appDialog.querySelector("[data-new-cv-label]").textContent = chosen ? newCvLabel(form.elements.company.value) : "";
  }
  async function uploadNewCv(file, company) {
    const body = new FormData(); body.append("label", newCvLabel(company)); body.append("cv_file", file);
    const version = await api("/api/cv-versions", { method: "POST", body });
    state.cvs.unshift(version); renderCvLibrary();
    return version;
  }
  appDialog.querySelector("[data-new-cv-input]").addEventListener("change", renderNewCv);
  appDialog.querySelector("[data-application-form]").elements.company.addEventListener("input", renderNewCv);
  appDialog.querySelector("[data-clear-new-cv]").addEventListener("click", () => {
    appDialog.querySelector("[data-new-cv-input]").value = ""; renderNewCv();
  });
  function renderJobFile(application) {
    const current = appDialog.querySelector("[data-job-file-current]");
    current.hidden = !application?.job_description_filename;
    appDialog.querySelector("[data-job-file-name]").textContent = application?.job_description_filename || "";
  }
  async function uploadJobFile(id, file) {
    const body = new FormData(); body.append("job_file", file);
    const updated = await api(`/api/applications/${id}/job-description`, { method: "POST", body });
    return updated;
  }
  appDialog.querySelector("[data-remove-job-file]").addEventListener("click", async () => {
    const id = appDialog.querySelector("[data-application-form]").elements.application_id.value;
    const error = document.querySelector("[data-application-error]"); error.textContent = "";
    try {
      const updated = await api(`/api/applications/${id}/job-description`, { method: "DELETE" });
      renderJobFile(updated);
    } catch (exc) { error.textContent = exc.message; }
  });
  function applicationPayload(form) {
    const data = Object.fromEntries(new FormData(form));
    delete data.application_id; delete data.job_file; delete data.new_cv_file;
    if (form.elements.cv_version_id.disabled) data.cv_version_id = form.elements.cv_version_id.value;
    ["applied_date", "next_action_due", "cv_version_id"].forEach((name) => { if (!data[name]) data[name] = null; });
    return data;
  }
  document.querySelectorAll("[data-open-application]").forEach((button) => button.addEventListener("click", () => openApplicationDialog()));
  document.querySelectorAll("[data-open-cv]").forEach((button) => button.addEventListener("click", () => cvDialog.showModal()));
  document.querySelectorAll("[data-open-history]").forEach((button) => button.addEventListener("click", (event) => openHistory(event).catch((error) => window.alert(error.message))));
  historyDialog.querySelector("[data-history-back]").addEventListener("click", renderHistory);
  historyDialog.addEventListener("close", () => {
    if (location.hash === "#history") history.replaceState(history.state, "", location.pathname + location.search);
  });
  async function readArchiveSummary() {
    const summary = archiveDialog.querySelector("[data-archive-summary]");
    const submit = archiveDialog.querySelector("button[type=submit]");
    const retry = archiveDialog.querySelector("[data-archive-retry]");
    submit.disabled = true;
    retry.hidden = true;
    summary.textContent = "Counting active applications and CV versions…";
    try {
      const [totals, cvs] = await Promise.all([api("/api/applications/totals"), api("/api/cv-versions")]);
      const applications = Object.values(totals).reduce((sum, count) => sum + count, 0);
      const total = applications + cvs.length;
      summary.textContent = total
        ? `${applications} applications and ${cvs.length} CV versions will be archived.`
        : "This workspace is already empty.";
      submit.disabled = total === 0;
    } catch (error) {
      summary.textContent = `Could not count the active workspace. ${error.message}`;
      retry.hidden = false;
    }
  }
  archiveDialog.querySelector("[data-archive-retry]").onclick = readArchiveSummary;
  document.querySelector("[data-open-archive]").onclick = () => {
    archiveDialog.querySelector("[data-archive-error]").textContent = "";
    archiveDialog.showModal();
    readArchiveSummary();
  };
  document.querySelectorAll('.tracker-dialog button[value="cancel"]').forEach((button) => button.addEventListener("click", (event) => {
    event.preventDefault(); button.closest("dialog").close();
  }));
  document.querySelector("[data-application-form]").addEventListener("submit", async (event) => {
    if (event.submitter?.value === "cancel") return;
    event.preventDefault(); const form = event.currentTarget; const id = form.elements.application_id.value; const data = applicationPayload(form);
    const jobFile = form.elements.job_file.files?.[0];
    const newCvFile = form.elements.new_cv_file.files?.[0];
    const submitButton = form.querySelector("[data-application-submit]");
    const submitLabel = submitButton.textContent;
    document.querySelector("[data-application-error]").textContent = "";
    submitButton.disabled = true;
    try {
      if (newCvFile) {
        // Upload first: if the CV is rejected, nothing else is saved and the form stays as typed.
        submitButton.textContent = "Uploading CV…";
        const version = await uploadNewCv(newCvFile, data.company || "");
        form.elements.new_cv_file.value = ""; renderNewCv();
        form.elements.cv_version_id.value = version.id;
        data.cv_version_id = version.id;
        submitButton.textContent = submitLabel;
      }
      let saved;
      if (id) {
        saved = await api(`/api/applications/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
      } else {
        saved = await api("/api/applications", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
        form.elements.application_id.value = saved.id;
      }
      if (jobFile) {
        submitButton.textContent = "Reading job description…";
        try { await uploadJobFile(saved.id, jobFile); }
        catch (uploadError) {
          await refreshWorkspace(); renderJobFile(saved);
          submitButton.textContent = "Save changes";
          throw new Error(`Application saved, but the job file was not: ${uploadError.message}`);
        }
      }
      form.reset(); appDialog.close();
      if (state.filter !== "all") state.filter = saved.status;
      stages.get(saved.status).cursors = [null];
      await refreshWorkspace();
    }
    catch (error) { document.querySelector("[data-application-error]").textContent = error.message; }
    finally {
      submitButton.disabled = false;
      if (submitButton.textContent.startsWith("Reading")) submitButton.textContent = "Save changes";
      if (submitButton.textContent.startsWith("Uploading")) submitButton.textContent = submitLabel;
    }
  });
  document.querySelector("[data-cv-form]").addEventListener("submit", async (event) => {
    if (event.submitter?.value === "cancel") return;
    event.preventDefault(); const form = event.currentTarget; document.querySelector("[data-cv-error]").textContent = "";
    try { state.cvs.unshift(await api("/api/cv-versions", { method: "POST", body: new FormData(form) })); form.reset(); renderCvLibrary(); }
    catch (error) { document.querySelector("[data-cv-error]").textContent = error.message; }
  });
  archiveDialog.querySelector("[data-archive-form]").addEventListener("submit", async (event) => {
    if (event.submitter?.value === "cancel") return;
    event.preventDefault();
    const form = event.currentTarget;
    const button = event.submitter;
    button.disabled = true; button.textContent = "Archiving…";
    archiveDialog.querySelector("[data-archive-error]").textContent = "";
    try {
      await api("/api/workspace-archives", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ label: new FormData(form).get("label") }),
      });
      form.reset();
      state.filter = "all";
      stages.forEach(stage => { stage.cursors = [null]; });
      archiveDialog.close();
      await refreshWorkspace();
      await openHistory();
    } catch (error) {
      archiveDialog.querySelector("[data-archive-error]").textContent = error.message;
    } finally {
      button.disabled = false; button.textContent = "Archive and start fresh";
    }
  });
  function setFilter(filter) {
    state.filter = filter;
    renderBoard();
    rememberBoard();
  }
  document.querySelectorAll("[data-filter]").forEach(button => {
    button.onclick = () => setFilter(state.filter === button.dataset.filter ? "all" : button.dataset.filter);
  });
  document.querySelector("[data-clear-filter]").onclick = () => {
    const previous = state.filter;
    setFilter("all");
    document.querySelector(`[data-filter="${previous}"]`).focus();
  };
  document.querySelector("[data-mobile-filter]").onchange = event => setFilter(event.target.value);

  const guide = document.querySelector("[data-guide]");
  try { guide.open = localStorage.getItem("advisory.guide.dismissed") !== "yes"; } catch { /* Storage is optional. */ }
  guide.ontoggle = () => {
    try { localStorage.setItem("advisory.guide.dismissed", guide.open ? "no" : "yes"); } catch { /* Session only. */ }
  };
  document.querySelector("[data-dismiss-guide]").onclick = () => { guide.open = false; guide.querySelector("summary").focus(); };

  let refreshId = 0;
  const pendingStages = new Set();
  let needsCvLibrary = false;
  async function refreshWorkspace(changedStages) {
    if (!changedStages) needsCvLibrary = true;
    for (const status of changedStages || statuses) pendingStages.add(status);
    const request = ++refreshId;
    document.querySelector("[data-open-archive]").disabled = true;
    boardMessage("Loading applications…");
    try {
      const [totals, cvs] = await Promise.all([
        api("/api/applications/totals"),
        needsCvLibrary ? api("/api/cv-versions") : null
      ]);
      if (refreshId !== request) return;
      state.totals = totals;
      if (cvs !== null) {
        state.cvs = cvs;
        renderCvLibrary();
        needsCvLibrary = false;
      }
      renderBoard();
      document.querySelector("[data-open-archive]").disabled = false;
      boardMessage("");
      // A superseded totals request leaves its stages for the latest request.
      const affected = [...pendingStages];
      pendingStages.clear();
      await Promise.all(affected.map(status =>
        loadStage(status, totals[status] === 0 ? [null] : stages.get(status).cursors)
      ));
    } catch (error) {
      if (refreshId === request) boardMessage(`Could not load your workspace. ${error.message}`, true);
    }
  }

  document.querySelector("[data-board-retry]").onclick = () => refreshWorkspace([]);
  function start() {
    refreshWorkspace();
    if (location.hash === "#history") openHistory();
  }
  window.addEventListener("pageshow", event => { if (event.persisted) refreshWorkspace(); });

  const authGate = document.querySelector("[data-auth-gate]");
  if (!authGate) {
    api("/api/session").then(session => { document.querySelector("[data-admin-link]").hidden = session.role !== "admin"; }).catch(() => {});
    start();
  }
  else window.addEventListener("load", () => {
    const clientId = authGate.dataset.clientId;
    const errorNode = authGate.querySelector("[data-auth-error]");
    async function enter(session) {
      if (session.access === "approved") {
        authGate.hidden = true;
        document.querySelector("[data-admin-link]").hidden = session.role !== "admin";
        start(); return;
      }
      const stateNode = authGate.querySelector("[data-access-state]");
      stateNode.hidden = false;
      stateNode.querySelector("[data-access-title]").textContent = session.access === "rejected" ? "Access was not approved" : "Approval is required";
      stateNode.querySelector("[data-access-copy]").textContent = session.access === "rejected" ? "Contact the administrator if you believe this is a mistake." : "Send a request to the administrator. Your private workspace stays locked until approval.";
      const requestButton = stateNode.querySelector("[data-request-access]");
      requestButton.hidden = session.access === "rejected";
      requestButton.onclick = async () => { requestButton.disabled = true; try { await api("/api/access-request", { method: "POST" }); requestButton.textContent = "Request sent"; } catch (error) { requestButton.disabled = false; errorNode.textContent = error.message; } };
    }
    api("/api/session").then(enter).catch(() => {
      if (!clientId || !window.google?.accounts?.id) { errorNode.textContent = "Google sign-in could not be loaded."; return; }
      google.accounts.id.initialize({ client_id: clientId, callback: async (response) => {
        authToken = response.credential; errorNode.textContent = "";
        try {
          const session = await api("/api/session/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ credential: response.credential }) });
          await enter(session);
        } catch (error) { errorNode.textContent = error.message; }
      }});
      google.accounts.id.renderButton(authGate.querySelector("[data-google-signin]"), { theme: "outline", size: "large", shape: "rectangular" });
    });
  });
})();
