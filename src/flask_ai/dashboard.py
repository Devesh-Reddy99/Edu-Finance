import dash
from dash import dcc, html, dash_table
from dash.dependencies import Input, Output
import plotly.graph_objects as go
import plotly.express as px
import requests
import json
import os
import pandas as pd
from datetime import datetime

# ── Config ────────────────────────────────────────────────────────────────────
SPRING_BASE_URL = "http://localhost:8080"
FLASK_BASE_URL  = "http://localhost:5000"
LOG_FILE        = "data/agent_log.json"

# ── Auth ──────────────────────────────────────────────────────────────────────
def get_finance_token():
    resp = requests.post(
        f"{SPRING_BASE_URL}/api/auth/login",
        json={"email": "finance@eventbudget.local", "password": "password123"}
    )
    if resp.status_code == 200:
        return resp.json()["token"]
    return None

# ── Data fetchers ─────────────────────────────────────────────────────────────
def fetch_budgets():
    token = get_finance_token()
    if not token:
        return []
    resp = requests.get(
        f"{SPRING_BASE_URL}/api/finance/budgets",
        headers={"Authorization": f"Bearer {token}"}
    )
    return resp.json() if resp.status_code == 200 else []


def fetch_all_claims():
    token = get_finance_token()
    if not token:
        return []
    budgets = fetch_budgets()
    all_claims = []
    for b in budgets:
        resp = requests.get(
            f"{SPRING_BASE_URL}/api/finance/budgets/{b['budgetId']}/claims",
            headers={"Authorization": f"Bearer {token}"}
        )
        if resp.status_code == 200:
            for c in resp.json():
                c["eventName"] = b["eventName"]
            all_claims.extend(resp.json())
    return all_claims


def fetch_agent_logs():
    if not os.path.exists(LOG_FILE):
        return []
    with open(LOG_FILE, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return []


# ── App setup ─────────────────────────────────────────────────────────────────
app = dash.Dash(
    __name__,
    title="EventBudget AI Dashboard",
    suppress_callback_exceptions=True
)

# ── Color scheme ──────────────────────────────────────────────────────────────
COLORS = {
    "bg":        "#0f172a",
    "card":      "#1e293b",
    "border":    "#334155",
    "primary":   "#3b82f6",
    "success":   "#22c55e",
    "warning":   "#f59e0b",
    "danger":    "#ef4444",
    "text":      "#f1f5f9",
    "subtext":   "#94a3b8",
}

CARD_STYLE = {
    "backgroundColor": COLORS["card"],
    "border":          f"1px solid {COLORS['border']}",
    "borderRadius":    "12px",
    "padding":         "20px",
    "marginBottom":    "20px",
}

# ── Layout ─────────────────────────────────────────────────────────────────────
app.layout = html.Div(
    style={"backgroundColor": COLORS["bg"], "minHeight": "100vh",
           "fontFamily": "Inter, sans-serif", "color": COLORS["text"]},
    children=[

        # ── Header ────────────────────────────────────────────────────────────
        html.Div(
            style={"backgroundColor": COLORS["card"],
                   "borderBottom": f"1px solid {COLORS['border']}",
                   "padding": "16px 32px",
                   "display": "flex", "justifyContent": "space-between",
                   "alignItems": "center"},
            children=[
                html.Div([
                    html.H1("EventBudget AI",
                            style={"margin": 0, "fontSize": "22px",
                                   "color": COLORS["primary"]}),
                    html.P("Intelligent Budget Analytics Dashboard",
                           style={"margin": 0, "fontSize": "13px",
                                  "color": COLORS["subtext"]}),
                ]),
                html.Div([
                    html.Button("🔄 Refresh", id="refresh-btn",
                                style={"backgroundColor": COLORS["primary"],
                                       "color": "white", "border": "none",
                                       "padding": "8px 16px", "borderRadius": "8px",
                                       "cursor": "pointer", "marginRight": "10px"}),
                    html.Button("▶ Run Agent", id="run-agent-btn",
                                style={"backgroundColor": COLORS["success"],
                                       "color": "white", "border": "none",
                                       "padding": "8px 16px", "borderRadius": "8px",
                                       "cursor": "pointer"}),
                ]),
            ]
        ),

        # ── Agent run status ──────────────────────────────────────────────────
        html.Div(id="agent-status", style={"padding": "0 32px"}),

        # ── Auto refresh ──────────────────────────────────────────────────────
        dcc.Interval(id="interval", interval=30000, n_intervals=0),

        # ── Main content ──────────────────────────────────────────────────────
        html.Div(style={"padding": "24px 32px"}, children=[

            # ── KPI cards row ─────────────────────────────────────────────────
            html.Div(id="kpi-cards",
                     style={"display": "grid",
                            "gridTemplateColumns": "repeat(4, 1fr)",
                            "gap": "16px", "marginBottom": "24px"}),

            # ── Row 1: Budget utilization + Category breakdown ─────────────────
            html.Div(style={"display": "grid",
                            "gridTemplateColumns": "2fr 1fr",
                            "gap": "20px", "marginBottom": "20px"},
                     children=[
                         html.Div(style=CARD_STYLE, children=[
                             html.H3("Budget Utilization by Category",
                                     style={"margin": "0 0 16px 0",
                                            "fontSize": "16px"}),
                             dcc.Graph(id="utilization-chart",
                                       config={"displayModeBar": False})
                         ]),
                         html.Div(style=CARD_STYLE, children=[
                             html.H3("Spend Distribution",
                                     style={"margin": "0 0 16px 0",
                                            "fontSize": "16px"}),
                             dcc.Graph(id="category-pie",
                                       config={"displayModeBar": False})
                         ]),
                     ]),

            # ── Row 2: Claims timeline + Vendor spend ─────────────────────────
            html.Div(style={"display": "grid",
                            "gridTemplateColumns": "1fr 1fr",
                            "gap": "20px", "marginBottom": "20px"},
                     children=[
                         html.Div(style=CARD_STYLE, children=[
                             html.H3("Claims Over Time",
                                     style={"margin": "0 0 16px 0",
                                            "fontSize": "16px"}),
                             dcc.Graph(id="claims-timeline",
                                       config={"displayModeBar": False})
                         ]),
                         html.Div(style=CARD_STYLE, children=[
                             html.H3("Top Vendors by Spend",
                                     style={"margin": "0 0 16px 0",
                                            "fontSize": "16px"}),
                             dcc.Graph(id="vendor-chart",
                                       config={"displayModeBar": False})
                         ]),
                     ]),

            # ── Row 3: Agent log table ─────────────────────────────────────────
            html.Div(style=CARD_STYLE, children=[
                html.Div(style={"display": "flex", "justifyContent": "space-between",
                                "alignItems": "center", "marginBottom": "16px"},
                         children=[
                             html.H3("AI Agent Audit Log",
                                     style={"margin": 0, "fontSize": "16px"}),
                             html.Span(id="agent-log-count",
                                       style={"color": COLORS["subtext"],
                                              "fontSize": "13px"}),
                         ]),
                html.Div(id="agent-log-table")
            ]),

        ]),
    ]
)


# ── Helper: KPI card ──────────────────────────────────────────────────────────
def kpi_card(title, value, subtitle="", color=None):
    return html.Div(
        style={**CARD_STYLE, "marginBottom": 0},
        children=[
            html.P(title, style={"margin": "0 0 8px 0", "fontSize": "12px",
                                  "color": COLORS["subtext"],
                                  "textTransform": "uppercase",
                                  "letterSpacing": "0.05em"}),
            html.H2(str(value),
                    style={"margin": "0 0 4px 0", "fontSize": "28px",
                           "color": color or COLORS["text"]}),
            html.P(subtitle, style={"margin": 0, "fontSize": "12px",
                                     "color": COLORS["subtext"]}),
        ]
    )


# ── Helper: risk badge ────────────────────────────────────────────────────────
def risk_badge(risk):
    color_map = {"HIGH": COLORS["danger"], "MEDIUM": COLORS["warning"],
                 "LOW": COLORS["success"], "UNKNOWN": COLORS["subtext"]}
    return html.Span(
        risk,
        style={"backgroundColor": color_map.get(risk, COLORS["subtext"]),
               "color": "white", "padding": "2px 8px",
               "borderRadius": "4px", "fontSize": "11px",
               "fontWeight": "bold"}
    )


def rec_badge(rec):
    color_map = {"APPROVE": COLORS["success"],
                 "FLAG_FOR_REVIEW": COLORS["warning"],
                 "ESCALATE": COLORS["danger"]}
    return html.Span(
        rec,
        style={"backgroundColor": color_map.get(rec, COLORS["subtext"]),
               "color": "white", "padding": "2px 8px",
               "borderRadius": "4px", "fontSize": "11px",
               "fontWeight": "bold"}
    )


# ── Chart theme ───────────────────────────────────────────────────────────────
CHART_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color=COLORS["text"], size=12),
    margin=dict(l=10, r=10, t=10, b=10),
    showlegend=True,
    legend=dict(bgcolor="rgba(0,0,0,0)"),
    xaxis=dict(gridcolor=COLORS["border"], linecolor=COLORS["border"]),
    yaxis=dict(gridcolor=COLORS["border"], linecolor=COLORS["border"]),
)


# ── Main callback ─────────────────────────────────────────────────────────────
@app.callback(
    [Output("kpi-cards", "children"),
     Output("utilization-chart", "figure"),
     Output("category-pie", "figure"),
     Output("claims-timeline", "figure"),
     Output("vendor-chart", "figure"),
     Output("agent-log-table", "children"),
     Output("agent-log-count", "children")],
    [Input("interval", "n_intervals"),
     Input("refresh-btn", "n_clicks")]
)
def update_dashboard(n_intervals, n_clicks):
    budgets = fetch_budgets()
    claims  = fetch_all_claims()
    logs    = fetch_agent_logs()

    # ── KPIs ──────────────────────────────────────────────────────────────────
    total_budget    = sum(b["totalAmount"] for b in budgets)
    total_committed = sum(
        sum(cat["committedAmount"] for cat in b["categories"])
        for b in budgets
    )
    total_claims    = len(claims)
    pending_claims  = sum(1 for c in claims if c["status"] == "PENDING_APPROVAL")
    approved_claims = sum(1 for c in claims
                          if c["status"] in ["APPROVED", "AUTO_APPROVED"])
    agent_runs      = sum(1 for l in logs if l.get("type") == "run_summary")
    flagged_count   = sum(
        l.get("flagged", 0) for l in logs if l.get("type") == "run_summary"
    )

    utilization_pct = (total_committed / total_budget * 100) if total_budget > 0 else 0

    kpis = [
        kpi_card("Total Budget", f"₹{total_budget:,.0f}",
                 f"{utilization_pct:.1f}% utilized", COLORS["primary"]),
        kpi_card("Total Claims", total_claims,
                 f"{pending_claims} pending", COLORS["warning"]),
        kpi_card("Approved Claims", approved_claims,
                 f"{approved_claims}/{total_claims} processed", COLORS["success"]),
        kpi_card("Agent Flagged", flagged_count,
                 f"{agent_runs} agent runs", COLORS["danger"]),
    ]

    # ── Utilization chart ─────────────────────────────────────────────────────
    if budgets:
        cat_names, allocated, committed, available = [], [], [], []
        for b in budgets:
            for cat in b["categories"]:
                cat_names.append(cat["expenseCategoryName"])
                allocated.append(cat["allocatedAmount"])
                committed.append(cat["committedAmount"])
                available.append(cat["availableBalance"])

        util_fig = go.Figure()
        util_fig.add_trace(go.Bar(
            name="Committed", x=cat_names, y=committed,
            marker_color=COLORS["warning"],
            text=[f"₹{v:,.0f}" for v in committed],
            textposition="inside"
        ))
        util_fig.add_trace(go.Bar(
            name="Available", x=cat_names, y=available,
            marker_color=COLORS["primary"],
            text=[f"₹{v:,.0f}" for v in available],
            textposition="inside"
        ))
        util_fig.update_layout(
            **CHART_LAYOUT,
            barmode="stack",
            height=300,
            margin=dict(l=40, r=10, t=10, b=40)
        )
    else:
        util_fig = go.Figure()
        util_fig.update_layout(**CHART_LAYOUT, height=300)
        util_fig.add_annotation(text="No budget data",
                                 xref="paper", yref="paper",
                                 x=0.5, y=0.5, showarrow=False)

    # ── Category pie ──────────────────────────────────────────────────────────
    if claims:
        df_claims = pd.DataFrame(claims)
        cat_spend = df_claims.groupby("expenseCategoryName")["amount"].sum().reset_index()
        pie_fig = go.Figure(go.Pie(
            labels=cat_spend["expenseCategoryName"],
            values=cat_spend["amount"],
            hole=0.4,
            marker_colors=[COLORS["primary"], COLORS["success"],
                           COLORS["warning"], COLORS["danger"]]
        ))
        pie_fig.update_layout(**CHART_LAYOUT, height=300,
                               margin=dict(l=10, r=10, t=10, b=10))
    else:
        pie_fig = go.Figure()
        pie_fig.update_layout(**CHART_LAYOUT, height=300)
        pie_fig.add_annotation(text="No claims data",
                                xref="paper", yref="paper",
                                x=0.5, y=0.5, showarrow=False)

    # ── Claims timeline ───────────────────────────────────────────────────────
    if claims:
        df_t = pd.DataFrame(claims)
        df_t["expenseDate"] = pd.to_datetime(df_t["expenseDate"])
        df_t = df_t.groupby(
            df_t["expenseDate"].dt.strftime("%Y-%m")
        )["amount"].sum().reset_index()
        df_t.columns = ["month", "amount"]

        timeline_fig = go.Figure(go.Scatter(
            x=df_t["month"], y=df_t["amount"],
            mode="lines+markers",
            line=dict(color=COLORS["primary"], width=2),
            marker=dict(size=8, color=COLORS["primary"]),
            fill="tozeroy",
            fillcolor=f"rgba(59,130,246,0.1)"
        ))
        timeline_fig.update_layout(
            **CHART_LAYOUT, height=280,
            margin=dict(l=40, r=10, t=10, b=40)
        )
    else:
        timeline_fig = go.Figure()
        timeline_fig.update_layout(**CHART_LAYOUT, height=280)
        timeline_fig.add_annotation(text="No claims data",
                                     xref="paper", yref="paper",
                                     x=0.5, y=0.5, showarrow=False)

    # ── Vendor chart ──────────────────────────────────────────────────────────
    if claims:
        df_v = pd.DataFrame(claims)
        vendor_spend = df_v.groupby("vendor")["amount"].sum().nlargest(8).reset_index()
        vendor_fig = go.Figure(go.Bar(
            x=vendor_spend["amount"],
            y=vendor_spend["vendor"],
            orientation="h",
            marker_color=COLORS["primary"],
            text=[f"₹{v:,.0f}" for v in vendor_spend["amount"]],
            textposition="outside"
        ))
        vendor_fig.update_layout(
            **CHART_LAYOUT, height=280,
            margin=dict(l=120, r=60, t=10, b=40),
            xaxis=dict(gridcolor=COLORS["border"]),
            yaxis=dict(gridcolor="rgba(0,0,0,0)")
        )
    else:
        vendor_fig = go.Figure()
        vendor_fig.update_layout(**CHART_LAYOUT, height=280)
        vendor_fig.add_annotation(text="No vendor data",
                                   xref="paper", yref="paper",
                                   x=0.5, y=0.5, showarrow=False)

    # ── Agent log table ───────────────────────────────────────────────────────
    assessments = [l for l in logs if l.get("type") == "claim_assessment"]

    if assessments:
        rows = []
        for a in reversed(assessments):
            rows.append(html.Tr([
                html.Td(f"#{a.get('claimId', '-')}",
                        style={"padding": "10px 12px",
                               "color": COLORS["primary"],
                               "fontWeight": "bold"}),
                html.Td(risk_badge(a.get("risk", "UNKNOWN")),
                        style={"padding": "10px 12px"}),
                html.Td(rec_badge(a.get("recommendation", "-")),
                        style={"padding": "10px 12px"}),
                html.Td(a.get("reason", "-"),
                        style={"padding": "10px 12px",
                               "color": COLORS["subtext"],
                               "fontSize": "13px"}),
                html.Td("⚠️" if a.get("shap_flagged") else "✅",
                        style={"padding": "10px 12px",
                               "textAlign": "center"}),
                html.Td(
                    a.get("timestamp", "")[:16].replace("T", " "),
                    style={"padding": "10px 12px",
                           "color": COLORS["subtext"],
                           "fontSize": "12px"}
                ),
            ], style={"borderBottom": f"1px solid {COLORS['border']}",
                      "transition": "background 0.2s"}))

        table = html.Table(
            style={"width": "100%", "borderCollapse": "collapse"},
            children=[
                html.Thead(html.Tr([
                    html.Th(h, style={"padding": "10px 12px",
                                      "textAlign": "left",
                                      "color": COLORS["subtext"],
                                      "fontSize": "12px",
                                      "textTransform": "uppercase",
                                      "borderBottom": f"2px solid {COLORS['border']}"})
                    for h in ["Claim", "Risk", "Recommendation",
                              "Reason", "SHAP", "Timestamp"]
                ])),
                html.Tbody(rows)
            ]
        )
        log_count = f"{len(assessments)} assessments logged"
    else:
        table = html.P("No agent assessments yet. Click 'Run Agent' to analyze claims.",
                       style={"color": COLORS["subtext"], "textAlign": "center",
                              "padding": "40px"})
        log_count = "0 assessments"

    return kpis, util_fig, pie_fig, timeline_fig, vendor_fig, table, log_count


# ── Run agent button callback ──────────────────────────────────────────────────
@app.callback(
    Output("agent-status", "children"),
    Input("run-agent-btn", "n_clicks"),
    prevent_initial_call=True
)
def trigger_agent(n_clicks):
    try:
        resp = requests.get(f"{FLASK_BASE_URL}/agent/run", timeout=60)
        if resp.status_code == 200:
            result = resp.json()
            return html.Div(
                style={"backgroundColor": "#14532d",
                       "border": "1px solid #16a34a",
                       "borderRadius": "8px",
                       "padding": "12px 20px",
                       "margin": "12px 0 0 0",
                       "color": "#bbf7d0"},
                children=[
                    html.Strong("✅ Agent run complete — "),
                    html.Span(result.get("summary", "Done"))
                ]
            )
    except Exception as e:
        pass
    return html.Div(
        style={"backgroundColor": "#7f1d1d",
               "border": "1px solid #dc2626",
               "borderRadius": "8px",
               "padding": "12px 20px",
               "margin": "12px 0 0 0",
               "color": "#fecaca"},
        children="❌ Agent run failed. Make sure Flask is running on port 5000."
    )


if __name__ == "__main__":
    print("Dashboard running at http://localhost:8050")
    app.run(debug=True, port=8050)