"""관리 명령. python -m app.adapters.inbound.cli migrate"""
import os
import sys

from app.bootstrap.database import prepare_database
from app.bootstrap.settings import load_settings

if __name__ == "__main__":
    if sys.argv[1:] != ["migrate"]:
        sys.exit("usage: python -m app.adapters.inbound.cli migrate")
    created = prepare_database(load_settings(os.environ))
    print("migrate: done (owner row " + ("created" if created else "already exists") + ")")
