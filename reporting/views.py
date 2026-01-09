from django.shortcuts import render
from django.http import HttpResponse

def members(request):
    return render(request, 'reporting/base.html')


def reports(request):
    return render(request, 'reporting/reporting.html')

def report_statistics(request):
    return render(request, 'reporting/report_statistics.html')  

def settings(request):
    return render(request, 'reporting/settings.html')