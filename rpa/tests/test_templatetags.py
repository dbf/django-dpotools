from datetime import date
from types import SimpleNamespace

from django.conf import settings
from django.template.loader import render_to_string
from django.test import TestCase
from django.utils.translation import gettext

from rpa.forms import TimeLimitForErasureForm
from rpa.templatetags.rpa_get_date_intro import rpa_get_date_intro


def _fake_rpa(elements):
    """Build a fake RPA whose ``rpa_names.all()`` yields ``elements``."""
    return SimpleNamespace(rpa_names=SimpleNamespace(all=lambda: elements))


class RpaGetDateIntroTest(TestCase):
    def test_two_elements_with_date_intro(self):
        """Two elements each carrying a date_intro render as the
        concatenated Y-m-d strings (no separator)."""
        el1 = SimpleNamespace(date_intro=date(2022, 11, 16))
        el2 = SimpleNamespace(date_intro=date(2022, 11, 17))
        rpa = _fake_rpa([el1, el2])
        self.assertEqual(rpa_get_date_intro(rpa), "2022-11-162022-11-17")

    def test_none_input(self):
        """A None input yields an empty string (outer AttributeError)."""
        self.assertEqual(rpa_get_date_intro(None), "")

    def test_element_with_date_changed_only(self):
        """An element without date_intro but with date_changed renders
        'YYYY-MM-DD (chgd.)' via the inner fallback."""
        el1 = SimpleNamespace(date_changed=date(2022, 11, 16))
        rpa = _fake_rpa([el1])
        expected = "2022-11-16 (" + gettext("chgd.") + ")"
        self.assertEqual(rpa_get_date_intro(rpa), expected)

    def test_element_without_dates(self):
        """An element with neither date yields an empty string (inner
        except swallows the missing attribute)."""
        el1 = SimpleNamespace()
        rpa = _fake_rpa([el1])
        self.assertEqual(rpa_get_date_intro(rpa), "")

    def test_element_raising_on_date_intro(self):
        """An element whose date_intro property raises yields an empty
        string (outer except Exception)."""

        class _Raising:
            @property
            def date_intro(self):
                raise ValueError("no date available")

        rpa = _fake_rpa([_Raising()])
        self.assertEqual(rpa_get_date_intro(rpa), "")


class DpoCommentFieldTemplateTest(TestCase):
    """Render dpo-comment-field.html against a bound/unbound
    TimeLimitForErasureForm and check the button styling.
    """

    def _render(self, form):
        return render_to_string(
            "dpo-comment-field.html",
            {
                "field": form["tle_dpo_comment"],
                "forloop": {"counter0": 0},
                "settings": settings,
            },
        )

    def test_btn_warning_for_open_comment(self):
        """A bound form with a DPO comment and the comment not closed
        renders the warning button."""
        form = TimeLimitForErasureForm(data={"tle_dpo_comment": "Some DPO comment."})
        html = self._render(form)
        self.assertIn("btn-warning", html)
        self.assertNotIn("btn-light", html)

    def test_btn_light_for_unbound_form(self):
        """An unbound form (no comment value) renders the light button."""
        form = TimeLimitForErasureForm()
        html = self._render(form)
        self.assertIn("btn-light", html)
        self.assertNotIn("btn-warning", html)

    def test_btn_light_for_closed_comment(self):
        """A bound form with a comment but dpo_comment_closed set renders
        the light button."""
        form = TimeLimitForErasureForm(
            data={
                "tle_dpo_comment": "Some DPO comment.",
                "dpo_comment_closed": "on",
            }
        )
        html = self._render(form)
        self.assertIn("btn-light", html)
        self.assertNotIn("btn-warning", html)
