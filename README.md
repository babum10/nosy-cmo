# Nosy CMO

**Autonomous Website Intelligence, CRO + Competitive Analysis Agent — powered by Claude Code**

Nosy CMO is a fully automated marketing intelligence system that runs weekly to audit [kodemsecurity.com](https://www.kodemsecurity.com), monitor 7 competitors, identify conversion gaps, and deliver a structured report with specific, revenue-tied recommendations.

---

## What It Does

Every week (or on demand), Nosy CMO:

1. **Crawls kodemsecurity.com** — Screaming Frog-style SEO audit across up to 80 pages: titles, H1s, meta descriptions, canonicals, schema markup, response times, 4xx errors, duplicate content, image alt text, and more.

2. **Fetches Kodem + 7 competitor homepages** — Direct page analysis of Snyk, Veracode, Checkmarx, Endor Labs, Aikido Security, Oligo Security, and Upwind Security.

3. **Runs competitive web searches** — Live intelligence on messaging shifts, funding, new product claims, and positioning changes (last 30 days).

4. **Generates a full CMO-grade report** — Structured Markdown covering cold reads, runtime wedge scoring, conversion architecture, category capture gaps, SEO findings, enterprise trust signals, and a prioritized experiments backlog.

5. **Emails the report** — To specified recipients via `sendmail`.

---

## Architecture

```
nosy-cmo/
├── nosy-cmo            # Main CLI (bash) — entry point for all commands
├── seo_crawler.py      # Screaming Frog-style SEO crawler (Python)
├── CLAUDE.md           # System prompt for the Claude agent (defines CMO persona + report format)
├── send_report.py      # Email sender helper (Python + sendmail)
├── reports/            # Generated Markdown reports (gitignored)
├── seo/                # SEO audit JSON files (gitignored)
└── logs/               # Run logs (gitignored)
```

**Runtime flow:**

```
nosy-cmo run
    │
    ├─ Phase 1: seo_crawler.py
    │     └─ Crawls kodemsecurity.com → seo/seo-audit-YYYY-MM-DD.json
    │
    └─ Phase 2: claude --print (CLAUDE.md as system prompt)
          ├─ Reads SEO audit JSON
          ├─ Fetches Kodem + 7 competitor pages (WebFetch)
          ├─ Runs competitive searches (WebSearch)
          ├─ Writes report → reports/nosy-cmo-report-YYYY-MM-DD.md
          └─ Sends email via sendmail
```

---

## Prerequisites

- **Claude Code CLI** — [claude.ai/download](https://claude.ai/download)
- **Python 3.8+**
- **Python packages:** `requests`, `beautifulsoup4` (auto-installed on first run)
- **macOS** (for `launchd` scheduling — Linux cron works too)
- **`sendmail`** available at `/usr/sbin/sendmail` for email delivery

---

## Installation

```bash
# Clone the repo
git clone https://github.com/kodemsec-gtm/nosy-cmo.git ~/nosy-cmo
cd ~/nosy-cmo

# Make the CLI executable
chmod +x nosy-cmo

# Add to PATH (add to ~/.zshrc or ~/.bashrc)
export PATH="$HOME/nosy-cmo:$PATH"

# Verify
nosy-cmo help
```

---

## Usage

```
nosy-cmo <command>
```

| Command | Description |
|---|---|
| `run` | Run full analysis: SEO crawl + Claude analysis + email report |
| `schedule` | Schedule weekly run every Sunday at 9:00 PM via macOS launchd |
| `unschedule` | Remove the scheduled weekly run |
| `status` | Show schedule status, last report, and last SEO audit info |
| `seo-only` | Run only the SEO crawler (no Claude analysis) |
| `help` | Show usage |

### Examples

```bash
nosy-cmo run              # Run now (takes 3–5 minutes)
nosy-cmo schedule         # Enable weekly Sunday 9PM automation
nosy-cmo status           # Check schedule + last report info
nosy-cmo seo-only         # Quick SEO crawl only
```

---

## Output

### Report (`reports/nosy-cmo-report-YYYY-MM-DD.md`)

A structured Markdown report with 11 sections:

1. **Executive Summary** — 5 bullets, actionable and revenue-tied
2. **Cold Read Panel** — 3 personas: CISO, AppSec Lead, Security Engineer
3. **Runtime Wedge Score** (0–10) — Is the runtime differentiation clear?
4. **SEO Health Score** (0–10) — Top issues table with pipeline impact
5. **Competitive Threat Radar** — Per-competitor messaging shifts and displacement risk
6. **Conversion Friction Findings** — Exact copy rewrites, CTA changes, section reorders
7. **Category Capture Gaps** — Missing pages with SEO title, intent, outline, ARR impact
8. **Enterprise Trust Signal Review** — Proof density audit, missing trust signals flagged
9. **Experiments Backlog** — Prioritized table with rationale, metric, effort, expected impact
10. **30–60–90 Day ARR Plan** — Sequenced roadmap tied to pipeline
11. **Scorecard** — Clarity / Differentiation / Proof / Friction / Competitive Defensibility / Category Ownership / SEO Health / Overall

### SEO Audit (`seo/seo-audit-YYYY-MM-DD.json`)

Structured JSON from the crawler:

```json
{
  "summary": {
    "seo_health_score": 7.4,
    "total_pages_crawled": 80,
    "critical_issues": { "pages_4xx": [], "missing_h1_tags": [], ... },
    "high_priority_issues": { "duplicate_titles": {}, ... },
    ...
  },
  "pages": [ { "url": "...", "title": "...", "h1_tags": [], ... } ]
}
```

---

## Configuration

### Customizing the CMO Persona (`CLAUDE.md`)

`CLAUDE.md` is the system prompt injected into every Claude run. Edit it to:
- Update company/competitor details
- Change the target domain
- Adjust report sections
- Modify email recipients

Key fields in `CLAUDE.md`:
- `Domain:` — your website
- `Competitors:` — list of competitor domains to analyze
- `Email Spec:` — From, To, Subject for the weekly email

### Adjusting the SEO Crawler (`seo_crawler.py`)

| Variable | Default | Description |
|---|---|---|
| `TARGET_DOMAIN` | `kodemsecurity.com` | Domain to crawl |
| `START_URL` | `https://www.kodemsecurity.com` | Crawl start point |
| `MAX_PAGES` | `80` | Max pages to crawl per run |
| `CRAWL_DELAY` | `0.5s` | Delay between requests |

---

## Scheduling

### macOS (launchd)

```bash
nosy-cmo schedule       # Every Sunday at 9:00 PM
nosy-cmo unschedule     # Remove schedule
```

Installs a plist at `~/Library/LaunchAgents/com.kodemsecurity.nosy-cmo.plist`. Logs go to `logs/launchd-stdout.log` and `logs/launchd-stderr.log`.

### Linux (cron)

```bash
# Add to crontab (crontab -e):
0 21 * * 0 /path/to/nosy-cmo/nosy-cmo run >> /path/to/nosy-cmo/logs/cron.log 2>&1
```

---

## Competitors Monitored

| Competitor | Domain | Threat Level (as of Feb 2026) |
|---|---|---|
| Snyk | snyk.io | Critical — "AI Security Fabric" pivot Feb 2026 |
| Endor Labs | endorlabs.com | High — reachability SCA + AI SAST |
| Checkmarx | checkmarx.com | Medium — "#1 in Agentic AppSec" claim |
| Aikido Security | aikido.dev | Medium — freemium + AI pentesting |
| Oligo Security | oligo.security | Medium — pure runtime focus |
| Veracode | veracode.com | Medium — repositioning as App Risk Mgmt |
| Upwind Security | upwind.io | Low — cloud/infra runtime, different buyer |

---

## Claude Permissions

The CLI runs Claude with `--dangerously-skip-permissions` to allow automated tool use (WebFetch, WebSearch, Write, Read, Bash) without interactive prompts. This is intentional for unattended scheduled runs.

The allowed tools are explicitly scoped:
```bash
--allowedTools "WebFetch,WebSearch,Write,Read,Bash"
```

---

## Logs

All run output is captured to `logs/nosy-cmo-YYYY-MM-DD.log`. If a run completes but no report file is found at the expected path, a warning is logged and printed to stdout.

---

## License

Internal tool — Kodem Security. Not for public distribution.
