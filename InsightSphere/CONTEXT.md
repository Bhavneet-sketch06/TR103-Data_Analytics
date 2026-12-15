# InsightSphere: context for the next session

A handoff note. Read this first to continue the work without re-discovering it. Last updated 2026-11-28 (upload review card redesigned the same day).

**In short:** the dashboard is finished and pushed to GitHub. A TR-103 training report about it is in `Report/` (local only, not pushed). No work is in progress; wait for the user's next request.

## What this is

InsightSphere is a Streamlit sales-analytics dashboard. The owner rebuilt it from a 5.5/10 student project into something close to a real-world BI product. The main ideas:

- Upload any sales CSV or Excel file, confirm the column mapping, and every page fills in.
- Run locally, the data never leaves the machine. Deployed (Streamlit Community Cloud, main file
  `InsightSphere/app.py` in the TR103 repo), uploads sit only on the app's server and are cleared on restart,
  so in-app wording avoids "never leaves your computer".
- It's built for non-technical users: every page states its conclusions in plain words.

**Status: complete.** Phases 1, 2, 3 and 5 of the rebuild plan are done, along with a final plain-language pass. Phase 4 (a Claude "Ask AI" assistant) was **deliberately skipped**: the owner decided the app is complete without it, and it would need an API key and paid credit. Don't add AI features unless asked.

The original plan file: `C:\Users\bhavn\.claude\plans\indexed-toasting-fog.md`.

## The owner's preferences (follow these)

- **Push as you go.** Commit and push every finished step to GitHub (see "Git and GitHub" below) without being asked. Never force-push.
- **Plain language everywhere.** The user isn't technical. Avoid jargon ("vs last year", not "vs LY"; "pts", not "pp"; "Method / Typical error", not "model / MASE"). Pages should say what to conclude: profit or loss, up or down, what to do.
- **One job per page, nothing said twice.** Each page answers one question (Overview: is the business
  doing well; Sales: products; Customers: customers; Regions: places; Operations: discounts and shipping;
  Forecast: the future). Takeaways add meaning to the tiles instead of restating their numbers, and
  cards don't repeat the takeaways. Before adding anything, check it isn't already on another page.
- **Never present made-up numbers.** Every sentence and figure must be computed from the data.
- **"Clean SaaS" look** (Stripe/Linear-like) with designed light and dark themes, plus gentle motion: cards rise in, tiles lift on hover, insights sit in highlighted callouts. Keep text large enough to read at a glance. Check UI changes in **both themes**, and at 1440, 1280, 768 and 390 px.
- **The app starts empty.** Nothing is analysed until a file is uploaded, or until "Try sample data" is pressed on purpose.
- **The landing page hero is a fixed screenshot** of the dashboard (`static/hero-light.png`, `static/hero-dark.png`). It's shown whatever data is loaded, with no caption under it. Retake it if the Overview's look changes.

## Run and test

From a terminal (e.g. VS Code's) in the project folder:

```bash
cd "C:\Users\bhavn\OneDrive\Desktop\Business_Insights_Dashboard"
python -m streamlit run app.py      # opens http://localhost:8501; Ctrl+C stops it
python -m pytest                    # 113 tests, about 1.5 minutes
python -m pip install -r requirements-dev.txt   # only on a new machine or "module not found"
```

- **Python setup:** the packages are installed in the system Python 3.14. The `venv/` folder is old and empty; ignore it.
- **Requirements:** `requirements.txt` lists streamlit 1.59, pandas 3, numpy 2, plotly 6, statsmodels 0.15 and openpyxl. `requirements-dev.txt` adds pytest.
- **`.claude/launch.json`** (git-ignored) runs a preview server on port 8510 with `--server.headless true`. `.streamlit/config.toml` has `headless = true`: with `false`, Streamlit Community Cloud hangs at the first-run email prompt and the app never starts. So locally `streamlit run` doesn't open a browser; open http://localhost:8501.
- **`.streamlit/config.toml` is generated.** Change `ui/tokens.py`, then run `python -m ui.tokens` to rewrite it.

## Architecture

```
app.py            st.navigation; theme CSS; background warm-up of statsmodels; sidebar (not on Home)
core/             pure pandas, unit-tested; no UI
  schema.py       18 canonical fields (order_date + revenue required), synonym matching, capabilities
  cleaning.py     safe cleaning: blank rows, duplicates, text normalising, numbers ($€,%), dates
                  (day-first vs month-first detected from the whole column); never fills missing numbers
  ingest.py       read CSV/XLSX (encoding fallback), apply mapping, derive (profit = revenue - cost,
                  discount 20 -> 0.20, ship_days, synthetic order_id), save uploads to data/uploads/<digest>
  state.py        active dataset: None until upload; "sample" only when chosen; kept in ?ds= URL param
  filters.py      date presets anchored to the data's last date, comparison windows (only when fully
                  covered by data), dimension filters (region/category/segment), cross-filter queue
  metrics.py      KPIs, series, breakdowns, top movers, comparison-series alignment
  insights.py     plain-language: overview_verdict, trend/breakdown one-liners, *_takeaways per page
  anomalies.py    unusual months: out-of-sample expectation, robust z >= 3.5, skips slices < 15 orders/month
  forecasting.py  seasonal naive / ETS / SARIMA, rolling-origin back-test, Auto = lowest MASE, 80/95% ranges
  simulator.py    what-if: discount (data-driven slope per category), price, volume; waterfall steps
  analytics/      customers.py (RFM, cohorts, new vs returning), products.py (Pareto/ABC, loss-makers,
                  discount bands, seasonality), operations.py (shipping, US state detection)
  db.py           SQLite database/insightsphere.db (git-ignored): revenue targets. Its forecast-runs
                  functions still exist (and are tested) but no page uses them since Saved runs was removed.
ui/
  tokens.py       single source of design tokens (light/dark) -> CSS variables + config.toml
  theme.css       all styling, written against --is-* variables
  components.py   KPI tile, card(help=, insight=), verdict_banner, takeaways, item lists, empty states, tips
  blocks.py       KPI row (+ hover help), trend card, ranked bars, cross-filter charts, cached forecast/anomalies
  charts.py       Plotly house style, color maps, heatmap labels, formatters
  shell.py        page shell: header with date controls + theme switch, sidebar, PageContext, page()
  upload.py       upload + review card on the Home page: rows, columns, time covered, revenue,
                  health check, unlocked views; column matching collapsed, opens itself only on a problem
  report.py       one-click self-contained HTML report (inline SVG charts), prints to A4 PDF
views/            one file per page: home, overview, sales, customers, regions, operations, forecast, data
static/           hero images, served at app/static/ (enableStaticServing = true)
docs/screenshots/ README images
tests/            unit tests + AppTest renders of every page with 4 uploads (sample, renamed, minimal, messy)
```

**Navigation:**

- Home (`/`, the landing page; no sidebar)
- Analytics: Overview (`/overview`), Sales, Customers, Regions, Operations
- Planning: Forecast (`/forecast`), with Forecast / What-if tabs
- There is no Data page: it was removed on 2026-11-28 because Home already handles uploads.

## What each page shows

- **Home:**
  - A hero ("Your sales, decoded.") with the fixed screenshot.
  - "Upload your data" scrolls to a big drop zone. After a drop, a review card sums up the file
    (stats from `ingest.upload_summary`) with "Continue to dashboard".
  - "Try sample data"; "Continue with <file>" when data is loaded.
  - Feature cards and a footer.
- **Overview:**
  - A "Bottom line" verdict banner.
  - KPI tiles (change vs the comparison period, sparkline, target progress).
  - A trend chart with a bold conclusion line.
  - "Alerts and changes": unusual months, then category and sub-category movers
    (`highlights(headline=False)`; revenue and margin are already in the verdict and tiles).
  - **Download report**.
- **Sales:** product tiles (items sold, products sold, price per item, products losing money), takeaways,
  product mix treemap, biggest loss-makers, seasonality, and "Look up any product" (collapsed).
- **Customers:** 4 customer tiles, takeaways, RFM segments, new vs returning, and top customers.
- **Regions:** region tiles, takeaways, a US map (revenue or margin), a state ranking with a Profit/Loss
  column, and a state explorer.
- **Operations:** 5 tiles, takeaways, margin by discount band, discount vs margin scatter, ship modes,
  and how long orders take.
- **Forecast:**
  - Controls in plain words: "What to forecast", "Plan by" (Month/Week), "How many months ahead".
    The method is always Auto (no Method picker, no method-comparison table: too technical).
  - Tiles (next N months, likely range, busiest month ahead, "Usually off by"), 2 takeaways (quietest
    month, how far to trust it), the chart ("What happened" / Forecast / Likely and Possible range),
    a "Month by month" table (Expected, Could be as low as, Could be as high as) and Download CSV.
  - **What-if** tab: three lever meters (Discounts, Prices, Items sold). Each says what its position
    means ("5 pts deeper"), gives an example ("Average discount 16% -> 21%") and its own profit effect.
    The meter fills from the centre in blue (profit up) or orange (profit down), colored per slider by
    CSS injected for `.st-key-wi-*`. Then result tiles, the waterfall and a by-category table.
  - The Saved runs tab was removed at the user's request (2026-11-28).
- **Data page: removed** (2026-11-28, the user found it redundant with Home). Uploading a new file on Home
  replaces the current one. Lost with it: Remove dataset, the row explorer/export and the monthly-target
  editor (`blocks._revenue_target` still reads saved targets, so tiles show progress only if targets exist).

## Gotchas learned the hard way

- **Theme switching:** done in place by calling Streamlit's own React `setTheme`, found through the `.stApp` fiber (see `ui/shell.py`).
  - Never reload the page for it.
  - The helper script and a hidden "theme-sync" button live in `st-key-hidden-*` containers. They, and their layout wrapper, are `display:none`.
  - On a session's first run, the switch is synced to the theme stored in localStorage.
- **Charts read the theme from the switch's value** (`charts.current_mode()`), because `st.context.theme` lags one rerun.
- **Streamlit's header and toolbar** sit above the page. When the sidebar is collapsed they swallow clicks, so `theme.css` gives them `pointer-events: none`, with their own buttons re-enabled.
  - The header logo (`stHeaderLogo`) is hidden on Home.
  - On other pages, content gets extra top padding whenever that logo shows.
- **`st.html` strips inline SVG**, so HTML components render through `st.markdown(unsafe_allow_html=True)`. Use `<div>`, not `<p>`.
- **Run scripts with `st.html(..., unsafe_allow_javascript=True)`** inside a hidden container, not `components.html`. The iframe it creates shifts the layout.
- **Deferred `st.download_button(data=callable)`** runs in a background thread with no session. Capture everything the callable needs when the button is drawn (see `views/overview.py`).
- **AppTest `switch_page` matches pages by URL path**, so each page's file name must equal its `url_path`. That's why the Forecast page is `views/forecast.py`.
- **pandas 3:** `stack()` keeps NaN, and `.round()` warns on datetimes.
- **Headless-browser screenshots (Edge over CDP)** were used for visual QA. The scripts lived in the session scratchpad, which is temporary, so recreate them if needed.
  - Use a random debugging port and wait about 15 seconds for Streamlit to render.
  - The in-app browser pane is too small for layout checks.
- **Styling hooks that changed in Streamlit 1.59:**
  - Tabs are react-aria: `[role=tablist] > [data-testid=stTab][aria-selected]`, not `[data-baseweb=tab]`.
  - Segmented controls: `[data-testid=stButtonGroup] button[data-variant=segmented_control][aria-checked]`.
- **Entrance animations use `animation-fill-mode: backwards`**, never `both`. With `both` the finished
  animation keeps `transform: none` applied and silently cancels the hover lift on tiles and cards.
- **KPI tiles use a container query** (`.is-kpi { container-type: inline-size }`): in tiles narrower than
  215px the change badge sits under the label in every tile alike, so the numbers line up.
- **Shell heredocs** in this Windows Git Bash sometimes choke on apostrophes. Write longer edit scripts to a file and run them.

## Deployment

- **Live:** https://insightsphere-dashboard.streamlit.app (Streamlit Community Cloud, deployed 2026-12-15).
- **Source:** repo `Bhavneet-sketch06/TR103-Data_Analytics`, branch `main`, main file `InsightSphere/app.py`,
  Python 3.14 (the version the tests pass on). No secrets needed.
- It redeploys by itself when `tr103/main` changes; if it shows "Oh no. Error running app", open
  Manage app (bottom right) for the logs, and use ⋮ → Reboot app after pushing a fix.
- First deploy failed because `headless = false` made Streamlit wait at its first-run email prompt; it is now `true`.
- Vercel was considered and ruled out: it can't keep a Streamlit server and its live connection running.

## Git and GitHub

- **Branch:** work happens on `rebuild/v2` (the old `master` has only the original commit).
- **Destination:** pushes go to **TR103-Data_Analytics**, https://github.com/Bhavneet-sketch06/TR103-Data_Analytics, into the `InsightSphere/` folder on `main`, next to the owner's weekly training PDFs. Never touch the PDFs.
- **Remotes:**
  - `tr103` is that repo.
  - `origin` is `Bhavneet-sketch06/InsightSphere`, which still has the **old** version. Only push there if asked.
- **How a push works:** a separate git worktree on branch `tr103-main` follows `tr103/main`, and changes move into it with `git subtree`:

```bash
# 1. commit in the project (end the message with the Co-Authored-By line)
git add -A && git commit -m "..."

# 2. merge into the TR103 checkout and push
cd <worktree>                                  # git worktree list shows it
git fetch tr103 && git merge --ff-only tr103/main
git subtree merge --prefix=InsightSphere rebuild/v2 -m "Update InsightSphere: ..."
git push tr103 tr103-main:main
```

- **If the worktree is gone** (it lived in a temporary folder):

```bash
git worktree prune
git worktree add <some-folder> tr103-main
cd <some-folder> && git fetch tr103 && git merge --ff-only tr103/main
```

- **If `git subtree merge` says "working tree has modifications"**, Windows temp clean-up has emptied the worktree's files.
  - Check that `git status` there lists only deletions (` D`).
  - Then run `git restore .` in the worktree and retry.
- **Check that GitHub matches the project:** run `git fetch tr103`, then `git rev-parse "rebuild/v2^{tree}"` must equal `git rev-parse "tr103/main:InsightSphere"`.
- **State at handoff (2026-11-28):** they matched. The only uncommitted item is the `Report/` folder, which is untracked on purpose (see below).

## TR-103 training report (separate from the app)

- **What and where:** `Report/TR103_Training_Report_Bhavneet_Kour.docx`. This is the user's college training report about InsightSphere, in the GNDEC "Four Weeks Training" Word format. It was written in another session on 2026-11-13.
- **Not in git, on purpose.** The user said "not yet" to pushing it, so **ask before committing it**. The usual push-as-you-go rule doesn't cover it. It also holds personal details (name, roll numbers), and the repo is public.
- **The user's rules for the report:**
  - Write in the first person, in a plain student voice, so it reads as the user's own work. Use "%" rather than "per cent".
  - Keep it to **50–55 pages** in total (it was 55 at handoff).
  - Week plan:
    - weeks 1–3: Python, NumPy, pandas and Matplotlib;
    - week 4: Seaborn, then the project starts;
    - week 5: the analysis pages;
    - week 6: forecasting, testing and the report.
  - The project must never look crammed into the last week.
  - Results figures come from the Superstore sample. Never invent numbers.
- **Still for the user to fill in** (highlighted yellow in the document):
  - the GNDEC logo and the declaration date;
  - the Director's and the trainer's names;
  - the HoD's name and the company address.
  - The Principal's name (copied from the college's sample) isn't highlighted, but also needs checking.
- **How it was built:** Node docx-js scripts in a temporary session folder, now gone. Word's COM automation updated the contents fields and exported a PDF to check page counts. To edit it now, either change the .docx directly (e.g. python-docx, or by hand in Word), or regenerate it after rewriting the scripts.

## Possible next steps (none requested yet)

- Finish the training report's highlighted fields, then decide whether to push it.
- Deploy for free on Streamlit Community Cloud, so the dashboard opens from a link.
- Update the old `origin` repo (`Bhavneet-sketch06/InsightSphere`) to the new version.
- After any visible UI change, retake `static/hero-*.png` and `docs/screenshots/*`.
