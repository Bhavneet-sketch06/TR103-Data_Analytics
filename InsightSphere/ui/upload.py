"""
Upload and review flow, shared by the Home and Data pages.

    uploaded = upload.file_picker("home")
    if uploaded is not None:
        upload.mapping_step(uploaded, "home", on_done=...)

After a file is dropped, one review card shows what's in it (rows, columns,
dates, revenue), a short health check and the views it unlocks. The column
matching is pre-filled and tucked into a collapsible section; it opens by
itself only when something needs fixing.
"""

from __future__ import annotations

from typing import Callable

import streamlit as st

from core import ingest, state
from core.schema import FIELDS, suggest_mapping, validate_mapping
from ui import components as ui
from ui.charts import money

TYPES = ["csv", "xlsx", "xls"]


def _nonce_key(key: str) -> str:
    return f"_upload-nonce-{key}"


def file_picker(key: str):
    """The file drop zone. Bumping its nonce (after use or cancel) clears it."""
    nonce = st.session_state.setdefault(_nonce_key(key), 0)
    return st.file_uploader("Sales file", type=TYPES, key=f"upload-{key}-{nonce}",
                            label_visibility="collapsed")


def clear(key: str) -> None:
    st.session_state[_nonce_key(key)] = st.session_state.get(_nonce_key(key), 0) + 1


# ----------------------------------------------------------
# Review pieces (plain HTML, styled in theme.css under .is-review-*)
# ----------------------------------------------------------

def _file_size(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    return f"{max(n / 1024, 0.1):.0f} KB" if n >= 1024 else f"{n} bytes"


def _rows(n: int, noun: str = "row") -> str:
    return f"{n:,} {noun}" + ("" if n == 1 else "s")


def _share(x: float) -> str:
    return "under 0.1%" if 0 < x < 0.001 else f"{x:.1%}"


def _header(name: str, size: int, ready: bool) -> str:
    kind = "Excel" if name.lower().endswith((".xlsx", ".xls")) else "CSV"
    tone, text = ("good", "Ready to analyse") if ready else ("warn", "Needs a quick fix")
    return (
        '<div class="is-review-head">'
        f'<div class="is-review-file"><div class="is-review-icon">{ui.icon("file", 24)}</div>'
        f'<div style="min-width:0"><div class="is-review-name" title="{ui.esc(name)}">{ui.esc(name)}</div>'
        f'<div class="is-review-meta">{kind} file · {_file_size(size)} · checked on your computer</div></div></div>'
        f'<span class="is-review-status {tone}"><span class="is-review-dot"></span>{text}</span></div>'
    )


def _stats(s: dict) -> str:
    if s["rows_ready"] is None:
        rows_sub = "match a date and revenue below"
    elif s["rows_ready"] == s["rows_in_file"]:
        rows_sub = "all ready to analyse"
    else:
        rows_sub = f"{s['rows_ready']:,} ready to analyse"
    if s["months"]:
        span_value = f"{s['months']} month{'s' if s['months'] != 1 else ''}"
        span_sub = f"{s['date_min']:%b %Y} – {s['date_max']:%b %Y}"
    else:
        span_value, span_sub = "—", "match an order date below"
    revenue_value = money(s["revenue_total"]) if s["revenue_total"] is not None else "—"
    tiles = [  # (icon, tint from the chart palette, label, value, note)
        ("rows", 1, "Rows", f"{s['rows_in_file']:,}", rows_sub),
        ("columns", 7, "Columns", f"{s['columns']:,}", f"{s['fields_mapped']} used by the dashboard"),
        ("calendar", 2, "Time covered", span_value, span_sub),
        ("dollar", 3, "Total revenue", revenue_value,
         "from the rows ready to analyse" if s["revenue_total"] is not None else "match a revenue column below"),
    ]
    return '<div class="is-review-stats">' + "".join(
        f'<div class="is-review-stat" style="--tone: var(--is-series-{tint})">'
        f'<div class="is-review-stat-top"><span class="is-review-stat-icon">{ui.icon(ic, 18)}</span>'
        f'<span class="is-review-stat-label">{label}</span></div>'
        f'<div class="is-review-stat-value">{ui.esc(value)}</div>'
        f'<div class="is-review-stat-sub">{ui.esc(sub)}</div></div>'
        for ic, tint, label, value, sub in tiles
    ) + "</div>"


def _checks(s: dict) -> list[dict]:
    checks = []
    if s["missing_cells"] == 0:
        checks.append({"tone": "good", "title": "No missing values", "body": "Every cell in the file has a value."})
    else:
        where = " and ".join(f"“{c}”" for c in s["missing_top"])
        checks.append({
            "tone": "warn",
            "title": f"{_rows(s['missing_cells'], 'empty cell')} ({_share(s['missing_share'])})",
            "body": f"Mostly in {where}. They're left empty and never guessed.",
        })
    if s["duplicates"] == 0:
        checks.append({"tone": "good", "title": "No duplicate rows", "body": "Every row in the file is unique."})
    else:
        checks.append({"tone": "info", "title": f"{_rows(s['duplicates'], 'duplicate row')}",
                       "body": "Exact copies are removed, so nothing is counted twice."})
    if s["no_date"] is not None:
        if s["no_date"] == 0:
            body = (f"From {s['date_min']:%d %b %Y} to {s['date_max']:%d %b %Y}." if s["date_min"] is not None
                    else "Every row has a date.")
            checks.append({"tone": "good", "title": "All order dates are readable", "body": body})
        else:
            one = s["no_date"] == 1
            checks.append({"tone": "warn",
                           "title": f"{_rows(s['no_date'])} {'has' if one else 'have'} no readable order date",
                           "body": "It's left out, because it can't be placed on a timeline." if one
                                   else "They're left out, because they can't be placed on a timeline."})
    if s["no_revenue"] is not None:
        if s["no_revenue"] == 0:
            checks.append({"tone": "good", "title": "All revenue values are numbers",
                           "body": "So every total adds up correctly."})
        else:
            one = s["no_revenue"] == 1
            checks.append({"tone": "warn",
                           "title": f"{_rows(s['no_revenue'])} {'has' if one else 'have'} no revenue value",
                           "body": "It's left out of totals." if one else "They're left out of totals."})
    if s["blank_rows"]:
        checks.append({"tone": "info", "title": f"{_rows(s['blank_rows'], 'empty line')} skipped",
                       "body": "Spacer lines with no values at all, common in exported reports."})
    return checks


def _check_grid(checks: list[dict]) -> str:
    icons = {"good": "check", "warn": "alert", "info": "info"}
    return '<div class="is-review-checks">' + "".join(
        f'<div class="is-review-check {c["tone"]}"><span class="is-review-check-icon">{ui.icon(icons[c["tone"]], 18)}</span>'
        f'<div style="min-width:0"><div class="is-review-check-title">{ui.esc(c["title"])}</div>'
        f'<div class="is-review-check-body">{ui.esc(c["body"])}</div></div></div>'
        for c in checks
    ) + "</div>"


def _unlocks(unlocks) -> str:
    pills = "".join(
        f'<span class="is-review-unlock on">{ui.icon("check", 15)}{ui.esc(label)}</span>' if on else
        f'<span class="is-review-unlock off" title="Needs a column your file may not have">'
        f'{ui.icon("lock", 14)}{ui.esc(label)}</span>'
        for label, on in unlocks
    )
    return f'<div class="is-review-unlocks">{pills}</div>'


def _section(label: str, icon_name: str, badge: str, tone: str) -> str:
    return (f'<div class="is-review-label"><span class="is-review-label-icon">{ui.icon(icon_name, 16)}</span>'
            f'<span>{ui.esc(label)}</span><span class="is-review-badge {tone}">{ui.esc(badge)}</span></div>')


def _health_badge(checks: list[dict]) -> tuple[str, str]:
    to_look = sum(c["tone"] == "warn" for c in checks)
    if to_look:
        return f"{to_look} to look at", "warn"
    return ("All clear", "good") if all(c["tone"] == "good" for c in checks) else ("Fixed for you", "info")


# ----------------------------------------------------------
# The review step
# ----------------------------------------------------------

def mapping_step(uploaded, key: str, *, on_done: Callable[[str], None],
                 confirm_label: str = "Continue to dashboard") -> None:
    """
    Review card for a freshly uploaded file. Columns are matched
    automatically; the confirm button activates the dataset across the app
    and calls on_done(filename).
    """
    data = uploaded.getvalue()
    try:
        raw, report = ingest.read_and_clean(data, uploaded.name)
    except ValueError as exc:
        st.error(str(exc))
        return

    nonce = st.session_state.get(_nonce_key(key), 0)
    ui.stepper(["Upload", "Review", "Explore"], active=1)
    pending_key = f"_pending-mapping-{ingest.file_digest(data)}"
    suggested = st.session_state.setdefault(pending_key, suggest_mapping(raw.columns))

    with st.container(key=f"card-review-{key}"):
        head = st.container()   # filled once the mapping below is known

        with st.expander("Check how your columns were matched", icon=":material/tune:",
                         expanded=bool(validate_mapping(suggested, raw)), key=f"match-{key}-{nonce}"):
            ui.render('<div class="is-card-sub" style="margin:0 0 10px">We matched these automatically. '
                      "Order date and revenue are required; every other field unlocks more views.</div>")
            options = ["—"] + list(raw.columns)
            chosen = {}
            cols = st.columns(3, gap="medium")
            for i, field in enumerate(FIELDS):
                current = suggested.get(field.key)
                with cols[i % 3]:
                    pick = st.selectbox(
                        field.label + (" *" if field.required else ""), options,
                        index=options.index(current) if current in options else 0,
                        key=f"map-{key}-{nonce}-{field.key}", help=field.help or None,
                    )
                chosen[field.key] = None if pick == "—" else pick

        with st.expander("Preview the first rows", icon=":material/table_view:", key=f"preview-{key}-{nonce}"):
            st.dataframe(raw.head(8), hide_index=True, width="stretch")

        problems = validate_mapping(chosen, raw)
        summary = ingest.upload_summary(raw, report, chosen)

        with head:
            ui.render(_header(uploaded.name, uploaded.size, ready=not problems) + _stats(summary))
            for problem in problems:
                st.warning(problem, icon=":material/error:")
            checks = _checks(summary)
            unlocked = sum(on for _, on in summary["unlocks"])
            ui.render(_section("Health check", "shield", *_health_badge(checks)) + _check_grid(checks)
                      + _section("What you'll be able to see", "layout",
                                 f"{unlocked} of {len(summary['unlocks'])} views", "info")
                      + _unlocks(summary["unlocks"]))

        with st.container(horizontal=True, horizontal_alignment="right", key=f"review-actions-{key}"):
            cancel = st.button("Cancel", type="tertiary", key=f"cancel-{key}")
            apply = st.button(confirm_label, type="primary", icon=":material/arrow_forward:",
                              icon_position="right", disabled=bool(problems), key=f"apply-{key}")

    if cancel:
        clear(key)
        st.session_state.pop(pending_key, None)
        st.rerun()
    if apply:
        state.activate_upload(data, uploaded.name, chosen)
        clear(key)
        st.session_state.pop(pending_key, None)
        on_done(uploaded.name)
