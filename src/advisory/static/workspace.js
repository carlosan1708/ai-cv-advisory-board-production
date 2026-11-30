window.AdvisoryWorkspace = (() => {
  function loadError(node, error, retry) {
    node.hidden = false;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "text-action";
    button.textContent = "Retry";
    button.onclick = async () => {
      button.disabled = true;
      node.firstChild.textContent = "Loading… ";
      try { await retry(); }
      catch (exc) { loadError(node, exc, retry); }
    };
    node.replaceChildren(document.createTextNode(`${error.message} `), button);
  }

  // Load a bounded set of options. A bookmarked application may be much older.
  function applicationPicker(api, append) {
    const button = document.querySelector("[data-more-applications]");
    const message = document.querySelector("[data-picker-status]");
    let cursor = null;
    button.onclick = async () => {
      button.disabled = true;
      message.textContent = "Loading applications…";
      try {
        const page = await api(`/api/applications/page?cursor=${encodeURIComponent(cursor)}`);
        append(page.items);
        cursor = page.next_cursor;
        button.hidden = !cursor;
        message.textContent = `${page.items.length} more applications loaded.`;
        if (!cursor) document.querySelector("[data-application-select], [data-practice-application]").focus();
      } catch (error) {
        message.textContent = `Could not load applications. ${error.message} Try again.`;
      } finally { button.disabled = false; }
    };
    return async () => {
      const page = await api("/api/applications/page");
      const url = new URL(location.href);
      const id = url.searchParams.get("application");
      let requested = page.items.find(item => item.id === id);
      if (id && !requested) {
        try {
          requested = await api(`/api/applications/${encodeURIComponent(id)}`);
          page.items.unshift(requested);
        } catch (error) {
          if (error.status !== 404) throw error;
          document.querySelector("[data-bookmark-notice]").hidden = false;
          url.searchParams.delete("application");
          history.replaceState(history.state, "", url);
        }
      }
      cursor = page.next_cursor;
      button.hidden = !cursor;
      return { items: page.items, requested, missingBookmark: Boolean(id && !requested) };
    };
  }

  document.querySelectorAll('[role="tablist"]').forEach(list => {
    list.addEventListener("keydown", event => {
      const tabs = [...list.querySelectorAll('[role="tab"]:not([hidden]):not(:disabled)')];
      const current = tabs.indexOf(event.target);
      if (current < 0) return;
      const index = { ArrowRight: current + 1, ArrowLeft: current - 1, Home: 0, End: tabs.length - 1 }[event.key];
      if (index === undefined) return;
      event.preventDefault();
      const target = tabs[(index + tabs.length) % tabs.length];
      target.focus();
      target.click();
    });
  });
  return { loadError, applicationPicker };
})();
