import requests
import json
import os
from datetime import datetime
from google import genai

# ── Config ────────────────────────────────────────────────────────────────────
GEMINI_API_KEY  = "AIzaSyAb8RN6IWA-Wmr0V8xeeEYcg4jCa-j7I3nTnGRGYhybOpWo3jPw"
SPRING_BASE_URL = "http://localhost:8080"
FLASK_BASE_URL  = "http://localhost:5000"
LOG_FILE        = "data/agent_log.json"

client = genai.Client(api_key=GEMINI_API_KEY)

APPROVERS = [
    ("coordinator@eventbudget.local", "password123"),
    ("dean@eventbudget.local", "password123"),
    ("finance@eventbudget.local", "password123")
]

def get_spring_token(email: str, password: str) -> str:
    resp = requests.post(
        f"{SPRING_BASE_URL}/api/auth/login",
        json={"email": email, "password": password}
    )
    if resp.status_code != 200:
        print(f"[AGENT] Login failed for {email}")
        return None
    return resp.json()["token"]


def get_pending_claims(token: str) -> list:
    resp = requests.get(
        f"{SPRING_BASE_URL}/api/approver/claims/pending",
        headers={"Authorization": f"Bearer {token}"}
    )
    if resp.status_code != 200:
        print(resp.text)
        return []
    return resp.json()


def get_all_pending_claims() -> list:
    all_claims = []
    for email, password in APPROVERS:
        print(f"\n[AGENT] Checking {email}")
        token = get_spring_token(email, password)
        if token is None:
            continue
        claims = get_pending_claims(token)
        print(f"[AGENT] Found {len(claims)} claims")
        for claim in claims:
            claim["currentApprover"] = email
        all_claims.extend(claims)

    unique = {}
    for claim in all_claims:
        unique[claim["claimId"]] = claim
    return list(unique.values())


def get_budget_utilization(budget_id: int, token: str) -> dict:
    resp = requests.get(
        f"{SPRING_BASE_URL}/api/finance/budgets/{budget_id}",
        headers={"Authorization": f"Bearer {token}"}
    )
    if resp.status_code == 200:
        budget = resp.json()
        return {
            "budgetId":    budget["budgetId"],
            "eventName":   budget["eventName"],
            "totalAmount": budget["totalAmount"],
            "categories":  [
                {
                    "name":               c["expenseCategoryName"],
                    "allocatedAmount":    c["allocatedAmount"],
                    "committedAmount":    c["committedAmount"],
                    "approvedExpenditure":c["approvedExpenditure"],
                    "availableBalance":   c["availableBalance"],
                    "utilizationPercent": c["utilizationPercent"],
                }
                for c in budget["categories"]
            ]
        }
    return {}


def explain_claims(claims: list) -> list:
    if not claims:
        return []

    finance_token = get_spring_token("finance@eventbudget.local", "password123")
    payload = []
    for c in claims:
        budget_data = get_budget_utilization(c["budgetId"], finance_token)
        allocated = next(
            (cat["allocatedAmount"] for cat in budget_data.get("categories", [])
             if cat["name"] == c["expenseCategoryName"]),
            100000
        )
        payload.append({
            "claimId":         c["claimId"],
            "amount":          c["amount"],
            "allocatedAmount": allocated,
            "vendor":          c.get("vendor", "Unknown"),
            "category":        c["expenseCategoryName"],
            "expenseDate":     c["expenseDate"],
        })

    resp = requests.post(
        f"{FLASK_BASE_URL}/explain/batch",
        json={"claims": payload}
    )
    if resp.status_code == 200:
        return resp.json().get("results", [])
    return []


def log_action(entry: dict):
    os.makedirs("data", exist_ok=True)
    logs = []
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r") as f:
            try:
                logs = json.load(f)
            except json.JSONDecodeError:
                logs = []
    entry["timestamp"] = datetime.now().isoformat()
    logs.append(entry)
    with open(LOG_FILE, "w") as f:
        json.dump(logs, f, indent=2)


def run_agent() -> dict:
    print("\n[AGENT] Starting agentic loop...")

    claims = get_all_pending_claims()
    print(f"\n[AGENT] Total pending claims: {len(claims)}")

    if not claims:
        summary = {
            "status":  "completed",
            "message": "No pending claims found",
            "actions": [],
            "ran_at":  datetime.now().isoformat()
        }
        log_action({"type": "run_summary", **summary})
        return summary

    shap_results = explain_claims(claims)
    print(f"[AGENT] SHAP explained {len(shap_results)} claims")

    claims_summary = []
    for i, claim in enumerate(claims):
        shap = shap_results[i] if i < len(shap_results) else {}
        claims_summary.append({
            "claimId":          claim["claimId"],
            "vendor":           claim.get("vendor", "Unknown"),
            "amount":           claim["amount"],
            "category":         claim["expenseCategoryName"],
            "status":           claim["status"],
            "currentApprover":  claim.get("currentApprover", "Unknown"),
            "flagged":          shap.get("flagged", False),
            "riskLevel":        shap.get("riskLevel", "UNKNOWN"),
            "probability":      shap.get("probability", 0),
            "explanation":      shap.get("explanation", ""),
        })

    prompt = f"""
You are an AI financial auditor for a college event budget management system.

You have been given {len(claims_summary)} pending expense claims to analyze.
Each claim has been pre-screened by a SHAP anomaly detection model.

Here are the claims with their SHAP analysis:
{json.dumps(claims_summary, indent=2)}

For each claim provide:
1. A risk assessment (HIGH / MEDIUM / LOW)
2. A recommendation (APPROVE / FLAG_FOR_REVIEW / ESCALATE)
3. A detailed 2-3 sentence reason mentioning the amount, vendor, category, and SHAP explanation

Then provide an overall 2-3 sentence summary.

Respond in this exact JSON format:
{{
  "claim_assessments": [
    {{
      "claimId": <id>,
      "risk": "<HIGH|MEDIUM|LOW>",
      "recommendation": "<APPROVE|FLAG_FOR_REVIEW|ESCALATE>",
      "reason": "<2-3 sentences>"
    }}
  ],
  "summary": "<2-3 sentence overall summary>"
}}

Return only valid JSON, no markdown, no extra text.
"""

    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt
    )
    raw = response.text.strip()

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        gemini_output = json.loads(raw)
    except json.JSONDecodeError:
        gemini_output = {"claim_assessments": [], "summary": raw}

    print(f"[AGENT] Gemini analysis complete")
    print(f"[AGENT] Summary: {gemini_output.get('summary', '')}")

    actions = []
    for assessment in gemini_output.get("claim_assessments", []):
        action = {
            "type":             "claim_assessment",
            "claimId":          assessment["claimId"],
            "risk":             assessment["risk"],
            "recommendation":   assessment["recommendation"],
            "reason":           assessment["reason"],
            "shap_flagged":     next((c["flagged"] for c in claims_summary if c["claimId"] == assessment["claimId"]), False),
            "shap_explanation": next((c["explanation"] for c in claims_summary if c["claimId"] == assessment["claimId"]), ""),
        }
        log_action(action)
        actions.append(action)
        print(f"[AGENT] Claim {assessment['claimId']}: {assessment['recommendation']} ({assessment['risk']})")

    summary_entry = {
        "type":         "run_summary",
        "total_claims": len(claims),
        "flagged":      sum(1 for c in claims_summary if c["flagged"]),
        "summary":      gemini_output.get("summary", ""),
        "ran_at":       datetime.now().isoformat()
    }
    log_action(summary_entry)

    return {
        "status":      "completed",
        "total":       len(claims),
        "assessments": actions,
        "summary":     gemini_output.get("summary", ""),
        "ran_at":      datetime.now().isoformat()
    }


if __name__ == "__main__":
    result = run_agent()
    print("\n[AGENT] Final result:")
    print(json.dumps(result, indent=2))