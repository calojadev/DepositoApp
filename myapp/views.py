import io

import qrcode
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.db.models import Sum, F
from django.forms import modelformset_factory
from django.http import JsonResponse, HttpResponse

from .decorators import rol_required
from .forms import PedidoForm, DetallePedidoForm, ProductoForm, EntradaLineaFormSet, SalidaLineaFormSet
from .models import (
    Producto, Pedido, DetallePedido,
    StockInventario, MovimientoStock, CodigoQR, Auditoria,
)

ESTADOS_ACTIVOS = ['pendiente', 'en_preparacion', 'completado']


@rol_required('admin', 'vendedor', 'supervisor', 'operador')
def dashboard(request):
    user = request.user
    rol = getattr(user, 'rol', 'operador')

    if rol == 'vendedor' and not user.is_staff:
        qs_base = Pedido.objects.filter(usuario=user)
    else:
        qs_base = Pedido.objects.all()

    context = {
        'total_pedidos': qs_base.count(),
        'pedidos_pendientes': qs_base.filter(estado='pendiente').count(),
        'pedidos_en_preparacion': qs_base.filter(estado='en_preparacion').count(),
        'pedidos_completados': qs_base.filter(estado='completado').count(),
        'pedidos_recientes': qs_base.select_related('usuario').order_by('-fecha_pedido')[:5],
        'productos_stock_bajo': Producto.objects.filter(
            stock_inventario__cantidad_disponible__lte=F('stock_minimo')
        ).select_related('stock_inventario').order_by('stock_inventario__cantidad_disponible'),
    }
    return render(request, 'myapp/dashboard.html', context)


@rol_required('supervisor', 'admin')
def productos(request):
    productos_qs = Producto.objects.select_related('stock_inventario').order_by('nombre')
    context = {
        'productos': productos_qs,
        'total_productos': productos_qs.count(),
        'stock_bajo': productos_qs.filter(
            stock_inventario__cantidad_disponible__lte=F('stock_minimo')
        ).count(),
        'sin_stock': productos_qs.filter(stock_inventario__cantidad_disponible=0).count(),
    }
    return render(request, 'myapp/productos.html', context)


@rol_required('admin', 'vendedor', 'supervisor', 'operador')
def pedidos(request):
    user = request.user
    rol = getattr(user, 'rol', 'operador')
    estado_filtro = request.GET.get('estado', '')

    qs = Pedido.objects.select_related('usuario').order_by('fecha_pedido')

    if rol == 'vendedor' and not user.is_staff:
        qs = qs.filter(usuario=user)

    if estado_filtro:
        qs = qs.filter(estado=estado_filtro)
    else:
        qs = qs.filter(estado__in=ESTADOS_ACTIVOS)

    pedidos_list = []
    for pedido in qs:
        total_unidades = pedido.detalles.aggregate(
            total=Sum('cantidad_solicitada')
        )['total'] or 0
        pedidos_list.append({'pedido': pedido, 'total_unidades': total_unidades})

    if rol == 'vendedor' and not user.is_staff:
        qs_count = Pedido.objects.filter(usuario=user)
    else:
        qs_count = Pedido.objects.all()

    context = {
        'pedidos_list': pedidos_list,
        'estado_filtro': estado_filtro,
        'estados': Pedido.ESTADOS,
        'prioridades': Pedido.PRIORIDADES,
        'total_pedidos': qs_count.filter(estado__in=ESTADOS_ACTIVOS).count(),
        'pedidos_pendientes': qs_count.filter(estado='pendiente').count(),
        'pedidos_en_preparacion': qs_count.filter(estado='en_preparacion').count(),
        'pedidos_completados': qs_count.filter(estado='completado').count(),
    }
    return render(request, 'myapp/pedidos.html', context)


@rol_required('supervisor', 'operador', 'admin')
def cambiar_estado(request, pk):
    if request.method != 'POST':
        return redirect('pedidos')

    pedido = get_object_or_404(Pedido, pk=pk)
    nuevo_estado = request.POST.get('estado', '')
    estados_validos = dict(Pedido.ESTADOS)
    user = request.user
    rol = getattr(user, 'rol', 'operador')

    if nuevo_estado not in estados_validos:
        messages.error(request, 'Estado no válido.')
        return redirect('pedidos')

    if pedido.estado in ('despachado', 'cancelado'):
        messages.warning(
            request,
            f'El pedido #{pedido.id} ya está {pedido.get_estado_display()} y no puede modificarse.',
        )
        return redirect('pedidos')

    # Operador: solo pendiente → en_preparacion o en_preparacion → completado
    if rol == 'operador' and not user.is_staff:
        transiciones_ok = {
            'pendiente': 'en_preparacion',
            'en_preparacion': 'completado',
        }
        if nuevo_estado != transiciones_ok.get(pedido.estado):
            messages.error(
                request,
                'Como operador solo puedes iniciar preparación (Pendiente → En Preparación) '
                'o marcar como completado (En Preparación → Completado).',
            )
            return redirect('pedidos')

    # Solo supervisor (o admin) puede despachar
    if nuevo_estado == 'despachado' and rol not in ('supervisor', 'admin') and not user.is_staff:
        messages.error(request, 'Solo el supervisor puede despachar pedidos.')
        return redirect('pedidos')

    # Validar que todas las líneas estén chequeadas antes de completar (operador)
    if nuevo_estado == 'completado' and rol == 'operador' and not user.is_staff:
        sin_check = pedido.detalles.exclude(estado_linea='completado').exists()
        if sin_check:
            messages.error(
                request,
                'Debes verificar todos los productos antes de marcar el pedido como completado.',
            )
            return redirect('detalle_pedido', pk=pk)
        # Resetear estado_linea para que el supervisor re-verifique
        pedido.detalles.all().update(estado_linea='pendiente')

    # Validar que todas las líneas estén chequeadas antes de despachar (supervisor/admin)
    if nuevo_estado == 'despachado' and (rol in ('supervisor', 'admin') or user.is_staff):
        sin_check = pedido.detalles.exclude(estado_linea='completado').exists()
        if sin_check:
            messages.error(
                request,
                'Debes verificar todos los productos antes de despachar el pedido.',
            )
            return redirect('detalle_pedido', pk=pk)

    estado_anterior = pedido.get_estado_display()
    pedido.estado = nuevo_estado
    pedido.save()

    Auditoria.objects.create(
        usuario=request.user,
        accion='CAMBIO_ESTADO',
        descripcion=f'Pedido #{pedido.id}: {estado_anterior} → {pedido.get_estado_display()}',
    )

    if nuevo_estado == 'despachado':
        for detalle in pedido.detalles.select_related('producto__stock_inventario'):
            try:
                stock = detalle.producto.stock_inventario
                cantidad_anterior = stock.cantidad_disponible
                descontado = min(detalle.cantidad_solicitada, stock.cantidad_disponible)
                stock.cantidad_disponible = max(0, stock.cantidad_disponible - detalle.cantidad_solicitada)
                stock.save()

                detalle.cantidad_despachada = descontado
                detalle.estado_linea = 'despachado' if descontado >= detalle.cantidad_solicitada else 'parcial'
                detalle.save()

                MovimientoStock.objects.create(
                    producto=detalle.producto,
                    usuario=request.user,
                    tipo='salida',
                    cantidad=descontado,
                    observacion=f'Despacho por Pedido #{pedido.id}',
                )
                Auditoria.objects.create(
                    usuario=request.user,
                    accion='DESCUENTO_STOCK',
                    descripcion=(
                        f'Producto "{detalle.producto.nombre}" (Pedido #{pedido.id}): '
                        f'{cantidad_anterior} → {stock.cantidad_disponible} (−{descontado})'
                    ),
                )
            except StockInventario.DoesNotExist:
                pass

        messages.success(request, f'Pedido #{pedido.id} despachado. Stock actualizado.')
    else:
        messages.success(request, f'Pedido #{pedido.id} cambiado a {pedido.get_estado_display()}.')

    return redirect('pedidos')


@rol_required('operador', 'supervisor', 'admin')
def toggle_linea_completado(request, pk, detalle_pk):
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Método no permitido'}, status=405)

    pedido = get_object_or_404(Pedido, pk=pk)
    detalle = get_object_or_404(DetallePedido, pk=detalle_pk, pedido=pedido)
    user = request.user
    rol = getattr(user, 'rol', 'operador')

    # Operador: solo puede chequear en pedidos en_preparacion
    if rol == 'operador' and not user.is_staff:
        if pedido.estado != 'en_preparacion':
            return JsonResponse({'ok': False, 'error': 'El pedido no está en preparación.'}, status=403)
    # Supervisor: solo puede chequear en pedidos completados
    elif rol == 'supervisor' and not user.is_staff:
        if pedido.estado != 'completado':
            return JsonResponse({'ok': False, 'error': 'El pedido no está en estado completado.'}, status=403)
    # Admin/is_staff: puede chequear en en_preparacion o completado
    elif user.is_staff or rol == 'admin':
        if pedido.estado not in ('en_preparacion', 'completado'):
            return JsonResponse({'ok': False, 'error': 'No se puede modificar el estado de este pedido.'}, status=403)

    # Toggle estado_linea
    if detalle.estado_linea == 'completado':
        detalle.estado_linea = 'pendiente'
    else:
        detalle.estado_linea = 'completado'
    detalle.save()

    todas_completadas = not pedido.detalles.exclude(estado_linea='completado').exists()

    return JsonResponse({
        'ok': True,
        'nuevo_estado': detalle.estado_linea,
        'todas_completadas': todas_completadas,
    })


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


@rol_required('vendedor', 'admin')
def crear_pedido(request):
    DetallePedidoFormSet = modelformset_factory(
        DetallePedido,
        form=DetallePedidoForm,
        extra=1,
        min_num=1,
        validate_min=True,
        can_delete=False,
    )

    if request.method == 'POST':
        form = PedidoForm(request.POST)
        formset = DetallePedidoFormSet(request.POST, queryset=DetallePedido.objects.none())
        if form.is_valid() and formset.is_valid():
            pedido = form.save(commit=False)
            pedido.usuario = request.user
            pedido.estado = 'pendiente'
            pedido.save()
            for detalle_form in formset:
                if detalle_form.cleaned_data and not detalle_form.cleaned_data.get('DELETE', False):
                    detalle = detalle_form.save(commit=False)
                    detalle.pedido = pedido
                    detalle.save()
            messages.success(request, f'Pedido #{pedido.id} creado exitosamente.')
            return redirect('pedidos')
    else:
        form = PedidoForm()
        formset = DetallePedidoFormSet(queryset=DetallePedido.objects.none())

    context = {
        'form': form,
        'formset': formset,
    }
    return render(request, 'myapp/crear_pedido.html', context)


@rol_required('vendedor', 'supervisor', 'admin')
def editar_pedido(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    user = request.user
    rol = getattr(user, 'rol', 'operador')

    # Vendedor solo puede editar sus propios pedidos
    if rol == 'vendedor' and not user.is_staff and pedido.usuario != user:
        messages.error(request, 'No tienes permiso para editar este pedido.')
        return redirect('pedidos')

    # No se puede editar un pedido ya despachado o cancelado
    if pedido.estado in ('despachado', 'cancelado'):
        messages.warning(
            request,
            f'El pedido #{pedido.id} ya está {pedido.get_estado_display()} y no puede editarse.',
        )
        return redirect('detalle_pedido', pk=pk)

    DetallePedidoFormSet = modelformset_factory(
        DetallePedido,
        form=DetallePedidoForm,
        extra=1,
        min_num=1,
        validate_min=True,
        can_delete=True,
    )

    if request.method == 'POST':
        form = PedidoForm(request.POST, instance=pedido)
        formset = DetallePedidoFormSet(
            request.POST,
            queryset=DetallePedido.objects.filter(pedido=pedido),
        )
        if form.is_valid() and formset.is_valid():
            pedido = form.save(commit=False)
            pedido.estado = 'pendiente'
            pedido.save()
            # Resetear todas las líneas
            pedido.detalles.all().update(estado_linea='pendiente', cantidad_despachada=0)
            for detalle_form in formset:
                if not detalle_form.cleaned_data:
                    continue
                if detalle_form.cleaned_data.get('DELETE', False):
                    if detalle_form.instance.pk:
                        detalle_form.instance.delete()
                elif detalle_form.cleaned_data.get('producto'):
                    detalle = detalle_form.save(commit=False)
                    detalle.pedido = pedido
                    detalle.estado_linea = 'pendiente'
                    detalle.cantidad_despachada = 0
                    detalle.save()
            Auditoria.objects.create(
                usuario=user,
                accion='CAMBIO_ESTADO',
                descripcion=f'Pedido #{pedido.id} editado y vuelto a estado Pendiente.',
            )
            messages.success(request, f'Pedido #{pedido.id} actualizado. Volvió a estado Pendiente.')
            return redirect('detalle_pedido', pk=pedido.pk)
    else:
        form = PedidoForm(instance=pedido)
        formset = DetallePedidoFormSet(
            queryset=DetallePedido.objects.filter(pedido=pedido),
        )

    context = {
        'form': form,
        'formset': formset,
        'pedido': pedido,
    }
    return render(request, 'myapp/editar_pedido.html', context)


@rol_required('admin', 'vendedor', 'supervisor', 'operador')
def detalle_pedido(request, pk):
    pedido = get_object_or_404(Pedido.objects.select_related('usuario'), pk=pk)
    user = request.user
    rol = getattr(user, 'rol', 'operador')

    if rol == 'vendedor' and not user.is_staff and pedido.usuario != user:
        messages.error(request, 'No tienes permiso para ver este pedido.')
        return redirect('pedidos')

    detalles = pedido.detalles.select_related('producto__stock_inventario')
    todas_completadas = detalles.exists() and not detalles.exclude(estado_linea='completado').exists()

    context = {
        'pedido': pedido,
        'detalles': detalles,
        'estados': Pedido.ESTADOS,
        'todas_completadas': todas_completadas,
    }
    return render(request, 'myapp/detalle_pedido.html', context)


@rol_required('supervisor', 'admin')
def movimientos(request):
    movimientos_qs = MovimientoStock.objects.select_related(
        'producto', 'usuario'
    ).order_by('-fecha_movimiento')[:100]
    context = {'movimientos': movimientos_qs}
    return render(request, 'myapp/movimientos.html', context)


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


@rol_required('supervisor', 'admin')
def entrada_stock(request):
    if request.method == 'POST':
        formset = EntradaLineaFormSet(request.POST)
        if formset.is_valid():
            registros = 0
            for form in formset:
                if not form.cleaned_data:
                    continue
                producto = form.cleaned_data['producto']
                cantidad = form.cleaned_data['cantidad']
                observacion = form.cleaned_data.get('observacion', '')
                stock = producto.stock_inventario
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
            errores = []
            lineas = []
            for form in formset:
                if not form.cleaned_data:
                    continue
                producto = form.cleaned_data['producto']
                cantidad = form.cleaned_data['cantidad']
                observacion = form.cleaned_data.get('observacion', '')
                stock = producto.stock_inventario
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
