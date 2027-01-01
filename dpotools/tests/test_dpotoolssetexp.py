from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.template import Context, Template
from django.test import TestCase, override_settings

from dpotools.dpotoolssetexp import (
    ExportedSettings,
    SettingsExportError,
    UndefinedSettingError,
    UnexportedSettingError,
    settings_export,
)


@override_settings(
    SETTINGS_EXPORT=["CONTROLLER_NAME", "SUPAUTH_NAME", "DPO_COMM_COL_PRS"],
    CONTROLLER_NAME="P. Monty Software PLC",
    SUPAUTH_NAME="State DP Commissioner",
    DPO_COMM_COL_PRS="#60e080",
)
class SettingsExportTestCase(TestCase):
    """Common fixtures: three exported settings, no custom variable name."""

    def test_default_context_variable_name_is_settings(self):
        """The exported settings are provided under the variable
        'settings' by default.
        """
        context = settings_export(None)
        self.assertEqual(list(context), ["settings"])
        self.assertEqual(
            context["settings"]["CONTROLLER_NAME"], "P. Monty Software PLC"
        )

    def test_all_listed_settings_are_exported(self):
        """Every name in SETTINGS_EXPORT shows up in the context."""
        context = settings_export(None)
        exported = context["settings"]
        self.assertEqual(
            exported,
            {
                "CONTROLLER_NAME": "P. Monty Software PLC",
                "SUPAUTH_NAME": "State DP Commissioner",
                "DPO_COMM_COL_PRS": "#60e080",
            },
        )

    def test_exported_settings_are_dict_subclass(self):
        """The exported mapping is a dict subclass, so dict methods work
        in templates (items(), keys(), ...).
        """
        exported = settings_export(None)["settings"]
        self.assertIsInstance(exported, dict)
        self.assertIsInstance(exported, ExportedSettings)
        self.assertEqual(
            set(exported.keys()),
            {"CONTROLLER_NAME", "SUPAUTH_NAME", "DPO_COMM_COL_PRS"},
        )

    def test_dict_methods_still_accessible_from_template(self):
        """Template access to dict methods (e.g. settings.items) must not
        raise UnexportedSettingError.
        """
        template = Template(
            "{% for key, value in settings.items %}"
            "{{ key }}={{ value }};"
            "{% endfor %}"
        )
        rendered = template.render(Context(settings_export(None)))
        self.assertIn("CONTROLLER_NAME=P. Monty Software PLC", rendered)
        self.assertIn("SUPAUTH_NAME=State DP Commissioner", rendered)

    def test_exported_value_renders_in_template(self):
        """A template can read an exported setting via settings.<KEY>."""
        template = Template("{{ settings.CONTROLLER_NAME }}")
        rendered = template.render(Context(settings_export(None)))
        self.assertEqual(rendered, "P. Monty Software PLC")

    def test_undefined_setting_raises(self):
        """Listing a nonexistent setting in SETTINGS_EXPORT must raise
        UndefinedSettingError.
        """
        self.assertTrue(issubclass(UndefinedSettingError, SettingsExportError))
        self.assertTrue(issubclass(SettingsExportError, ImproperlyConfigured))
        with self.assertRaises(UndefinedSettingError):
            with override_settings(SETTINGS_EXPORT=["DOES_NOT_EXIST"]):
                settings_export(None)

    def test_unexported_setting_access_raises_in_template(self):
        """Accessing a settings key that was not exported must raise
        UnexportedSettingError ('errors should never pass silently').
        """
        template = Template("{{ settings.SECRET_KEY }}")
        with self.assertRaises(UnexportedSettingError):
            template.render(Context(settings_export(None)))

    def test_custom_variable_name_changes_context_key(self):
        """SETTINGS_EXPORT_VARIABLE_NAME renames the context variable."""
        with override_settings(SETTINGS_EXPORT_VARIABLE_NAME="cfg"):
            context = settings_export(None)
            self.assertEqual(list(context), ["cfg"])
            template = Template("{{ cfg.CONTROLLER_NAME }}")
            rendered = template.render(Context(context))
        self.assertEqual(rendered, "P. Monty Software PLC")

    def test_template_render_without_custom_variable_name_is_empty(self):
        """Without the override, a 'cfg' variable is not in the context
        at all and renders as an empty string.
        """
        template = Template("{{ cfg.CONTROLLER_NAME }}")
        rendered = template.render(Context(settings_export(None)))
        self.assertEqual(rendered, "")

    def test_variable_name_is_lazy_module_attribute(self):
        """VARIABLE_NAME must not be resolved at import time; it is
        provided lazily (and defers to SETTINGS_EXPORT_VARIABLE_NAME).
        """
        import importlib

        import dpotools.dpotoolssetexp as module

        reloaded = importlib.reload(module)
        self.assertNotIn("VARIABLE_NAME", reloaded.__dict__)
        with override_settings(SETTINGS_EXPORT_VARIABLE_NAME="cfg"):
            self.assertEqual(reloaded.VARIABLE_NAME, "cfg")
        self.assertEqual(reloaded.VARIABLE_NAME, "settings")

    def test_empty_settings_export_yields_empty_mapping(self):
        """An empty SETTINGS_EXPORT yields an empty mapping."""
        with override_settings(SETTINGS_EXPORT=[]):
            exported = settings_export(None)["settings"]
        self.assertEqual(exported, {})

    def test_unset_settings_export_yields_empty_mapping(self):
        """SETTINGS_EXPORT not defined at all yields an empty mapping."""
        wrapped = settings._wrapped
        memoized_export = settings.__dict__.pop("SETTINGS_EXPORT", None)
        had_export = hasattr(wrapped, "SETTINGS_EXPORT")
        saved_export = getattr(wrapped, "SETTINGS_EXPORT", None)
        if had_export:
            delattr(wrapped, "SETTINGS_EXPORT")
        try:
            exported = settings_export(None)["settings"]
            self.assertEqual(exported, {})
        finally:
            if had_export:
                setattr(wrapped, "SETTINGS_EXPORT", saved_export)
            if memoized_export is not None:
                settings.__dict__["SETTINGS_EXPORT"] = memoized_export


class SettingsExportIntegrationTest(TestCase):
    """End-to-end: the context processor works through the template
    engine as configured in dpotools/settings.py.
    """

    def test_context_processor_registered_and_working(self):
        """The configured TEMPLATES context processors contain the new
        processor and no longer the third-party one.
        """
        processors = []
        for engine in settings.TEMPLATES:
            processors.extend(engine.get("OPTIONS", {}).get("context_processors", []))
        self.assertIn("dpotools.dpotoolssetexp.settings_export", processors)
        self.assertNotIn("django_settings_export.settings_export", processors)

    def test_real_setting_exported_via_template_engine(self):
        """Rendering a template through the engine exposes the real
        SETTINGS_EXPORT values (e.g. CONTROLLER_NAME from
        local_settings_fake).
        """
        from django.template import Engine
        from django.template.context import make_context
        from django.test import RequestFactory

        request = RequestFactory().get("/")
        engine = Engine.get_default()
        template = engine.from_string(
            "{{ settings.CONTROLLER_NAME }}|{{ settings.DPO_WEB }}"
        )
        context = make_context({}, request=request)
        rendered = template.render(context)
        self.assertEqual(
            rendered,
            "{}|{}".format(settings.CONTROLLER_NAME, settings.DPO_WEB),
        )

    def test_unexported_real_setting_fails_loudly_via_engine(self):
        """A real, non-exported setting must not be renderable."""
        from django.template import Engine
        from django.template.context import make_context
        from django.test import RequestFactory

        request = RequestFactory().get("/")
        engine = Engine.get_default()
        template = engine.from_string("{{ settings.SECRET_KEY }}")
        context = make_context({}, request=request)
        with self.assertRaises(UnexportedSettingError):
            template.render(context)
