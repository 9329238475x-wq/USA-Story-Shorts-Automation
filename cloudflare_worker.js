function renderControlRoomHTML() {
  return `<!DOCTYPE html>
<html lang="hi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>USA STORY SHORTS • CONTROL ROOM</title>
  <link href="https://fonts.googleapis.com/css2?family=Teko:wght@600;700&family=Noto+Sans+Devanagari:wght@400;600;700;900&display=swap" rel="stylesheet">
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { background: radial-gradient(circle at 50% 10%, #0d213f 0%, #070c1a 55%, #020308 100%); color: #f8fafc; font-family: "Noto Sans Devanagari", system-ui, sans-serif; min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 16px; }
    .panel { background: linear-gradient(180deg, rgba(15, 23, 42, 0.96) 0%, rgba(8, 12, 24, 0.98) 100%); border: 2px solid #06b6d4; border-radius: 22px; width: 100%; max-width: 550px; padding: 26px 22px; box-shadow: 0 25px 70px rgba(0,0,0,0.9), 0 0 40px rgba(6, 182, 212, 0.25); text-align: center; }
    .badge { display: inline-flex; align-items: center; gap: 7px; background: linear-gradient(90deg, #0284c7, #06b6d4); color: #fff; font-size: 11px; font-weight: 900; padding: 5px 14px; border-radius: 99px; letter-spacing: 0.8px; margin-bottom: 10px; }
    .dot { width: 8px; height: 8px; background: #22c55e; border-radius: 50%; animation: pulse 1.2s infinite; }
    @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
    h1 { font-family: "Teko", sans-serif; font-size: 38px; letter-spacing: 1.5px; line-height: 1; color: #38bdf8; margin-bottom: 6px; text-transform: uppercase; }
    .subtitle { color: #94a3b8; font-size: 13px; margin-bottom: 18px; }
    .info-card { background: rgba(255, 255, 255, 0.04); border: 1px solid rgba(56, 189, 248, 0.22); border-radius: 14px; padding: 13px 15px; font-size: 13px; color: #e2e8f0; margin-bottom: 18px; text-align: left; line-height: 1.75; }
    .info-card span { color: #34d399; font-weight: 700; }
    .btn-group { display: flex; flex-direction: column; gap: 11px; margin-bottom: 16px; }
    .btn { width: 100%; border: none; border-radius: 14px; padding: 14px 16px; font-size: 15px; font-weight: 900; cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 9px; transition: transform 0.2s, filter 0.2s; font-family: "Noto Sans Devanagari", sans-serif; color: #ffffff; }
    .btn-sched { background: linear-gradient(135deg, #0284c7 0%, #2563eb 100%); border: 1.5px solid #38bdf8; box-shadow: 0 6px 20px rgba(37, 99, 235, 0.4); }
    .btn-pub { background: linear-gradient(135deg, #10b981 0%, #059669 100%); border: 1.5px solid #34d399; box-shadow: 0 6px 20px rgba(16, 185, 129, 0.35); }
    .btn-priv { background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%); border: 1.5px solid #fbbf24; box-shadow: 0 6px 20px rgba(245, 158, 11, 0.3); }
    .btn:hover { transform: translateY(-2px); filter: brightness(1.08); }
    .btn:disabled { opacity: 0.6; cursor: not-allowed; transform: none !important; }
    .status-box { min-height: 54px; background: #050811; border-radius: 12px; padding: 13px 15px; font-size: 13.5px; display: flex; flex-direction: column; align-items: center; justify-content: center; border: 1px solid #1e293b; margin-bottom: 16px; line-height: 1.5; }
    .links { display: flex; flex-wrap: wrap; justify-content: center; gap: 14px; font-size: 12.5px; border-top: 1px solid rgba(255,255,255,0.1); padding-top: 14px; }
    .links a { color: #60a5fa; text-decoration: none; font-weight: 700; }
  </style>
</head>
<body>
  <div class="panel">
    <div class="badge"><div class="dot"></div> 1-CRON • USA AM+PM AUTOPILOT</div>
    <h1>USA Story Shorts Room</h1>
    <div class="subtitle">OmniVoice CPU • Gemini 3.8 Flash • 2 Videos / Single Trigger</div>
    <div class="info-card">
      ⏰ <b>Single Daily Cron:</b> <span>0 11 * * *</span> (11:00 UTC = 06:00 AM EST / 04:30 PM IST)<br>
      🌅 <b>Video #1 Schedule:</b> <span>09:00 AM USA Time</span> (America/New_York)<br>
      🌆 <b>Video #2 Schedule:</b> <span>07:00 PM USA Time</span> (America/New_York)<br>
      ⚙️ <b>Pipeline:</b> 1 Trigger -> 2 Unique English OmniVoice Shorts (1.70x YT Clips)
    </div>
    <div class="btn-group">
      <button class="btn btn-sched" onclick="runAction('/api/trigger', { privacy: 'scheduled', count: '2' }, '2 Videos (Scheduled USA 09:00 AM & 07:00 PM ET)')">🚀 अभी चलाएँ: 2 Videos (Scheduled USA AM + PM)</button>
      <button class="btn btn-pub" onclick="runAction('/api/trigger', { privacy: 'public', count: '2' }, '2 Videos (Instant Public)')">🌍 अभी चलाएँ: 2 Videos तुरंत Public</button>
      <button class="btn btn-priv" onclick="runAction('/api/trigger', { privacy: 'private', count: '1' }, '1 Video (Private Test)')">🔒 Private टेस्ट रन (1 Video)</button>
    </div>
    <div class="status-box" id="statusBox">ऊपर किसी बटन से तुरंत Kaggle CPU पर USA Shorts रन शुरू करें।</div>
    <div class="links">
      <a href="https://github.com/9329238475x-wq/USA-Story-Shorts-Automation/actions" target="_blank">📊 GitHub Actions</a>
      <a href="https://www.kaggle.com/code/sonuji12345/usa-satisfying-story-shorts-omnivoice" target="_blank">🧠 Kaggle Notebook</a>
      <a href="/status" target="_blank">📋 JSON Status</a>
    </div>
  </div>
  <script>
    async function runAction(endpoint, payload, label) {
      const box = document.getElementById("statusBox");
      const btns = Array.from(document.querySelectorAll(".btn"));
      btns.forEach(b => b.disabled = true);
      box.style.color = "#fde047";
      box.textContent = "⏳ " + label + " के लिए Kaggle क्लाउड को ट्रिगर भेजा जा रहा है...";
      try {
        const res = await fetch(endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const data = await res.json();
        if (res.ok && data.ok) {
          box.style.color = "#34d399";
          box.replaceChildren();
          box.append("✅ सफल! GitHub Action + Kaggle CPU शुरू हो गया!", document.createElement("br"));
          const link = document.createElement("a");
          link.href = "https://github.com/9329238475x-wq/USA-Story-Shorts-Automation/actions";
          link.target = "_blank";
          link.style.color = "#60a5fa";
          link.style.marginTop = "4px";
          link.textContent = "👉 GitHub Actions लाइव स्टेटस देखें";
          box.append(link);
        } else {
          box.style.color = "#f87171";
          box.textContent = "❌ एरर: " + (data.error || "Unknown error");
        }
      } catch (err) {
        box.style.color = "#f87171";
        box.textContent = "❌ नेटवर्क एरर: " + err.message;
      } finally {
        setTimeout(() => btns.forEach(b => b.disabled = false), 4000);
      }
    }
  </script>
</body>
</html>`;
}

function logJson(level, payload) {
  const entry = { ts: new Date().toISOString(), level, ...payload };
  (level === "error" ? console.error : console.log)(JSON.stringify(entry));
}

async function triggerGithubWorkflow(env, { privacy = "scheduled", count = "2", lang = "en", tts = "omnivoice" } = {}) {
  const owner = env.GITHUB_OWNER || "9329238475x-wq";
  const repo = env.GITHUB_REPO || "USA-Story-Shorts-Automation";
  const workflowId = env.WORKFLOW_ID || "run_usa_shorts.yml";
  const ref = env.GIT_REF || "main";

  if (!env.GH_TOKEN) {
    throw new Error("Missing Worker secret GH_TOKEN");
  }

  const url = `https://api.github.com/repos/${owner}/${repo}/actions/workflows/${workflowId}/dispatches`;
  const resp = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "usa-shorts-cron-scheduler/1.0",
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      ref,
      inputs: {
        privacy: String(privacy),
        count: String(count),
        lang: String(lang),
        tts: String(tts),
      },
    }),
  });

  if (!resp.ok) {
    const errText = await resp.text();
    throw new Error(`GitHub dispatch failed (${resp.status}): ${errText.slice(0, 300)}`);
  }

  const result = { action: "github_workflow_dispatched", workflowId, privacy, count: String(count), lang, tts };
  logJson("info", result);
  return result;
}

export default {
  async scheduled(controller, env, ctx) {
    const cron = controller.cron || "0 11 * * *";
    const work = (async () => {
      try {
        logJson("info", { event: "usa_daily_cron_trigger", cron, videos: 2 });
        await triggerGithubWorkflow(env, { privacy: "scheduled", count: "2", lang: "en", tts: "omnivoice" });
      } catch (err) {
        logJson("error", { event: "cron_error", cron, message: err?.message || String(err) });
        throw err;
      }
    })();
    ctx.waitUntil(work);
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/") {
      return new Response(renderControlRoomHTML(), { headers: { "Content-Type": "text/html; charset=utf-8" } });
    }

    if (request.method === "GET" && url.pathname === "/status") {
      return Response.json({
        service: "usa-shorts-cron-scheduler",
        repo: `${env.GITHUB_OWNER || "9329238475x-wq"}/${env.GITHUB_REPO || "USA-Story-Shorts-Automation"}`,
        crons_used: 1,
        cron_utc: "0 11 * * *",
        videos_per_trigger: 2,
        usa_schedule_slots: ["09:00 AM America/New_York", "07:00 PM America/New_York"],
        gh_token_configured: Boolean(env.GH_TOKEN),
      });
    }

    if (request.method === "POST" && url.pathname === "/api/trigger") {
      try {
        let body = {};
        try { body = await request.json(); } catch {}
        const privacy = ["scheduled", "public", "private", "unlisted", "none"].includes(body.privacy) ? body.privacy : "scheduled";
        const count = String(body.count === "1" || body.count === 1 ? "1" : "2");
        const lang = ["en", "hi", "both"].includes(body.lang) ? body.lang : "en";
        const res = await triggerGithubWorkflow(env, { privacy, count, lang, tts: "omnivoice" });
        return Response.json({ ok: true, ...res });
      } catch (err) {
        logJson("error", { event: "ui_trigger_error", message: err?.message || String(err) });
        return Response.json({ ok: false, error: err?.message || String(err) }, { status: 500 });
      }
    }

    return Response.json({ error: "Not found" }, { status: 404 });
  },
};
