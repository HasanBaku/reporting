from django.contrib import admin
from .models import (
    Department, DepartmentUser, ReportingPeriod,
    MetricDefinition, Report, ReportMetricEntry
)

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    search_fields = ("name",)

@admin.register(DepartmentUser)
class DepartmentUserAdmin(admin.ModelAdmin):
    list_display = ("user", "department")
    search_fields = ("user__username", "user__email", "department__name")
    list_filter = ("department",)

@admin.register(ReportingPeriod)
class ReportingPeriodAdmin(admin.ModelAdmin):
    list_display = ("label", "period_type", "year", "month", "quarter")
    list_filter = ("period_type", "year")

@admin.register(MetricDefinition)
class MetricDefinitionAdmin(admin.ModelAdmin):
    list_display = ("department", "name", "unit", "is_active", "sort_order")
    list_filter = ("department", "is_active")
    search_fields = ("name",)

class ReportMetricInline(admin.TabularInline):
    model = ReportMetricEntry
    extra = 0

@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("department", "period", "status", "created_by", "updated_at")
    list_filter = ("status", "department", "period__period_type", "period__year")
    search_fields = ("department__name", "created_by__username", "period__label")
    inlines = [ReportMetricInline]
