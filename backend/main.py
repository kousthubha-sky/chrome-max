from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, col, delete, select

from data.seed import seed
from db import create_db, db_engine, get_session
from engine.chain import verify_evidence
from engine.fingerprint import identify
from engine.rules import run_rules
from models import Alert, Email, Employee, Event


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db()
    with Session(db_engine) as session:
        seed(session)  # no-op once the DB has data
    yield


app = FastAPI(title="LeakHunt", lifespan=lifespan)

# Open CORS for local dev only. Lock this down before any real deployment.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/employees", response_model=list[Employee])
def list_employees(session: Session = Depends(get_session)):
    return session.exec(select(Employee)).all()


@app.get("/alerts", response_model=list[Alert])
def list_alerts(session: Session = Depends(get_session)):
    """All alerts, highest score first."""
    return session.exec(select(Alert).order_by(col(Alert.score).desc(), col(Alert.id))).all()


@app.get("/employees/{employee_id}/timeline", response_model=list[Event])
def employee_timeline(employee_id: str, session: Session = Depends(get_session)):
    """One employee's events, oldest first."""
    if session.get(Employee, employee_id) is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    query = select(Event).where(Event.employee_id == employee_id).order_by(col(Event.ts))
    return session.exec(query).all()


@app.post("/scan")
def scan(session: Session = Depends(get_session)):
    """Run the detection rules over all events and replace the stored alerts."""
    events = session.exec(select(Event).order_by(col(Event.ts))).all()
    emails = session.exec(select(Email)).all()
    employees = session.exec(select(Employee)).all()
    alerts = run_rules(events, emails, employees)
    session.exec(delete(Alert))
    session.add_all(alerts)
    session.commit()
    return {"alerts_created": len(alerts)}


@app.get("/emails/{event_id}", response_model=Email)
def received_email(event_id: int, session: Session = Depends(get_session)):
    """The content of the received email behind an event."""
    email = session.exec(select(Email).where(Email.event_id == event_id)).first()
    if email is None:
        raise HTTPException(status_code=404, detail="No email for this event")
    return email


@app.post("/fingerprint/identify")
def fingerprint_identify(file: UploadFile, session: Session = Depends(get_session)):
    """Upload a leaked document and find out whose copy it was."""
    leaked_text = file.file.read().decode("utf-8", errors="replace")
    employees = session.exec(select(Employee)).all()
    employee_id, confidence = identify(leaked_text, employees)
    return {"employee_id": employee_id, "confidence": confidence}


@app.get("/evidence/verify")
def evidence_verify(session: Session = Depends(get_session)):
    """Check the event hash chain and every received email for tampering. Reports the first broken event, if any."""
    events = session.exec(select(Event).order_by(col(Event.id))).all()
    emails = session.exec(select(Email)).all()
    ok, first_broken_event_id = verify_evidence(events, emails)
    return {"ok": ok, "first_broken_event_id": first_broken_event_id, "events": len(events)}
