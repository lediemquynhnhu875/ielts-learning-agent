"""Manual alternative to automatic startup migrations for the development schema."""

import argparse
import base64
from collections import Counter
import json
from pathlib import Path
from uuid import UUID

from ...core.config import Settings
from ielts_agent.modules.exercise_bank.repository import Bank
from ielts_agent.modules.mock_exams.catalog_repository import MockCatalog
from ielts_agent.infrastructure.db.seeds.loader import import_exercise_seed


def main():
    parser = argparse.ArgumentParser(description="Manage the IELTS development PostgreSQL database")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Apply pending database migrations")
    local_parser = commands.add_parser("import-local", help="Copy former local stores into PostgreSQL without deleting originals")
    for source in ("speaking-db", "speaking-checkpoints", "writing-db", "writing-vectors", "personalization-dir"):
        local_parser.add_argument(f"--{source}", type=Path)
    local_parser.add_argument("--trust-local-checkpoints", action="store_true",
                              help="Trust only local checkpoints previously written by this application")
    commands.add_parser("assemble-mock", help="Assemble mock exam sections from verified bank content")
    import_parser = commands.add_parser("import-mock-content", help="Import reviewed Writing and Speaking content")
    import_parser.add_argument("path", type=Path, help="JSON file containing reviewed source records")
    for skill in ("reading", "listening"):
        seed_parser = commands.add_parser(f"seed-{skill}", help=f"Import verified {skill} items into the current bank")
        seed_parser.add_argument("path", type=Path, help="JSON bundle of verified items")
    tag_parser = commands.add_parser("tag-listening-part", help="Assign a verified Listening item to a Part")
    tag_parser.add_argument("item_id", type=UUID)
    tag_parser.add_argument("part", type=int, choices=range(1, 5))
    args = parser.parse_args()
    bank = Bank(Settings.from_env().database_url)
    if args.command == "init":
        bank.initialize()
        print("IELTS development schema initialized.")
        return
    if args.command == "import-local":
        from .local_import import import_local
        try:
            result = import_local(bank.database_url, speaking_db=args.speaking_db,
                                  speaking_checkpoints=args.speaking_checkpoints,
                                  writing_db=args.writing_db, writing_vectors=args.writing_vectors,
                                  personalization_dir=args.personalization_dir,
                                  trust_local_checkpoints=args.trust_local_checkpoints)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(json.dumps(result, ensure_ascii=False))
        return
    catalog = MockCatalog(bank)
    try:
        if args.command == "assemble-mock":
            print(f"Assembled {catalog.assemble()} mock exam sections.")
        elif args.command == "tag-listening-part":
            print(f"Assembled {catalog.tag_listening_part(str(args.item_id), args.part)} mock exam sections.")
        elif args.command in {"seed-reading", "seed-listening"}:
            results = import_exercise_seed(bank, args.path, args.command.removeprefix("seed-"))
            counts = Counter()
            for key, status, item_id in results:
                counts[status] += 1
                print(f"{key}: {status} ({item_id})")
            print(f"Inserted: {counts['inserted']}. Skipped: {counts['already_loaded'] + counts['duplicate_content']}. "
                  f"Conflicts: {counts['conflicting_id']}.")
            if counts["conflicting_id"]:
                raise SystemExit(1)
        else:
            records = _read_mock_content(args.path)
            imported, assembled = catalog.import_content(records)
            print(f"Imported {imported} sources and assembled {assembled} mock exam sections.")
    except (OSError, ValueError) as error:
        parser.error(str(error))


def _read_mock_content(path: Path) -> list[dict]:
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError("Mock content file must contain a list of records")
    types = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
    for record in records:
        visual = record.get("visual") if isinstance(record, dict) else None
        if not isinstance(visual, dict) or "image_file" not in visual:
            continue
        filename = visual.pop("image_file")
        if not isinstance(filename, str) or "image_url" in visual:
            raise ValueError("Provide either image_file or inline image_url for Task 1")
        image = path.parent / filename
        media_type = types.get(image.suffix.lower())
        if not media_type or image.stat().st_size > 524288:
            raise ValueError("Task 1 image must be PNG, JPEG or WebP up to 512 KiB")
        visual["image_url"] = f"data:{media_type};base64,{base64.b64encode(image.read_bytes()).decode('ascii')}"
    return records


if __name__ == "__main__":
    main()
