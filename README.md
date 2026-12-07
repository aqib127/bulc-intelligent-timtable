
# IUTSOS - BULC

Intelligent University Timetable Scheduling
and Optimization System.

Developed specifically for
Bahria University Lahore Campus.

## Technology Stack

- React.js
- TypeScript
- FastAPI
- Python
- PostgreSQL
- Genetic Algorithm
- Simulated Annealing

## Project Structure

- frontend: React application
- backend: FastAPI application
- database: Database configuration
- datasets: Historical and synthetic datasets
- docs: Project documentation
- scripts: Utility scripts

## Development Setup

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Database

From the project root:

```bash
docker compose up -d db
```

## API Documentation

http://127.0.0.1:8000/docs

## Frontend

http://localhost:5173

## Campus

Bahria University Lahore Campus
