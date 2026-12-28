"""Tests for dpotools/dpotoolsmsf.py - the DPOTMultiSelField model field
(stores multiple choice values as comma-separated strings) and its
helper classes.
"""

from types import SimpleNamespace

from django import forms
from django.core.exceptions import ValidationError
from django.test import TestCase

from dpotools.dpotoolsmsf import (
    DPOTMultiSelField,
    JoinedMaxLengthValidator,
    MultiSelectValue,
    _SaveValuePlaceholder,
    _FalsyChoicesList,
    _choice_display_map,
    _flatten_choices,
)

from rpa.models import TOM


class FlattenChoicesTest(TestCase):
    def test_flat_choices(self):
        choices = [
            ("a", "A"),
            ("b", "B"),
        ]
        self.assertEqual(list(_flatten_choices(choices)), [("a", "A"), ("b", "B")])

    def test_optgroup_choices(self):
        choices = [
            ("group", [("a", "A"), ("b", "B")]),
            ("c", "C"),
        ]
        self.assertEqual(
            list(_flatten_choices(choices)),
            [
                ("a", "A"),
                ("b", "B"),
                ("c", "C"),
            ],
        )

    def test_none_choices(self):
        self.assertEqual(list(_flatten_choices(None)), [])


class ChoiceDisplayMapTest(TestCase):
    def test_str_keys(self):
        choices = [
            ("a", "A"),
            ("b", "B"),
        ]
        self.assertEqual(_choice_display_map(choices), {"a": "A", "b": "B"})

    def test_int_keys(self):
        choices = [
            (1, "One"),
            (2, "Two"),
        ]
        mapping = _choice_display_map(choices)
        self.assertEqual(mapping[1], "One")
        self.assertEqual(mapping["1"], "One")
        self.assertEqual(mapping["2"], "Two")


class SaveValuePlaceholderTest(TestCase):
    def test_str(self):
        placeholder = _SaveValuePlaceholder(["a", "b", "c"])
        self.assertEqual(str(placeholder), "a,b,c")

    def test_sql_expressions_flags(self):
        placeholder = _SaveValuePlaceholder(["a"])
        self.assertFalse(placeholder.contains_aggregate)
        self.assertFalse(placeholder.contains_column_references)
        self.assertFalse(placeholder.contains_over_clause)


class MultiSelectValueTest(TestCase):
    def test_list_behavior(self):
        value = MultiSelectValue({"a": "A"}, ["a", "b"])
        self.assertEqual(list(value), ["a", "b"])
        self.assertIn("a", value)
        self.assertEqual(len(value), 2)

    def test_str_with_display_labels(self):
        value = MultiSelectValue({"a": "A", "b": "B"}, ["a", "b"])
        self.assertEqual(str(value), "A, B")

    def test_str_falls_back_to_raw_value(self):
        value = MultiSelectValue({"a": "A"}, ["a", "unknown"])
        self.assertEqual(str(value), "A, unknown")

    def test_str_with_int_keys(self):
        value = MultiSelectValue({1: "One", "1": "One"}, [1])
        self.assertEqual(str(value), "One")

    def test_repr(self):
        value = MultiSelectValue({"a": "A"}, ["a", "b"])
        self.assertEqual(repr(value), "MultiSelectValue(values=['a', 'b'])")

    def test_resolve_expression_for_save(self):
        value = MultiSelectValue({"a": "A"}, ["a", "b"])
        resolved = value.resolve_expression(for_save=True)
        self.assertIsInstance(resolved, _SaveValuePlaceholder)
        self.assertEqual(list(resolved), ["a", "b"])

    def test_resolve_expression_default(self):
        value = MultiSelectValue({"a": "A"}, ["a", "b"])
        resolved = value.resolve_expression(for_save=False)
        self.assertEqual(resolved, ["a", "b"])
        self.assertNotIsInstance(resolved, MultiSelectValue)


class JoinedMaxLengthValidatorTest(TestCase):
    def test_none_value(self):
        validator = JoinedMaxLengthValidator(10)
        validator(None)

    def test_str_within_limit(self):
        validator = JoinedMaxLengthValidator(10)
        validator("a,b,c")
        validator("a," * 5)

    def test_str_exceeding_limit(self):
        validator = JoinedMaxLengthValidator(10)
        with self.assertRaises(ValidationError) as cm:
            validator("a" * 11)
        self.assertEqual(cm.exception.code, "max_joined_length")

    def test_iterable_value(self):
        validator = JoinedMaxLengthValidator(4)
        validator(["a", "b"])
        with self.assertRaises(ValidationError) as cm:
            validator(["a", "b", "c", "d", "e"])
        self.assertEqual(cm.exception.code, "max_joined_length")

    def test_message_contains_limit(self):
        validator = JoinedMaxLengthValidator(5)
        with self.assertRaises(ValidationError) as cm:
            validator("a" * 6)
        self.assertIn("5", str(cm.exception.message))


class FalsyChoicesListTest(TestCase):
    def test_bool_is_false(self):
        self.assertFalse(_FalsyChoicesList([]))
        self.assertFalse(_FalsyChoicesList([("a", "A")]))

    def test_still_a_list(self):
        fl = _FalsyChoicesList(
            [
                ("a", "A"),
                ("b", "B"),
            ]
        )
        self.assertEqual(len(fl), 2)
        self.assertEqual(fl[0], ("a", "A"))


class DPOTMultiSelFieldTest(TestCase):
    choices = [
        ("a", "A"),
        ("b", "B"),
    ]

    def make_field(self, **kwargs):
        defaults = {"choices": self.choices, "max_length": 10}
        defaults.update(kwargs)
        return DPOTMultiSelField(**defaults)

    def _make_dummy_class(self):
        class _MetaStub:
            def __init__(self):
                self.fields = []

            def add_field(self, field, private=False):
                self.fields.append(field)

        class _DummyModel:
            def _get_FIELD_display(self, field):
                return str(getattr(self, field.attname))

        _DummyModel._meta = _MetaStub()
        return _DummyModel

    def test_init_appends_joined_max_length_validator(self):
        field = self.make_field()
        self.assertIn(JoinedMaxLengthValidator, [type(v) for v in field.validators])

    def test_explicit_max_length_kept(self):
        field = self.make_field(max_length=42)
        self.assertEqual(field.max_length, 42)

    def test_auto_max_length_computed_from_choices(self):
        field = DPOTMultiSelField(choices=self.choices)
        self.assertEqual(field.max_length, len("a,b"))

    def test_auto_max_length_default_without_choices(self):
        field = DPOTMultiSelField(choices=None)
        self.assertEqual(field.max_length, 200)

    def test_auto_max_length_with_optgroups(self):
        field = DPOTMultiSelField(choices=[("group", [("a", "A"), ("b", "B")])])
        self.assertEqual(field.max_length, len("a,b"))

    def test_flatchoices(self):
        field = self.make_field()
        self.assertIsInstance(field.flatchoices, _FalsyChoicesList)
        self.assertFalse(field.flatchoices)
        self.assertEqual(list(field.flatchoices), self.choices)

    def test_to_python_none_and_empty(self):
        field = self.make_field()
        for value in (None, ""):
            result = field.to_python(value)
            self.assertIsInstance(result, MultiSelectValue)
            self.assertEqual(list(result), [])

    def test_to_python_string(self):
        field = self.make_field()
        result = field.to_python(" a , b ,, ")
        self.assertEqual(list(result), ["a", "b"])

    def test_to_python_iterables(self):
        field = self.make_field()
        self.assertEqual(list(field.to_python(["a", "b"])), ["a", "b"])
        self.assertEqual(list(field.to_python(("a", "b"))), ["a", "b"])
        self.assertEqual(sorted(field.to_python({"a", "b"})), ["a", "b"])
        self.assertEqual(list(field.to_python(frozenset({"a"}))), ["a"])

    def test_to_python_scalar(self):
        field = self.make_field()
        result = field.to_python(42)
        self.assertEqual(list(result), ["42"])

    def test_from_db_value(self):
        field = self.make_field()
        self.assertIsNone(field.from_db_value(None, None, None))
        result = field.from_db_value("a,b", None, None)
        self.assertIsInstance(result, MultiSelectValue)
        self.assertEqual(list(result), ["a", "b"])

    def test_get_prep_value(self):
        field = self.make_field()
        self.assertEqual(field.get_prep_value(None), "")
        self.assertEqual(field.get_prep_value("a,b"), "a,b")
        self.assertEqual(field.get_prep_value(["a", "b"]), "a,b")

    def test_value_to_string(self):
        field = self.make_field()
        field.set_attributes_from_name("sel")
        obj = SimpleNamespace(sel=["a", "b"])
        self.assertEqual(field.value_to_string(obj), "a,b")

    def test_validate_returns_early(self):
        field = self.make_field(editable=False)
        field.validate(["a"], None)
        no_choices_field = DPOTMultiSelField(choices=None, max_length=10)
        no_choices_field.validate(["a"], None)
        editable_field = self.make_field()
        editable_field.validate(None, None)
        editable_field.validate("", None)

    def test_validate_valid_value(self):
        field = self.make_field()
        field.validate(["a", "b"], None)
        field.validate("a", None)

    def test_validate_invalid_choice(self):
        field = self.make_field()
        with self.assertRaises(ValidationError) as cm:
            field.validate(["a", "nope"], None)
        self.assertEqual(cm.exception.code, "invalid_choice")

    def test_get_default(self):
        field = DPOTMultiSelField(choices=self.choices, max_length=10, default=1)
        self.assertEqual(field.get_default(), "1")
        field = DPOTMultiSelField(choices=self.choices, max_length=10, default="a")
        self.assertEqual(field.get_default(), "a")

    def test_formfield(self):
        field = self.make_field(blank=True)
        formfield = field.formfield()
        self.assertIsInstance(formfield, forms.MultipleChoiceField)
        self.assertIsInstance(formfield.widget, forms.CheckboxSelectMultiple)
        self.assertFalse(formfield.required)
        self.assertIsNone(getattr(formfield, "initial", None))

    def test_formfield_with_default(self):
        field = self.make_field(blank=True, default="a")
        formfield = field.formfield()
        self.assertEqual(formfield.initial, "a")

    def test_contribute_to_class_with_choices(self):
        field = self.make_field()
        field.set_attributes_from_name("sel")
        cls = self._make_dummy_class()
        field.contribute_to_class(cls, "sel")
        instance = cls()
        instance.sel = ["a", "b"]
        self.assertEqual(cls.get_sel_list(instance), ["A", "B"])
        self.assertEqual(cls.get_sel_display(instance), "A, B")

    def test_contribute_to_class_unknown_value(self):
        field = self.make_field()
        field.set_attributes_from_name("sel")
        cls = self._make_dummy_class()
        field.contribute_to_class(cls, "sel")
        instance = cls()
        instance.sel = ["a", "zz"]
        self.assertEqual(cls.get_sel_list(instance), ["A", "zz"])
        self.assertEqual(cls.get_sel_display(instance), "A, zz")

    def test_contribute_to_class_none_value(self):
        field = self.make_field()
        field.set_attributes_from_name("sel")
        cls = self._make_dummy_class()
        field.contribute_to_class(cls, "sel")
        instance = cls()
        instance.sel = None
        self.assertEqual(cls.get_sel_list(instance), [])
        self.assertEqual(cls.get_sel_display(instance), "")

    def test_contribute_to_class_without_choices(self):
        field = DPOTMultiSelField(choices=None, max_length=10)
        cls = self._make_dummy_class()
        field.contribute_to_class(cls, "sel")
        self.assertFalse(hasattr(cls, "get_sel_list"))
        self.assertFalse(hasattr(cls, "get_sel_display"))


class DPOTMultiSelFieldORMTest(TestCase):
    """Test DPOTMultiSelField via an actual model field (TOM) using the
    ORM (save and reload).
    """

    fixtures = [
        "models-users-groups-permissions.json",
        "testrpa-complete.json",
    ]

    def test_save_and_reload_round_trip(self):
        tom = TOM.objects.get()
        selected = [
            "tom_pseudo_no_pseudo",
            "tom_pseudo_only_pseudo",
        ]
        tom.tom_pseudonym_selection = selected
        tom.save()
        reloaded = TOM.objects.get(pk=tom.pk)
        self.assertIsInstance(reloaded.tom_pseudonym_selection, MultiSelectValue)
        self.assertEqual(list(reloaded.tom_pseudonym_selection), selected)

    def test_display_method_after_reload(self):
        tom = TOM.objects.get()
        selected = ["tom_pseudo_no_pseudo"]
        tom.tom_pseudonym_selection = selected
        tom.save()
        reloaded = TOM.objects.get(pk=tom.pk)
        labels = {key: str(label) for key, label in TOM.TOM_PSEUDONYMIZATION_CHOICES}
        self.assertEqual(
            reloaded.get_tom_pseudonym_selection_display(),
            ", ".join(labels[key] for key in selected),
        )

    def test_value_to_string_serialization(self):
        from django.core import serializers

        tom = TOM.objects.get()
        selected = ["tom_pseudo_no_pseudo", "tom_pseudo_only_pseudo"]
        tom.tom_pseudonym_selection = selected
        tom.save()
        reloaded = TOM.objects.get(pk=tom.pk)
        data = serializers.serialize("python", [reloaded])
        self.assertEqual(
            data[0]["fields"]["tom_pseudonym_selection"],
            "tom_pseudo_no_pseudo,tom_pseudo_only_pseudo",
        )
