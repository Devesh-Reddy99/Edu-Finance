from flask import Flask, request, jsonify
import pandas as pd
import numpy as np
import joblib

app = Flask(__name__)

# ── Load model bundle once at startup ────────────────────────────────────────
bundle       = joblib.load("model/shap_model.pkl")
clf          = bundle["clf"]
explainer    = bundle["explainer"]
le_vendor    = bundle["le_vendor"]
le_category  = bundle["le_category"]
FEATURES     = bundle["features"]
CATEGORY_AVG = bundle["category_avg"]


def safe_encode(le, value: str) -> int:
    if value in le.classes_:
        return int(le.transform([value])[0])
    return 0


def build_explanation(flagged, shap_dict, amount, vs_avg, vendor, category):
    if not flagged:
        return "No anomaly detected. Claim is within normal parameters."

    top = sorted(shap_dict.items(), key=lambda x: abs(x[1]), reverse=True)[:3]
    parts = []
    for feat, val in top:
        sign = "+" if val > 0 else "-"
        pct  = abs(round(val * 100, 1))
        if feat == "vs_avg_ratio":
            parts.append(f"amount is {round(vs_avg, 2)}x category average ({sign}{pct}%)")
        elif feat == "amount_ratio":
            parts.append(f"high budget consumption ({sign}{pct}%)")
        elif feat == "vendor_enc":
            parts.append(f"vendor '{vendor}' is unrecognized ({sign}{pct}%)")
        elif feat == "category_enc":
            parts.append(f"category '{category}' pattern ({sign}{pct}%)")
        elif feat == "amount":
            parts.append(f"raw amount Rs{amount:,.0f} ({sign}{pct}%)")
        else:
            parts.append(f"{feat} ({sign}{pct}%)")

    return "Flagged — " + ", ".join(parts)


@app.route("/health")
def health():
    return jsonify({"status": "ok", "model": "shap_model_v1"})


@app.route("/explain", methods=["POST"])
def explain():
    body = request.get_json(force=True)

    required = ["amount", "allocatedAmount", "vendor", "category", "expenseDate"]
    missing  = [f for f in required if f not in body]
    if missing:
        return jsonify({"error": f"Missing fields: {missing}"}), 400

    try:
        amount    = float(body["amount"])
        allocated = float(body["allocatedAmount"])
        vendor    = str(body["vendor"])
        category  = str(body["category"])
        exp_date  = pd.to_datetime(body["expenseDate"])
    except (ValueError, TypeError) as e:
        return jsonify({"error": f"Invalid field value: {e}"}), 400

    cat_avg      = CATEGORY_AVG.get(category, allocated * 0.1)
    amount_ratio = amount / max(allocated, 1)
    vs_avg_ratio = amount / max(cat_avg, 1)
    vendor_enc   = safe_encode(le_vendor, vendor)
    category_enc = safe_encode(le_category, category)

    row = pd.DataFrame([{
        "amount":          amount,
        "allocatedAmount": allocated,
        "amount_ratio":    amount_ratio,
        "vs_avg_ratio":    vs_avg_ratio,
        "vendor_enc":      vendor_enc,
        "category_enc":    category_enc,
        "expense_month":   exp_date.month,
        "expense_dow":     exp_date.dayofweek,
    }])[FEATURES]

    prob    = float(clf.predict_proba(row)[0][1])
    flagged = prob >= 0.5

    # ── SHAP — handle all output shapes across shap versions ─────────────────
    shap_vals = explainer.shap_values(row)
    if isinstance(shap_vals, list):
        sv = np.array(shap_vals[1]).flatten()
    else:
        sv = np.array(shap_vals).flatten()
    shap_dict = {feat: round(float(v), 4) for feat, v in zip(FEATURES, sv)}

    explanation = build_explanation(
        flagged, shap_dict, amount, vs_avg_ratio, vendor, category
    )

    return jsonify({
        "claimId":     body.get("claimId"),
        "flagged":     flagged,
        "probability": round(prob, 4),
        "riskLevel":   "HIGH" if prob > 0.7 else "MEDIUM" if prob > 0.4 else "LOW",
        "shapValues":  shap_dict,
        "explanation": explanation,
        "categoryAvg": cat_avg,
        "amountRatio": round(amount_ratio, 4),
        "vsAvgRatio":  round(vs_avg_ratio, 4),
    })


@app.route("/explain/batch", methods=["POST"])
def explain_batch():
    body   = request.get_json(force=True)
    claims = body.get("claims", [])
    if not claims:
        return jsonify({"error": "No claims provided"}), 400

    results = []
    for claim in claims:
        amount    = float(claim["amount"])
        allocated = float(claim["allocatedAmount"])
        vendor    = str(claim["vendor"])
        category  = str(claim["category"])
        exp_date  = pd.to_datetime(claim["expenseDate"])

        cat_avg      = CATEGORY_AVG.get(category, allocated * 0.1)
        amount_ratio = amount / max(allocated, 1)
        vs_avg_ratio = amount / max(cat_avg, 1)
        vendor_enc   = safe_encode(le_vendor, vendor)
        category_enc = safe_encode(le_category, category)

        row = pd.DataFrame([{
            "amount":          amount,
            "allocatedAmount": allocated,
            "amount_ratio":    amount_ratio,
            "vs_avg_ratio":    vs_avg_ratio,
            "vendor_enc":      vendor_enc,
            "category_enc":    category_enc,
            "expense_month":   exp_date.month,
            "expense_dow":     exp_date.dayofweek,
        }])[FEATURES]

        prob    = float(clf.predict_proba(row)[0][1])
        flagged = prob >= 0.5

        shap_vals = explainer.shap_values(row)
        if isinstance(shap_vals, list):
            sv = np.array(shap_vals[1]).flatten()
        else:
            sv = np.array(shap_vals).flatten()
        shap_dict = {feat: round(float(v), 4) for feat, v in zip(FEATURES, sv)}

        explanation = build_explanation(
            flagged, shap_dict, amount, vs_avg_ratio, vendor, category
        )

        results.append({
            "claimId":     claim.get("claimId"),
            "flagged":     flagged,
            "probability": round(prob, 4),
            "riskLevel":   "HIGH" if prob > 0.7 else "MEDIUM" if prob > 0.4 else "LOW",
            "shapValues":  shap_dict,
            "explanation": explanation,
            "categoryAvg": cat_avg,
            "amountRatio": round(amount_ratio, 4),
            "vsAvgRatio":  round(vs_avg_ratio, 4),
        })

    return jsonify({"results": results, "total": len(results)})

@app.route("/agent/run", methods=["GET"])
def agent_run():
    from agent import run_agent
    result = run_agent()
    return jsonify(result)

@app.route("/agent/logs", methods=["GET"])
def agent_logs():
    import json, os
    log_file = "data/agent_log.json"
    if not os.path.exists(log_file):
        return jsonify([])
    with open(log_file, "r") as f:
        return jsonify(json.load(f))


if __name__ == "__main__":
    app.run(port=5000, debug=True)
    