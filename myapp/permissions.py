def obtener_rol(user):
    """Devuelve el rol del usuario, o 'operador' si no tiene uno asignado."""
    return getattr(user, 'rol', 'operador')


def es_operador_estricto(user):
    """True si el usuario es operador sin privilegios de staff."""
    return obtener_rol(user) == 'operador' and not user.is_staff


def es_supervisor_estricto(user):
    """True si el usuario es supervisor sin privilegios de staff."""
    return obtener_rol(user) == 'supervisor' and not user.is_staff


def es_vendedor_estricto(user):
    """True si el usuario es vendedor sin privilegios de staff."""
    return obtener_rol(user) == 'vendedor' and not user.is_staff


def es_admin_efectivo(user):
    """True si el usuario tiene privilegios de administrador (rol admin o is_staff)."""
    return user.is_staff or obtener_rol(user) == 'admin'


def puede_despachar(user):
    """True si el usuario puede despachar pedidos (supervisor, admin o staff)."""
    return user.is_staff or obtener_rol(user) in ('supervisor', 'admin')


def vendedor_sin_acceso_a_pedido(user, pedido):
    """True si el usuario es vendedor (no staff) y el pedido no le pertenece."""
    return es_vendedor_estricto(user) and pedido.usuario != user
