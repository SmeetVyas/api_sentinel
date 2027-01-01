"""
URL configuration for API Sentinel project.
"""

from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    # Standard Built-in Django Admin Interface
    path('admin/', admin.site.urls),
    
    # Core app handles root dashboard, authentication, user profiles, platform admin, and project management
    path('', include('core.urls')),
    
    # Endpoints & Request Builder
    path('endpoints/', include('endpoints.urls')),
    
    # Testing Engine (Suites, Cases, Assertions, Runs, Regressions)
    path('testing/', include('testing_engine.urls')),
    
    # Scheduled Monitoring
    path('monitoring/', include('monitoring.urls')),
    
    # Analytics, Reporting, and Documentation
    path('analytics/', include('analytics.urls')),
]

handler400 = 'core.views.error_400_view'
handler403 = 'core.views.error_403_view'
handler404 = 'core.views.error_404_view'
handler500 = 'core.views.error_500_view'
