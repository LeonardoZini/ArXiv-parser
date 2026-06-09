# arXiv Newsletter Parser

This project downloads a daily arXiv newsletter slice for `cs.AI` and `cs.CV`, matches papers against a YAML config, generates per-paper markdown files, builds a daily summary in markdown and HTML, and can send that summary by email through a systemd user timer.

## Flow

The pipeline is:

1. `downloader.py`
2. `parser.py`
3. `summary.py`
4. `daily_newsletter_daemon.py`

Main folders:

- `newsletters/`: raw downloaded newsletter-like text files
- `relevant_papers/`: matched paper markdown files grouped by topic and author
- `summary/`: daily summary files in `.md` and `.html`
- `systemd/`: user systemd service and timer units

## Requirements

Python dependencies:

- `arxiv`
- `pyyaml`

Example install:

```bash
pip install arxiv pyyaml
```

If you use conda, make sure the same interpreter is used by the systemd service through `PYTHON_BIN` in `.env.newsletter`.

## YAML config

The configuration lives in [keywords.yaml](./keywords.yaml).

Structure:

```yaml
topic:
  dlm: "diffusion && language"
  super-resolution: "super-resolution || super resolution"

authors:
  - "Kaiming He"
  - "Jinwoo Kim"
```

### Topic rules

Each topic key is the output group name. The value defines the matching rule.

Supported syntax:

```yaml
topic:
  topic_name: "term1 && term2"
```

Both terms must appear.

```yaml
topic:
  topic_name: "term1 || term2"
```

At least one term must appear.

```yaml
topic:
  topic_name: "diffusion &5& language"
```

The terms must appear within 5 words of each other.

```yaml
topic:
  topic_name:
    - "diffusion && language"
    - 5
```

Same meaning as the inline proximity form above.

Notes:

- Matching is case-insensitive.
- Topic matching is done on `title + abstract`.
- Output folder names are slugified from the topic name, for example `scaling laws` becomes `scaling_laws`.

### Author rules

Authors are matched by exact name against the parsed author list:

```yaml
authors:
  - "Firstname Lastname"
```

## Manual commands

### 1. Download a newsletter day

By default, `downloader.py` uses `yesterday`, but the meaning of the date is the newsletter date, not a plain calendar-day API filter.

For a newsletter date `2026-06-05`, the downloader fetches the UTC window:

- start: `2026-06-03 18:00 UTC`
- end: `2026-06-04 18:00 UTC`

Run:

```bash
python3 downloader.py
python3 downloader.py --date yesterday
python3 downloader.py --date today
python3 downloader.py --date 2026-06-05
python3 downloader.py --date 2026_06_05
```

Optional categories override:

```bash
python3 downloader.py --date 2026-06-05 --categories cs.AI cs.CV
python3 downloader.py --date 2026-06-05 --categories cs.CV
```

Output:

- `newsletters/YYYY_MM_DD.txt`

### 2. Parse newsletters with the YAML filters

Parse all downloaded newsletters:

```bash
python3 parser.py
```

Parse a single day:

```bash
python3 parser.py --date 2026-06-05
python3 parser.py --date 2026_06_05
```

Output structure:

```text
relevant_papers/
├── by_topic/
│   └── <topic_slug>/
│       └── YYYY_MM_DD/
│           └── <arxiv_id>.md
└── by_authors/
    └── <author_slug>/
        └── YYYY_MM_DD/
            └── <arxiv_id>.md
```

Each paper markdown file contains:

- title
- arXiv id
- newsletter date
- authors
- categories
- matched topics
- matched authors
- arXiv URL
- abstract

### 3. Build the daily summary

Create summary files for one day:

```bash
python3 summary.py 2026-06-05
python3 summary.py 2026_06_05
```

Output:

- `summary/YYYY_MM_DD.md`
- `summary/YYYY_MM_DD.html`

The HTML file is the one used in the email.

### 4. Run the full pipeline once

```bash
python3 daily_newsletter_daemon.py
```

Optional one-run date override through the environment:

```bash
NEWSLETTER_DATE=2026_06_05 python3 daily_newsletter_daemon.py
```

This script:

1. downloads the newsletter
2. parses matches with `keywords.yaml`
3. builds the markdown and HTML summary
4. sends the email

## Email configuration

Create `.env.newsletter` in the project root.

Typical contents:

```bash
PYTHON_BIN=/path/to/your/python
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=your_username
SMTP_PASSWORD=your_password
SMTP_USE_TLS=true
MAIL_FROM=sender@example.com
MAIL_TO=recipient1@example.com,recipient2@example.com
```

Optional:

```bash
NEWSLETTER_DATE=2026_06_05
```

This is useful for testing, but remove it for normal daily automation or the daemon will keep sending the same day.

## systemd user daemon

The project uses a user service and timer:

- [systemd/arxiv-newsletter.service](./systemd/arxiv-newsletter.service)
- [systemd/arxiv-newsletter.timer](./systemd/arxiv-newsletter.timer)

The timer runs every day at `08:00`.

Before installing the service, open `systemd/arxiv-newsletter.service` and replace:

```text
</path/to/project>
```

with the absolute path of your local project folder.

### Install the user timer

Recommended:

```bash
bash install_user_systemd.sh
```

Manual equivalent:

```bash
mkdir -p ~/.config/systemd/user
cp systemd/arxiv-newsletter.service ~/.config/systemd/user/
cp systemd/arxiv-newsletter.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now arxiv-newsletter.timer
```

### Check status

```bash
systemctl --user status arxiv-newsletter.timer
systemctl --user status arxiv-newsletter.service
systemctl --user list-timers
```

### Run immediately

This runs the pipeline now, without affecting tomorrow's timer schedule:

```bash
systemctl --user start arxiv-newsletter.service
```

Or restart it:

```bash
systemctl --user restart arxiv-newsletter.service
```

### Stop or disable

Stop only the current timer instance:

```bash
systemctl --user stop arxiv-newsletter.timer
```

Disable automatic future runs:

```bash
systemctl --user disable --now arxiv-newsletter.timer
```

### After changing files

If you change Python code such as:

- `downloader.py`
- `parser.py`
- `summary.py`
- `daily_newsletter_daemon.py`

you do not need to restart the timer. The next scheduled run will use the updated code.

If you change `.env.newsletter`:

```bash
systemctl --user restart arxiv-newsletter.service
```

If you change the systemd unit files:

```bash
cp systemd/arxiv-newsletter.service ~/.config/systemd/user/
cp systemd/arxiv-newsletter.timer ~/.config/systemd/user/
systemctl --user daemon-reload
```

## Logs and debugging

Recent logs:

```bash
journalctl --user -u arxiv-newsletter.service --no-pager -n 100
journalctl --user -u arxiv-newsletter.timer --no-pager -n 100
```

Live logs:

```bash
journalctl --user -u arxiv-newsletter.service -f
```

Common issues:

- `Missing dependency: install the 'arxiv' package first`
  - the systemd service is using the wrong Python interpreter
  - set `PYTHON_BIN` in `.env.newsletter`

- `socket.gaierror: [Errno -5] No address associated with hostname`
  - `SMTP_HOST` is wrong or not resolvable

- timer refuses to start because the service is not loaded
  - copy both unit files into `~/.config/systemd/user/`
  - run `systemctl --user daemon-reload`

## Typical daily workflow

Manual:

```bash
python3 downloader.py --date 2026-06-05
python3 parser.py --date 2026-06-05
python3 summary.py 2026-06-05
```

Automatic:

```bash
systemctl --user start arxiv-newsletter.service
```

or let the timer run it every morning at 08:00.
