// Streamlit bridge (16 Dec 2026). The Streamlit app shows this very page inside a Streamlit component.
// There is no /api/ server there, so when the page runs inside Streamlit, every fetch("/api/...") is passed
// to Python (streamlit_app.py -> webapp/routes.py) and the answer comes back the same way. On Vercel this
// file does nothing: Streamlit adds ?streamlitUrl= to the component's address, and Vercel never does.
"use strict";
(function () {
  if (!/[?&]streamlitUrl=/.test(location.search) || window.parent === window) return;
  document.documentElement.classList.add("in-streamlit");
  const post = (type, extra) => window.parent.postMessage({ isStreamlitMessage: true, type, ...extra }, "*");
  const queue = [];          // requests not yet sent to Python, one at a time
  let current = null;        // the request Python is working on
  let seq = 0;
  let ready = false;         // Streamlit has drawn the component once, so it can take values
  const realFetch = window.fetch.bind(window);

  function pump() {
    if (!ready || current || !queue.length) return;
    current = queue.shift();
    post("streamlit:setComponentValue", { value: { id: current.id, path: current.path, body: current.body }, dataType: "json" });
  }
  window.fetch = function (input, init) {
    const url = typeof input === "string" ? input : input.url;
    if (!/^\/api\//.test(url)) return realFetch(input, init);
    return new Promise((resolve, reject) => {
      let body = null;
      try { body = init && init.body ? JSON.parse(init.body) : null; } catch (e) { return reject(e); }
      queue.push({ id: `${Date.now()}-${++seq}`, path: url, body, resolve });
      pump();
    });
  };
  window.addEventListener("message", (ev) => {
    const d = ev.data || {};
    if (d.type !== "streamlit:render") return;
    if (!ready) { ready = true; pump(); }
    const r = d.args && d.args.reply;
    if (!r || !current || r.id !== current.id) return;
    const done = current;
    current = null;
    done.resolve(new Response(JSON.stringify(r.data), { status: r.status, headers: { "Content-Type": "application/json" } }));
    pump();
  });
  // The page fills the browser window: streamlit_app.py stretches this frame to the window's height.
  const size = () => { let h = 800; try { h = window.parent.innerHeight; } catch (e) { /* cross-origin */ } post("streamlit:setFrameHeight", { height: h }); };
  post("streamlit:componentReady", { apiVersion: 1 });
  size();
  window.addEventListener("resize", size);
})();
