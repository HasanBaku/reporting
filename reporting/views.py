from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db import transaction
from django.utils import timezone
from .models import Report, ReportingPeriod, ReportMetricEntry
from .models import (
    Department,
    ReportingPeriod,
    Report,
    MetricDefinition,
    ReportMetricEntry,
)
from .forms import MonthlyPeriodSelectForm, ReportForm, ReportMetricFormSet

# =========================
# HOME
# =========================
def reporting_home(request):

    reports = Report.objects.select_related("department", "period")

    # 🔍 Filters
    year = request.GET.get("year")
    month = request.GET.get("month")
    department_id = request.GET.get("department")

    if year:
        reports = reports.filter(period__year=year)

    if month:
        reports = reports.filter(period__month=month)

    if department_id and request.user.is_superuser:
        reports = reports.filter(department_id=department_id)

    reports = reports.order_by("-updated_at")[:50]

    # Stats for dashboard
    all_reports = Report.objects.all()
    total_count = all_reports.count()
    submitted_count = all_reports.filter(status=Report.SUBMITTED).count()
    draft_count = all_reports.filter(status=Report.DRAFT).count()

    # Dropdown data
    years = (
        ReportingPeriod.objects
        .values_list("year", flat=True)
        .distinct()
        .order_by("-year")
    )

    months = range(1, 13)
    departments = Department.objects.all()
    current_year = timezone.now().year

    return render(
        request,
        "reporting/home.html",
        {
            "reports": reports,
            "years": years,
            "months": months,
            "departments": departments,
            "current_year": current_year,
            "total_count": total_count,
            "submitted_count": submitted_count,
            "draft_count": draft_count,
        },
    )


# =========================
# SUPERADMIN: SELECT DEPARTMENT
# =========================

def select_department(request):
    if not request.user.is_superuser:
        return redirect("reporting:create_monthly")

    if request.method == "POST":
        dept_id = request.POST.get("department_id")
        if not dept_id:
            messages.error(request, "Please select a department.")
            return redirect("reporting:select_department")
        return redirect("reporting:create_monthly_for_dept", dept_id=dept_id)

    return render(
        request,
        "reporting/select_department.html",
        {"departments": Department.objects.all()},
    )


# =========================
# CREATE / OPEN MONTHLY REPORT
# =========================

@transaction.atomic
def create_monthly_report(request, dept_id=None):
    # Get department: from dept_id (superuser) or from user's DepartmentUser (regular user)
    if dept_id:
        department = get_object_or_404(Department, id=dept_id)
    else:
        # For non-superusers, get department from their DepartmentUser relationship
        try:
            department = request.user.departmentuser.department
        except AttributeError:
            messages.error(request, "You are not associated with any department.")
            return redirect("reporting:reporting_home")

    if request.method == "POST":
        form = MonthlyPeriodSelectForm(request.POST)
        if form.is_valid():
            year = int(form.cleaned_data["year"])
            month = int(form.cleaned_data["month"])

            period, _ = ReportingPeriod.objects.get_or_create(
                period_type=ReportingPeriod.MONTHLY,
                year=year,
                month=month,
                quarter=None,
            )

            # 🔒 HARD LOCK after submission
            existing_submitted = Report.objects.filter(
                department=department,
                period=period,
                status=Report.SUBMITTED,
            ).exists()

            if existing_submitted:
                messages.error(
                    request,
                    "A submitted report already exists for this department and period."
                )
                return redirect("reporting:reporting_home")

            report, created = Report.objects.get_or_create(
                department=department,
                period=period,
                defaults={
                    "created_by": request.user,
                    "created_for_department": department,
                    "status": Report.DRAFT,
                },
            )


            # Prefill metrics if new
            if created:
                defs = (
                    MetricDefinition.objects
                    .filter(department=department, is_active=True)
                    .order_by("sort_order", "name")
                )

                for i, d in enumerate(defs):
                    ReportMetricEntry.objects.create(
                        report=report,
                        name=d.name,
                        unit=d.unit,
                        value=0,
                        sort_order=i,
                        is_required=d.is_required,  # 👈 store requirement per entry
                    )
            return redirect("reporting:edit_report", report_id=report.id)
    else:
        form = MonthlyPeriodSelectForm()

    return render(
        request,
        "reporting/select_month.html",
        {
            "form": form,
            "department": department,
        },
    )


# =========================
# EDIT REPORT
# =========================

@transaction.atomic
def edit_report(request, report_id):
    report = get_object_or_404(
        Report.objects.select_related("department", "period"),
        id=report_id,
    )


    # 🔒 HARD LOCK: submitted reports are immutable
    if report.status == Report.SUBMITTED and request.method == "POST":
        messages.error(
            request,
            "This report has already been submitted and cannot be modified."
        )
        return redirect("reporting:edit_report", report_id=report.id)

    if request.method == "POST":
        report_form = ReportForm(request.POST, instance=report)
        formset = ReportMetricFormSet(
            request.POST,
            instance=report,
            prefix="entries",
        )

        # Pre-fill sort_order BEFORE validation
        for i, form in enumerate(formset.forms):
            if form.instance.pk is None:
                form.instance.sort_order = i

        if report_form.is_valid() and formset.is_valid():
            action = request.POST.get("action", "save")

            # 🔒 Validate mandatory fields before submit
            if action == "submit":
                for form in formset:
                    if not form.cleaned_data:
                        continue

                    if form.instance.is_required:
                        value = form.cleaned_data.get("value")
                        if value in (None, ""):
                            messages.error(
                                request,
                                "All mandatory fields must be filled before submission."
                            )
                            return render(
                                request,
                                "reporting/edit_report.html",
                                {
                                    "report": report,
                                    "report_form": report_form,
                                    "formset": formset,
                                },
                            )

            report_form.save()
            formset.save()

            if action == "submit":
                report.status = Report.SUBMITTED
                report.save(update_fields=["status"])
                try_generate_quarterly_report(
                    department=report.department,
                    year=report.period.year,
                    month=report.period.month,
                    created_by=request.user,
                )
                messages.success(request, "Report submitted successfully.")
            else:
                messages.success(request, "Draft saved successfully.")

            return redirect("reporting:edit_report", report_id=report.id)

    else:
        report_form = ReportForm(instance=report)
        formset = ReportMetricFormSet(
            instance=report,
            prefix="entries",
        )

    return render(
        request,
        "reporting/edit_report.html",
        {
            "report": report,
            "report_form": report_form,
            "formset": formset,
        },
    )



@transaction.atomic
def delete_report(request, report_id):
    report = get_object_or_404(Report, id=report_id)

    if request.method == "POST":
        report.delete()
        messages.success(request, "Report deleted successfully.")
        return redirect("reporting:reporting_home")

    # GET → confirmation page
    return render(
        request,
        "reporting/confirm_delete.html",
        {"report": report},
    )





def reporting_statistics(request):
    if not request.user.is_superuser:
        return render(request, "reporting/forbidden.html", status=403)

    # ✅ 1. Resolve year FIRST
    current_year = timezone.now().year
    try:
        year = int(request.GET.get("year", current_year))
    except (TypeError, ValueError):
        year = current_year
    # ✅ 2. Fetch departments
    departments = Department.objects.all().order_by("name")

    # ✅ 3. Fetch monthly reports
    monthly_reports = (
        Report.objects
        .select_related("department", "period")
        .filter(
            period__period_type=ReportingPeriod.MONTHLY,
            period__year=year,
        )
    )

    # Map: (dept_id, month) → monthly report
    report_map = {
        (r.department_id, int(r.period.month)): r
        for r in monthly_reports
        if r.period.month
    }

    # ✅ 4. Fetch quarterly reports (AFTER year exists)
    quarterly_reports = (
        Report.objects
        .select_related("department", "period")
        .filter(
            period__period_type=ReportingPeriod.QUARTERLY,
            period__year=year,
        )
    )

    quarterly_map = {
        (r.department_id, r.period.quarter): r
        for r in quarterly_reports
    }

    month_names = {
        1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr",
        5: "May", 6: "Jun", 7: "Jul", 8: "Aug",
        9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
    }

    quarters = {
        1: [1, 2, 3],
        2: [4, 5, 6],
        3: [7, 8, 9],
        4: [10, 11, 12],
    }

    stats_rows = []

    for dept in departments:
        months = {}

        for m in range(1, 13):
            r = report_map.get((dept.id, m))
            if not r:
                months[m] = {"state": "missing", "report_id": None}
            elif r.status == Report.SUBMITTED:
                months[m] = {"state": "submitted", "report_id": r.id}
            else:
                months[m] = {"state": "draft", "report_id": r.id}

        q_summary = {}

        for q, q_months in quarters.items():
            submitted = sum(
                1 for m in q_months if months[m]["state"] == "submitted"
            )
            drafts = sum(
                1 for m in q_months if months[m]["state"] == "draft"
            )

            if submitted == 3:
                q_state = "complete"
            elif submitted == 0 and drafts == 0:
                q_state = "empty"
            else:
                q_state = "partial"

            q_report = quarterly_map.get((dept.id, q))

            q_summary[q] = {
                "submitted": submitted,
                "drafts": drafts,
                "missing": 3 - submitted - drafts,
                "label": f"{submitted}/3",
                "state": q_state,
                "report_id": q_report.id if q_report else None,
            }

        stats_rows.append({
            "department": dept,
            "months": months,
            "quarters": q_summary,
        })

    years = list(range(current_year - 3, current_year + 2))

    return render(
        request,
        "reporting/statistics.html",
        {
            "year": year,
            "years": years,
            "rows": stats_rows,
            "month_names": month_names,
            "months_range": range(1, 13),
            "quarters_range": [1, 2, 3, 4],
        },
    )

def get_quarter(month):
    return (month - 1) // 3 + 1


from .models import Report, ReportingPeriod

def try_generate_quarterly_report(*, department, year, month, created_by):
    """
    If all 3 months of a quarter are SUBMITTED,
    generate a quarterly report (once).
    """

    quarter = get_quarter(month)

    q_months = {
        1: [1, 2, 3],
        2: [4, 5, 6],
        3: [7, 8, 9],
        4: [10, 11, 12],
    }[quarter]

    # Fetch all monthly reports for this quarter
    monthly_reports = (
        Report.objects
        .select_related("period")
        .filter(
            department=department,
            period__year=year,
            period__month__in=q_months,
            period__period_type=ReportingPeriod.MONTHLY,
        )
    )

    # Check submission state
    submitted_count = sum(
        1 for r in monthly_reports if r.status == Report.SUBMITTED
    )

    if submitted_count != 3:
        return  # ❌ Quarter not complete yet

    # Ensure quarterly period exists
    q_period, _ = ReportingPeriod.objects.get_or_create(
        period_type=ReportingPeriod.QUARTERLY,
        year=year,
        quarter=quarter,
        month=None,
    )

    # Prevent duplicates (CRITICAL)
    quarterly_report, created = Report.objects.get_or_create(
        department=department,
        period=q_period,
        defaults={
            "status": Report.SUBMITTED,
            "created_for_department": department,
            "created_by": created_by,
        },
    )

    if not created:
        return  # already generated

    # OPTIONAL: aggregate metrics here later
    # e.g. sum monthly metrics into quarterly metrics

    return quarterly_report




def view_quarterly_report(request, report_id):
    report = get_object_or_404(
        Report.objects.select_related("department", "period"),
        id=report_id,
        period__period_type=ReportingPeriod.QUARTERLY,
    )

    quarter = report.period.quarter
    year = report.period.year

    quarter_months = {
        1: [1, 2, 3],
        2: [4, 5, 6],
        3: [7, 8, 9],
        4: [10, 11, 12],
    }[quarter]

    # Fetch submitted monthly reports
    monthly_reports = (
        Report.objects
        .select_related("period")
        .prefetch_related("entries")
        .filter(
            department=report.department,
            period__year=year,
            period__month__in=quarter_months,
            period__period_type=ReportingPeriod.MONTHLY,
            status=Report.SUBMITTED,
        )
        .order_by("period__month")
    )

    # Build metric aggregation
    metrics = {}

    for r in monthly_reports:
        month = r.period.month

        for e in r.entries.all():
            metrics.setdefault(
                e.name,
                {
                    "unit": e.unit,
                    "values": {},
                    "row": [],
                    "total": 0,
                },
            )

            metrics[e.name]["values"][month] = e.value
            metrics[e.name]["total"] += e.value

    # Expand rows in correct month order (NO template logic)
    for metric in metrics.values():
        metric["row"] = [
            metric["values"].get(m) for m in quarter_months
        ]

    return render(
        request,
        "reporting/quarterly_summary.html",
        {
            "report": report,
            "quarter": quarter,
            "year": year,
            "months": quarter_months,
            "metrics": metrics,
        },
    )


def department_statistics(request, department_id):
    # 🔐 permission: superadmin OR department owner
    department = get_object_or_404(Department, id=department_id)

    # year selector
    current_year = timezone.now().year
    try:
        year = int(request.GET.get("year", current_year))
    except (TypeError, ValueError):
        year = current_year

    # ---- FETCH MONTHLY SUBMITTED REPORTS ----
    monthly_reports = (
        Report.objects
        .select_related("period")
        .prefetch_related("entries")
        .filter(
            department=department,
            period__year=year,
            period__period_type=ReportingPeriod.MONTHLY,
            status=Report.SUBMITTED,
        )
    )

    monthly_map = {
        r.period.month: r
        for r in monthly_reports
    }

    # ---- FETCH QUARTERLY REPORTS ----
    quarterly_reports = (
        Report.objects
        .select_related("period")
        .filter(
            department=department,
            period__year=year,
            period__period_type=ReportingPeriod.QUARTERLY,
        )
    )

    quarterly_map = {
        r.period.quarter: r
        for r in quarterly_reports
    }

    # ---- BUILD METRIC-CENTRIC STRUCTURE ----
    metrics = {}

    for report in monthly_reports:
        month = report.period.month
        for entry in report.entries.all():
            metrics.setdefault(
                entry.name,
                {
                    "unit": entry.unit,
                    "months": {},
                    "quarters": {},
                    "annual": 0,
                }
            )

            metrics[entry.name]["months"][month] = entry.value
            metrics[entry.name]["annual"] += entry.value

    quarters = {
        1: [1, 2, 3],
        2: [4, 5, 6],
        3: [7, 8, 9],
        4: [10, 11, 12],
    }

    # ---- QUARTERLY SUMS (ONLY IF QUARTER EXISTS) ----
    for metric, data in metrics.items():
        for q, months in quarters.items():
            if q not in quarterly_map:
                data["quarters"][q] = None
                continue

            q_sum = sum(
                data["months"].get(m, 0)
                for m in months
            )
            data["quarters"][q] = q_sum

    # ---- HALF-YEAR SUMS ----
    for metric, data in metrics.items():
        q1 = data["quarters"].get(1)
        q2 = data["quarters"].get(2)
        q3 = data["quarters"].get(3)
        q4 = data["quarters"].get(4)

        data["H1"] = (
            (q1 or 0) + (q2 or 0)
            if (q1 is not None or q2 is not None)
            else None
        )

        data["H2"] = (
            (q3 or 0) + (q4 or 0)
            if (q3 is not None or q4 is not None)
            else None
        )

    month_names = {
        1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr",
        5: "May", 6: "Jun", 7: "Jul", 8: "Aug",
        9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
    }

    years = list(range(current_year - 3, current_year + 2))

    return render(
        request,
        "reporting/department_statistics.html",
        {
            "department": department,
            "year": year,
            "years": years,
            "metrics": metrics,
            "quarters": quarters,
            "months_range": range(1, 13),
            "month_names": month_names,
        },
    )