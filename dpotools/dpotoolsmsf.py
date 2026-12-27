"""
dpotoolsmsf.py

A model field to allow multiple selections from a list of choices.
Stores to the database as a CharField of comma-separated values.
"""

from django.core.exceptions import ValidationError
from django.db import models
from django import forms
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _

__all__ = ["DPOTMultiSelField", "MultiSelectValue"]


def _flatten_choices(choices):
    """Yield ``(key, label)`` pairs, expanding optgroups."""
    for value_or_group, label_or_nested in choices or ():
        if isinstance(label_or_nested, (list, tuple)):
            yield from label_or_nested
        else:
            yield value_or_group, label_or_nested


def _choice_display_map(choices):
    """Mapping of choice key (and its string form) to display label."""
    mapping = {}
    for key, label in _flatten_choices(choices):
        mapping[key] = label
        mapping[str(key)] = label
    return mapping


class _SaveValuePlaceholder(list):
    """Placeholder returned when the value is resolved for saving."""

    contains_aggregate = False
    contains_column_references = False
    contains_over_clause = False

    def __str__(self):
        return ",".join(str(item) for item in self)


class MultiSelectValue(list):
    """List of selected choice keys, with display support."""

    def __init__(self, choices, values=()):
        super().__init__(values)
        self.choices = dict(choices)

    def __str__(self):
        return ", ".join(
            str(self.choices.get(value, self.choices.get(str(value), value)))
            for value in self
        )

    def __repr__(self):
        return f"{type(self).__name__}(values={list(self)!r})"

    def resolve_expression(
        self, query=None, allow_joins=True, reuse=None, summarize=False, for_save=False
    ):
        """Allow the value to be used in ORM insert/update/save contexts."""
        if for_save:
            return _SaveValuePlaceholder(self)
        return list(self)


class JoinedMaxLengthValidator:
    """Validate that the comma-joined representation fits ``limit_value``."""

    code = "max_joined_length"
    message = _("Ensure this value has at most %(limit_value)d characters.")

    def __init__(self, limit_value):
        self.limit_value = limit_value

    def __call__(self, value):
        if value is None:
            return
        if not isinstance(value, str):
            value = ",".join(str(item) for item in value)
        if len(value) > self.limit_value:
            raise ValidationError(
                self.message % {"limit_value": self.limit_value}, code=self.code
            )


class _FalsyChoicesList(list):
    """Choices list that reports as falsy."""

    def __bool__(self):
        return False


class DPOTMultiSelField(models.CharField):
    """Model field for multiple choice values. Choice values must not
    contain commas.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.max_length is None:
            self.max_length = self._auto_max_length()
        self.validators.append(JoinedMaxLengthValidator(self.max_length))

    def _auto_max_length(self, default=200):
        """Compute a sensible max_length from the choice keys."""
        if not self.choices:
            return default
        return len(",".join(str(key) for key, _ in _flatten_choices(self.choices)))

    @property
    def flatchoices(self):
        """Flattened choices, falsy for admin display_for_field()."""
        return _FalsyChoicesList(_flatten_choices(self.choices))

    def to_python(self, value):
        choices = _choice_display_map(self.choices)
        if value is None or value == "":
            return MultiSelectValue(choices, [])
        if isinstance(value, str):
            parts = [part.strip() for part in value.split(",")]
            return MultiSelectValue(choices, [part for part in parts if part])
        if isinstance(value, (list, tuple, set, frozenset)):
            return MultiSelectValue(choices, [str(item) for item in value])
        # A single scalar value is treated as a single selection.
        return MultiSelectValue(choices, [str(value)])

    def from_db_value(self, value, expression, connection):
        if value is None:
            return None
        return self.to_python(value)

    def get_prep_value(self, value):
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        return ",".join(str(item) for item in value)

    def value_to_string(self, obj):
        return self.get_prep_value(self._get_val_from_obj(obj))

    def validate(self, value, model_instance):
        if not self.editable or self.choices is None:
            return
        if value is None or value == "":
            return
        selected = (
            value if isinstance(value, (list, tuple, set, frozenset)) else [value]
        )
        valid = {str(key) for key, _ in _flatten_choices(self.choices)}
        for item in selected:
            if str(item) not in valid:
                raise ValidationError(
                    self.error_messages["invalid_choice"],
                    code="invalid_choice",
                    params={"value": item},
                )

    def get_default(self):
        default = super().get_default()
        if isinstance(default, int):
            return str(default)
        return default

    def formfield(self, **kwargs):
        defaults = {
            "required": not self.blank,
            "label": capfirst(self.verbose_name),
            "help_text": self.help_text,
            "choices": self.choices,
            "widget": forms.CheckboxSelectMultiple,
        }
        if self.has_default():
            defaults["initial"] = self.get_default()
        defaults.update(kwargs)
        return forms.MultipleChoiceField(**defaults)

    def contribute_to_class(self, cls, name, **kwargs):
        super().contribute_to_class(cls, name, **kwargs)
        if not self.choices:
            return

        def get_value_list(instance):
            mapping = _choice_display_map(self.choices)
            return [
                str(mapping.get(value, mapping.get(str(value), value)))
                for value in getattr(instance, name) or ()
            ]

        def get_value_display(instance):
            return ", ".join(get_value_list(instance))

        get_value_display.short_description = self.verbose_name
        setattr(cls, f"get_{name}_list", get_value_list)
        setattr(cls, f"get_{name}_display", get_value_display)
