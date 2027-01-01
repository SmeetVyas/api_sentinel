"""
URL routes for Endpoints application, Request Builder, and Collection Portability.
"""

from django.urls import path
from endpoints import views

urlpatterns = [
    path('', views.endpoint_list_view, name='endpoint_list'),
    path('new/', views.endpoint_create_view, name='endpoint_create'),
    path('<int:pk>/edit/', views.endpoint_update_view, name='endpoint_update'),
    path('<int:pk>/delete/', views.endpoint_delete_view, name='endpoint_delete'),
    path('<int:pk>/duplicate/', views.endpoint_duplicate_view, name='endpoint_duplicate'),
    path('<int:pk>/test/', views.endpoint_test_direct_view, name='endpoint_test_direct'),

    # Request Builder & API Endpoints
    path('builder/', views.request_builder_view, name='request_builder'),
    path('builder/send/', views.request_builder_send_api, name='request_builder_send_api'),
    path('builder/save/', views.request_builder_save_endpoint_api, name='request_builder_save_endpoint_api'),
    path('builder/history/', views.request_builder_history_api, name='request_builder_history_api'),
    path('builder/history/<int:pk>/', views.request_builder_history_api, name='request_builder_history_detail_api'),

    # Collection Import & Export
    path('collection/export/<int:project_id>/', views.export_collection_view, name='export_collection'),
    path('collection/import/', views.import_collection_view, name='import_collection'),
]
