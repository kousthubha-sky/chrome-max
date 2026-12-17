from sqlmodel import Session, select

from models import Employee

EMPLOYEES = [
    Employee(id="dwight", name="Dwight Schrute", role="Assistant to the Regional Manager", clearance=2),
    Employee(id="jim", name="Jim Halpert", role="Sales Representative", clearance=1),
    Employee(id="angela", name="Angela Martin", role="Head of Accounting", clearance=3),
    Employee(id="michael", name="Michael Scott", role="Regional Manager", clearance=3),
    Employee(id="pam", name="Pam Beesly", role="Office Administrator", clearance=1),
    Employee(id="ryan", name="Ryan Howard", role="Temp", clearance=1),
    Employee(id="andy", name="Andy Bernard", role="Sales Representative", clearance=1),
    Employee(id="kevin", name="Kevin Malone", role="Accountant", clearance=2),
    Employee(id="oscar", name="Oscar Martinez", role="Accountant", clearance=2),
    Employee(id="stanley", name="Stanley Hudson", role="Sales Representative", clearance=1),
    Employee(id="phyllis", name="Phyllis Vance", role="Sales Representative", clearance=1),
    Employee(id="toby", name="Toby Flenderson", role="HR Representative", clearance=3),
]


def seed(session: Session) -> None:
    """Insert 12 sample employees and their chained events. Does nothing if data already exists."""
    if session.exec(select(Employee)).first():
        return
    session.add_all(EMPLOYEES)
    session.commit()
