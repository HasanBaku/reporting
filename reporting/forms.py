from django import forms
from datetime import datetime

from .models import Report, ReportMetricEntry


# =========================
# MONTHLY PERIOD SELECT
# =========================
class MonthlyPeriodSelectForm(forms.Form):
    year = forms.ChoiceField(label="Year")
    month = forms.ChoiceField(label="Month")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        current_year = datetime.now().year
        self.fields["year"].choices = [
            (y, y) for y in range(current_year - 3, current_year + 2)
        ]

        self.fields["month"].choices = [
            (1, "January"), (2, "February"), (3, "March"),
            (4, "April"), (5, "May"), (6, "June"),
            (7, "July"), (8, "August"), (9, "September"),
            (10, "October"), (11, "November"), (12, "December"),
        ]


# =========================
# REPORT META FORM
# =========================
class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ["notes"]  # ← ONLY fields user can edit


# =========================
# METRIC FORMSET
# =========================
ReportMetricFormSet = forms.inlineformset_factory(
    Report,
    ReportMetricEntry,
    fields=["name", "value", "unit", "comment", "sort_order"],
    extra=0,
    can_delete=True,   # ✅ MUST BE TRUE
    widgets={
        "sort_order": forms.HiddenInput(),
    },
)
class ReportMetricForm(forms.ModelForm):
    class Meta:
        model = ReportMetricEntry
        fields = ["name", "value", "unit", "comment", "sort_order"]
        widgets = {
            "sort_order": forms.HiddenInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sort_order"].required = False


ReportMetricFormSet = forms.inlineformset_factory(
    Report,
    ReportMetricEntry,
    form=ReportMetricForm,
    extra=0,
    can_delete=True,
)