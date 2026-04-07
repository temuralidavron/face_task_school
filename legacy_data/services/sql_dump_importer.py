import json
import re
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from django.apps import apps
from django.core.management.color import no_style
from django.db import connection, models, transaction


COPY_HEADER_RE = re.compile(
    r'^COPY public\.(?P<table>"[^"]+"|\w+) \((?P<columns>.+)\) FROM stdin;\s*$'
)


@dataclass(frozen=True)
class CopyTable:
    table_name: str
    columns: tuple[str, ...]
    rows: tuple[tuple[str | None, ...], ...]


def import_backup_sql(sql_file_path: str | Path, batch_size: int = 1000, truncate: bool = False) -> dict[str, int]:
    copy_tables = load_copy_tables(sql_file_path)
    model_map = {
        model._meta.db_table: model
        for model in apps.get_app_config("legacy_data").get_models()
    }
    ordered_models = sort_models_by_dependencies(model_map.values())

    imported_counts: dict[str, int] = {}
    with transaction.atomic():
        if truncate:
            truncate_tables([model._meta.db_table for model in reversed(ordered_models)])

        for model in ordered_models:
            table_name = model._meta.db_table
            copy_table = copy_tables.get(table_name)
            if copy_table is None:
                continue

            imported_counts[table_name] = bulk_insert_copy_rows(
                model=model,
                copy_table=copy_table,
                batch_size=batch_size,
            )

        reset_model_sequences(ordered_models)

    return imported_counts


def load_copy_tables(sql_file_path: str | Path) -> dict[str, CopyTable]:
    copy_tables: dict[str, CopyTable] = {}
    path = Path(sql_file_path)

    with path.open("r", encoding="utf-8", newline="") as file_obj:
        while True:
            line = file_obj.readline()
            if not line:
                break

            match = COPY_HEADER_RE.match(line)
            if not match:
                continue

            table_name = normalize_identifier(match.group("table"))
            columns = tuple(
                normalize_identifier(column.strip())
                for column in match.group("columns").split(",")
            )
            rows = []

            while True:
                row_line = file_obj.readline()
                if not row_line:
                    raise ValueError(f"COPY block for table '{table_name}' was not closed.")

                row_line = row_line.rstrip("\r\n")
                if row_line == r"\.":
                    break

                rows.append(parse_copy_row(row_line, len(columns), table_name))

            copy_tables[table_name] = CopyTable(
                table_name=table_name,
                columns=columns,
                rows=tuple(rows),
            )

    return copy_tables


def parse_copy_row(row_line: str, expected_column_count: int, table_name: str) -> tuple[str | None, ...]:
    values = row_line.split("\t")
    if len(values) != expected_column_count:
        raise ValueError(
            f"COPY row column mismatch in '{table_name}': "
            f"expected {expected_column_count}, got {len(values)}"
        )

    return tuple(None if value == r"\N" else unescape_copy_text(value) for value in values)


def unescape_copy_text(value: str) -> str:
    chars: list[str] = []
    index = 0

    while index < len(value):
        char = value[index]
        if char != "\\":
            chars.append(char)
            index += 1
            continue

        if index + 1 >= len(value):
            chars.append("\\")
            break

        next_char = value[index + 1]
        if next_char == "b":
            chars.append("\b")
            index += 2
        elif next_char == "f":
            chars.append("\f")
            index += 2
        elif next_char == "n":
            chars.append("\n")
            index += 2
        elif next_char == "r":
            chars.append("\r")
            index += 2
        elif next_char == "t":
            chars.append("\t")
            index += 2
        elif next_char == "v":
            chars.append("\v")
            index += 2
        elif next_char == "x":
            hex_digits = value[index + 2 : index + 4]
            if len(hex_digits) == 2 and all(digit in "0123456789abcdefABCDEF" for digit in hex_digits):
                chars.append(chr(int(hex_digits, 16)))
                index += 4
            else:
                chars.append(next_char)
                index += 2
        elif next_char in "01234567":
            octal_digits = next_char
            index += 2
            for _ in range(2):
                if index < len(value) and value[index] in "01234567":
                    octal_digits += value[index]
                    index += 1
                else:
                    break
            chars.append(chr(int(octal_digits, 8)))
        else:
            chars.append(next_char)
            index += 2

    return "".join(chars)


def bulk_insert_copy_rows(model: type[models.Model], copy_table: CopyTable, batch_size: int) -> int:
    column_to_attname = {
        field.column: field.attname
        for field in model._meta.concrete_fields
        if field.column is not None
    }
    fields_by_attname = {
        field.attname: field
        for field in model._meta.concrete_fields
        if field.column is not None
    }
    objects = []
    inserted = 0

    for raw_row in copy_table.rows:
        attrs = {}
        for column, raw_value in zip(copy_table.columns, raw_row, strict=True):
            attname = column_to_attname[column]
            field = fields_by_attname[attname]
            attrs[attname] = convert_value(raw_value, field)
        objects.append(model(**attrs))

        if len(objects) >= batch_size:
            model.objects.bulk_create(objects, batch_size=batch_size)
            inserted += len(objects)
            objects.clear()

    if objects:
        model.objects.bulk_create(objects, batch_size=batch_size)
        inserted += len(objects)

    return inserted


def convert_value(raw_value: str | None, field: models.Field):
    if raw_value is None:
        return None

    if isinstance(field, models.JSONField):
        return json.loads(raw_value)

    if field.get_internal_type() in {
        "AutoField",
        "BigAutoField",
        "IntegerField",
        "BigIntegerField",
        "PositiveIntegerField",
        "PositiveSmallIntegerField",
        "SmallIntegerField",
    }:
        return int(raw_value)

    if isinstance(field, models.BooleanField):
        return raw_value.lower() in {"t", "true", "1"}

    if isinstance(field, models.FloatField):
        return float(raw_value)

    if isinstance(field, models.DateTimeField):
        parsed_value = datetime.fromisoformat(raw_value)
        if parsed_value.tzinfo is not None:
            return parsed_value.replace(tzinfo=None)
        return parsed_value

    return raw_value


def sort_models_by_dependencies(models_list) -> list[type[models.Model]]:
    model_list = list(models_list)
    model_set = set(model_list)
    dependencies = {model: set() for model in model_list}
    reverse_dependencies = defaultdict(set)

    for model in model_list:
        for field in model._meta.concrete_fields:
            if not field.is_relation or field.remote_field is None:
                continue
            remote_model = field.remote_field.model
            if isinstance(remote_model, str) or remote_model not in model_set or remote_model == model:
                continue
            dependencies[model].add(remote_model)
            reverse_dependencies[remote_model].add(model)

    ready = deque(model for model in model_list if not dependencies[model])
    ordered_models = []

    while ready:
        model = ready.popleft()
        ordered_models.append(model)

        for dependent in list(reverse_dependencies[model]):
            dependencies[dependent].discard(model)
            if not dependencies[dependent]:
                ready.append(dependent)

    if len(ordered_models) != len(model_list):
        remaining = [model for model in model_list if model not in ordered_models]
        ordered_models.extend(remaining)

    return ordered_models


def truncate_tables(table_names: list[str]) -> None:
    if not table_names:
        return

    quoted_tables = ", ".join(connection.ops.quote_name(table_name) for table_name in table_names)
    with connection.cursor() as cursor:
        cursor.execute(f"TRUNCATE TABLE {quoted_tables} RESTART IDENTITY CASCADE;")


def reset_model_sequences(models_list: list[type[models.Model]]) -> None:
    sql_list = connection.ops.sequence_reset_sql(no_style(), models_list)
    if not sql_list:
        return

    with connection.cursor() as cursor:
        for sql in sql_list:
            cursor.execute(sql)


def normalize_identifier(identifier: str) -> str:
    identifier = identifier.strip()
    if identifier.startswith('"') and identifier.endswith('"'):
        return identifier[1:-1].replace('""', '"')
    return identifier
