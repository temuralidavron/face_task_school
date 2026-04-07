from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from django import forms
from django.core.files.storage import default_storage
from django.db import models
from django.forms import modelform_factory
from django.utils.text import slugify


class ControlPanelFormService:
    SYSTEM_EXCLUDED_FIELDS = {
        "created_at",
        "updated_at",
        "deleted_at",
        "last_login",
        "password_last_updated",
        "confirmed_at",
    }
    TABLE_EXCLUDED_FIELDS = {
        "face-data": {"embedding", "new_embedding"},
    }

    @classmethod
    def model_is_writable(cls, model: type[models.Model]) -> bool:
        return not isinstance(model._meta.pk, models.CompositePrimaryKey)

    @classmethod
    def build_form(
        cls,
        model: type[models.Model],
        table_slug: str,
        data=None,
        files=None,
        instance: models.Model | None = None,
    ) -> forms.ModelForm:
        if not cls.model_is_writable(model):
            raise ValueError("Composite PK table uchun form o'chirilgan.")

        form_class = cls._build_form_class(model=model, table_slug=table_slug)
        form = form_class(data=data, files=files, instance=instance)
        cls._style_form(form)
        cls._style_relation_labels(form)
        return form

    @classmethod
    def _build_form_class(
        cls,
        model: type[models.Model],
        table_slug: str,
    ) -> type[forms.ModelForm]:
        form_class = modelform_factory(
            model,
            fields=cls._editable_field_names(model=model, table_slug=table_slug),
        )
        if table_slug != "face-data":
            return form_class
        return cls._build_face_data_form_class(form_class)

    @classmethod
    def _build_face_data_form_class(
        cls,
        base_form_class: type[forms.ModelForm],
    ) -> type[forms.ModelForm]:
        service = cls

        class FaceDataControlForm(base_form_class):
            image_upload = forms.FileField(
                required=False,
                help_text=(
                    "Yangi rasm yuklang. Saqlanganda `image` maydoni media ichidagi "
                    "path bilan yangilanadi va ArcFace embedding qayta olinadi."
                ),
            )

            class Meta(base_form_class.Meta):
                fields = base_form_class.Meta.fields

            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.fields["image"].required = False
                self.fields["image"].help_text = (
                    "Mavjud relative/absolute path. Agar upload qilsangiz bu qiymat "
                    "avtomatik yangilanadi."
                )

            def clean(self):
                cleaned_data = super().clean()
                image_ref = str(cleaned_data.get("image") or "").strip()
                uploaded_file = cleaned_data.get("image_upload")
                if not image_ref and uploaded_file is None:
                    raise forms.ValidationError(
                        "FaceData uchun `image` path yoki yangi rasm upload qilish kerak."
                    )
                return cleaned_data

            def save(self, commit: bool = True):
                instance = super().save(commit=False)
                uploaded_file = self.cleaned_data.get("image_upload")
                if uploaded_file is not None:
                    instance.image = service._store_face_data_upload(
                        uploaded_file=uploaded_file,
                        instance=instance,
                    )
                else:
                    instance.image = str(self.cleaned_data.get("image") or "").strip()

                if commit:
                    instance.save()
                    self.save_m2m()
                return instance

        return FaceDataControlForm

    @classmethod
    def _editable_field_names(
        cls,
        model: type[models.Model],
        table_slug: str,
    ) -> list[str]:
        excluded_fields = (
            cls.SYSTEM_EXCLUDED_FIELDS
            | cls.TABLE_EXCLUDED_FIELDS.get(table_slug, set())
        )
        field_names = []

        for field in model._meta.fields:
            if field.primary_key or not field.editable:
                continue
            if field.name in excluded_fields:
                continue
            field_names.append(field.name)

        return field_names

    @staticmethod
    def _store_face_data_upload(uploaded_file, instance: models.Model) -> str:
        suffix = Path(getattr(uploaded_file, "name", "")).suffix.lower() or ".jpg"
        original_stem = Path(getattr(uploaded_file, "name", "face")).stem
        file_stub = slugify(original_stem) or "face"

        owner_bits = []
        student_id = getattr(instance, "student_id", None)
        employee_id = getattr(instance, "employee_id", None)
        if student_id:
            owner_bits.append(f"student-{student_id}")
        if employee_id:
            owner_bits.append(f"employee-{employee_id}")
        owner_dir = "_".join(owner_bits) or "unassigned"

        relative_path = Path("face_data") / owner_dir / f"{file_stub}-{uuid4().hex[:12]}{suffix}"
        saved_path = default_storage.save(str(relative_path), uploaded_file)
        return Path(saved_path).as_posix()

    @staticmethod
    def _style_form(form: forms.ModelForm) -> None:
        for field_name, form_field in form.fields.items():
            form_field.label = field_name.replace("_", " ").title()
            widget = form_field.widget

            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = "cp-checkbox"
                continue

            if isinstance(
                widget,
                (forms.Select, forms.SelectMultiple),
            ):
                widget.attrs["class"] = "cp-input cp-select"
                continue

            if isinstance(form_field, forms.JSONField):
                widget.attrs["class"] = "cp-input cp-textarea cp-mono"
                widget.attrs.setdefault("rows", 7)
                continue

            if isinstance(form_field, forms.BooleanField):
                widget.attrs["class"] = "cp-checkbox"
                continue

            if isinstance(form_field, forms.DateTimeField):
                form_field.widget = forms.DateTimeInput(
                    attrs={"class": "cp-input", "type": "datetime-local"},
                )
                continue

            if isinstance(form_field, forms.DateField):
                form_field.widget = forms.DateInput(
                    attrs={"class": "cp-input", "type": "date"},
                )
                continue

            if isinstance(widget, forms.Textarea):
                widget.attrs["class"] = "cp-input cp-textarea"
                widget.attrs.setdefault("rows", 4)
                continue

            widget.attrs["class"] = "cp-input"

    @staticmethod
    def _style_relation_labels(form: forms.ModelForm) -> None:
        for form_field in form.fields.values():
            if not isinstance(form_field, forms.ModelChoiceField):
                continue
            form_field.label_from_instance = ControlPanelFormService._format_relation

    @staticmethod
    def _format_relation(instance: models.Model) -> str:
        for attr_name in (
            "full_name",
            "name",
            "username",
            "title",
            "code",
            "student_id_number",
            "employee_id_number",
            "device_id",
            "ip_address",
        ):
            value = getattr(instance, attr_name, None)
            if value:
                return f"#{instance.pk} | {value}"
        return f"#{instance.pk}"
