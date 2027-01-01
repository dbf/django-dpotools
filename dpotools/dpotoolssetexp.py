"""
dpotoolssetexp.py - export selected Django settings to templates.
* The template context processor ``dpotools.dpotoolssetexp.settings_export``
  adds every setting listed in ``settings.SETTINGS_EXPORT`` to the
  template context.
* The context variable defaults to ``settings`` and can be renamed via
  ``settings.SETTINGS_EXPORT_VARIABLE_NAME``.
* Errors never pass silently: listing a setting that does not exist
  raises UndefinedSettingError; accessing a setting that was not
  exported from a template raises UnexportedSettingError.  Both derive
  from SettingsExportError, which derives from ImproperlyConfigured.
"""

from django.conf import settings as django_settings
from django.core.exceptions import ImproperlyConfigured

__all__ = [
    "settings_export",
    "SettingsExportError",
    "UndefinedSettingError",
    "UnexportedSettingError",
    "ExportedSettings",
]

#: Django setting that holds the list of setting names to export.
SETTINGS_EXPORT_NAME = "SETTINGS_EXPORT"

#: Django setting that holds the template context variable name.
EXPORT_VARIABLE_NAME_SETTING = "SETTINGS_EXPORT_VARIABLE_NAME"

#: Context variable name used when EXPORT_VARIABLE_NAME_SETTING is unset.
DEFAULT_VARIABLE_NAME = "settings"


class SettingsExportError(ImproperlyConfigured):
    """Base class for all settings-export configuration errors."""


class UndefinedSettingError(SettingsExportError):
    """A name listed in SETTINGS_EXPORT does not exist on the settings."""


class UnexportedSettingError(SettingsExportError):
    """A template accessed a settings key that was not exported."""


class ExportedSettings(dict):
    """Mapping of the exported settings that fails loudly on unknown keys."""

    def __getitem__(self, key):
        try:
            return dict.__getitem__(self, key)
        except KeyError:
            if hasattr(self, key):
                raise
            raise UnexportedSettingError(
                'The "{key}" setting key is not accessible from '
                'templates: add "{key}" to `settings.SETTINGS_EXPORT` '
                "to export it.".format(key=key)
            )


def __getattr__(name):
    """Lazily expose ``VARIABLE_NAME`` for API parity with the original."""
    if name == "VARIABLE_NAME":
        return _export_variable_name()
    raise AttributeError("module {!r} has no attribute {!r}".format(__name__, name))


def _export_variable_name():
    """Return the name of the template context variable to use."""
    return getattr(django_settings, EXPORT_VARIABLE_NAME_SETTING, DEFAULT_VARIABLE_NAME)


def _collect_exported_settings():
    """Build the exported settings mapping from SETTINGS_EXPORT."""
    exported = ExportedSettings()
    for name in getattr(django_settings, SETTINGS_EXPORT_NAME, []):
        try:
            value = getattr(django_settings, name)
        except AttributeError:
            raise UndefinedSettingError(
                '"settings.{name}" is listed in settings.SETTINGS_EXPORT '
                "but no such setting exists.".format(name=name)
            )
        exported[name] = value
    return exported


def settings_export(request):
    """Template context processor; exports SETTINGS_EXPORT to templates."""
    return {_export_variable_name(): _collect_exported_settings()}
