# pyrefly: ignore [missing-import]
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
# pyrefly: ignore [missing-import]
from sqlalchemy.orm import sessionmaker, DeclarativeBase
# pyrefly: ignore [missing-import]
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Text
from datetime import datetime

# ─── DATABASE CONFIGURATION ──────────────────────────────────────────────────
# We use SQLite as a lightweight, serverless relational database.
# Because FastAPI is highly asynchronous, standard synchronous SQLite operations
# would block the event loop, severely degrading real-time performance.
# Thus, we use `aiosqlite` (prefixed with `sqlite+aiosqlite://`) to provide 
# non-blocking asynchronous interaction with the SQLite database file (`proctoring.db`).
DATABASE_URL = "sqlite+aiosqlite:///./proctoring.db"

# Create the async engine.
# `echo=False` prevents verbose SQL log spamming in console, keeping logs readable.
engine = create_async_engine(DATABASE_URL, echo=False)

# Configure the sessionmaker to act as a factory for AsyncSession objects.
# - `class_=AsyncSession` ensures the created sessions support async/await patterns.
# - `expire_on_commit=False` prevents SQLAlchemy from automatically expiring instance
#   attributes upon transaction commits. This is crucial for async workflows where we 
#   frequently access attributes after committing without triggering redundant database fetches.
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


# ─── BASE DECLARATIVE CLASS ──────────────────────────────────────────────────
# In SQLAlchemy 2.0, all database models inherit from a common DeclarativeBase.
class Base(DeclarativeBase):
    # `__allow_unmapped__=True` permits standard SQLAlchemy columns (without Mapped[T])
    # to co-exist with modern typing formats, avoiding compilation warnings.
    __allow_unmapped__ = True


# ─── DATABASE MODELS ──────────────────────────────────────────────────────────

class Session(Base):
    """
    Represents an active or historical candidate assessment session.
    Tracks overall session state, candidate details, cumulative risk assessment,
    and the final proctoring verdict.
    """
    __tablename__ = "sessions"
    
    # Unique identifier for the proctoring session
    id = Column(Integer, primary_key=True, index=True)
    
    # Candidate's full name, provided during assessment entry
    candidate_name = Column(String, nullable=False)
    
    # Timestamp indicating when the assessment was initialized
    start_time = Column(DateTime, default=datetime.utcnow)
    
    # Timestamp indicating when the candidate concluded or was terminated
    end_time = Column(DateTime, nullable=True)
    
    # Cumulative risk score from 0.0 (completely trusted) to 100.0 (high risk)
    # Incremented progressively when anomalies are detected by the visual analyzer
    risk_score = Column(Float, default=0.0)
    
    # The final proctoring label based on the final risk_score:
    # - TRUSTED (0-39)
    # - SUSPICIOUS (40-69)
    # - HIGH RISK (70-100)
    verdict = Column(String, default="TRUSTED")


class GazeEvent(Base):
    """
    Logs periodic gaze tracking observations.
    A gaze event is written roughly every second while the webcam stream is active.
    This acts as a high-frequency time-series record of where the candidate looked.
    """
    __tablename__ = "gaze_events"
    
    # Unique identifier for the gaze event log
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign key referencing the active session
    session_id = Column(Integer, nullable=False)
    
    # Exact moment this frame analysis was completed
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # Detected gaze direction: 'CENTER', 'LEFT', 'RIGHT', 'UP', 'DOWN', or 'NONE'
    gaze_direction = Column(String)
    
    # AI confidence rating (1.0 default) representing eye-cascade detection reliability
    confidence = Column(Float, default=1.0)
    
    # Set to True if the gaze was looking away from the screen (flagged direction)
    flagged = Column(Boolean, default=False)


class Alert(Base):
    """
    Stores specific, high-priority proctoring violations or anomalies.
    Alerts are generated when a frame is marked as flagged (e.g. no face, multiple faces,
    gaze off, rapid head turn, or whispering movement).
    """
    __tablename__ = "alerts"
    
    # Unique identifier for the generated alert
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign key referencing the associated session
    session_id = Column(Integer, nullable=False)
    
    # Exact timestamp when the violation was captured
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # Classification category: 'GAZE_OFF', 'MULTIPLE_FACES', 'NO_FACE', 'LIP_MOVEMENT', 'HEAD_TURN_RAPID'
    alert_type = Column(String)
    
    # Severity assessment indicator: 'LOW', 'MEDIUM', or 'HIGH'
    severity = Column(String)
    
    # Local server file path where the annotated visual evidence (screenshot JPEG) is saved
    screenshot_path = Column(String, nullable=True)
    
    # A human-readable description of the anomaly for the proctor's assessment review
    description = Column(Text, nullable=True)


# ─── DATABASE INTERFACE UTILITIES ────────────────────────────────────────────

async def init_db():
    """
    Initializes database tables.
    Runs during FastAPI startup to ensure SQLite schema objects exist before any API requests.
    """
    async with engine.begin() as conn:
        # Performs non-blocking schema compilation and execution
        await conn.run_sync(Base.metadata.create_all)


async def get_db():
    """
    FastAPI dependency that yields an active SQLAlchemy AsyncSession.
    Ensures safe resource cleanup by automatically closing the connection 
    once the request finishes processing (via generator-based context management).
    """
    async with AsyncSessionLocal() as session:
        yield session

