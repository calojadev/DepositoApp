from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import redirect, render

from ..decorators import rol_required
from ..forms import EntradaLineaFormSet, SalidaLineaFormSet
from ..barcodes import variantes
from ..models import MovimientoStock, Producto, StockInventario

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


def mapa_codigos():
    """Código de barras → id de producto activo, para escanear en los formularios."""
    productos = Producto.objects.filter(activo=True).values_list('pk', 'codigo_barras')
    return {variante: pk for pk, codigo in productos if codigo for variante in variantes(codigo)}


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
    return render(request, 'myapp/entrada_stock.html', {'formset': formset, 'codigos': mapa_codigos()})


@rol_required('supervisor', 'admin')
def salida_manual(request):
    if request.method == 'POST':
        formset = SalidaLineaFormSet(request.POST)
        if formset.is_valid():
            lineas = [form.cleaned_data for form in formset if form.cleaned_data]
            # El mismo producto puede venir en varias líneas: se valida y descuenta el total.
            totales = {}
            for linea in lineas:
                totales[linea['producto']] = totales.get(linea['producto'], 0) + linea['cantidad']

            with transaction.atomic():
                errores = []
                stocks = {}
                for producto, total in totales.items():
                    stock = StockInventario.objects.select_for_update().get(producto=producto)
                    if stock.cantidad_disponible < total:
                        errores.append(
                            f'"{producto.nombre}": stock insuficiente '
                            f'(disponible: {stock.cantidad_disponible}, solicitado: {total}).'
                        )
                    stocks[producto] = stock
                if errores:
                    for err in errores:
                        messages.error(request, err)
                else:
                    for producto, stock in stocks.items():
                        stock.cantidad_disponible -= totales[producto]
                        stock.save()
                    for linea in lineas:
                        MovimientoStock.objects.create(
                            producto=linea['producto'],
                            usuario=request.user,
                            tipo='salida',
                            cantidad=linea['cantidad'],
                            observacion=linea.get('observacion', ''),
                        )
                    messages.success(request, f'Salida manual registrada: {len(lineas)} línea(s) dada(s) de baja.')
                    return redirect('movimientos')
    else:
        formset = SalidaLineaFormSet()
    return render(request, 'myapp/salida_manual.html', {'formset': formset, 'codigos': mapa_codigos()})
