import io

import qrcode
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render

from ..decorators import rol_required
from ..models import CodigoQR, Producto


@rol_required('supervisor', 'admin')
def escanear_qr(request):
    qr_encontrado = None
    codigo_buscado = ''

    if request.method == 'POST':
        codigo_buscado = request.POST.get('codigo_qr', '').strip()
        if codigo_buscado:
            try:
                qr_encontrado = CodigoQR.objects.select_related(
                    'producto__stock_inventario', 'creado_por'
                ).get(codigo=codigo_buscado, activo=True)
            except CodigoQR.DoesNotExist:
                messages.error(
                    request,
                    f'No se encontró ningún código QR activo con el valor "{codigo_buscado}".',
                )

    context = {
        'qr': qr_encontrado,
        'codigo_buscado': codigo_buscado,
    }
    return render(request, 'myapp/escanear_qr.html', context)


@rol_required('supervisor', 'admin')
def qr_image(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    qr_obj = get_object_or_404(CodigoQR, producto=producto, activo=True)
    img = qrcode.make(qr_obj.codigo)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return HttpResponse(buf.getvalue(), content_type='image/png')
