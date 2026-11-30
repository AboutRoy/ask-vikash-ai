/*!
 * Ask Vikash AI - chat widget for vikashkumarroy.com (Blogger)
 * Embed:  <script src="https://YOUR-SERVICE.onrender.com/widget.js" defer></script>
 * Inline mode (e.g. on a dedicated "Ask AI" page): add <div id="vkr-ai-inline"></div> above the script tag.
 * Optional attributes on the script tag: data-title="..." data-button="..." data-position="left"
 *   data-contact="off" hides the "Ask Vikash directly" link; data-contact-label="..." changes its text
 */
(function () {
  if (window.__vkrAiLoaded) return;
  window.__vkrAiLoaded = true;

  var script = document.currentScript || (function () {
    var s = document.querySelectorAll('script[src*="widget.js"]');
    return s[s.length - 1];
  })();
  var BASE = new URL(script.src).origin;
  var API = BASE + "/chat";
  var TITLE = script.getAttribute("data-title") || "Ask Vikash AI";
  var BUTTON = script.getAttribute("data-button") || "💬 Ask Vikash AI";
  var LEFT = script.getAttribute("data-position") === "left";
  var STORE = "vkr-ai-chat-v1";
  var CONTACT_ON = script.getAttribute("data-contact") !== "off";
  var CONTACT_LABEL = script.getAttribute("data-contact-label") || "Need hands-on help? \uD83D\uDCE9 Ask Vikash directly";
  var SUGGESTIONS = [
    "Design: how many Cloud Connectors per resource location?",
    "Deploy: steps to create an MCS machine catalog on Azure",
    "Troubleshoot: VDA shows Unregistered in Citrix DaaS",
    "Troubleshoot: slow logon with FSLogix profiles",
    "Blog: what has Vikash written about StoreFront?"
  ];

  // ------------------------------------------------------------------ styles
  var css = [
    ".vkr-ai,.vkr-ai *{box-sizing:border-box;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif}",
    ".vkr-ai-btn{position:fixed;bottom:20px;" + (LEFT ? "left" : "right") + ":20px;z-index:99998;border:0;border-radius:28px;padding:13px 18px;background:#0b5cad;color:#fff;font-size:15px;font-weight:600;box-shadow:0 6px 20px rgba(0,0,0,.25);cursor:pointer}",
    ".vkr-ai-btn:hover{background:#094a8c}",
    ".vkr-ai-panel{position:fixed;bottom:84px;" + (LEFT ? "left" : "right") + ":20px;z-index:99999;width:400px;max-width:calc(100vw - 24px);height:620px;max-height:calc(100vh - 110px);background:#fff;color:#1d2430;border-radius:14px;box-shadow:0 12px 40px rgba(0,0,0,.28);display:none;flex-direction:column;overflow:hidden}",
    ".vkr-ai-panel.open{display:flex}",
    ".vkr-ai-inline .vkr-ai-panel{position:static;display:flex;width:100%;max-width:100%;height:680px;max-height:none;box-shadow:0 2px 14px rgba(0,0,0,.12);border:1px solid #e3e7ee}",
    ".vkr-ai-head{background:#0b5cad;color:#fff;padding:12px 14px;display:flex;align-items:center;gap:8px}",
    ".vkr-ai-head b{flex:1;font-size:15px}",
    ".vkr-ai-head button{background:rgba(255,255,255,.15);border:0;color:#fff;border-radius:6px;padding:5px 9px;font-size:12px;cursor:pointer}",
    ".vkr-ai-log{flex:1;overflow-y:auto;padding:14px;background:#f6f8fb;font-size:14px;line-height:1.5}",
    ".vkr-ai-msg{margin:0 0 12px;max-width:100%}",
    ".vkr-ai-user{margin-left:auto;background:#0b5cad;color:#fff;padding:9px 12px;border-radius:12px 12px 2px 12px;width:fit-content;max-width:88%;white-space:pre-wrap;word-wrap:break-word}",
    ".vkr-ai-bot{background:#fff;border:1px solid #e3e7ee;padding:10px 12px;border-radius:12px 12px 12px 2px;word-wrap:break-word}",
    ".vkr-ai-bot p{margin:0 0 8px}.vkr-ai-bot ul,.vkr-ai-bot ol{margin:0 0 8px;padding-left:20px}.vkr-ai-bot li{margin:2px 0}",
    ".vkr-ai-bot .vkr-h{font-weight:700;margin-top:6px}",
    ".vkr-ai-bot code{background:#eef2f7;padding:1px 4px;border-radius:4px;font-family:Consolas,Menlo,monospace;font-size:12.5px}",
    ".vkr-ai-bot pre{background:#1e2533;color:#e6edf3;padding:10px;border-radius:8px;overflow-x:auto;margin:0 0 8px}",
    ".vkr-ai-bot pre code{background:none;color:inherit;padding:0}",
    ".vkr-ai-bot a{color:#0b5cad}",
    ".vkr-cite{display:inline-block;font-size:10.5px;line-height:15px;min-width:16px;text-align:center;background:#e2ecf8;color:#0b5cad!important;border-radius:8px;padding:0 4px;margin:0 1px;text-decoration:none;vertical-align:1px}",
    ".vkr-ai-status{color:#6a7382;font-style:italic;font-size:13px}",
    ".vkr-ai-src{margin-top:8px;border-top:1px solid #eef1f5;padding-top:6px;font-size:12px}",
    ".vkr-ai-src div{margin:2px 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".vkr-ai-src a{text-decoration:none}.vkr-ai-src span{color:#8a93a3}",
    ".vkr-ai-src .vkr-blog{display:inline-block;background:#fff3d6;color:#8a5a00;border-radius:6px;padding:0 5px;margin-right:4px;font-size:10.5px;font-weight:600}",
    ".vkr-cite.vkr-cite-blog{background:#fff3d6;color:#8a5a00!important}",
    ".vkr-ai-chips{display:flex;flex-direction:column;gap:6px}",
    ".vkr-ai-chips button{text-align:left;background:#fff;border:1px solid #cfd8e6;border-radius:10px;padding:8px 10px;font-size:13px;color:#1d2430;cursor:pointer}",
    ".vkr-ai-chips button:hover{border-color:#0b5cad}",
    ".vkr-ai-form{display:flex;gap:8px;padding:10px;border-top:1px solid #e3e7ee;background:#fff}",
    ".vkr-ai-form textarea{flex:1;resize:none;border:1px solid #cfd8e6;border-radius:10px;padding:9px 10px;font-size:14px;height:44px;max-height:120px;outline:none;color:#1d2430;background:#fff}",
    ".vkr-ai-form textarea:focus{border-color:#0b5cad}",
    ".vkr-ai-form button{border:0;background:#0b5cad;color:#fff;border-radius:10px;padding:0 16px;font-weight:600;cursor:pointer}",
    ".vkr-ai-form button:disabled{opacity:.5;cursor:default}",
    ".vkr-ai-foot{font-size:11px;color:#8a93a3;text-align:center;padding:0 10px 8px;background:#fff}",
    ".vkr-ai-off{margin:40px 12px;text-align:center;color:#1d2430}.vkr-ai-off b{display:block;font-size:16px;margin-bottom:6px}",
    ".vkr-ai-cta{background:#f0f6ff;border-top:1px solid #e3e7ee;text-align:center;padding:7px 10px;font-size:13px}",
    ".vkr-ai-cta a{color:#0b5cad;font-weight:600;text-decoration:none;cursor:pointer}",
    ".vkr-ai-lead{background:#fff;border:1px solid #cfd8e6;border-radius:12px;padding:12px;margin:0 0 12px}",
    ".vkr-ai-lead b{display:block;margin-bottom:6px}.vkr-ai-lead p{margin:0 0 8px;font-size:13px;color:#4a5363}",
    ".vkr-ai-lead input[type=text],.vkr-ai-lead input[type=email],.vkr-ai-lead textarea{width:100%;border:1px solid #cfd8e6;border-radius:8px;padding:7px 9px;font-size:13.5px;margin:0 0 7px;color:#1d2430;background:#fff}",
    ".vkr-ai-lead textarea{height:90px;resize:vertical}",
    ".vkr-ai-lead label{display:flex;gap:6px;align-items:flex-start;font-size:12px;color:#4a5363;margin:2px 0 8px}",
    ".vkr-ai-lead .vkr-hp{position:absolute;left:-9999px;width:1px;height:1px;opacity:0}",
    ".vkr-ai-lead .vkr-row{display:flex;gap:8px}.vkr-ai-lead button{border:0;border-radius:8px;padding:8px 14px;font-weight:600;cursor:pointer}",
    ".vkr-ai-lead .vkr-go{background:#0b5cad;color:#fff}.vkr-ai-lead .vkr-no{background:#eef1f5;color:#1d2430}",
    ".vkr-ai-lead .vkr-err{color:#b00020;font-size:12.5px;margin:0 0 6px}",
    "@media (max-width:520px){.vkr-ai-panel:not(.vkr-inline-panel){right:0;left:0;bottom:0;width:100vw;max-width:100vw;height:100vh;max-height:100vh;border-radius:0}}"
  ].join("");
  var style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  // ------------------------------------------------------------------ safe mini-markdown
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function safeUrl(u) { return /^https?:\/\//i.test(u) ? u : "#"; }
  function inline(s, sources) { // s is already escaped
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener nofollow">$1</a>');
    s = s.replace(/\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]/g, function (m, list) {
      return list.split(",").map(function (n) {
        var src = sources[parseInt(n, 10) - 1];
        if (!src) return "";
        return '<a class="vkr-cite' + (src.blog ? " vkr-cite-blog" : "") + '" href="' + esc(safeUrl(src.url)) + '" target="_blank" rel="noopener nofollow" title="' +
          esc(src.title) + '">' + parseInt(n, 10) + "</a>";
      }).join("");
    });
    return s;
  }
  function md(text, sources) {
    var out = [], lines = String(text).split("\n"), inCode = false, code = [], list = null, m;
    function closeList() { if (list) { out.push("</" + list + ">"); list = null; } }
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      if (/^\s*```/.test(line)) {
        if (inCode) { out.push("<pre><code>" + esc(code.join("\n")) + "</code></pre>"); code = []; inCode = false; }
        else { closeList(); inCode = true; }
        continue;
      }
      if (inCode) { code.push(line); continue; }
      if ((m = line.match(/^\s*#{1,4}\s+(.*)/))) {
        closeList(); out.push('<p class="vkr-h">' + inline(esc(m[1]), sources) + "</p>");
      } else if ((m = line.match(/^\s*[-*•]\s+(.*)/))) {
        if (list !== "ul") { closeList(); out.push("<ul>"); list = "ul"; }
        out.push("<li>" + inline(esc(m[1]), sources) + "</li>");
      } else if ((m = line.match(/^\s*(\d+)[.)]\s+(.*)/))) {
        if (list !== "ol") { closeList(); out.push("<ol>"); list = "ol"; }
        out.push('<li value="' + parseInt(m[1], 10) + '">' + inline(esc(m[2]), sources) + "</li>");
      } else if (line.trim()) {
        closeList(); out.push("<p>" + inline(esc(line), sources) + "</p>");
      } // blank lines keep lists open so numbering continues
    }
    if (inCode) out.push("<pre><code>" + esc(code.join("\n")) + "</code></pre>");
    closeList();
    return out.join("");
  }

  // ------------------------------------------------------------------ DOM
  function el(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  }
  var inlineHost = document.getElementById("vkr-ai-inline");
  var root = el("div", "vkr-ai" + (inlineHost ? " vkr-ai-inline" : ""));
  var panel = el("div", "vkr-ai-panel" + (inlineHost ? " vkr-inline-panel" : ""));
  var head = el("div", "vkr-ai-head");
  head.appendChild(el("b", null, esc(TITLE)));
  var newBtn = el("button", null, "New chat");
  head.appendChild(newBtn);
  var closeBtn = null;
  if (!inlineHost) { closeBtn = el("button", null, "✕"); closeBtn.setAttribute("aria-label", "Close"); head.appendChild(closeBtn); }
  var log = el("div", "vkr-ai-log");
  var form = el("form", "vkr-ai-form");
  var input = el("textarea");
  input.placeholder = "Ask about Citrix DaaS design, deployment or troubleshooting…";
  input.maxLength = 1500;
  var send = el("button", null, "Send");
  send.type = "submit";
  form.appendChild(input); form.appendChild(send);
  var foot = el("div", "vkr-ai-foot", "AI answers from this blog and public web sources. Verify before changing production.<br>" +
    "Questions and approximate location (city/country) are logged to improve this service.<br>" +
    "Independent project, not affiliated with Citrix or Cloud Software Group. Citrix® is a trademark of Cloud Software Group, Inc.");
  var cta = el("div", "vkr-ai-cta");
  var ctaLink = el("a", null, esc(CONTACT_LABEL));
  ctaLink.setAttribute("role", "button"); ctaLink.tabIndex = 0;
  cta.appendChild(ctaLink);
  panel.appendChild(head); panel.appendChild(log);
  if (CONTACT_ON) panel.appendChild(cta);
  panel.appendChild(form); panel.appendChild(foot);
  root.appendChild(panel);

  var openBtn = null;
  if (inlineHost) {
    inlineHost.appendChild(root);
  } else {
    openBtn = el("button", "vkr-ai-btn", esc(BUTTON));
    root.appendChild(openBtn);
    document.body.appendChild(root);
    openBtn.onclick = function () { panel.classList.toggle("open"); if (panel.classList.contains("open")) input.focus(); };
    closeBtn.onclick = function () { panel.classList.remove("open"); };
  }

  // ------------------------------------------------------------------ state
  var history = []; // [{role, content, sources}]
  var busy = false;
  var unavailable = false;
  function setUnavailable(msg) {
    unavailable = true; leadOpen = null;
    log.innerHTML = '<div class="vkr-ai-off"><b>⚠️ ' + esc(msg || "This page is not available until further notice.") +
      "</b>Please check back later." + (CONTACT_ON ? " You can still send your question to Vikash using the link below." : "") + "</div>";
    input.disabled = true; send.disabled = true;
    input.placeholder = "Temporarily unavailable";
  }
  function save() { try { sessionStorage.setItem(STORE, JSON.stringify(history.slice(-20))); } catch (e) {} }
  function load() { try { history = JSON.parse(sessionStorage.getItem(STORE) || "[]") || []; } catch (e) { history = []; } }

  function sourcesHtml(sources) {
    if (!sources || !sources.length) return "";
    return '<div class="vkr-ai-src"><b>Sources</b>' + sources.map(function (s, i) {
      return '<div>' + (i + 1) + '. ' + (s.blog ? '<span class="vkr-blog">📘 From the blog</span>' : "") + '<a href="' + esc(safeUrl(s.url)) + '" target="_blank" rel="noopener nofollow">' +
        esc(s.title) + '</a> <span>' + esc(s.blog && s.published ? s.published : s.host) + '</span></div>';
    }).join("") + "</div>";
  }
  function addUser(text) {
    var d = el("div", "vkr-ai-msg vkr-ai-user"); d.textContent = text; log.appendChild(d); scroll();
  }
  function addBot() { var d = el("div", "vkr-ai-msg vkr-ai-bot"); log.appendChild(d); scroll(); return d; }
  function renderBot(node, text, sources, status) {
    node.innerHTML = (text ? md(text, sources || []) : "") +
      (status ? '<div class="vkr-ai-status">' + esc(status) + "</div>" : "") + sourcesHtml(sources);
  }
  function scroll() { log.scrollTop = log.scrollHeight; }
  function welcome() {
    log.innerHTML = ""; leadOpen = null;
    var w = addBot();
    w.innerHTML = "<p>Hi! I search <strong>Vikash's blog posts</strong> and the web (Citrix docs and KBs, Microsoft/AWS/GCP docs, " +
      "expert blogs) and give you one consolidated answer with sources. Ask about <strong>design, deployment or " +
      "troubleshooting</strong> of Citrix DaaS.</p>";
    var chips = el("div", "vkr-ai-chips");
    SUGGESTIONS.forEach(function (q) {
      var b = el("button"); b.type = "button"; b.textContent = q;
      b.onclick = function () { input.value = q.replace(/^\w+:\s*/, ""); form.requestSubmit ? form.requestSubmit() : submit(); };
      chips.appendChild(b);
    });
    w.appendChild(chips);
  }
  function restore() {
    load();
    if (!history.length) { welcome(); return; }
    log.innerHTML = "";
    history.forEach(function (m) {
      if (m.role === "user") addUser(m.content); else renderBot(addBot(), m.content, m.sources);
    });
  }

  // ------------------------------------------------------------------ streaming request
  function submit(ev) {
    if (ev) ev.preventDefault();
    var q = input.value.trim();
    if (!q || busy || unavailable) return;
    if (history.length === 0) log.innerHTML = "";
    busy = true; send.disabled = true; input.value = "";
    addUser(q);
    history.push({ role: "user", content: q });
    var node = addBot(), text = "", sources = [], status = "Thinking…";
    renderBot(node, text, sources, status);

    var payload = history.slice(-8).map(function (m) { return { role: m.role, content: String(m.content).slice(0, 6000) }; });
    fetch(API, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: payload, page: location.origin + location.pathname }) })
      .then(function (res) {
        if (res.status === 503) {
          return res.json().catch(function () { return {}; }).then(function (j) {
            history.pop(); setUnavailable(j && j.detail); text = ""; throw null;
          });
        }
        if (!res.ok) {
          return res.json().catch(function () { return {}; }).then(function (j) {
            throw new Error((j && typeof j.detail === "string") ? j.detail : "The assistant is unavailable right now. Please try again shortly.");
          });
        }
        var reader = res.body.getReader(), dec = new TextDecoder(), buf = "";
        function handle(block) {
          var evName = "message", data = "";
          block.split("\n").forEach(function (l) {
            if (l.indexOf("event:") === 0) evName = l.slice(6).trim();
            else if (l.indexOf("data:") === 0) data += l.slice(5).trim();
          });
          var val; try { val = JSON.parse(data); } catch (e) { return; }
          if (evName === "status") status = val;
          else if (evName === "sources") sources = val || [];
          else if (evName === "token") { text += val; status = ""; }
          else if (evName === "error") { status = ""; text += (text ? "\n\n" : "") + "⚠️ " + val; }
          else if (evName === "unavailable") { setUnavailable(val); text = ""; return; }
          else if (evName === "done") status = "";
          renderBot(node, text, sources, status);
          scroll();
        }
        function pump() {
          return reader.read().then(function (r) {
            if (r.done) { if (buf.trim()) handle(buf); return; }
            buf += dec.decode(r.value, { stream: true });
            var parts = buf.split("\n\n"); buf = parts.pop();
            parts.forEach(handle);
            return pump();
          });
        }
        return pump();
      })
      .catch(function (err) {
        if (err === null || unavailable) return;
        text += (text ? "\n\n" : "") + "⚠️ " + (err && err.message ? err.message : "Network error.");
      })
      .then(function () {
        if (unavailable) { history = history.filter(function (m) { return m.content; }); save(); busy = false; return; }
        renderBot(node, text, sources, "");
        if (text) history.push({ role: "assistant", content: text, sources: sources });
        else history.pop();
        save();
        busy = false; send.disabled = false; input.focus(); scroll();
      });
  }

  // ------------------------------------------------------------------ "Ask Vikash directly" form
  var leadOpen = null;
  function lastQuestion() {
    for (var i = history.length - 1; i >= 0; i--) if (history[i].role === "user") return history[i].content;
    return "";
  }
  function openLead() {
    if (leadOpen) { leadOpen.scrollIntoView({ behavior: "smooth", block: "nearest" }); return; }
    var card = el("div", "vkr-ai-lead");
    card.innerHTML = "<b>\uD83D\uDCE9 Ask Vikash directly</b>" +
      "<p>Describe your problem and Vikash will reply to you by email. Your chat with the assistant is included so you don't have to repeat yourself.</p>" +
      '<div class="vkr-err" style="display:none"></div>' +
      '<input type="text" name="name" placeholder="Your name" maxlength="100">' +
      '<input type="email" name="email" placeholder="Work email" maxlength="200">' +
      '<input type="text" name="company" placeholder="Company (optional)" maxlength="150">' +
      '<textarea name="message" maxlength="3000" placeholder="What do you need help with? Environment, versions, what you have tried..."></textarea>' +
      '<input type="text" name="website" class="vkr-hp" tabindex="-1" autocomplete="off" aria-hidden="true">' +
      '<label><input type="checkbox" name="consent"> I agree that Vikash may contact me by email about this request.</label>' +
      '<div class="vkr-row"><button type="button" class="vkr-go">Send to Vikash</button><button type="button" class="vkr-no">Cancel</button></div>';
    var q = function (n) { return card.querySelector('[name="' + n + '"]'); };
    var err = card.querySelector(".vkr-err");
    var lq = lastQuestion();
    if (lq) q("message").value = lq;
    function fail(m) { err.textContent = m; err.style.display = "block"; }
    card.querySelector(".vkr-no").onclick = function () { card.remove(); leadOpen = null; };
    card.querySelector(".vkr-go").onclick = function () {
      var name = q("name").value.trim(), email = q("email").value.trim(), message = q("message").value.trim();
      if (!name) return fail("Please enter your name.");
      if (!/^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$/.test(email)) return fail("Please enter a valid email address.");
      if (message.length < 5) return fail("Please describe what you need help with.");
      if (!q("consent").checked) return fail("Please tick the box so Vikash can reply to you.");
      var btn = card.querySelector(".vkr-go"); btn.disabled = true; btn.textContent = "Sending\u2026"; err.style.display = "none";
      var transcript = history.slice(-6).map(function (m) { return { role: m.role, content: String(m.content).slice(0, 4000) }; });
      fetch(BASE + "/contact", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name, email: email, company: q("company").value.trim(), message: message,
          consent: true, website: q("website").value, page: location.origin + location.pathname, transcript: transcript }) })
        .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (res) {
          if (!res.ok) { btn.disabled = false; btn.textContent = "Send to Vikash";
            return fail(typeof res.j.detail === "string" ? res.j.detail : "Couldn't send. Please try again."); }
          card.innerHTML = "<b>\u2705 Sent!</b><p>Thanks, " + esc(name) + ". Vikash will reply to <strong>" + esc(email) +
            "</strong> by email.</p>";
          leadOpen = null;
        })
        .catch(function () { btn.disabled = false; btn.textContent = "Send to Vikash"; fail("Network error. Please try again."); });
    };
    log.appendChild(card); leadOpen = card;
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
    q(lq ? "name" : "message").focus();
  }
  ctaLink.onclick = openLead;
  ctaLink.onkeydown = function (e) { if (e.key === "Enter") openLead(); };

  form.addEventListener("submit", submit);
  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); }
  });
  newBtn.onclick = function () { if (busy || unavailable) return; history = []; save(); welcome(); };
  restore();
  fetch(BASE + "/status").then(function (r) { return r.json(); }).then(function (j) {
    if (j && j.available === false) setUnavailable(j.message);
  }).catch(function () {});
})();
