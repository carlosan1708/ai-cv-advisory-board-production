(() => {
  let authToken = ""; let versions = []; let activeVersion = null;
  const grid = document.querySelector("[data-cv-grid]"); const empty = document.querySelector("[data-cv-empty]");
  const uploadDialog = document.querySelector("[data-upload-dialog]"); const reviewDialog = document.querySelector("[data-review-dialog]"); const editDialog = document.querySelector("[data-edit-dialog]");
  async function api(url, options = {}) { options.headers = { ...(options.headers || {}), ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}) }; const response = await fetch(url, options); const payload = await response.json().catch(() => ({})); if (!response.ok) { const detail = payload.detail; throw new Error((typeof detail === "object" ? detail.message : detail) || "Something went wrong"); } return payload; }
  function fillList(node, items) { node.replaceChildren(...items.map((item) => { const li = document.createElement("li"); li.textContent = item; return li; })); }
  function render() { grid.replaceChildren(); empty.hidden = versions.length > 0; grid.hidden = versions.length === 0; document.querySelector("[data-cv-count]").textContent = `${versions.length} version${versions.length === 1 ? "" : "s"}`; versions.forEach((version) => { const card = document.querySelector("#cv-card-template").content.firstElementChild.cloneNode(true); card.querySelector("h3").textContent = version.label; card.querySelector(".cv-file-name").textContent = `${version.filename} · ${Math.ceil(version.byte_count / 1024)} KB`; card.querySelector(".cv-version-date").textContent = new Date(version.created_at).toLocaleDateString(undefined,{month:"short",day:"numeric",year:"numeric"}); card.querySelector(".cv-lineage").textContent = version.parent_version_id ? "Revised from an earlier library version" : "Original upload"; card.querySelector("[data-review]").onclick = () => review(version); card.querySelector("[data-edit]").onclick = () => edit(version); const download = card.querySelector("[data-download]"); download.href = `/api/cv-versions/${version.id}/download`; download.onclick = async (event) => { if (!authToken) return; event.preventDefault(); const response = await fetch(download.href,{headers:{Authorization:`Bearer ${authToken}`}}); if (!response.ok) return; const objectUrl = URL.createObjectURL(await response.blob()); const link = document.createElement("a"); link.href = objectUrl; link.download = version.filename; link.click(); URL.revokeObjectURL(objectUrl); }; grid.append(card); }); }
  async function load() {
    const node = document.querySelector("[data-loading-workspace]");
    try {
      versions = await api("/api/cv-versions");
      render();
      node.hidden = true;
    } catch (error) { window.AdvisoryWorkspace.loadError(node, error, load); }
  }
  async function review(version) { activeVersion = version; reviewDialog.showModal(); reviewDialog.querySelector("[data-review-title]").textContent = version.label; reviewDialog.querySelector("[data-review-loading]").hidden = false; reviewDialog.querySelector("[data-review-result]").hidden = true; reviewDialog.querySelector("[data-review-error]").textContent = ""; try { const {review: result} = await api(`/api/cv-versions/${version.id}/ai-review`,{method:"POST"}); reviewDialog.querySelector("[data-review-score]").textContent = result.quality_score; reviewDialog.querySelector("[data-review-summary]").textContent = result.summary; fillList(reviewDialog.querySelector("[data-review-strengths]"),result.strengths); fillList(reviewDialog.querySelector("[data-review-gaps]"),result.improvement_areas); fillList(reviewDialog.querySelector("[data-review-actions]"),result.next_actions); reviewDialog.querySelector("[data-review-result]").hidden = false; } catch(error) { reviewDialog.querySelector("[data-review-error]").textContent = error.message; } finally { reviewDialog.querySelector("[data-review-loading]").hidden = true; } }
  async function edit(version) {
    activeVersion = version;
    const isCurrent = openEditor();
    const form = editDialog.querySelector("[data-edit-form]");
    const save = form.querySelector("button[type=submit]");
    const feedback = form.querySelector("[data-edit-error]");
    form.elements.source_id.value = version.id;
    form.elements.label.value = `${version.label} · revised`;
    form.elements.cv_text.value = "";
    form.elements.cv_text.disabled = true;
    save.disabled = true;
    feedback.textContent = "Loading CV content…";
    async function readSource() {
      try {
        const detail = await api(`/api/cv-versions/${version.id}`);
        if (!isCurrent()) return;
        form.elements.cv_text.value = detail.extracted_text;
        form.elements.cv_text.disabled = false;
        save.disabled = false;
        feedback.textContent = "";
      } catch (error) {
        if (isCurrent()) window.AdvisoryWorkspace.loadError(feedback, error, readSource);
      }
    }
    await readSource();
  }
  document.querySelectorAll('dialog button[value="cancel"]').forEach((button)=>button.onclick=(event)=>{event.preventDefault();button.closest("dialog").close();});
  function versionForm(dialog, endpoint, feedback) {
    const form = dialog.querySelector("form");
    const button = form.querySelector("button[type=submit]");
    const label = button.textContent;
    let opening = 0;
    form.onsubmit = async event => {
      if (event.submitter?.value === "cancel") return;
      event.preventDefault();
      if (button.disabled) return;
      const submitted = opening;
      const isCurrent = () => dialog.open && opening === submitted;
      button.disabled = true;
      button.textContent = "Saving…";
      feedback.textContent = "";
      try {
        versions.unshift(await api(endpoint(form), { method: "POST", body: new FormData(form) }));
        render();
        if (isCurrent()) {
          form.reset();
          dialog.close();
        }
      } catch (error) {
        if (isCurrent()) feedback.textContent = error.message;
      } finally {
        if (isCurrent()) {
          button.disabled = false;
          button.textContent = label;
        }
      }
    };
    return () => {
      const current = ++opening;
      button.textContent = label;
      button.disabled = false;
      feedback.textContent = "";
      dialog.showModal();
      return () => dialog.open && opening === current;
    };
  }
  const openUpload = versionForm(uploadDialog, () => "/api/cv-versions", uploadDialog.querySelector("[data-upload-error]"));
  const openEditor = versionForm(editDialog, form => `/api/cv-versions/${form.elements.source_id.value}/revisions`, editDialog.querySelector("[data-edit-error]"));
  document.querySelectorAll("[data-open-upload]").forEach(button => { button.onclick = openUpload; });
  document.querySelector("[data-edit-from-review]").onclick=()=>{reviewDialog.close();if(activeVersion)edit(activeVersion);};
  const gate=document.querySelector("[data-auth-gate]"); async function enter(){const session=await api("/api/session");if(session.access!=="approved")throw new Error("Workspace access is not approved");if(session.role==="admin")document.querySelector("[data-admin-link]").hidden=false;if(gate)gate.hidden=true;await load();}
  if(!gate)enter().catch((error)=>{window.AdvisoryWorkspace.loadError(document.querySelector("[data-loading-workspace]"),error,enter);}); else window.addEventListener("load",()=>{const errorNode=gate.querySelector("[data-auth-error]");api("/api/session").then(async(session)=>{if(session.access!=="approved")throw new Error("Workspace access is not approved");if(session.role==="admin")document.querySelector("[data-admin-link]").hidden=false;gate.hidden=true;await load();}).catch(()=>{if(!window.google?.accounts?.id){errorNode.textContent="Google sign-in could not be loaded.";return;}google.accounts.id.initialize({client_id:gate.dataset.clientId,callback:async(response)=>{authToken=response.credential;try{const session=await api("/api/session/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({credential:response.credential})});if(session.access==="approved"){if(session.role==="admin")document.querySelector("[data-admin-link]").hidden=false;gate.hidden=true;await load();return;}const state=gate.querySelector("[data-access-state]");state.hidden=false;state.querySelector("[data-access-title]").textContent="Approval is required";state.querySelector("[data-access-copy]").textContent="Request access from the workspace administrator.";state.querySelector("[data-request-access]").onclick=async()=>{await api("/api/access-request",{method:"POST"});state.querySelector("[data-request-access]").textContent="Request sent";};}catch(error){errorNode.textContent=error.message;}}});google.accounts.id.renderButton(gate.querySelector("[data-google-signin]"),{theme:"outline",size:"large"});});});
})();
