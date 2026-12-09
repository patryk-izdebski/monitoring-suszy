import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine

PROJEKT = Path(__file__).resolve().parent.parent
OUTPUT = PROJEKT / "output"

load_dotenv(PROJEKT / ".env", override=True)
engine = create_engine(os.environ["DATABASE_URL"])

POWIATY = {
    "1214": "proszowicki",
    "0411": "radziejowski",
}
