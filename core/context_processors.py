"""
Context processors for API Sentinel.
Makes user project list, active project context, notifications, and profile available across templates.
"""

def global_project_context(request):
    """
    Supplies the user's projects and the currently active project to all templates.
    """
    if not request.user.is_authenticated:
        return {
            'user_projects': [],
            'active_project': None,
            'active_project_id': None,
        }

    # Avoid circular import by importing Project inside function
    from core.models import Project

    projects = Project.objects.filter(owner=request.user).order_by('name')
    active_project_id = request.GET.get('project') or request.session.get('active_project_id')
    active_project = None

    if active_project_id:
        try:
            active_project = projects.get(id=active_project_id)
            request.session['active_project_id'] = str(active_project.id)
        except (Project.DoesNotExist, ValueError):
            request.session.pop('active_project_id', None)
            active_project = None

    return {
        'user_projects': projects,
        'active_project': active_project,
        'active_project_id': active_project.id if active_project else None,
    }


def global_platform_context(request):
    """
    Supplies global notifications, user profile status, and demo mode indicator to all templates.
    """
    if not request.user.is_authenticated:
        return {
            'unread_notifications_count': 0,
            'recent_notifications': [],
            'is_demo_user': False,
        }

    from core.models import Notification

    unread_notifications = Notification.objects.filter(user=request.user, is_read=False)
    unread_count = unread_notifications.count()
    recent_notifications = Notification.objects.filter(user=request.user).order_by('-created_at')[:6]
    is_demo_user = (request.user.username == 'demo_user')

    return {
        'unread_notifications_count': unread_count,
        'recent_notifications': recent_notifications,
        'is_demo_user': is_demo_user,
    }
