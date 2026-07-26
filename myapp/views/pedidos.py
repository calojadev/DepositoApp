from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, Sum
from django.forms import modelformset_factory
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .. import permissions
from ..decorators import rol_required
from ..forms import DetallePedidoForm, PedidoForm
from ..models import Auditoria, DetallePedido, MovimientoStock, Pedido, Producto, StockInventario

ESTADOS_ACTIVOS = ['pendiente', 'en_preparacion', 'completado']
PEDIDOS_POR_PAGINA = 20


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

    paginator = Paginator(qs, PEDIDOS_POR_PAGINA)
    page_obj = paginator.get_page(request.GET.get('page'))

    pedidos_list = []
    for pedido in page_obj.object_list:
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
        'page_obj': page_obj,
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
    if permissions.es_operador_estricto(user):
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
    if nuevo_estado == 'despachado' and not permissions.puede_despachar(user):
        messages.error(request, 'Solo el supervisor puede despachar pedidos.')
        return redirect('pedidos')

    # Validar que todas las líneas estén chequeadas antes de completar (operador)
    if nuevo_estado == 'completado' and permissions.es_operador_estricto(user):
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
    if nuevo_estado == 'despachado' and permissions.puede_despachar(user):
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
        with transaction.atomic():
            for detalle in pedido.detalles.select_related('producto'):
                try:
                    stock = StockInventario.objects.select_for_update().get(producto=detalle.producto)
                except StockInventario.DoesNotExist:
                    continue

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

    # Operador: solo puede chequear en pedidos en_preparacion
    if permissions.es_operador_estricto(user):
        if pedido.estado != 'en_preparacion':
            return JsonResponse({'ok': False, 'error': 'El pedido no está en preparación.'}, status=403)
    # Supervisor: solo puede chequear en pedidos completados
    elif permissions.es_supervisor_estricto(user):
        if pedido.estado != 'completado':
            return JsonResponse({'ok': False, 'error': 'El pedido no está en estado completado.'}, status=403)
    # Admin/is_staff: puede chequear en en_preparacion o completado
    elif permissions.es_admin_efectivo(user):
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

    # Vendedor solo puede editar sus propios pedidos
    if permissions.vendedor_sin_acceso_a_pedido(user, pedido):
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

    if permissions.vendedor_sin_acceso_a_pedido(user, pedido):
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
