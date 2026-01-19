# GeoSmart Credit Enablement – Version 1

## Overview

**GeoSmart Credit Enablement** is a web-based, location-aware credit decisioning prototype designed to showcase how financial institutions (e.g., American Express) can use **real-time location intelligence** and **geofencing** to proactively enable customer spending while maintaining strong risk controls.

In Version 1, the system:

* Captures the user's live location via the browser (with explicit permission)
* Identifies nearby **Points of Interest (POIs)** such as malls, cafes, and hotels
* Applies **geofencing logic** to detect when the user is inside a spend hotspot
* Runs a **rule-based credit campaign** for a single dummy user
* Recommends a temporary credit limit adjustment
* Triggers an email notification explaining the decision

This version intentionally avoids machine learning and focuses on **explainability, system design, and financial realism**.

---

## Vision

Financial institutions often face a trade-off between enabling customer spend and managing credit risk. This project demonstrates a **context-aware credit enablement flow** where location signals act as a real-time trigger for personalized financial decisions.

The long-term vision (future versions) includes:

* ML-based risk scoring
* Multiple users
* Event streaming
* Mobile-first deployment

Version 1 establishes a clean and extensible foundation.

---

## System Architecture

```
Browser (User)
  └─ Geolocation API
        ↓
Frontend (HTML + JS + Leaflet)
        ↓
FastAPI Backend
  ├─ POI Discovery (Overpass API)
  ├─ Geofencing Engine
  ├─ Credit Campaign Logic
  ├─ Dummy User Store (SQLite)
  └─ Email Notification (SMTP)
```

---

## End-to-End Flow

1. User opens the web application
2. Browser requests location permission
3. Latitude & longitude are sent to the backend
4. Backend queries nearby POIs using OpenStreetMap + Overpass API
5. Geofencing logic checks if the user is inside a hotspot radius
6. If inside a geofence:

   * Credit KPIs are evaluated
   * A credit limit recommendation is generated
   * A campaign email is triggered
7. Frontend displays:

   * Nearby hotspot
   * Current credit limit
   * Recommended credit limit
   * Reasoning

---

## Key Features

* Permission-based location tracking
* Real-time POI discovery
* Radius-based geofencing
* Rule-based credit decisioning
* Explainable outputs
* Finance-compliant assumptions
* Fully open-source / free stack

---

## KPIs Used (Version 1)

The system uses simplified but realistic credit KPIs:

### 1. Credit Utilization Ratio

Current spend divided by total credit limit.

* < 40% → Low risk
* 40–70% → Medium risk
* > 70% → High risk

---

### 2. Credit Score Band (Dummy)

Static score used as a risk anchor:

* 750+ → Excellent
* 700–749 → Good
* 650–699 → Moderate
* < 650 → Risky

---

### 3. Merchant Category Risk

Different POIs imply different spend probabilities:

* Mall / Airport → High
* Hotel → Medium-High
* Cafe → Medium

---

### 4. Geofence Status

* Inside geofence → Campaign eligible
* Outside geofence → No action

---

## Credit Campaign Logic (Rule-Based)

This version uses deterministic logic instead of ML.

### Example Rules

* **Increase Credit Limit** if:

  * Credit utilization < 40%
  * Credit score ≥ 700
  * User is inside a high-spend hotspot

* **No Change** if:

  * Medium utilization
  * Medium-risk merchant

* **Restrict / Decrease** if:

  * Utilization > 70%
  * Low credit score

### Output Example

* Current limit: ₹150,000
* Recommended limit: ₹180,000
* Change: +20%

**Reasoning:**

* Low utilization
* Good credit score
* High-probability spend location

---

## Technology Stack

### Frontend

* HTML5
* Vanilla JavaScript
* Leaflet.js (map rendering)
* OpenStreetMap tiles

### Backend

* Python 3
* FastAPI
* Uvicorn
* Pydantic

### Geospatial

* OpenStreetMap (data)
* Overpass API (POI queries)
* geopy (distance calculation)

### Data Storage

* SQLite
* SQLAlchemy

### Notifications

* SMTP (Gmail / Mailtrap)

### Dev & Infra

* Git & GitHub
* Docker (optional)

---

## Open-Source & Free Resources Used

* OpenStreetMap – open geospatial data
* Overpass API – POI query engine
* Leaflet.js – map visualization (folium)
* FastAPI – backend framework
* SQLite – lightweight database
* geopy – geospatial utilities

No paid APIs or proprietary datasets are used in Version 1.

---

## Assumptions & Limitations

* Single dummy user
* Synthetic credit data
* Web-based location only (no background tracking)
* Credit limit changes are **recommendations**, not actual account updates
* No machine learning in Version 1

These constraints are intentional and aligned with financial compliance norms.

---

## Future Enhancements

* ML-based credit risk scoring
* Multiple users
* Event-driven architecture (Kafka / Redis Streams)
* Mobile app with persistent geofencing
* Real-time dashboards
* Explainable AI (SHAP / feature attribution)

---

## Why This Project Matters

This project demonstrates:

* Real-time decision systems
* Location intelligence in finance
* Risk-aware design
* Explainable credit logic
* Scalable architecture thinking

It mirrors how modern financial institutions design **proactive, customer-centric credit systems**.

---

## Author

Parth Joshi

---

## Disclaimer

This project is for educational and demonstration purposes only. All user data, credit scores, and decisions are synthetic and do not represent real financial advice or services.
