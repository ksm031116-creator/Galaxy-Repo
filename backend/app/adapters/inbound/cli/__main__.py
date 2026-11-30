"""관리 명령. python -m app.adapters.inbound.cli migrate | restore <백업 묶음>"""
import os
import sys

from app.adapters.inbound.cli.restore import run as run_restore
from app.bootstrap.container import build_container
from app.bootstrap.database import prepare_database
from app.bootstrap.settings import load_settings

if __name__ == "__main__":
    command = sys.argv[1:2]
    if command == ["migrate"] and len(sys.argv) == 2:
        created = prepare_database(load_settings(os.environ))
        print("migrate: done (owner row " + ("created" if created else "already exists") + ")")
    elif command == ["restore"]:
        container = build_container(load_settings(os.environ))
        sys.exit(run_restore(sys.argv[2:], container.get("backup_service")))
    else:
        sys.exit("usage: python -m app.adapters.inbound.cli migrate | restore <archive> [--yes]")
