from django.shortcuts import render

from ..decorators import rol_required
from ..models import Producto


@rol_required('supervisor', 'admin')
def escanear_codigo(request):
    codigo = request.GET.get('codigo', '').strip()
    producto = Producto.buscar_por_codigo(codigo) if codigo else None
    return render(request, 'myapp/escanear.html', {'producto': producto, 'codigo': codigo})
