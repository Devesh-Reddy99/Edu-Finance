# Edu-Finance: AI-Powered Event Budget Management System

## Overview

Edu-Finance is an intelligent financial management platform designed for educational institutions to manage event budgets, expense claims, approvals, and financial auditing.

The system combines traditional enterprise software with explainable AI and agentic decision-making.

---

## Key Features

### Event Budget Management

* Event creation and budgeting
* Expense category allocation
* Budget utilization tracking
* Financial reporting

### Multi-Level Approval Workflow

* Coordinator approval
* Dean approval
* Finance approval
* Approval routing strategies

### Role-Based Access Control

* Event Organizer
* Approving Authority
* Finance Administrator

### Explainable AI

* SHAP-based anomaly detection
* Fraud risk analysis
* Claim explainability
* Probability scoring

### Agentic AI Auditor

The AI agent:

* Collects pending expense claims.
* Retrieves budget utilization data.
* Sends claims to the SHAP prediction service.
* Uses Gemini AI for financial auditing.
* Generates risk assessments.
* Recommends:

  * APPROVE
  * FLAG_FOR_REVIEW
  * ESCALATE
* Logs all actions for auditing.

### AI Risk Assessment

Each expense claim receives:

* Risk level (HIGH/MEDIUM/LOW)
* Fraud probability
* SHAP explanation
* AI-generated reasoning
* Recommendation

---

## System Architecture

```text
Event Organizer
       ↓
Spring Boot Backend
       ↓
Expense Claims
       ↓
SHAP Prediction Service
       ↓
AI Agent (Gemini)
       ↓
Risk Assessment
       ↓
Approval Recommendation
```

---

## Technology Stack

### Backend

* Java Spring Boot
* Spring Security
* JWT Authentication
* Maven

### AI Services

* Python
* Flask
* SHAP
* Scikit-learn
* Gemini API

### Database

* H2 Database

### Frontend

* HTML
* CSS
* JavaScript

### Visualization

* Dashboard Analytics

---

## Project Structure

```text
src/
├── main/                 # Spring Boot backend
├── flask_ai/
│   ├── agent.py          # AI auditor agent
│   ├── app.py            # Flask API
│   ├── train.py          # Model training
│   ├── dashboard.py      # Analytics dashboard
│   └── model/
└── resources/
```

---

## AI Agent Workflow

1. Fetch pending claims.
2. Collect budget information.
3. Perform SHAP analysis.
4. Generate risk scores.
5. Send data to Gemini.
6. Produce recommendations.
7. Store audit logs.

---

## Future Improvements

* PostgreSQL integration
* Docker deployment
* Cloud deployment
* Real-time notifications
* Large language model fine-tuning
* Fraud detection improvements

---

## Author

Devesh Reddy

B.Tech Computer Science Engineering
PES University

---

## Research Areas

* Explainable AI (XAI)
* Agentic AI Systems
* Financial Risk Assessment
* Workflow Automation
* Intelligent Decision Support Systems
