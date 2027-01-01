"""
URL routes for Platform Analytics, Reports, and API Documentation.
"""

from django.urls import path
from analytics import views

urlpatterns = [
    path('', views.analytics_overview_view, name='analytics'),
    path('reports/run/<int:pk>/csv/', views.export_test_run_csv_view, name='export_test_run_csv'),
    path('reports/run/<int:pk>/pdf/', views.export_test_run_pdf_view, name='export_test_run_pdf'),
    path('docs/api/', views.api_docs_view, name='api_docs'),
]
