"""
Usage monitor for the assistant.

* Email alerts (Resend HTTPS API; many free hosts block normal SMTP ports):
    - NOTIFY_MODE=visitor : one email per new visitor per day + a daily summary   (default)
    - NOTIFY_MODE=every   : one email per question + daily summary (watch the 100 emails/day free cap)
    - NOTIFY_MODE=digest  : daily summary only
    - NOTIFY_MODE=off
* Approximate visitor location (city / region / country) from the IP via api.country.is (free, HTTPS, no key).
  Raw IPs are never stored or emailed; visitors get an anonymous daily ID.
* Free-tier tracking: Tavily credits (GET /usage), Groq daily requests (response headers), 429s from every provider.
* Automatic pause: when free limits are used up, /status reports "unavailable" and the widget shows
  PAUSED_MESSAGE until the limit resets (or you resume manually).
"""

import asyncio
import hashlib
import html
import ipaddress
import json
import os
import re
import time
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def parse_duration(s):
    """Groq reset headers look like '2m59.56s', '7.66s', '1h2m', '450ms'."""
    if not s:
        return None
    parts = re.findall(r"([\d.]+)\s*(ms|h|m|s)", s)
    if not parts:
        return None
    return sum(float(v) * {"h": 3600, "m": 60, "s": 1, "ms": 0.001}[u] for v, u in parts)


def flag(cc: str) -> str:
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in cc) if len(cc) == 2 and cc.isalpha() and cc.isupper() else ""


def next_midnight(tzname: str) -> float:
    now = datetime.now(ZoneInfo(tzname))
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def first_of_next_month_utc() -> float:
    now = datetime.now(timezone.utc)
    y, m = (now.year + 1, 1) if now.month == 12 else (now.year, now.month + 1)
    return datetime(y, m, 1, tzinfo=timezone.utc).timestamp()


def log(**kw):
    print(json.dumps(kw, ensure_ascii=False, default=str), flush=True)


class Monitor:
    def __init__(self, bot_name: str):
        self.bot = bot_name
        self.client: httpx.AsyncClient | None = None
        self.resend_key = _env("RESEND_API_KEY")
        self.to = _env("NOTIFY_EMAIL")
        self.sender = _env("NOTIFY_FROM", f"{bot_name} <onboarding@resend.dev>")
        self.mode = _env("NOTIFY_MODE", "visitor").lower()
        try:
            self.tz = ZoneInfo(_env("NOTIFY_TIMEZONE", "UTC"))
        except Exception:
            self.tz = ZoneInfo("UTC")
        self.digest_hour = _int("DIGEST_HOUR", 21)
        self.visitor_cap = _int("MAX_VISITOR_EMAILS_PER_DAY", 60)  # Resend free plan: 100 emails/day in total
        self.policy = _env("PAUSE_WHEN_EXHAUSTED", "all").lower()  # all | llm | never
        self.paused_message = _env("PAUSED_MESSAGE", "This page is not available until further notice.")
        self.tavily_key = _env("TAVILY_API_KEY")
        self.salt = os.urandom(16)
        self.tasks: set = set()
        self.tavily = {"used": None, "limit": None, "plan": None, "checked": 0.0, "exhausted": False}
        self.llm: dict = {}
        self.pause = None
        self.alerted: set = set()
        self.last_email_error = None
        self.geo_cache: dict = {}
        self._new_day()

    # ------------------------------------------------------------------ helpers
    def _today(self) -> str:
        return datetime.now(self.tz).strftime("%Y-%m-%d")

    def _new_day(self):
        self.day = self._today()
        self.emails = 0
        self.visitor_emails = 0
        self.visitors: set = set()
        self.questions = 0
        self.failed = 0
        self.leads = 0
        self.locations: Counter = Counter()
        self.recent: deque = deque(maxlen=30)
        self.digest_sent = False

    def _roll(self):
        if self._today() != self.day:
            self._new_day()

    def spawn(self, coro):
        try:
            task = asyncio.get_running_loop().create_task(coro)
        except RuntimeError:  # no event loop (e.g. called from a test); skip the background job
            coro.close()
            return
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def _fmt_time(self, ts) -> str:
        return datetime.fromtimestamp(ts, self.tz).strftime("%d %b %Y %H:%M %Z") if ts else "manual resume"

    def visitor_id(self, ip: str) -> str:
        return hashlib.sha256(self.salt + self.day.encode() + ip.encode()).hexdigest()[:8]

    # ------------------------------------------------------------------ location
    async def locate(self, ip: str) -> dict:
        unknown = {"label": "Unknown location", "country": "", "flag": ""}
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return unknown
        if addr.is_private or addr.is_loopback or addr.is_reserved:
            return {"label": "Private network", "country": "", "flag": ""}
        hit = self.geo_cache.get(ip)
        if hit and time.time() - hit[0] < 86400:
            return hit[1]
        loc = unknown
        try:
            r = await self.client.get(f"https://api.country.is/{ip}", params={"fields": "city,subdivision"}, timeout=4)
            if r.status_code == 200:
                j = r.json()

                def name(v):
                    if isinstance(v, list):
                        v = v[0] if v else ""
                    if isinstance(v, dict):
                        return v.get("name") or (v.get("names") or {}).get("en") or ""
                    return v if isinstance(v, str) else ""

                cc = (j.get("country") or "").upper()
                parts = [p for p in (name(j.get("city")), name(j.get("subdivision"))) if p]
                if cc:
                    parts.append(cc)
                loc = {"label": ", ".join(parts) or "Unknown location", "country": cc, "flag": flag(cc)}
        except (httpx.HTTPError, ValueError):
            pass
        if len(self.geo_cache) > 5000:
            self.geo_cache.clear()
        self.geo_cache[ip] = (time.time(), loc)
        return loc

    # ------------------------------------------------------------------ email
    def email_ready(self) -> bool:
        return bool(self.resend_key and self.to and self.client)

    async def send_email(self, subject: str, body_html: str, kind: str, reply_to: str | None = None) -> bool:
        if not self.email_ready():
            self.last_email_error = "RESEND_API_KEY or NOTIFY_EMAIL is not set"
            return False
        self._roll()
        if self.emails >= 95 or (kind == "visitor" and self.visitor_emails >= self.visitor_cap):
            self.last_email_error = "daily email cap reached"
            return False
        payload = {"from": self.sender, "to": [self.to], "subject": re.sub(r"\s+", " ", subject)[:150], "html": body_html}
        if reply_to:
            payload["reply_to"] = reply_to  # pressing Reply answers the visitor directly
        try:
            r = await self.client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {self.resend_key}"},
                json=payload,
                timeout=15,
            )
        except httpx.HTTPError as e:
            self.last_email_error = f"network error: {type(e).__name__}"
            log(email_error=self.last_email_error)
            return False
        if r.status_code in (200, 201, 202):
            self.emails += 1
            self.last_email_error = None
            if kind == "visitor":
                self.visitor_emails += 1
            return True
        try:
            detail = r.json().get("message") or r.text
        except ValueError:
            detail = r.text
        self.last_email_error = f"Resend HTTP {r.status_code}: {detail}"[:300]
        log(email_error=self.last_email_error)
        return False

    async def send_lead(self, lead: dict, ip: str) -> bool:
        """'Ask Vikash directly' request from the chat: emailed to the owner with Reply-To set to the visitor."""
        self._roll()
        loc = await self.locate(ip)
        rows = [
            ("Name", lead["name"]),
            ("Email", lead["email"]),
            ("Company", lead.get("company") or "-"),
            ("From (approx.)", f"{loc['label']} {loc['flag']}".strip()),
            ("Page", lead.get("page") or "-"),
            ("When", datetime.now(self.tz).strftime("%d %b %Y %H:%M %Z")),
            ("Consent", "Agreed to be contacted by email about this request"),
        ]
        table = "<table>" + "".join(
            f"<tr><td style='padding:3px 10px 3px 0;color:#666;vertical-align:top'>{html.escape(k)}</td>"
            f"<td>{html.escape(str(v))}</td></tr>" for k, v in rows
        ) + "</table>"
        msg = html.escape(lead["message"]).replace("\n", "<br>")
        convo = "".join(
            f"<p style='margin:6px 0'><b>{'Visitor' if m['role'] == 'user' else 'AI'}:</b> "
            f"{html.escape(m['content'][:1200]).replace(chr(10), '<br>')}</p>"
            for m in lead.get("transcript", [])[-6:]
        )
        inner = (
            f"<p style='font-size:15px'><b>Reply to this email to answer {html.escape(lead['name'])} directly.</b></p>"
            f"{table}<h3 style='margin:16px 0 6px'>Their message</h3>"
            f"<div style='background:#f6f8fb;border-left:3px solid #0b5cad;padding:10px'>{msg}</div>"
            + (f"<h3 style='margin:16px 0 6px'>Their chat with the assistant</h3>{convo}" if convo else "")
        )
        who = lead["name"] + (f" ({lead['company']})" if lead.get("company") else "")
        ok = await self.send_email(f"💼 Ask Vikash: request from {who}, {loc['label']}",
                                   self._wrap("New direct request from your blog", inner), "lead", reply_to=lead["email"])
        if ok:
            self.leads += 1
            log(lead={"location": loc["label"], "company": lead.get("company") or "", "page": lead.get("page") or ""})
        return ok

    def _usage_rows(self) -> list:
        rows = []
        t = self.tavily
        if self.tavily_key:
            if t["used"] is not None and t["limit"]:
                rows.append(("Web search (Tavily)", f"{t['used']} / {t['limit']} credits this month ({100 * t['used'] // t['limit']}%)"))
            else:
                rows.append(("Web search (Tavily)", "usage not checked yet"))
        for name, st in self.llm.items():
            parts = []
            if st.get("limit"):
                parts.append(f"{st.get('remaining', '?')} / {st['limit']} requests left today")
            if st.get("blocked_until", 0) > time.time():
                parts.append(f"limit reached ({st.get('reason')}) until {self._fmt_time(st['blocked_until'])}")
            rows.append((f"AI model ({name})", "; ".join(parts) or "OK"))
        rows.append(("Emails sent today", f"{self.emails} / 100 (Resend free plan)"))
        rows.append(("Status", f"PAUSED: {self.pause['reason']}" if self.pause else "Available"))
        return rows

    def _wrap(self, title: str, inner: str) -> str:
        usage = "".join(
            f"<tr><td style='padding:3px 10px 3px 0;color:#666'>{html.escape(k)}</td><td>{html.escape(v)}</td></tr>"
            for k, v in self._usage_rows()
        )
        return (
            "<div style='font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#1d2430'>"
            f"<h2 style='color:#0b5cad;margin:0 0 12px'>{html.escape(title)}</h2>{inner}"
            f"<h3 style='margin:18px 0 6px'>Free-tier usage</h3><table>{usage}</table>"
            f"<p style='color:#888;font-size:12px'>Sent by {html.escape(self.bot)}. Change alerts with NOTIFY_MODE in your Render environment settings.</p></div>"
        )

    # ------------------------------------------------------------------ visitor tracking
    async def record(self, ip: str, question: str, page: str, n_sources: int, blog_titles: list, ok: bool, secs: float):
        self._roll()
        vid = self.visitor_id(ip)
        new = vid not in self.visitors
        self.visitors.add(vid)
        self.questions += 1
        if not ok:
            self.failed += 1
        loc = await self.locate(ip)
        self.locations[loc["label"]] += 1
        item = {
            "time": datetime.now(self.tz).strftime("%H:%M"),
            "visitor": vid,
            "location": loc["label"],
            "flag": loc["flag"],
            "question": question[:300],
            "page": (page or "")[:300],
            "ok": ok,
            "sources": n_sources,
            "blog_posts": blog_titles[:2],
            "secs": secs,
        }
        self.recent.append(item)
        log(visit={k: v for k, v in item.items() if k != "flag"})
        if self.mode == "every" or (self.mode == "visitor" and new):
            rows = [
                ("When", datetime.now(self.tz).strftime("%d %b %Y %H:%M %Z")),
                ("From (approx.)", f"{loc['label']} {loc['flag']}".strip()),
                ("Visitor", f"#{vid} ({'first question today' if new else 'returning today'})"),
                ("Page", item["page"] or "unknown"),
                ("Question", item["question"]),
                ("Result", (f"answered with {n_sources} sources in {secs}s" if ok else "FAILED (see server logs)")),
            ]
            if blog_titles:
                rows.append(("Your posts cited", "; ".join(blog_titles[:2])))
            inner = "<table>" + "".join(
                f"<tr><td style='padding:3px 10px 3px 0;color:#666;vertical-align:top'>{html.escape(k)}</td>"
                f"<td>{html.escape(str(v))}</td></tr>" for k, v in rows
            ) + "</table>"
            subject = f"{'New visitor' if new else 'New question'} on {self.bot} from {loc['label']} {loc['flag']}"
            await self.send_email(subject, self._wrap("Someone is using your assistant", inner), "visitor")

    def _digest_html(self) -> str:
        top = ", ".join(f"{html.escape(k)} ({v})" for k, v in self.locations.most_common(8)) or "none"
        items = "".join(
            f"<li><b>{html.escape(r['time'])}</b> · {html.escape(r['location'])} · {html.escape(r['question'])}"
            f"{'' if r['ok'] else ' <b style=color:#c00>(failed)</b>'}</li>"
            for r in list(self.recent)[-15:]
        )
        inner = (
            f"<p><b>{self.questions}</b> questions from <b>{len(self.visitors)}</b> visitors today "
            f"({self.failed} failed). <b>{self.leads}</b> direct requests.</p><p><b>Top locations:</b> {top}</p>"
            f"<h3 style='margin:14px 0 6px'>Latest questions</h3><ol>{items or '<li>none</li>'}</ol>"
        )
        return self._wrap(f"{self.bot}: daily summary for {self.day}", inner)

    # ------------------------------------------------------------------ free-tier tracking
    async def refresh_tavily(self):
        if not (self.tavily_key and self.client):
            return
        try:
            r = await self.client.get(
                "https://api.tavily.com/usage", headers={"Authorization": f"Bearer {self.tavily_key}"}, timeout=10
            )
            if r.status_code == 200:
                j = r.json()
                key, acc = j.get("key") or {}, j.get("account") or {}
                used = acc.get("plan_usage") if acc.get("plan_usage") is not None else key.get("usage")
                limit = acc.get("plan_limit") or key.get("limit")
                self.tavily.update(used=used, limit=limit, plan=acc.get("current_plan"), checked=time.time())
                if used is not None and limit and used < limit:
                    self.tavily["exhausted"] = False
                self._check_tavily()
            else:
                log(tavily_usage_error=r.status_code)
        except (httpx.HTTPError, ValueError) as e:
            log(tavily_usage_error=type(e).__name__)

    def note_tavily(self, status: int):
        """Called after every Tavily search."""
        if status == 200 and self.tavily["used"] is not None:
            self.tavily["used"] += 1
        elif status in (432, 433):  # plan / pay-as-you-go limit exceeded
            self.tavily["exhausted"] = True
        self._check_tavily()

    def tavily_usable(self) -> bool:
        return bool(self.tavily_key) and not self.tavily["exhausted"]

    def _check_tavily(self):
        t = self.tavily
        if t["used"] is not None and t["limit"] and t["used"] >= t["limit"]:
            t["exhausted"] = True
        month = datetime.now(timezone.utc).strftime("%Y-%m")
        if t["exhausted"]:
            if self.policy == "all":
                self._auto_pause("Web search free credits (Tavily) are used up for this month", first_of_next_month_utc())
            elif f"tavily-out-{month}" not in self.alerted:
                self.alerted.add(f"tavily-out-{month}")
                self._alert("Tavily credits used up: switched to free DuckDuckGo search",
                            "<p>The assistant keeps working using DuckDuckGo until the credits reset on the 1st.</p>")
        elif t["used"] is not None and t["limit"] and t["used"] >= 0.8 * t["limit"] and f"tavily-80-{month}" not in self.alerted:
            self.alerted.add(f"tavily-80-{month}")
            self._alert(f"Tavily search credits at {100 * t['used'] // t['limit']}%",
                        "<p>You have used 80% of this month's free web search credits.</p>")

    def on_llm(self, name: str, status: int, headers, body_text: str = ""):
        st = self.llm.setdefault(name, {"blocked_until": 0.0})
        rem, lim = headers.get("x-ratelimit-remaining-requests"), headers.get("x-ratelimit-limit-requests")
        if rem and rem.isdigit():
            st["remaining"] = int(rem)
        if lim and lim.isdigit():
            st["limit"] = int(lim)
        reset = parse_duration(headers.get("x-ratelimit-reset-requests"))
        if reset:
            st["reset_at"] = time.time() + reset
        if status == 429:
            text = body_text.lower()
            compact = re.sub(r"[\s_\-]", "", text)
            daily = "perday" in compact or "requests per day" in text or "(rpd)" in text or st.get("remaining") == 0
            if daily:
                if name == "gemini":
                    until = next_midnight("America/Los_Angeles")  # Gemini daily quotas reset at midnight Pacific
                elif name == "groq":
                    until = st.get("reset_at") or time.time() + 3600
                else:
                    until = next_midnight("UTC")
                st.update(blocked_until=until, reason="daily free limit reached")
            else:
                ra = headers.get("retry-after", "")
                wait = float(ra) if re.fullmatch(r"\d+(\.\d+)?", ra or "") else 60.0
                st.update(blocked_until=time.time() + min(max(wait, 5), 3600), reason="rate limited")
        elif status == 200:
            st["blocked_until"] = 0.0
            st.pop("reason", None)
        if st.get("limit") and st.get("remaining") is not None and st["remaining"] <= 0.15 * st["limit"]:
            key = f"llm-low-{name}-{self._today()}"
            if key not in self.alerted:
                self.alerted.add(key)
                self._alert(f"{name}: only {st['remaining']} AI requests left today",
                            f"<p>The {html.escape(name)} free daily request limit is almost used up. "
                            "Other configured providers will take over when it runs out.</p>")

    def llm_available(self, name: str) -> bool:
        return self.llm.get(name, {}).get("blocked_until", 0) <= time.time()

    def check_llm_exhaustion(self, names: list):
        """Called when no provider could answer. Pauses only if every provider is blocked for 10+ minutes."""
        if not names or self.policy == "never":
            return
        blocks = [self.llm.get(n, {}).get("blocked_until", 0) for n in names]
        if all(b > time.time() + 600 for b in blocks):
            self._auto_pause("AI model free limits are used up", min(blocks))

    # ------------------------------------------------------------------ pause / resume
    def _alert(self, subject: str, inner: str):
        log(alert=subject)
        if self.client:
            self.spawn(self.send_email(f"⚠️ {self.bot}: {subject}", self._wrap(subject, inner), "alert"))

    def _auto_pause(self, reason: str, until: float):
        if self.pause:
            return
        self.pause = {"reason": reason, "since": time.time(), "until": until, "manual": False}
        self._alert(f"Paused: {reason}",
                    f"<p>Visitors now see: <i>{html.escape(self.paused_message)}</i></p>"
                    f"<p>It resumes automatically around <b>{self._fmt_time(until)}</b>, or resume it now with "
                    "<code>POST /admin/resume</code>.</p>")

    def pause_manually(self, reason: str):
        self.pause = {"reason": reason or "paused by owner", "since": time.time(), "until": None, "manual": True}
        log(paused=self.pause["reason"])

    def resume(self, auto: bool = False):
        self.pause = None
        self.tavily["exhausted"] = False
        for st in self.llm.values():
            st["blocked_until"] = 0.0
        if self.client:
            self.spawn(self.refresh_tavily())
        if auto:
            self._alert("Resumed automatically", "<p>Free limits have reset and the assistant is available again.</p>")
        log(resumed=True, auto=auto)

    def is_paused(self) -> bool:
        p = self.pause
        if not p:
            return False
        if not p["manual"] and p["until"] and time.time() >= p["until"]:
            self.resume(auto=True)
            return False
        return True

    # ------------------------------------------------------------------ background + admin
    async def run_background(self):
        await self.refresh_tavily()
        last_tavily = time.time()
        while True:
            await asyncio.sleep(60)
            self.is_paused()  # triggers automatic resume when a limit resets
            self._roll()
            now = datetime.now(self.tz)
            if self.mode != "off" and now.hour == self.digest_hour and not self.digest_sent:
                self.digest_sent = True
                if self.questions or self.pause or self.leads:
                    await self.send_email(
                        f"{self.bot} daily summary: {self.questions} questions, {len(self.visitors)} visitors",
                        self._digest_html(), "digest",
                    )
            if time.time() - last_tavily > 1800:
                last_tavily = time.time()
                await self.refresh_tavily()

    def snapshot(self) -> dict:
        self._roll()
        return {
            "status": "paused" if self.is_paused() else "available",
            "pause": self.pause,
            "today": {
                "date": self.day, "questions": self.questions, "failed": self.failed,
                "visitors": len(self.visitors), "locations": dict(self.locations.most_common(20)),
                "emails_sent": self.emails, "direct_requests": self.leads,
            },
            "usage": dict(self._usage_rows()),
            "recent": list(self.recent),
            "email_configured": bool(self.resend_key and self.to),
            "email_to": (self.to[:2] + "***" + self.to[self.to.find("@"):]) if "@" in self.to else "",
            "last_email_error": self.last_email_error,
            "notify_mode": self.mode,
            "pause_policy": self.policy,
        }
