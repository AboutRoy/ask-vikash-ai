# Ask Vikash AI: setup guide (free tier, hosted on Render)

An AI assistant for **vikashkumarroy.com**. Visitors ask about Citrix DaaS design, deployment or troubleshooting.
It searches **all your blog posts** and the web, then streams back one short answer with numbered sources,
citing your own posts first when they're relevant.

```
Blogger page ──► widget.js ──► /chat on Render (free)
                                 1. plan: rewrite the question, decide if the web is needed (AI)
                                 2. blog: meaning + keyword search over all your posts (index built at deploy time)
                                 3. web:  Tavily → DuckDuckGo fallback
                                 4. rank: your posts > Citrix docs/KB > MS/AWS/GCP docs > expert blogs > forums
                                 5. answer: Groq → Gemini fallback, streamed with [1][2] citations
                                 + email alerts, visitor location, free-tier tracking, automatic pause
```

Monthly cost: **$0**. No credit card is needed for any service below.

---

## Step 1: Get the free keys (15 min)

| Name | Service | Where | Notes |
|---|---|---|---|
| `TAVILY_API_KEY` | Tavily: web search | app.tavily.com | 1,000 credits/month |
| `GROQ_API_KEY` | Groq: main AI | console.groq.com → API Keys | daily limits under *Settings → Limits* |
| `GEMINI_API_KEY` | Google: backup AI | aistudio.google.com → Get API key | also copy the exact ID of a free **Flash-Lite** model → `GEMINI_MODEL` |
| `RESEND_API_KEY` | Resend: email alerts | resend.com → API Keys | sign up **with the email you want alerts at** |
| `ADMIN_TOKEN` | none: you make it up | password manager | protects the admin commands |
| `NOTIFY_EMAIL` | none | n/a | the same email you used for Resend |

Keep them in Notepad until Step 3, then delete that note. Never paste keys into Blogger or into code files.

## Step 2: Put the code on GitHub (10 min)

1. Create a free account at **github.com** if you don't have one.
2. Click **+ → New repository**. Name it `ask-vikash-ai`, choose **Public**, and click **Create repository**.
   The code is public; your keys never go into it.
3. On the new repo page, click **uploading an existing file**. Drag in these 9 files:
   `app.py`, `blog_index.py`, `monitor.py`, `build_index.py`, `widget.js`, `requirements.txt`, `Dockerfile`,
   `render.yaml`, `README.md`. Do **not** upload `.env.example`.
4. Click **Commit changes**.

## Step 3: Deploy on Render (15 min, mostly waiting)

1. Sign up at **render.com** using **Sign in with GitHub**.
2. Click **New → Blueprint**, pick your `ask-vikash-ai` repo, and click **Connect**.
3. Render reads `render.yaml` and asks for each secret: paste your keys, `NOTIFY_EMAIL` and `GEMINI_MODEL`.
4. Click **Apply** (or **Deploy Blueprint**). The first build takes about 5-10 minutes. It installs everything,
   downloads the small AI search model and **reads and indexes all your blog posts**.
5. When the service shows **Live**, copy its address from the top of the page, e.g.
   `https://ask-vikash-ai.onrender.com`. If that name was taken, Render adds a suffix; use whatever it shows.
6. Open that address in your browser. You should see:
   ```
   "status": "ok", "llm_providers": ["groq:...", "gemini:..."],
   "blog_index": "4xx posts, ... semantic+keyword, loaded pre-built index from 2026-..."
   ```
   - If `llm_providers` is `[]`, a key name is wrong; fix it under the service's **Environment** tab.
   - If `blog_index` says `not loaded` or `refresh failed`, wait 3 minutes and refresh the page; it builds itself.

**About the free plan:** the service **sleeps after 15 minutes without visitors** and takes **about a minute to
wake up** on the next visit. The chat shows "Thinking…" meanwhile. Option C in *Keep it awake* below avoids this.

## Step 4: Test from PowerShell (5 min)

```powershell
$SPACE = "https://ask-vikash-ai.onrender.com"      # your Render address
$H = @{ "X-Admin-Token" = "YOUR_ADMIN_TOKEN" }

# 1. Email test: check your inbox (and spam folder)
Invoke-RestMethod -Method Post -Uri "$SPACE/admin/test-email" -Headers $H

# 2. Ask a real question (prints the streamed answer chunks)
$body = @{ messages = @(@{ role = "user"; content = "VDA shows Unregistered in Citrix DaaS on Azure" }) } | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri "$SPACE/chat" -ContentType "application/json" -Body $body

# 3. Usage, visitors, locations, latest questions
Invoke-RestMethod -Uri "$SPACE/admin/stats" -Headers $H | ConvertTo-Json -Depth 5
```

## Step 5: Add it to Blogger (5 min)

**Floating "💬 Ask Vikash AI" button on every page:** go to **Layout → Add a Gadget** (Sidebar or Footer) →
**HTML/JavaScript**, leave the title empty, paste the line below (with your Render address) and click **Save**:
```html
<script src="https://ask-vikash-ai.onrender.com/widget.js" defer></script>
```

**A full "Ask AI" page:** go to **Pages → New page**, switch to **HTML view**, paste the lines below, publish,
and add the page to your menu:
```html
<div id="vkr-ai-inline"></div>
<script src="https://ask-vikash-ai.onrender.com/widget.js" defer></script>
```

If your blog also opens on another address (e.g. `xxxx.blogspot.com`), add it to the `ALLOWED_ORIGINS`
environment variable (comma-separated, with `https://`).

---

## Keep it awake (optional)

Free Render services sleep after 15 idle minutes. Your options:

- **A. Accept it.** The first visitor after a quiet spell waits about a minute.
- **B. Pay Render $7/month** for an always-on instance, later, once the blog earns.
- **C. Free ping.** Create a free job at **cron-job.org** that opens `https://<your-render-address>/status`
  every 10 minutes. One service running all month fits inside Render's 750 free hours. `/status` uses no
  search or AI credits. Render can change its free-tier rules, so check its terms.

While the service sleeps, today's counters reset and the evening summary can't be sent, so option C also
makes the email reports complete.

## Emails, visitor location and free-tier protection

**Emails you get** (to `NOTIFY_EMAIL`):
- **New visitor**: the first question from each visitor each day, with time, approximate city/region/country,
  the blog page they were on, the question, and a usage snapshot. `NOTIFY_MODE=every` sends one email per
  question, `digest` sends the summary only, and `off` disables emails.
- **Daily summary** at `DIGEST_HOUR` (default 21:00 in `NOTIFY_TIMEZONE`).
- **Warnings**: Tavily at 80% of the month's credits, an AI provider below 15% of its daily requests.
- **Paused / resumed** notices.

Emails are capped at 60 visitor emails a day plus alerts, to stay under Resend's free limit of 100 per day.

**Privacy**: each visitor's IP is looked up once for an approximate location and is **never stored or emailed**.
The widget footer tells visitors that questions and approximate location are logged; mention this in your blog's
privacy policy too. VPN users show the VPN's location.

**When free limits run out** (`PAUSE_WHEN_EXHAUSTED`):
| Setting | Tavily credits used up | All AI models out for the day |
|---|---|---|
| `all` (default) | Pause until the 1st of next month | Pause until the limit resets |
| `llm` | Keep working with free DuckDuckGo search | Pause until the limit resets |
| `never` | DuckDuckGo fallback | "busy, try again" per question |

While paused, the chat shows **"This page is not available until further notice."** (`PAUSED_MESSAGE`), no API
calls are made, and you get an email. It resumes automatically when the limit resets.

## "Ask Vikash directly" requests

A link above the chat box ("Need hands-on help? 📩 Ask Vikash directly") opens a short form: name, work email,
company (optional), message and a consent tick-box. It's prefilled with the visitor's last question. You get an
email with their message, approximate location, the page they were on and their chat with the assistant.
**Press Reply in your email app to answer them directly.**

- It keeps working while the AI is paused, so you never lose a lead.
- Spam protection: a hidden bot trap and a limit of 3 requests per visitor per day (`CONTACT_DAILY_LIMIT_PER_IP`).
- To hide the link, add `data-contact="off"` to the script tag. To change its text, use `data-contact-label="..."`.
- `/admin/stats` shows today's `direct_requests`, and the daily summary counts them too.

## Admin commands (PowerShell, using `$SPACE` and `$H` from Step 4)

```powershell
Invoke-RestMethod -Uri "$SPACE/admin/stats" -Headers $H | ConvertTo-Json -Depth 5   # usage & visitors
Invoke-RestMethod -Method Post -Uri "$SPACE/admin/pause?reason=upgrade" -Headers $H  # take offline
Invoke-RestMethod -Method Post -Uri "$SPACE/admin/resume" -Headers $H                # bring back
Invoke-RestMethod -Method Post -Uri "$SPACE/admin/reindex" -Headers $H               # pick up a new post now
Invoke-RestMethod -Method Post -Uri "$SPACE/admin/test-email" -Headers $H            # check email
```

## How the blog search works

- At every deploy, `build_index.py` reads all posts from your Blogger feed, splits them into ~900-character pieces
  and gives each a **meaning-based embedding** plus a **keyword index**. The result is saved inside the app,
  so start-up after sleeping loads it in seconds.
- About 2 minutes after start-up, and then every 6 hours, it checks the feed and processes **only new or edited
  posts**. `/admin/reindex` does this immediately.
- Every month or so, rebuild the saved index so wake-ups stay fast: on Render, choose
  **Manual Deploy → Clear build cache & deploy**.
- Your Blogger feed must stay set to **Full** (Blogger → Settings → Site feed).
- Logs (Render → your service → **Logs**) show which posts matched each question and their similarity score.
  If unrelated posts are cited, raise `BLOG_MIN_SIMILARITY` (e.g. 0.65); if relevant ones are missed, lower it
  (e.g. 0.55).

## Free-tier budget

- **Tavily**: up to 2 credits per question → about 500 questions/month; repeat questions are cached for 24 h.
- **AI**: 2 calls per question (plan + answer). If one provider hits a limit, the next takes over.
- **Visitors** are limited to 25 questions/day and 5/minute each.
- **Render free**: 512 MB memory and a small CPU share, so answers take roughly 10-20 seconds. If Logs ever
  show "out of memory", set `EMBEDDINGS=off` (keyword-only blog search, much lighter).

## Settings (Render → your service → Environment)

| Variable | Default | Meaning |
|---|---|---|
| `NOTIFY_MODE` | visitor | visitor / every / digest / off |
| `NOTIFY_TIMEZONE` | Asia/Kolkata | time zone for emails and the summary |
| `DIGEST_HOUR` | 21 | summary hour |
| `PAUSE_WHEN_EXHAUSTED` | all | all / llm / never |
| `PAUSED_MESSAGE` | This page is not available until further notice. | what visitors see while paused |
| `MAX_QUERIES` | 2 | web searches per question |
| `MAX_PAGES` | 3 | web pages read per question |
| `BLOG_MAX_POSTS` | 2 | blog posts given to the AI per question |
| `BLOG_MIN_SIMILARITY` | 0.60 | relevance cut-off for blog matches |
| `BLOG_SKIP_LABELS` | Photography,Poetry,Humor | Blogger labels to leave out |
| `BOT_NAME` / `AUTHOR_NAME` | Ask Vikash AI / Vikash Kumar Roy | names used in answers |
| `GEMINI_MODEL` | (you set it) | exact free model ID from AI Studio |
| `EMBEDDINGS` | on | `off` = keyword-only blog search (lower memory) |
| `DAILY_LIMIT_PER_IP` / `MINUTE_LIMIT_PER_IP` | 25 / 5 | per-visitor limits |

After changing a variable, Render restarts the service automatically.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Build failed | Render → **Events/Logs**: send the last 20 lines for help |
| Widget button doesn't appear | Check the script address opens in a browser; make sure the gadget is saved |
| "Network error" in the chat | The service was waking up; try again in a minute. Otherwise add your blog address to `ALLOWED_ORIGINS` |
| "busy or hit a free-tier limit" | Logs show `llm_error ... 429`: limit reached; the Gemini backup should take over |
| No emails | Run the test-email command: its `error` field gives Resend's exact reason. `NOTIFY_EMAIL` must be your Resend sign-up address |
| Location "Unknown" | The lookup service was unreachable; answers still work |
| Paused but limits should have reset | Run the resume command, then check stats |
| Out of memory / restarts | Set `EMBEDDINGS=off` |

## Upgrading later

- **Always on:** Render paid instance ($7/month), no code changes.
- **Better answers:** switch `answer_stream` in `app.py` to an AI API with built-in web search (for example the
  Claude API web search tool). The widget, Blogger setup and monitoring stay the same.
