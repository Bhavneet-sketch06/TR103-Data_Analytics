"""Forecast: where the business is heading (Forecast), what would change it (What-if), and saved runs."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import db, filters, forecasting, insights, simulator
from core.schema import FIELD_BY_KEY
from ui import blocks, charts, shell
from ui import components as ui

ctx = shell.page("Forecast", "Where the business is heading, and what would change it.", date_controls=False)
if ctx is None:
    st.stop()

# Forecasts learn from all history (dimension filters still apply), not just the selected date range.
history = filters.apply_dimension_filters(ctx.df, filters.selections())
if history.empty:
    ui.empty_state("No orders match these filters", "Clear some filters to forecast.")
    st.stop()

t = charts.tokens_for(charts.current_mode())
selection_key = blocks.selection_key()
GRAIN_UNIT = {"Month": "month", "Week": "week"}


def _rounded(value: float, kind: str) -> str:
    """Whole thousands / one-decimal millions, so a range fits in a tile: $231K – $463K."""
    prefix = "$" if kind == "money" else ""
    if abs(value) >= 1e6:
        return f"{prefix}{value / 1e6:.1f}M"
    if abs(value) >= 1e3:
        return f"{prefix}{value / 1e3:.0f}K"
    return f"{prefix}{value:,.0f}"


forecast_tab, whatif_tab, runs_tab = st.tabs(
    [":material/insights: Forecast", ":material/tune: What-if", ":material/history: Saved runs"])

# ==========================================================
# FORECAST
# ==========================================================

with forecast_tab:
    st.space("xsmall")
    metric_options = [m for m in forecasting.METRICS
                      if m in ("revenue", "orders") or (m == "profit" and "profit" in history)
                      or (m == "units" and "quantity" in history)]
    c1, c2, c3 = st.columns([3, 1.5, 2.4], vertical_alignment="bottom", gap="medium")
    metric = c1.segmented_control("What to forecast", metric_options, default="revenue", key="fc-metric",
                                  format_func=forecasting.METRICS.get) or "revenue"
    grain = c2.segmented_control("Plan by", list(forecasting.SEASON), default="Month", key="fc-grain",
                                 help="Month suits most planning. Week shows the next few weeks in more detail.") \
        or "Month"
    max_h = 12 if grain == "Month" else 26
    horizon = c3.slider(f"How many {GRAIN_UNIT[grain]}s ahead", 3 if grain == "Month" else 4, max_h,
                        6 if grain == "Month" else 8, key=f"fc-h-{grain}")
    # Several methods are tested on your past data and the most accurate one is used.
    model = "Auto"

    try:
        with st.spinner("Learning from your past sales…"):
            result = blocks.cached_forecast(ctx.dataset.digest, selection_key, metric, grain, horizon, model, history)
    except ValueError as exc:
        ui.empty_state("Not enough history to forecast", str(exc), icon_name="chart")
        st.stop()

    f = result.forecast
    y = result.series
    chosen = result.comparison.set_index("model").loc[result.chosen]
    kind = "count" if metric in ("orders", "units") else "money"
    unit = GRAIN_UNIT[grain]

    # Same periods one year earlier, for context.
    year_ago = f.index - (pd.DateOffset(years=1) if grain == "Month" else pd.Timedelta(weeks=52))
    last_year = y.reindex(year_ago)
    change = (f.mean.sum() - last_year.sum()) / last_year.sum() if last_year.notna().all() and last_year.sum() else None

    st.space("small")
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        ui.kpi_tile(f"Next {horizon} {unit}s", blocks.fmt(f.mean.sum(), kind), change=change,
                    period=f"vs the same {unit}s last year" if change is not None else "expected in total",
                    help_text=f"The total expected over the next {horizon} {unit}s, and how it compares "
                              f"with the same {unit}s last year.")
    with k2:
        ui.kpi_tile("Likely range", f"{_rounded(f.lo80.sum(), kind)} – {_rounded(f.hi80.sum(), kind)}",
                    period="8 times in 10 the total lands here",
                    help_text="Nobody can predict the exact number. The real total will most likely fall "
                              "somewhere between these two.")
    with k3:
        busiest = int(f.mean.argmax())
        when = f"{f.index[busiest]:%b %Y}" if grain == "Month" else f"Wk of {f.index[busiest]:%b %d}"
        ui.kpi_tile(f"Busiest {unit} ahead", when, period=f"about {blocks.fmt(f.mean[busiest], kind)}",
                    help_text=f"The {unit} expected to sell the most. Have stock and staff ready.")
    with k4:
        mape = chosen["mape"]
        has_mape = mape is not None and pd.notna(mape)
        ui.kpi_tile("Usually off by", f"about {mape:.0%}" if has_mape else "—",
                    period=f"when tested on your past {unit}s",
                    help_text=f"We hid some of your past {unit}s, forecast them, and compared with what really "
                              "happened. This is how far off it was on average. Smaller is better.")

    st.space("small")
    ui.takeaways("fc-takeaways", insights.forecast_takeaways(result))

    # ---------- chart ----------
    st.space("small")
    shown = y.iloc[-(36 if grain == "Month" else 104):]
    accent = t["accent"]
    with ui.card("fc-chart", f"{forecasting.METRICS[metric]} forecast",
                 "Grey line: what really happened. Dashed line: the forecast. Shaded area: where it will "
                 "probably land.",
                 help="The dashed line is the most likely path. The darker shading is where the real number will "
                      "probably land (8 times in 10); the lighter shading is the wider possible range."):
        fig = go.Figure()
        band_x = [shown.index[-1], *f.index]
        for lo, hi, alpha, name in ((f.lo95, f.hi95, 0.10, "Possible range"), (f.lo80, f.hi80, 0.20, "Likely range")):
            fig.add_scatter(x=band_x + band_x[::-1],
                            y=[shown.iloc[-1], *hi] + [*lo[::-1], shown.iloc[-1]],
                            fill="toself", fillcolor=charts.rgba(accent, alpha), line=dict(width=0),
                            mode="lines", name=name, hoverinfo="skip")
        fig.add_scatter(x=shown.index, y=shown.values, name="What happened", mode="lines",
                        line=dict(color=t["text_2"], width=2), hovertemplate=blocks.HOVER[blocks.METRIC_FMT.get(metric, "count")])
        fig.add_scatter(x=band_x, y=[shown.iloc[-1], *f.mean], name="Forecast", mode="lines+markers",
                        line=dict(color=accent, width=2.5, dash="dash"), marker=dict(size=6),
                        hovertemplate=blocks.HOVER[blocks.METRIC_FMT.get(metric, "count")])
        fig.add_vline(x=shown.index[-1], line=dict(color=t["border_strong"], width=1, dash="dot"))
        charts.style(fig, height=380, legend=True, y_format=blocks.AXIS_FMT["money" if kind == "money" else "count"],
                     x_format="%b %Y" if grain == "Month" else "%b %d, %Y")
        fig.update_traces(selector=dict(fill="toself"), line_width=0)   # style() gives lines 2px; bands have none
        if metric in forecasting.NON_NEGATIVE:
            fig.update_yaxes(rangemode="tozero")
        charts.show(fig, key=f"fc-chart-{metric}-{grain}")
        for note in result.notes:
            st.caption(note)

    # ---------- month-by-month numbers ----------
    st.space("small")
    with ui.card("fc-table", f"{unit.title()} by {unit}",
                 f"The forecast for each {unit}, and how low or high it could reasonably go."):
        out = f.frame().reset_index(names="period")[["period", "forecast", "lo80", "hi80"]]
        st.dataframe(
            out, hide_index=True, width="stretch", height=charts.table_height(len(out), 8),
            column_config={
                "period": st.column_config.DateColumn(unit.title(), format="MMM YYYY" if grain == "Month"
                                                      else "MMM D, YYYY"),
                **{c: st.column_config.NumberColumn(label, format="dollar" if kind == "money" else "%d")
                   for c, label in (("forecast", "Expected"), ("lo80", "Could be as low as"),
                                    ("hi80", "Could be as high as"))},
            },
        )
        a, b = st.columns([1, 1])
        with a:
            blocks.download(out.rename(columns={"period": unit, "forecast": "expected", "lo80": "low",
                                                "hi80": "high"}),
                            f"forecast_{metric}_{grain.lower()}.csv", key="fc-dl", label="Download CSV")
        with b:
            if st.button("Save this forecast", icon=":material/bookmark_add:", width="stretch", key="fc-save"):
                db.save_run(
                    dataset_name=ctx.dataset.name, dataset_digest=ctx.dataset.digest, metric=metric,
                    grain=grain, horizon=horizon, model=result.chosen,
                    mape=float(chosen["mape"]) if chosen["mape"] is not None and pd.notna(chosen["mape"]) else None,
                    params={"filters": filters.selections(), "requested_model": model,
                            "mase": float(chosen["mase"]) if pd.notna(chosen["mase"]) else None},
                    results={"index": [d.isoformat() for d in f.index],
                             **{c: getattr(f, c).tolist() for c in ("mean", "lo80", "hi80", "lo95", "hi95")},
                             "history_index": [d.isoformat() for d in shown.index],
                             "history": shown.tolist()},
                )
                st.toast("Saved. You'll find it in the Saved runs tab.", icon=":material/check_circle:")

# ==========================================================
# WHAT-IF
# ==========================================================

with whatif_tab:
    st.space("xsmall")
    needed = [FIELD_BY_KEY[k].label for k in ("discount", "profit") if k not in history]
    if needed:
        ui.locked_state("The what-if simulator", needed)
    else:
        group = "category" if "category" in history else None
        recent = history[history["order_date"] > history["order_date"].max() - pd.DateOffset(months=12)]
        response = simulator.discount_response(recent, group or "category")
        base_h = horizon if grain == "Month" else 6
        try:
            baseline_run = blocks.cached_forecast(ctx.dataset.digest, selection_key, "revenue", "Month", base_h, "Auto", history)
            baseline_revenue = float(baseline_run.forecast.mean.sum())
            baseline_label = f"the forecast for the next {base_h} months"
        except ValueError:
            baseline_revenue = float(recent["revenue"].sum())
            baseline_label = "your last 12 months of sales"

        def _reset_levers():
            for key in ("wi-discount", "wi-price", "wi-volume"):
                st.session_state[key] = 0

        left, right = st.columns([4, 8], gap="medium")
        with left:
            with ui.card("wi-levers", "Try a change", f"Starting point: {baseline_label}."):
                d = st.slider("Give bigger or smaller discounts (points)", -10, 10, 0, key="wi-discount",
                              help="+5 means every discount is 5 points deeper (e.g. 15% off becomes 20% off).")
                p = st.slider("Raise or lower prices (%)", -10, 10, 0, key="wi-price",
                              help="Changes the price before any discount. Your costs stay the same.")
                v = st.slider("Sell more or fewer items (%)", -20, 20, 0, key="wi-volume",
                              help="More items sold also means more costs.")
                st.button("Start over", icon=":material/restart_alt:", on_click=_reset_levers, width="stretch",
                          key="wi-reset")
                st.caption("The discount effect is based on how profit moved with discounts in your last 12 "
                           "months of sales. It's a pattern from your data, not a guarantee.")
        result_sim = simulator.simulate(baseline_revenue, response, simulator.Levers(d / 100, p / 100, v / 100))
        with right:
            r1, r2, r3 = st.columns(3)
            base_rev, base_profit = result_sim["baseline_revenue"], result_sim["baseline_profit"]
            with r1:
                ui.kpi_tile("Revenue", charts.money(result_sim["revenue"]),
                            change=(result_sim["revenue"] - base_rev) / base_rev if base_rev else None,
                            period=f"without changes {charts.money(base_rev)}")
            with r2:
                ui.kpi_tile("Profit", charts.money(result_sim["profit"]),
                            change=(result_sim["profit"] - base_profit) / abs(base_profit) if base_profit else None,
                            period=(f"likely {charts.money(result_sim['profit_low'])} – "
                                    f"{charts.money(result_sim['profit_high'])}"
                                    if result_sim["profit_high"] - result_sim["profit_low"] > 1
                                    else f"without changes {charts.money(base_profit)}"))
            with r3:
                ui.kpi_tile("Profit margin", charts.pct(result_sim["margin"]),
                            change=(result_sim["margin"] - result_sim["baseline_margin"])
                            if result_sim["margin"] is not None else None, kind="pp",
                            period=f"without changes {charts.pct(result_sim['baseline_margin'])}")
            st.space("small")
            change = result_sim["profit"] - base_profit
            if abs(change) < 0.5:
                sentence = "Move the sliders to see how profit would change."
            else:
                sentence = (f"With these changes, profit would be {charts.money(result_sim['profit'])} instead of "
                            f"{charts.money(base_profit)}: {'more' if change > 0 else 'less'} by "
                            f"{charts.money(abs(change))}.")
            with ui.card("wi-waterfall", "Where the profit change comes from",
                         "Profit without changes, what each change adds or takes away, and the new profit.",
                         insight=sentence,
                         help="Start from the expected profit (left), add or subtract the effect of each "
                              "slider, and you get the new profit (right). Blue raises profit, orange lowers it."):
                names = {"Baseline": "Profit now", "Discount": "Discounts", "Price": "Prices", "Volume": "Items sold"}
                steps = [(names.get(n, n), v) for n, v in result_sim["steps"]]
                diverging = charts.diverging_scale()
                neg, pos = diverging[1][1], diverging[-2][1]
                fig = go.Figure(go.Waterfall(
                    x=[s for s, _ in steps] + ["New profit"],
                    y=[v for _, v in steps] + [0],
                    measure=["absolute", "relative", "relative", "relative", "total"],
                    text=[charts.money(v) if i == 0 else ("—" if abs(v) < 0.5 else
                                                           ("+" if v > 0 else "") + charts.money(v))
                          for i, (_, v) in enumerate(steps)] + [charts.money(result_sim["profit"])],
                    textposition="outside", cliponaxis=False, textfont=dict(color=t["text_2"]),
                    connector=dict(line=dict(color=t["border_strong"], width=1, dash="dot")),
                    increasing=dict(marker=dict(color=pos)), decreasing=dict(marker=dict(color=neg)),
                    totals=dict(marker=dict(color=t["text_3"])),
                    hovertemplate="%{x}: %{y:$,.0f}<extra></extra>",
                ))
                charts.style(fig, height=300, y_format="$~s", hovermode="closest")
                top = max(base_profit, result_sim["profit"], result_sim["profit_high"])
                fig.update_yaxes(range=[min(0, result_sim["profit"]) * 1.2, top * 1.25])
                fig.update_layout(waterfallgap=0.35)
                charts.show(fig, key="wi-waterfall")
            if group:
                with ui.card("wi-table", "By category", "How each category's profit would change."):
                    table = result_sim["table"].merge(response[[group, "slope", "discount"]],
                                                      left_on="group", right_on=group)
                    table["slope_pp"] = table["slope"]       # margin points per discount point
                    table["base_margin"] = table["baseline_profit"] / table["baseline_revenue"]
                    show = blocks.as_percent(table, "margin", "base_margin", "discount")
                    st.dataframe(
                        show[["group", "baseline_profit", "profit", "base_margin", "margin"]],
                        hide_index=True, width="stretch", height=charts.table_height(len(show)),
                        column_config={
                            "group": st.column_config.TextColumn("Category"),
                            "base_margin": blocks.pct_column("Margin now", width="small"),
                            "baseline_profit": st.column_config.NumberColumn("Profit now", format="dollar"),
                            "profit": st.column_config.NumberColumn("New profit", format="dollar"),
                            "margin": blocks.pct_column("New margin", width="small"),
                            "slope_pp": st.column_config.NumberColumn(
                                "Per +1pt discount", format="%.2f pt", width="small",
                                help="Observed change in margin (points) for each extra point of discount, "
                                     "across your order lines in the last 12 months."),
                        },
                    )

# ==========================================================
# SAVED RUNS
# ==========================================================

with runs_tab:
    st.space("xsmall")
    runs = db.list_runs()
    if runs.empty:
        ui.empty_state("No saved forecasts yet",
                       "On the Forecast tab, press “Save this forecast” to keep it here and compare later.",
                       icon_name="chart")
    else:
        runs = runs.assign(created_at=pd.to_datetime(runs["created_at"]), mape=runs["mape"] * 100,
                           metric=runs["metric"].map(lambda m: forecasting.METRICS.get(m, m)))
        with ui.card("runs-table", "Saved forecasts", "Newest first. Tick one or more to see them on a chart, "
                                                         "or to delete them."):
            event = st.dataframe(
                runs, hide_index=True, width="stretch", height=charts.table_height(len(runs), 10),
                key="runs-select", on_select="rerun", selection_mode="multi-row",
                column_order=["created_at", "dataset_name", "metric", "horizon", "grain", "mape"],
                column_config={
                    "created_at": st.column_config.DatetimeColumn("Saved", format="MMM D, YYYY h:mm a"),
                    "dataset_name": st.column_config.TextColumn("Dataset"),
                    "metric": st.column_config.TextColumn("Forecast of"),
                    "horizon": st.column_config.NumberColumn("Ahead", width="small"),
                    "grain": st.column_config.TextColumn("By", width="small"),
                    "mape": blocks.pct_column("Usually off by", width="small"),
                },
            )
            picked = runs.iloc[event.selection.rows]["id"].tolist() if event and event.selection.rows else []

            @st.dialog("Delete saved forecasts")
            def _confirm_delete(ids):
                st.write(f"Delete {len(ids)} saved forecast{'s' if len(ids) != 1 else ''}? This can't be undone.")
                a, b = st.columns(2)
                if a.button("Cancel", width="stretch"):
                    st.rerun()
                if b.button("Delete", type="primary", width="stretch"):
                    db.delete_runs(ids)
                    st.session_state.pop("runs-select", None)
                    st.rerun()

            with st.container(horizontal=True, horizontal_alignment="right"):
                if st.button("Delete selected", icon=":material/delete:", disabled=not picked, key="runs-delete"):
                    _confirm_delete(picked)
            if not picked:
                st.caption("Tip: tick the box at the start of a row to see that forecast on a chart.")

        if picked:
            st.space("small")
            with ui.card("runs-compare", "Compare forecasts", "Each saved forecast against what really happened."):
                fig = go.Figure()
                first = db.get_run(picked[0])["results"]
                fig.add_scatter(x=pd.to_datetime(first["history_index"]), y=first["history"], name="What happened",
                                mode="lines", line=dict(color=t["text_2"], width=2))
                colors = charts.series_colors()
                for i, run_id in enumerate(picked[:8]):
                    run = db.get_run(run_id)
                    res = run["results"]
                    label = f"Saved {pd.Timestamp(run['created_at']):%b %d, %H:%M}"
                    fig.add_scatter(x=pd.to_datetime(res["index"]), y=res["mean"], name=label,
                                    mode="lines+markers", line=dict(color=colors[i % len(colors)], width=2, dash="dash"),
                                    marker=dict(size=5))
                charts.style(fig, height=340, legend=True, y_format="~s", x_format="%b %Y")
                charts.show(fig, key="runs-compare")
                if len({db.get_run(i)["metric"] for i in picked}) > 1:
                    st.caption("These forecasts are of different things (e.g. revenue and orders), so compare "
                           "their shapes rather than their sizes.")
