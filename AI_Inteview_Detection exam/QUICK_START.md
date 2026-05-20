# Quick Start Guide

## Prerequisites Verified ✅
- Python 3.12.7 installed
- Node.js 20.17.0 installed
- npm 11.6.2 installed
- All dependencies installed
- All folders and files verified

---

## Running the Application

### Option 1: Development Mode (with hot reload)

**Terminal 1 - Backend:**
```bash
cd backend
uvicorn main:app --reload
```
Backend will run on: **http://localhost:8000**

**Terminal 2 - Frontend:**
```bash
cd frontend
npm run dev
```
Frontend will run on: **http://localhost:5173**

Then open your browser and navigate to: **http://localhost:5173**

---

### Option 2: Production Mode

**Build Frontend:**
```bash
cd frontend
npm run build
```

**Run Backend:**
```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000
```

Serve the built frontend files from the `frontend/dist/` folder using any static server.

---

## Available Pages

1. **Session History** (http://localhost:5173/history)
   - View all proctoring sessions
   - Start new sessions

2. **Candidate View** (http://localhost:5173/candidate)
   - Interview environment
   - Real-time monitoring
   - Face detection and gaze tracking

3. **Proctor Dashboard** (http://localhost:5173/proctor)
   - Real-time monitoring of candidates
   - Alert notifications
   - Risk score tracking

4. **Session Report** (http://localhost:5173/report/:id)
   - Detailed session analysis
   - Screenshots and alerts
   - PDF export

---

## API Endpoints

### Sessions
- `POST /sessions` - Create new session
- `GET /sessions` - List all sessions
- `GET /sessions/{id}` - Get session details
- `PATCH /sessions/{id}/end` - End session

### WebSocket
- `WS /ws/{session_id}` - Real-time detection updates

---

## Database

The SQLite database is automatically created at: `backend/proctoring.db`

Tables:
- `sessions` - Session records
- `gaze_events` - Eye tracking data
- `alerts` - Detection alerts

---

## Troubleshooting

### Port Already in Use
If port 8000 is already in use, run:
```bash
uvicorn main:app --reload --port 8001
```

### Dependencies Issues
Reinstall all dependencies:
```bash
# Backend
cd backend
pip install -r requirements.txt --force-reinstall

# Frontend
cd frontend
npm install --force
```

### Clear Cache
```bash
# Frontend
cd frontend
rm -r node_modules dist
npm install
npm run build

# Backend
cd backend
rm -r __pycache__
```

---

## Notes

✅ All packages have been verified
✅ All files are in correct locations
✅ No security vulnerabilities
✅ Production build ready
✅ Ready to deploy

Happy proctoring! 🎓
