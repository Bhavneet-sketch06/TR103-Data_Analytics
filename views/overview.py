"""Overview: the one-glance answer. Is the business doing well, and what changed?

Only the whole-business picture lives here; product, customer, region and
operations detail each have their own page, so nothing is said twice."""

from __future__ import annotations

import streamlit as st

from core import anomalies, filters, insights, metrics
from ui import blocks, report, shell
from ui import components as ui

def _report_button(page_ctx) -> None:
    """
    Download button for the HTML report. Streamlit builds a deferred download
    in a background thread with no session, so everything the report needs
    (data, filters, window) is captured now; only the work happens on click.
    """
    selections, key = filters.selections(), blocks.selection_key()
    history = filters.apply_dimension_filters(page_ctx.df, selections)
    digest, window_ = page_ctx.dataset.digest, page_ctx.window

    def build() -> str:
        alerts = blocks.cached_anomalies(digest, key, window_.start, window_.end, page_ctx.hist)
        try:
            forecast = blocks.cached_forecast(digest, key, "revenue", "Month", 6, "Auto", history)
        except ValueError:                 # not enough history to forecast: the report leaves it out
            forecast = None
        return report.build(page_ctx, selections, forecast=forecast, alerts=alerts)

    st.download_button(
        "Download report", data=build, file_name=report.file_name(page_ctx.dataset.name), mime="text/html",
        icon=":material/download:", key="ov-report", on_click="ignore",
        help="A one-page HTML report of this view: KPIs, trend, alerts, breakdowns and a 6-month forecast. "
             "Open it in any browser; use Print to save it as a PDF.",
    )


ctx = shell.page("Overview", "How the business is doing in the selected period.", actions=_report_button)
if ctx is None:
    st.stop()
if ctx.cur.empty:
    ui.empty_state("No orders in this range", "Try a wider date range, or clear some filters.")
    st.stop()

cur, prev, window = ctx.cur, ctx.prev, ctx.window
period = blocks.period_label(window)

# ----------------------------------------------------------
# KPIs
# ----------------------------------------------------------

st.space("small")
ui.verdict_banner(insights.overview_verdict(cur, prev, period))

st.space("small")
preferred = ["revenue", "profit", "margin", "orders", "aov", "customers", "units"]
available = [k for k in preferred if k in metrics.kpis(cur)]
blocks.kpi_row(ctx, available[:5])

# ----------------------------------------------------------
# Trend + highlights
# ----------------------------------------------------------

found = blocks.cached_anomalies(ctx.dataset.digest, blocks.selection_key(), window.start, window.end, ctx.hist)

st.space("small")
left, right = st.columns([2, 1], gap="medium")
with left:
    blocks.trend_card(ctx, "ov-trend", "Performance over time", alerts=found[found["scope"] == "Total"])
with right:
    subtitle = "Unusual months in this period" + (f", then what grew or shrank {period}" if prev is not None else "")
    with ui.card("ov-highlights", "Alerts and changes", subtitle,
                 help="Green = good news, red = a problem, amber = worth watching. A month is flagged as "
                      "unusual when it's far from what the months before it suggested."):
        alerts = anomalies.as_items(found, limit=3)
        if not alerts:
            alerts = [{"tone": "info", "title": "No unusual months",
                       "body": "Every month in this period was within the normal range for its slice."}]
        # Revenue and margin are already in the verdict and the tiles above.
        moves = insights.highlights(cur, prev, period, limit=6 - len(alerts), headline=False,
                                    dims=(("category", "Category"), ("sub_category", "Sub-category")))
        ui.item_list(alerts + moves)
        if prev is None:
            st.caption("Choose “Same period last year” or “Previous period” to also see what changed.")
