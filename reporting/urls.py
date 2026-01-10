from django.urls import path
from . import views

app_name = "reporting"

urlpatterns = [
    path("", views.reporting_home, name="reporting_home"),

    # monthly flow
    path("monthly/", views.create_monthly_report, name="create_monthly"),
    path("monthly/<int:dept_id>/", views.create_monthly_report, name="create_monthly_for_dept"),

    # superadmin department selection
    path("select-department/", views.select_department, name="select_department"),

    path("report/<int:report_id>/", views.edit_report, name="edit_report"),
    path(
    "report/<int:report_id>/delete/",
    views.delete_report,
    name="delete_report",
    ),
        path(
        "statistics/",
        views.reporting_statistics,
        name="reporting_statistics",
    ),
    path(
    "quarterly/<int:report_id>/",
    views.view_quarterly_report,
    name="view_quarterly_report",
    ),
    path(
        "statistics/department/<int:department_id>/",
        views.department_statistics,
        name="department_statistics",
    ),
]
