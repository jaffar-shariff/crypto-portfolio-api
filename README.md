# 💰 Crypto Portfolio Micro-SaaS API

A **multi-user RESTful API** for managing crypto portfolios and calculating their **live USD value** using the CoinGecko API.  
Built with **FastAPI**, **SQLite**, and **SQLAlchemy**.

---

## 🚀 Features

- 👥 **Multi-user (SaaS-style)**  
  - Create users (each user is like a customer/tenant)  
- 💼 **Portfolio Management (ERP-style records)**  
  - Add crypto assets (BTC, ETH, SOL, etc.) per user  
  - Store quantity held for each coin  
- 💵 **Live Valuation**  
  - Fetches real-time prices in USD from CoinGecko  
  - Calculates total portfolio value per user  
- 🧾 **Clean REST API**  
  - JSON-based endpoints ready for frontend or mobile apps  
- 📄 **Auto API docs** via Swagger UI

---

## 🧱 Tech Stack

- Python 3.x  
- FastAPI  
- SQLite  
- SQLAlchemy  
- httpx (for calling CoinGecko)  
- Uvicorn

---

## 📁 Project Structure

```text
crypto-portfolio-api/
│── main.py
│── requirements.txt
│── README.md
│── .gitignore
└── crypto_portfolio.db  (auto-created)

⚙️ Setup & Run
1️⃣ Install dependencies
pip install -r requirements.txt

2️⃣ Start the API server
uvicorn main:app --reload

3️⃣ Open API docs

Swagger UI:

http://127.0.0.1:8000/docs