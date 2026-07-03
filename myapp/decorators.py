from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required


def rol_required(*roles):
    """Restringe el acceso a usuarios cuyo rol coincida con alguno de los indicados.
    Los usuarios con is_staff=True siempre tienen acceso."""
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):
            user = request.user
            if user.is_staff:
                return view_func(request, *args, **kwargs)
            if hasattr(user, 'rol') and user.rol in roles:
                return view_func(request, *args, **kwargs)
            messages.error(request, 'No tienes permiso para acceder a esta sección.')
            return redirect('dashboard')
        return wrapper
    return decorator
