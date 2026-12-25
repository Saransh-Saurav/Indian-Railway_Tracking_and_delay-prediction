# 🚂 Indian Railway Tracker

A full-featured Indian Railway tracking web app with **PNR status checking**, **train search**, **live running status**, and **delay forecasts from 36 million past records**. Built with Flask and deployed on Vercel.

🔗 **Live Demo**: [railway-delay-prediction.vercel.app](https://railway-delay-prediction.vercel.app)

---

## ✨ Features

### 🎫 PNR Status Check
- Enter any 10-digit PNR number to get real-time booking status
- Displays train info, journey details, boarding/destination stations
- Shows passenger-wise booking and current status (CNF / WL / RAC)

### 🔍 Train Search
- Search trains between any two stations across India
- Autocomplete station names with station codes
- View train numbers, timings, and running days
- Seats and fares for every class, and warnings on cancelled or diverted trains
- Trips with a change of train, with the chance of making each connection

### 🚉 Station Board and Cancelled Trains
- Arrivals, departures and platforms at any station for the next 2 to 8 hours
- Search all cancelled, diverted and rescheduled trains

### 📍 Live Running Status
- Track any train's live running status
- See planned and real times at every stop, for today or any run in the last 30 days
- Coach order, food links (IRCTC eCatering) and vacant berths after charting
- Search by train number or train name
- See current position and delay information

### 🕵️ AI Detective
- A team of AI agents works out whether a train will really leave on time, and why
- Finds the train that brings your train's coaches, even when the app still says "on time"
- A Skeptic agent argues against the theory, and code stops the AI from inventing numbers

### 🧭 AI Planner
- Say what matters in your own words ("exam at 10 am, old mother, under ₹2000") and a team of AI agents picks a train and a backup
- Judges arrival with the ML forecast, checks seats and fares, and looks a day earlier when nothing is safe
- A Critic agent attacks the plan, and code removes every trip that breaks your rules before the AI can choose it

### 🛡️ Sign In and Journey Guardian
- Sign in with Google; the app never sees a password
- Emails when a train is late, changes by 15 minutes or more, is cancelled, or is about to arrive
- Before a train starts, the alert already uses the delay of its incoming coaches
- When it is serious, the Guardian calls the AI team that can help: the Detective explains the delay, and the Trip team finds another train
- Tells you when a refund is possible, and what to do before the train leaves

### 🔌 MCP Server
- Nine railway tools for AI apps such as Claude, including both AI agent teams
- Read-only, runs on your own computer, and leaves out everything personal

### 🗺️ Rail Map
- 8,873 stations and the railway network on a satellite or dark map
- Moving trains with small train icons, at positions estimated from the timetable and usual delays
- Search a train to see its route, stops and times
- Click a station to list its trains
- India's official outline and all states and union territories

### ⚡ Delay Forecast (ML)
- Predicts the delay for a train, station and date with a scikit-learn gradient boosting model
- Also shows the usual delay, the bad-day delay, and how often it runs over 30 minutes late
- Shows the live delay instead when the train is running today

Average error on 300,000 records from January and February 2026, using only earlier data:

| Method | Average error |
|---|---|
| Always guess 0 | 41.7 min |
| Usual delay (simple baseline) | 26.3 min |
| ML model (used here) | 26.2 min |

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python, Flask |
| **ML** | scikit-learn, NumPy |
| **Frontend** | HTML, CSS, JavaScript |
| **APIs** | RapidAPI (PNR Status), RailRadar API |
| **Deployment** | Vercel (Serverless Python) |

---

## 📁 Project Structure

```
├── app.py               # Routes and railway API calls
├── search.py            # Station and train search
├── alternatives.py      # Trains from nearby stations
├── delays.py            # Delay forecasts
├── train_delay_model.py # Tests and trains the delay model
├── model/               # Trained model
├── build_data.py        # Builds the files in data/
├── accounts.py          # Sign in with Google, and each user's alerts
├── alerts.py            # Watches trains and sends the emails
├── database.py          # The SQLite file with users and alerts
├── detective.py         # AI agent team that investigates delays
├── trip.py              # AI agent team that plans a trip
├── guardian.py          # Calls the right team when a watched train is in trouble
├── mcp_server.py        # The same tools for AI apps
├── rakes.py             # Which train brings another train's coaches
├── build_hindi.py       # Finds the Hindi station names
├── build_rakes.py       # Finds those coach links in past delays
├── sources.py           # Outside services
├── railmap.py           # Train routes and moving trains for the map
├── build_map.py         # Builds station positions, routes and lines
├── build_borders.py     # Builds the national and state borders
├── data/                # Stations, trains, and stops with delay history
├── static/              # CSS, images, and one JavaScript file per tool
├── templates/index.html
├── DOCUMENTATION.txt    # Every feature explained
└── tests/
```

---

## 🚀 Getting Started

### Prerequisites
- Python 3.11+
- API keys from [RapidAPI](https://rapidapi.com/) and [RailRadar](https://railradar.in/)

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/Saransh-Saurav/railway-delay-prediction.git
   cd railway-delay-prediction
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate        # Linux/Mac
   venv\Scripts\activate           # Windows
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and add your API keys:
   ```
   RAPIDAPI_KEY=your_rapidapi_key_here
   RAILAPI_KEY=your_railapi_key_here
   IRCTC_DEV_KEY=your_irctc_dev_key_here
   GEMINI_API_KEY=your_gemini_key_here
   GOOGLE_CLIENT_ID=your_client_id_here
   GOOGLE_CLIENT_SECRET=your_client_secret_here
   SECRET_KEY=any_long_random_text
   MAIL_ADDRESS=your_address@gmail.com
   MAIL_PASSWORD=your_gmail_app_password
   ```

5. **Run the app**
   ```bash
   python app.py
   ```
   Open [http://localhost:5000](http://localhost:5000) in your browser.

---

## 🔌 Connecting an AI App (MCP)

Install the extra packages with `pip install -r requirements-dev.txt`. Then, for Claude Code, run this with the full paths of your own folder:

```bash
claude mcp add railway --scope user -- "/path/to/venv/python" "/path/to/mcp_server.py"
```

Other apps ask for the same two things: the command (Python) and its argument (`mcp_server.py`). Then ask, for example, "Which trains go from Darbhanga to Delhi tomorrow, and which is least likely to be late?"

---

## 🔄 Refreshing the Data

This downloads about 1 GB from the [Kaggle delay dataset](https://www.kaggle.com/datasets/rxydenxd/indian-railways-delay-dataset) (MIT licence) into `raw/`:

```bash
pip install -r requirements-dev.txt
python build_data.py
python build_map.py
python build_rakes.py
python build_hindi.py
python build_borders.py
python train_delay_model.py
python -m pytest
```

The account tests also run on PostgreSQL when `TEST_POSTGRES_URL` holds the address of a test server.

---

## 🌐 Deployment on Vercel

1. Push your code to GitHub
2. Go to [vercel.com](https://vercel.com) → **Add New Project** → Import your repo
3. Add environment variables in the Vercel dashboard:
   - `RAPIDAPI_KEY`
   - `RAILAPI_KEY`
   - `IRCTC_DEV_KEY`
   - `GEMINI_API_KEY`
4. Click **Deploy**

For sign-in and email alerts, also:

1. Install [Supabase](https://vercel.com/marketplace/supabase) from the Vercel Marketplace and connect it to the project, which adds `POSTGRES_URL` by itself
2. Add `SECRET_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `MAIL_ADDRESS`, `MAIL_PASSWORD` and a long random `CRON_SECRET`
3. In the Google Cloud console, allow `https://your-site.vercel.app/auth/callback`
4. On [cron-job.org](https://cron-job.org), open `https://your-site.vercel.app/api/check-alerts` every 5 minutes with the header `Authorization: Bearer <CRON_SECRET>`

After that, every push to `main` updates the site by itself, and other branches get a separate preview. `vercel.json` sets the routing and `.python-version` the Python version.

---

## 📡 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Main web interface |
| `/map` | GET | Rail map |
| `/privacy` | GET | What is stored about people who sign in |
| `/api/map/stations`, `/network`, `/borders` | GET | Map layers |
| `/api/map/trains` | GET | Estimated positions of the trains running now |
| `/api/search?q=12301` | GET | Trains and stations together |
| `/api/trains/12301/route` | GET | Stops and route line |
| `/api/stations/CNB/trains` | GET | Trains at a station |
| `/api/stations?q=kanpur` | GET | Search all stations |
| `/api/trains?q=rajdhani` | GET | Search all trains |
| `/api/alternatives?from=NDLS&to=LTT` | GET | Other station pairs in the same cities |
| `/check?pnr=XXXXXXXXXX` | GET | Check PNR status |
| `/trains_between?from=NDLS&to=HWH&date=YYYY-MM-DD` | GET | Search trains between stations |
| `/api/detective?train=12566&station=NDLS` | GET | AI investigation, one JSON line per step |
| `/api/chart?train=12565&station=DBG` | GET | Vacant berths after charting |
| `/api/stations/CNB/board?hours=2` | GET | Station board |
| `/api/notices` | GET | Cancelled, diverted and rescheduled trains |
| `/api/fares`, `/api/seats`, `/api/connections` | GET | Fares, seats and trips with a change |
| `/login`, `/logout`, `/api/me` | GET, POST, GET | Sign in, sign out, who am I |
| `/api/alerts` | GET, POST, DELETE | The signed-in user's alerts |
| `/api/check-alerts` | GET | Checks the alerts that are due (for the timer only) |
| `/live_status?train=12301` | GET | Get live running status |
| `/predict_delay?train=12301&station=CNB&date=YYYY-MM-DD` | GET | Live delay today, or the ML forecast |
| `/health` | GET | Health check |

---

## 📸 Screenshots

| PNR Status | Train Search | Delay Prediction |
|:---:|:---:|:---:|
| Check real-time PNR status | Find trains between stations | Forecasts from past delays |

---

## ⚠️ Disclaimer

This is an **unofficial** project built for educational purposes. It is **not affiliated** with Indian Railways, IRCTC, or any government body. For official information, visit [indianrail.gov.in](https://www.indianrail.gov.in).

---

## 📄 License

This project is open source and available under the [MIT License](LICENSE).

---

## 🙋‍♂️ Author

**Saransh Saurav**
- GitHub: [@Saransh-Saurav](https://github.com/Saransh-Saurav)

---

⭐ If you found this useful, give it a star!
