import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
from sklearn.preprocessing import LabelEncoder
import shap
import joblib
import os

np.random.seed(42)
N = 300

# ── Schema mirrors EventBudget exactly ───────────────────────────────────────
# BudgetCategory table: categoryId 1=Venue, 2=Food, 3=Marketing, 4=Travel
# CategoryRule table: maxAmount per category (hard limits in Spring)
# ExpenseClaim table: amount, vendor, status, expenseDate, budgetCategoryId

CATEGORIES  = ["Venue", "Food", "Marketing", "Travel"]
ALLOCATED   = {"Venue": 150000, "Food": 100000, "Marketing": 80000,  "Travel": 170000}
CAT_LIMITS  = {"Venue": 20000,  "Food": 15000,  "Marketing": 8000,   "Travel": 25000}
CAT_AVG     = {"Venue": 12000,  "Food": 8000,   "Marketing": 5000,   "Travel": 15000}

VENDORS_NORMAL = [
    "Campus Caterers", "PrintZone", "DesignHub", "City Travels",
    "IndiGo Airlines", "Local Printers", "College Canteen",
    "Bus Services Ltd", "PES AV Club", "Sharma Decorators"
]
VENDORS_SUSPICIOUS = [
    "Unknown Caterer", "Mystery Agency", "XYZ Travels",
    "Luxury Events Pvt Ltd", "Gourmet Events Ltd", "No-Name Vendor",
    "Cash Vendor", "Unregistered Supplier"
]

# ── Generate rows ─────────────────────────────────────────────────────────────
rows = []
for i in range(N):
    category   = np.random.choice(CATEGORIES)
    limit      = CAT_LIMITS[category]
    allocated  = ALLOCATED[category]
    avg        = CAT_AVG[category]
    suspicious = np.random.random() < 0.35      # 35% flagged class

    if suspicious:
        # Inflated amount: 1.5x–4x the category average
        amount = np.random.uniform(avg * 1.5, avg * 4)
        vendor = np.random.choice(VENDORS_SUSPICIOUS)
        status = np.random.choice(
            ["REJECTED", "PENDING_APPROVAL", "INFO_REQUESTED"],
            p=[0.55, 0.30, 0.15]
        )
    else:
        # Normal amount: 20%–95% of category average
        amount = np.random.uniform(avg * 0.2, avg * 0.95)
        vendor = np.random.choice(VENDORS_NORMAL)
        status = np.random.choice(
            ["APPROVED", "AUTO_APPROVED", "PENDING_APPROVAL"],
            p=[0.50, 0.20, 0.30]
        )

    # Spread dates across Jan–Jun 2026 (all past dates, valid for Spring)
    expense_date = pd.Timestamp("2026-01-01") + pd.Timedelta(
        days=int(np.random.randint(0, 157))
    )

    rows.append({
        "claimId":         i + 1,
        "vendor":          vendor,
        "amount":          round(amount, 2),
        "category":        category,
        "allocatedAmount": allocated,
        "categoryAvg":     avg,
        "status":          status,
        "expenseDate":     expense_date.strftime("%Y-%m-%d"),
    })

df = pd.DataFrame(rows)

# ── Feature engineering ───────────────────────────────────────────────────────
# amount_ratio: how much of the allocated budget this single claim consumes
# vs_avg_ratio: how much this claim deviates from the category average
# These two are the most predictive features for anomaly detection
df["amount_ratio"]  = df["amount"] / df["allocatedAmount"]
df["vs_avg_ratio"]  = df["amount"] / df["categoryAvg"]
df["expense_month"] = pd.to_datetime(df["expenseDate"]).dt.month
df["expense_dow"]   = pd.to_datetime(df["expenseDate"]).dt.dayofweek

le_vendor   = LabelEncoder().fit(df["vendor"])
le_category = LabelEncoder().fit(df["category"])
df["vendor_enc"]   = le_vendor.transform(df["vendor"])
df["category_enc"] = le_category.transform(df["category"])

FEATURES = [
    "amount",           # raw claim amount
    "allocatedAmount",  # total budget for this category
    "amount_ratio",     # claim / allocated  — budget pressure signal
    "vs_avg_ratio",     # claim / category avg — overspend signal (most important)
    "vendor_enc",       # encoded vendor — unknown vendors score higher
    "category_enc",     # encoded category
    "expense_month",    # seasonality
    "expense_dow",      # day of week pattern
]

# ── Label: flagged if REJECTED/INFO_REQUESTED or >1.8x category average ──────
df["flagged"] = (
    (df["status"].isin(["REJECTED", "INFO_REQUESTED"])) |
    (df["vs_avg_ratio"] > 1.8)
).astype(int)

X = df[FEATURES]
y = df["flagged"]

print(f"\nDataset summary:")
print(f"  Total rows : {len(df)}")
print(f"  Flagged    : {y.sum()} ({y.mean()*100:.1f}%)")
print(f"  Clean      : {(y==0).sum()} ({(1-y.mean())*100:.1f}%)")

# ── Train / test split ────────────────────────────────────────────────────────
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

# ── Train RandomForest ────────────────────────────────────────────────────────
clf = RandomForestClassifier(
    n_estimators=150,
    max_depth=8,
    min_samples_leaf=3,
    random_state=42,
    class_weight="balanced"   # handles class imbalance automatically
)
clf.fit(X_train, y_train)

# ── Evaluate ──────────────────────────────────────────────────────────────────
y_pred = clf.predict(X_test)
print(f"\nModel performance on held-out test set:")
print(classification_report(y_test, y_pred, target_names=["Clean", "Flagged"]))

# ── Feature importance (RandomForest built-in) ────────────────────────────────
importances = pd.Series(clf.feature_importances_, index=FEATURES).sort_values(ascending=False)
print("Feature importances:")
for feat, imp in importances.items():
    print(f"  {feat:<20} {imp:.4f}")

# ── SHAP TreeExplainer ────────────────────────────────────────────────────────
# TreeExplainer is exact (not approximate) for tree-based models — fast + accurate
explainer = shap.TreeExplainer(clf)

# ── Save everything Flask needs ───────────────────────────────────────────────
os.makedirs("model", exist_ok=True)
joblib.dump({
    "clf":          clf,
    "explainer":    explainer,
    "le_vendor":    le_vendor,
    "le_category":  le_category,
    "features":     FEATURES,
    "category_avg": CAT_AVG,       # used at inference time in /explain
}, "model/shap_model.pkl")

# Save training data for reference / retraining later
df.to_csv("data/synthetic_training_data.csv", index=False)

print(f"\n✓ Model saved  → model/shap_model.pkl")
print(f"✓ Training CSV → data/synthetic_training_data.csv")
print(f"  (Open this CSV to inspect your training data)")