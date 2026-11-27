"""Initialize the shared local database and seed fictional demonstration accounts."""

import os

from sqlalchemy.orm import Session

from .app.store import Base, engine, seed


if __name__ == "__main__":
    os.environ["DEMO_MODE"] = "true"
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed(db)

