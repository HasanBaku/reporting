from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError


# If you already have Department somewhere else, import it and delete this model.
class Department(models.Model):
    name = models.CharField(max_length=120, unique=True)

    def __str__(self):
        return self.name


class DepartmentUser(models.Model):
    """
    Links a Django user to exactly one department.
    Staff can be superadmin OR department user.
    """
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="users")

    def __str__(self):
        return f"{self.user} -> {self.department}"


class ReportingPeriod(models.Model):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    PERIOD_TYPES = [(MONTHLY, "Monthly"), (QUARTERLY, "Quarterly")]

    period_type = models.CharField(max_length=20, choices=PERIOD_TYPES)
    year = models.PositiveIntegerField()
    month = models.PositiveIntegerField(null=True, blank=True)   # 1..12 for monthly
    quarter = models.PositiveIntegerField(null=True, blank=True) # 1..4 for quarterly

    label = models.CharField(max_length=60, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["period_type", "year", "month", "quarter"], name="uniq_reporting_period"),
        ]

    def clean(self):
        if self.period_type == self.MONTHLY:
            if not self.month or self.quarter:
                raise ValidationError("Monthly period must have month set and quarter empty.")
            if not (1 <= self.month <= 12):
                raise ValidationError("Month must be 1..12.")
        if self.period_type == self.QUARTERLY:
            if not self.quarter or self.month:
                raise ValidationError("Quarterly period must have quarter set and month empty.")
            if not (1 <= self.quarter <= 4):
                raise ValidationError("Quarter must be 1..4.")

    def save(self, *args, **kwargs):
        if not self.label:
            if self.period_type == self.MONTHLY:
                self.label = f"{self.year}-{self.month:02d}"
            else:
                self.label = f"Q{self.quarter} {self.year}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.label


class MetricDefinition(models.Model):
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="metric_definitions")
    name = models.CharField(max_length=120)
    unit = models.CharField(max_length=40, blank=True)

    is_required = models.BooleanField(default=False)  # 🔴 mandatory or not
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.department} — {self.name}"



class Report(models.Model):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    STATUSES = [(DRAFT, "Draft"), (SUBMITTED, "Submitted")]

    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="reports")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="reports")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reports_created"
    )
    created_for_department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name="reports_created_for"
    )

    status = models.CharField(max_length=20, choices=STATUSES, default=DRAFT)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["department", "period"], name="uniq_report_per_dept_period"),
        ]
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.department} / {self.period} ({self.status})"


class ReportMetricEntry(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="entries")

    name = models.CharField(max_length=120)
    value = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    unit = models.CharField(max_length=40, blank=True)
    comment = models.CharField(max_length=255, blank=True)

    is_required = models.BooleanField(default=False)  # 🔴 cannot delete
    sort_order = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.name}"
