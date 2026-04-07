from pathlib import Path

from django.core.management.base import BaseCommand

from legacy_data.services.sql_dump_importer import import_backup_sql


class Command(BaseCommand):
    help = "Import PostgreSQL COPY data from backup.sql into legacy_data models via bulk_create."

    def add_arguments(self, parser):
        parser.add_argument(
            "sql_file",
            nargs="?",
            default="backup.sql",
            help="Path to the PostgreSQL dump file.",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=1000,
            help="bulk_create batch size.",
        )
        parser.add_argument(
            "--truncate",
            action="store_true",
            help="Truncate legacy tables before importing.",
        )

    def handle(self, *args, **options):
        sql_file = Path(options["sql_file"])
        if not sql_file.exists():
            self.stderr.write(self.style.ERROR(f"SQL dump not found: {sql_file}"))
            return

        imported_counts = import_backup_sql(
            sql_file_path=sql_file,
            batch_size=options["batch_size"],
            truncate=options["truncate"],
        )

        total_rows = 0
        for table_name, row_count in imported_counts.items():
            total_rows += row_count
            self.stdout.write(self.style.SUCCESS(f"{table_name}: {row_count} rows imported"))

        self.stdout.write(self.style.SUCCESS(f"Done. Total imported rows: {total_rows}"))
