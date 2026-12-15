function renderControlRoomHTML() {
  return [
    '<!DOCTYPE html>',
    '<html lang="hi">',
    '<head>',
    '  <meta charset="UTF-8">',
    '  <meta name="viewport" content="width=device-width, initial-scale=1.0">',
    '  <title>USA STORY SHORTS • CONTROL ROOM</title>',
    '  <link href="https://fonts.googleapis.com/css2?family=Teko:wght@600;700&family=Noto+Sans+Devanagari:wght@400;600;700;900&display=swap" rel="stylesheet">',
    '  <style>',
    '    * { box-sizing: border-box; margin: 0; padding: 0; }',
    '    body { background: radial-gradient(circle at 50% 10%, #0d213f 0%, #070c1a 55%, #020308 100%); color: #f8fafc; font-family: "Noto Sans Devanagari", system-ui, sans-serif; min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 16px; }',
    '    .panel { background: linear-gradient(180deg, rgba(15, 23, 42, 0.96) 0%, rgba(8, 12, 24, 0.98) 100%); border: 2px solid #06b6d4; border-radius: 22px; width: 100%; max-width: 550px; padding: 26px 22px; box-shadow: 0 25px 70px rgba(0,0,0,0.9), 0 0 40px rgba(6, 182, 212, 0.25); text-align: center; }',
    '    .badge { display: inline-flex; align-items: center; gap: 7px; background: linear-gradient(90deg, #0284c7, #06b6d4); color: #fff; font-size: 11px; font-weight: 900; padding: 5px 14px; border-radius: 99px; letter-spacing: 0.8px; margin-bottom: 10px; }',
    '    .dot { width: 8px; height: 8px; background: #22c55e; border-radius: 50%; animation: pulse 1.2s infinite; }',
    '    @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }',
    '    h1 { font-family: "Teko", sans-serif; font-size: 38px; letter-spacing: 1.5px; line-height: 1; color: #38bdf8; margin-bottom: 6px; text-transform: uppercase; }',
    '    .subtitle { color: #94a3b8; font-size: 13px; margin-bottom: 18px; }',
    '    .info-card { background: rgba(255, 255, 255, 0.04); border: 1px solid rgba(56, 189, 248, 0.22); border-radius: 14px; padding: 13px 15px; font-size: 13px; color: #e2e8f0; margin-bottom: 18px; text-align: left; line-height: 1.75; }',
    '    .info-card span { color: #34d399; font-weight: 700; }',
    '    .btn-group { display: flex; flex-direction: column; gap: 11px; margin-bottom: 16px; }',
    '    .btn { width: 100%; border: none; border-radius: 14px; padding: 14px 16px; font-size: 15px; font-weight: 900; cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 9px; transition: transform 0.2s, filter 0.2s; font-family: "Noto Sans Devanagari", sans-serif; color: #ffffff; }',
    '    .btn-sched { background: linear-gradient(135deg, #0284c7 0%, #2563eb 100%); border: 1.5px solid #38bdf8; box-shadow: 0 6px 20px rgba(37, 99, 235, 0.4); }',
    '    .btn-pub { background: linear-gradient(135deg, #10b981 0%, #059669 100%); border: 1.5px solid #34d399; box-shadow: 0 6px 20px rgba(16, 185, 129, 0.35); }',
    '    .btn-priv { background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%); border: 1.5px solid #fbbf24; box-shadow: 0 6px 20px rgba(245, 158, 11, 0.3); }',
    '    .btn:hover { transform: translateY(-2px); filter: brightness(1.08); }',
    '    .btn:disabled { opacity: 0.6; cursor: not-allowed; transform: none !important; }',
    '    .status-box { min-height: 54px; background: #050811; border-radius: 12px; padding: 13px 15px; font-size: 13.5px; display: flex; flex-direction: column; align-items: center; justify-content: center; border: 1px solid #1e293b; margin-bottom: 16px; line-height: 1.5; }',
    '    .links { display: flex; flex-wrap: wrap; justify-content: center; gap: 14px; font-size: 12.5px; border-top: 1px solid rgba(255,255,255,0.1); padding-top: 14px; }',
    '    .links a { color: #60a5fa; text-decoration: none; font-weight: 700; }',
    '  </style>',
    '</head>',
    '<body>',
    '  <div class="panel">',
    '    <div class="badge"><div class="dot"></div> DIRECT KAGGLE CPU • 1-CRON AUTOPILOT</div>',
    '    <h1>USA Story Shorts Room</h1>',
    '    <div class="subtitle">OmniVoice CPU • Direct Kaggle Trigger (0 GH Billing Limits)</div>',
    '    <div class="info-card">',
    '      ⏰ <b>Single Daily Cron:</b> <span>0 11 * * *</span> (11:00 UTC = 06:00 AM EST / 04:30 PM IST)<br>',
    '      🌅 <b>Video #1 Schedule:</b> <span>09:00 AM USA Time</span> (America/New_York)<br>',
    '      🌆 <b>Video #2 Schedule:</b> <span>07:00 PM USA Time</span> (America/New_York)<br>',
    '      📧 <b>Alerts + Mode:</b> Direct Kaggle CPU -> YouTube AM/PM + Gmail Alert',
    '    </div>',
    '    <div class="btn-group">',
    '      <button type="button" class="btn btn-sched" data-privacy="scheduled" data-count="2" data-label="2 Videos (Scheduled USA AM + PM)">🚀 अभी चलाएँ: 2 Videos (Scheduled USA AM + PM)</button>',
    '      <button type="button" class="btn btn-pub" data-privacy="public" data-count="2" data-label="2 Videos (Instant Public)">🌍 अभी चलाएँ: 2 Videos तुरंत Public</button>',
    '      <button type="button" class="btn btn-priv" data-privacy="private" data-count="1" data-label="1 Video (Private Test)">🔒 Private टेस्ट रन (1 Video)</button>',
    '    </div>',
    '    <div class="status-box" id="statusBox">ऊपर किसी बटन से सीधे Kaggle CPU पर USA Shorts रन शुरू करें।</div>',
    '    <div class="links">',
    '      <a href="https://www.kaggle.com/code/sonuji12345/usa-satisfying-story-shorts-omnivoice" target="_blank">🧠 Kaggle Live Notebook</a>',
    '      <a href="https://github.com/9329238475x-wq/USA-Story-Shorts-Automation" target="_blank">🔒 Private GitHub Repo</a>',
    '      <a href="/status" target="_blank">📋 JSON Status</a>',
    '    </div>',
    '  </div>',
    '  <script>',
    '    async function runAction(endpoint, payload, label) {',
    '      const box = document.getElementById("statusBox");',
    '      const btns = Array.from(document.querySelectorAll(".btn"));',
    '      btns.forEach(function (b) { b.disabled = true; });',
    '      box.style.color = "#fde047";',
    '      box.textContent = "⏳ " + label + " के लिए सीधे Kaggle CPU को ट्रिगर भेजा जा रहा है...";',
    '      try {',
    '        const res = await fetch(endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });',
    '        const data = await res.json();',
    '        if (res.ok && data.ok) {',
    '          box.style.color = "#34d399";',
    '          box.replaceChildren();',
    '          box.append("✅ सफल! Kaggle CPU नोटबुक (v" + (data.versionNumber || "latest") + ") शुरू हो गई!", document.createElement("br"));',
    '          const link = document.createElement("a");',
    '          link.href = data.kernelUrl || "https://www.kaggle.com/code/sonuji12345/usa-satisfying-story-shorts-omnivoice";',
    '          link.target = "_blank";',
    '          link.style.color = "#60a5fa";',
    '          link.style.marginTop = "4px";',
    '          link.textContent = "👉 Kaggle Live Execution देखें";',
    '          box.append(link);',
    '        } else {',
    '          box.style.color = "#f87171";',
    '          box.textContent = "❌ एरर: " + (data.error || "Unknown error");',
    '        }',
    '      } catch (err) {',
    '        box.style.color = "#f87171";',
    '        box.textContent = "❌ नेटवर्क एरर: " + err.message;',
    '      } finally {',
    '        setTimeout(function () { btns.forEach(function (b) { b.disabled = false; }); }, 4000);',
    '      }',
    '    }',
    '    document.querySelectorAll(".btn[data-privacy]").forEach(function (btn) {',
    '      btn.addEventListener("click", function () {',
    '        runAction("/api/trigger", { privacy: btn.dataset.privacy, count: btn.dataset.count }, btn.dataset.label);',
    '      });',
    '    });',
    '  </script>',
    '</body>',
    '</html>'
  ].join("\n");
}

function toBase64Utf8(str) {
  const bytes = new TextEncoder().encode(str);
  let bin = "";
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin);
}

function fromBase64Utf8(b64) {
  const clean = String(b64 || "").replace(/\s+/g, "");
  const bin = atob(clean);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return new TextDecoder().decode(bytes);
}

function logJson(level, payload) {
  const entry = { ts: new Date().toISOString(), level, ...payload };
  (level === "error" ? console.error : console.log)(JSON.stringify(entry));
}

async function fetchPrivateNotebookTemplate(env) {
  const owner = env.GITHUB_OWNER || "9329238475x-wq";
  const repo = env.GITHUB_REPO || "USA-Story-Shorts-Automation";
  const ref = env.GIT_REF || "main";
  if (!env.GH_TOKEN) throw new Error("Missing Worker secret GH_TOKEN");
  const resp = await fetch(
    `https://api.github.com/repos/${owner}/${repo}/contents/kaggle_runner.ipynb?ref=${encodeURIComponent(ref)}`,
    {
      headers: {
        Authorization: `Bearer ${env.GH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "usa-shorts-cron-scheduler/2.0",
        "X-GitHub-Api-Version": "2022-11-28",
      },
    }
  );
  if (!resp.ok) {
    throw new Error(`Failed to fetch kaggle_runner.ipynb from GitHub (${resp.status})`);
  }
  const meta = await resp.json();
  return JSON.parse(fromBase64Utf8(meta.content));
}

async function pushAndStartKaggleKernel(env, { privacy = "scheduled", count = "2", lang = "en", tts = "omnivoice" } = {}) {
  const kagUser = (env.KAGGLE_USERNAME || "").trim();
  const kagKey = (env.KAGGLE_KEY || "").trim();
  if (!kagUser || !kagKey) throw new Error("Missing Worker secret KAGGLE_USERNAME or KAGGLE_KEY");
  if (!env.GEMINI_API_KEY) throw new Error("Missing Worker secret GEMINI_API_KEY");

  const nb = await fetchPrivateNotebookTemplate(env);
  const owner = env.GITHUB_OWNER || "9329238475x-wq";
  const repo = env.GITHUB_REPO || "USA-Story-Shorts-Automation";

  const runtimeEnv = {
    GH_TOKEN: env.GH_TOKEN || "",
    GITHUB_REPO: `${owner}/${repo}`,
    GEMINI_API_KEY: env.GEMINI_API_KEY,
    USA_LANGS: lang,
    USA_TTS_BACKEND: tts,
    USA_COUNT: String(count),
    USA_PRIVACY: String(privacy),
    OMNIVOICE_STEPS: "16",
    OMNIVOICE_CPU_BATCH: "2",
  };
  if (env.YOUTUBE_TOKEN_JSON) runtimeEnv.YOUTUBE_TOKEN_JSON = env.YOUTUBE_TOKEN_JSON;
  if (env.GMAIL_USER) runtimeEnv.GMAIL_USER = env.GMAIL_USER;
  if (env.GMAIL_APP_PASSWORD) runtimeEnv.GMAIL_APP_PASSWORD = env.GMAIL_APP_PASSWORD;
  if (env.NOTIFY_TO_EMAIL) runtimeEnv.NOTIFY_TO_EMAIL = env.NOTIFY_TO_EMAIL;

  const envB64 = toBase64Utf8(JSON.stringify(runtimeEnv));
  const injectPrefix = `_RUNTIME_ENV_B64 = ${JSON.stringify(envB64)}\n\n`;

  let injected = false;
  for (const cell of nb.cells || []) {
    if (cell.cell_type === "code") {
      if (!injected) {
        const orig = Array.isArray(cell.source) ? cell.source.join("") : String(cell.source || "");
        cell.source = injectPrefix + orig;
        injected = true;
      } else if (Array.isArray(cell.source)) {
        cell.source = cell.source.join("");
      }
      cell.outputs = [];
    } else if (Array.isArray(cell.source)) {
      cell.source = cell.source.join("");
    }
  }

  const slug = `${kagUser}/usa-satisfying-story-shorts-omnivoice`;
  const payload = {
    slug,
    newTitle: "USA Satisfying Story Shorts OmniVoice",
    text: JSON.stringify(nb),
    language: "python",
    kernelType: "notebook",
    isPrivate: true,
    enableGpu: false,
    enableTpu: false,
    enableInternet: true,
    datasetDataSources: [
      "sonuji12345/tts-offline-models",
      "sonuji12345/usa-automation-offline-wheels",
    ],
    competitionDataSources: [],
    kernelDataSources: [],
    modelDataSources: [],
    categoryIds: [],
    dockerImage: "gcr.io/kaggle-images/python@sha256:7de5e1496c568335455c8bb1f86f5c36f0591e87e92e9aa9f0eefcd07f227c66",
  };

  const resp = await fetch("https://www.kaggle.com/api/v1/kernels/push", {
    method: "POST",
    headers: {
      Authorization: `Basic ${btoa(kagUser + ":" + kagKey)}`,
      "Content-Type": "application/json",
      "User-Agent": "usa-shorts-cron-scheduler/2.0",
    },
    body: JSON.stringify(payload),
  });

  const txt = await resp.text();
  let data = {};
  try { data = JSON.parse(txt); } catch {}
  if (!resp.ok || data.error) {
    throw new Error(`Kaggle push failed (${resp.status}): ${(data.error || txt).slice(0, 300)}`);
  }

  const result = {
    action: "kaggle_kernel_started",
    slug,
    versionNumber: data.versionNumber || null,
    kernelUrl: data.url || `https://www.kaggle.com/code/${slug}`,
    privacy,
    count: String(count),
    lang,
    tts,
  };
  logJson("info", result);
  return result;
}

export default {
  async scheduled(controller, env, ctx) {
    const cron = controller.cron || "0 11 * * *";
    ctx.waitUntil((async () => {
      try {
        logJson("info", { event: "usa_daily_cron_direct_kaggle", cron, videos: 2 });
        await pushAndStartKaggleKernel(env, { privacy: "scheduled", count: "2", lang: "en", tts: "omnivoice" });
      } catch (err) {
        logJson("error", { event: "cron_error", cron, message: err?.message || String(err) });
        throw err;
      }
    })());
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/") {
      return new Response(renderControlRoomHTML(), { headers: { "Content-Type": "text/html; charset=utf-8" } });
    }
    if (request.method === "GET" && url.pathname === "/status") {
      return Response.json({
        service: "usa-shorts-cron-scheduler",
        mode: "direct_kaggle_push",
        repo: `${env.GITHUB_OWNER || "9329238475x-wq"}/${env.GITHUB_REPO || "USA-Story-Shorts-Automation"}`,
        crons_used: 1,
        cron_utc: "0 11 * * *",
        videos_per_trigger: 2,
        usa_schedule_slots: ["09:00 AM America/New_York", "07:00 PM America/New_York"],
        secrets_configured: {
          gh_token: Boolean(env.GH_TOKEN),
          kaggle: Boolean(env.KAGGLE_USERNAME && env.KAGGLE_KEY),
          gemini: Boolean(env.GEMINI_API_KEY),
          youtube_token: Boolean(env.YOUTUBE_TOKEN_JSON),
          gmail: Boolean(env.GMAIL_USER && env.GMAIL_APP_PASSWORD),
        },
      });
    }
    if (request.method === "POST" && url.pathname === "/api/trigger") {
      try {
        let body = {};
        try { body = await request.json(); } catch {}
        const privacy = ["scheduled", "public", "private", "unlisted", "none"].includes(body.privacy) ? body.privacy : "scheduled";
        const count = String(body.count === "1" || body.count === 1 ? "1" : "2");
        const lang = ["en", "hi", "both"].includes(body.lang) ? body.lang : "en";
        const res = await pushAndStartKaggleKernel(env, { privacy, count, lang, tts: "omnivoice" });
        return Response.json({ ok: true, ...res });
      } catch (err) {
        logJson("error", { event: "ui_trigger_error", message: err?.message || String(err) });
        return Response.json({ ok: false, error: err?.message || String(err) }, { status: 500 });
      }
    }
    return Response.json({ error: "Not found" }, { status: 404 });
  },
};
