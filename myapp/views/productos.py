from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render

from ..decorators import rol_required
from ..forms import ProductoForm
from ..models import Auditoria, CodigoQR, MovimientoStock, Producto, StockInventario

PEDIDOS_POR_PAGINA = 20


@rol_required('supervisor', 'admin')
def productos(request):
    productos_qs = Producto.objects.select_related('stock_inventario').order_by('nombre')
    paginator = Paginator(productos_qs, PEDIDOS_POR_PAGINA)
    page_obj = paginator.get_page(request.GET.get('page'))
    context = {
        'productos': page_obj,
        'page_obj': page_obj,
        'total_productos': productos_qs.count(),
        'stock_bajo': productos_qs.filter(
            stock_inventario__cantidad_disponible__lte=F('stock_minimo')
        ).count(),
        'sin_stock': productos_qs.filter(stock_inventario__cantidad_disponible=0).count(),
    }
    return render(request, 'myapp/productos.html', context)


@rol_required('supervisor', 'admin')
def nuevo_producto(request):
    if request.method == 'POST':
        form = ProductoForm(request.POST)
        if form.is_valid():
            producto = form.save(commit=False)
            if not producto.sku:
                producto.save()
                producto.sku = f'SKU-{producto.pk:04d}'
            producto.save()
            StockInventario.objects.create(
                producto=producto,
                cantidad_disponible=form.cleaned_data.get('stock_inicial') or 0,
                ubicacion=form.cleaned_data.get('ubicacion', ''),
            )
            stock_inicial = form.cleaned_data.get('stock_inicial') or 0
            if stock_inicial > 0:
                MovimientoStock.objects.create(
                    producto=producto,
                    usuario=request.user,
                    tipo='entrada',
                    cantidad=stock_inicial,
                    observacion='Stock inicial al crear el producto',
                )
            qr_obj = CodigoQR.objects.create(
                producto=producto,
                codigo=producto.sku,
                creado_por=request.user,
            )
            Auditoria.objects.create(
                usuario=request.user,
                accion='CREACION_QR',
                descripcion=f'QR generado para "{producto.nombre}" (código: {qr_obj.codigo})',
            )
            messages.success(request, f'Producto "{producto.nombre}" creado exitosamente.')
            return redirect('productos')
    else:
        form = ProductoForm()
    return render(request, 'myapp/producto_form.html', {'form': form, 'editar': False})


@rol_required('supervisor', 'admin')
def editar_producto(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    stock = producto.stock_inventario
    if request.method == 'POST':
        form = ProductoForm(request.POST, instance=producto)
        if form.is_valid():
            form.save()
            stock.ubicacion = form.cleaned_data.get('ubicacion', '')
            stock.save()
            messages.success(request, f'Producto "{producto.nombre}" actualizado correctamente.')
            return redirect('productos')
    else:
        form = ProductoForm(instance=producto, initial={'ubicacion': stock.ubicacion})
    return render(request, 'myapp/producto_form.html', {
        'form': form,
        'producto': producto,
        'editar': True,
        'stock': stock,
    })


@rol_required('admin')
def eliminar_producto(request, pk):
    if request.method != 'POST':
        return redirect('productos')
    producto = get_object_or_404(Producto, pk=pk)
    nombre = producto.nombre
    try:
        producto.delete()
        messages.success(request, f'Producto "{nombre}" eliminado correctamente.')
    except Exception:
        producto.activo = False
        producto.save()
        messages.warning(
            request,
            f'"{nombre}" no pudo eliminarse porque tiene movimientos o pedidos registrados. '
            f'Fue marcado como inactivo en su lugar.',
        )
    return redirect('productos')


@rol_required('supervisor', 'admin')
def toggle_activo_producto(request, pk):
    if request.method != 'POST':
        return redirect('productos')
    producto = get_object_or_404(Producto, pk=pk)
    producto.activo = not producto.activo
    producto.save()
    estado = 'activado' if producto.activo else 'desactivado'
    messages.success(request, f'Producto "{producto.nombre}" {estado} correctamente.')
    return redirect('productos')
