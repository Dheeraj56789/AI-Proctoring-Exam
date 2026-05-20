from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

# ─── PYDANTIC SCHEMAS ────────────────────────────────────────────────────────
# In modern FastAPI apps, Pydantic schemas (inheriting from BaseModel) serve 
# multiple critical roles:
# 1. Automatic request payload validation: Invalid data formats are rejected immediately with a 422 error.
# 2. Strict serialization: Data returned from APIs is strictly coerced to match the schema.
# 3. Automatic OpenAPI documentation generation: The models are displayed as models on the /docs (Swagger) page.

class SessionCreate(BaseModel):
    """
    Schema for creating a new Session.
    Used for validating the initial assessment creation POST request payload.
    """
    # Name of the student or candidate entering the assessment
    candidate_name: str


class SessionOut(BaseModel):
    """
    Schema representing a serialized session overview.
    Used as the response model when listing sessions or creating/concluding a session.
    """
    id: int
    candidate_name: str
    start_time: datetime
    end_time: Optional[datetime] = None
    risk_score: float
    verdict: str

    class Config:
        # Pydantic v2 ORM configuration.
        # `from_attributes = True` tells Pydantic to read standard database model properties
        # directly (e.g. `session.candidate_name` instead of a dictionary `session["candidate_name"]`).
        # This makes DB ORM conversions clean and automatic!
        from_attributes = True


class GazeEventOut(BaseModel):
    """
    Schema representing a high-frequency gaze event record.
    Used for serializing database rows to send to the frontend reports.
    """
    id: int
    session_id: int
    timestamp: datetime
    gaze_direction: str
    confidence: float
    flagged: bool

    class Config:
        # Enables direct parsing from SQLAlchemy GazeEvent objects
        from_attributes = True


class AlertOut(BaseModel):
    """
    Schema representing a flagged visual anomaly.
    Used for serializing proctoring violations displayed in the dashboards and reports.
    """
    id: int
    session_id: int
    timestamp: datetime
    alert_type: str
    severity: str
    screenshot_path: Optional[str] = None
    description: Optional[str] = None

    class Config:
        # Enables direct parsing from SQLAlchemy Alert objects
        from_attributes = True


class SessionDetail(BaseModel):
    """
    Comprehensive details of an assessment session.
    Combines the session overview, all raw gaze tracking events, and all generated alerts.
    Useful for fetching full historical visual reports.
    """
    session: SessionOut
    gaze_events: List[GazeEventOut]
    alerts: List[AlertOut]


class DetectionResult(BaseModel):
    """
    Detailed frame-by-frame analysis response.
    Encapsulates visual features computed in a single frame.
    """
    # Number of faces detected in the current camera frame
    face_count: int
    
    # Heuristically calculated eye looking direction: 'CENTER', 'LEFT', etc.
    gaze_direction: str
    
    # Confidence level based on eye detection
    confidence: float
    
    # Flagged as an anomaly or alert condition (e.g. looking away, whispering)
    flagged: bool
    
    # Optional alert categorization
    alert_type: Optional[str] = None
    
    # Optional severity classification: 'LOW', 'MEDIUM', 'HIGH'
    severity: Optional[str] = None
    
    # Description explaining the violation event
    description: Optional[str] = None
    
    # Delta risk added to the session score by this frame (0.0 if not flagged)
    risk_delta: float = 0.0

