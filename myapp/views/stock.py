from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import redirect, render

from ..decorators import rol_required
from ..forms import EntradaLineaFormSet, SalidaLineaFormSet
from ..models import MovimientoStock, StockInventario

PEDIDOS_POR_PAGINA = 20


@rol_required('supervisor', 'admin')
def movimientos(request):
    movimientos_qs = MovimientoStock.objects.select_related(
        'producto', 'usuario'
    ).order_by('-fecha_movimiento')
    paginator = Paginator(movimientos_qs, PEDIDOS_POR_PAGINA)
    page_obj = paginator.get_page(request.GET.get('page'))
    context = {'movimientos': page_obj, 'page_obj': page_obj}
    return render(request, 'myapp/movimientos.html', context)


@rol_required('supervisor', 'admin')
def entrada_stock(request):
    if request.method == 'POST':
        formset = EntradaLineaFormSet(request.POST)
        if formset.is_valid():
            registros = 0
            with transaction.atomic():
                for form in formset:
                    if not form.cleaned_data:
                        continue
                    producto = form.cleaned_data['producto']
                    cantidad = form.cleaned_data['cantidad']
                    observacion = form.cleaned_data.get('observacion', '')
                    stock = StockInventario.objects.select_for_update().get(producto=producto)
                    stock.cantidad_disponible += cantidad
                    stock.save()
                    MovimientoStock.objects.create(
                        producto=producto,
                        usuario=request.user,
                        tipo='entrada',
                        cantidad=cantidad,
                        observacion=observacion,
                    )
                    registros += 1
            if registros:
                messages.success(request, f'Entrada de stock registrada: {registros} producto(s) actualizado(s).')
            return redirect('movimientos')
    else:
        formset = EntradaLineaFormSet()
    return render(request, 'myapp/entrada_stock.html', {'formset': formset})


@rol_required('supervisor', 'admin')
def salida_manual(request):
    if request.method == 'POST':
        formset = SalidaLineaFormSet(request.POST)
        if formset.is_valid():
            with transaction.atomic():
                errores = []
                lineas = []
                for form in formset:
                    if not form.cleaned_data:
                        continue
                    producto = form.cleaned_data['producto']
                    cantidad = form.cleaned_data['cantidad']
                    observacion = form.cleaned_data.get('observacion', '')
                    stock = StockInventario.objects.select_for_update().get(producto=producto)
                    if stock.cantidad_disponible < cantidad:
                        errores.append(
                            f'"{producto.nombre}": stock insuficiente '
                            f'(disponible: {stock.cantidad_disponible}, solicitado: {cantidad}).'
                        )
                    else:
                        lineas.append((producto, cantidad, observacion, stock))
                if errores:
                    for err in errores:
                        messages.error(request, err)
                else:
                    for producto, cantidad, observacion, stock in lineas:
                        stock.cantidad_disponible -= cantidad
                        stock.save()
                        MovimientoStock.objects.create(
                            producto=producto,
                            usuario=request.user,
                            tipo='salida',
                            cantidad=cantidad,
                            observacion=observacion,
                        )
                    messages.success(request, f'Salida manual registrada: {len(lineas)} producto(s) dado(s) de baja.')
                    return redirect('movimientos')
    else:
        formset = SalidaLineaFormSet()
    return render(request, 'myapp/salida_manual.html', {'formset': formset})
