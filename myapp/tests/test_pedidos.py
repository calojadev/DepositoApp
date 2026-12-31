from django.urls import reverse

from myapp.models import Pedido

from .base import RolesTestCase


class CambiarEstadoOperadorTests(RolesTestCase):
    def setUp(self):
        super().setUp()
        self.producto, self.stock = self.crear_producto(stock=20)

    def test_operador_pendiente_a_en_preparacion(self):
        pedido = self.crear_pedido(estado='pendiente', detalles=[(self.producto, 5, 'pendiente')])
        self.client.force_login(self.operador)
        resp = self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'en_preparacion'})
        pedido.refresh_from_db()
        self.assertRedirects(resp, reverse('pedidos'))
        self.assertEqual(pedido.estado, 'en_preparacion')

    def test_operador_en_preparacion_a_completado_con_lineas_verificadas(self):
        pedido = self.crear_pedido(estado='en_preparacion', detalles=[(self.producto, 5, 'completado')])
        self.client.force_login(self.operador)
        self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'completado'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'completado')
        # Las lineas se resetean a pendiente para que el supervisor las re-verifique.
        self.assertFalse(pedido.detalles.exclude(estado_linea='pendiente').exists())

    def test_operador_no_puede_completar_sin_verificar_todas_las_lineas(self):
        pedido = self.crear_pedido(
            estado='en_preparacion',
            detalles=[(self.producto, 5, 'completado')],
        )
        # Segunda linea sin verificar.
        producto2, _ = self.crear_producto(nombre='Producto 2', stock=10)
        pedido.detalles.create(producto=producto2, cantidad_solicitada=2, estado_linea='pendiente')

        self.client.force_login(self.operador)
        resp = self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'completado'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'en_preparacion')
        self.assertRedirects(resp, reverse('detalle_pedido', args=[pedido.pk]))

    def test_operador_no_puede_saltar_de_pendiente_a_completado(self):
        pedido = self.crear_pedido(estado='pendiente', detalles=[(self.producto, 5, 'pendiente')])
        self.client.force_login(self.operador)
        self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'completado'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'pendiente')

    def test_operador_no_puede_despachar(self):
        pedido = self.crear_pedido(estado='completado', detalles=[(self.producto, 5, 'completado')])
        self.client.force_login(self.operador)
        self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'despachado'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'completado')

    def test_operador_no_puede_retroceder_estado(self):
        pedido = self.crear_pedido(estado='en_preparacion', detalles=[(self.producto, 5, 'pendiente')])
        self.client.force_login(self.operador)
        self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'pendiente'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'en_preparacion')


class CambiarEstadoSupervisorTests(RolesTestCase):
    def setUp(self):
        super().setUp()
        self.producto, self.stock = self.crear_producto(stock=20)

    def test_supervisor_puede_despachar_con_lineas_completadas(self):
        pedido = self.crear_pedido(estado='completado', detalles=[(self.producto, 5, 'completado')])
        self.client.force_login(self.supervisor)
        resp = self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'despachado'})
        pedido.refresh_from_db()
        self.assertRedirects(resp, reverse('pedidos'))
        self.assertEqual(pedido.estado, 'despachado')

    def test_supervisor_no_puede_despachar_sin_verificar_lineas(self):
        pedido = self.crear_pedido(estado='completado', detalles=[(self.producto, 5, 'pendiente')])
        self.client.force_login(self.supervisor)
        resp = self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'despachado'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'completado')
        self.assertRedirects(resp, reverse('detalle_pedido', args=[pedido.pk]))

    def test_supervisor_puede_mover_pendiente_a_en_preparacion(self):
        pedido = self.crear_pedido(estado='pendiente', detalles=[(self.producto, 5, 'pendiente')])
        self.client.force_login(self.supervisor)
        self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'en_preparacion'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'en_preparacion')


class CambiarEstadoPedidoInmodificableTests(RolesTestCase):
    def setUp(self):
        super().setUp()
        self.producto, self.stock = self.crear_producto(stock=20)

    def test_pedido_despachado_es_inmodificable(self):
        pedido = self.crear_pedido(estado='despachado', detalles=[(self.producto, 5, 'despachado')])
        self.client.force_login(self.supervisor)
        resp = self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'completado'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'despachado')
        self.assertRedirects(resp, reverse('pedidos'))

    def test_pedido_cancelado_es_inmodificable(self):
        pedido = self.crear_pedido(estado='cancelado', detalles=[(self.producto, 5, 'pendiente')])
        self.client.force_login(self.operador)
        resp = self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'en_preparacion'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'cancelado')
        self.assertRedirects(resp, reverse('pedidos'))


class ToggleLineaCompletadoTests(RolesTestCase):
    def setUp(self):
        super().setUp()
        self.producto, self.stock = self.crear_producto(stock=20)

    def _toggle(self, usuario, pedido, detalle):
        self.client.force_login(usuario)
        url = reverse('toggle_linea', args=[pedido.pk, detalle.pk])
        return self.client.post(url)

    def test_operador_puede_togglear_en_pedido_en_preparacion(self):
        pedido = self.crear_pedido(estado='en_preparacion', detalles=[(self.producto, 5, 'pendiente')])
        detalle = pedido.detalles.first()
        resp = self._toggle(self.operador, pedido, detalle)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])
        detalle.refresh_from_db()
        self.assertEqual(detalle.estado_linea, 'completado')

    def test_operador_no_puede_togglear_en_pedido_pendiente(self):
        pedido = self.crear_pedido(estado='pendiente', detalles=[(self.producto, 5, 'pendiente')])
        detalle = pedido.detalles.first()
        resp = self._toggle(self.operador, pedido, detalle)
        self.assertEqual(resp.status_code, 403)
        detalle.refresh_from_db()
        self.assertEqual(detalle.estado_linea, 'pendiente')

    def test_operador_no_puede_togglear_en_pedido_completado(self):
        pedido = self.crear_pedido(estado='completado', detalles=[(self.producto, 5, 'pendiente')])
        detalle = pedido.detalles.first()
        resp = self._toggle(self.operador, pedido, detalle)
        self.assertEqual(resp.status_code, 403)

    def test_supervisor_puede_togglear_en_pedido_completado(self):
        pedido = self.crear_pedido(estado='completado', detalles=[(self.producto, 5, 'pendiente')])
        detalle = pedido.detalles.first()
        resp = self._toggle(self.supervisor, pedido, detalle)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])
        detalle.refresh_from_db()
        self.assertEqual(detalle.estado_linea, 'completado')

    def test_supervisor_no_puede_togglear_en_pedido_en_preparacion(self):
        pedido = self.crear_pedido(estado='en_preparacion', detalles=[(self.producto, 5, 'pendiente')])
        detalle = pedido.detalles.first()
        resp = self._toggle(self.supervisor, pedido, detalle)
        self.assertEqual(resp.status_code, 403)

    def test_supervisor_no_puede_togglear_en_pedido_pendiente(self):
        pedido = self.crear_pedido(estado='pendiente', detalles=[(self.producto, 5, 'pendiente')])
        detalle = pedido.detalles.first()
        resp = self._toggle(self.supervisor, pedido, detalle)
        self.assertEqual(resp.status_code, 403)

    def test_toggle_es_reversible(self):
        pedido = self.crear_pedido(estado='en_preparacion', detalles=[(self.producto, 5, 'pendiente')])
        detalle = pedido.detalles.first()
        self._toggle(self.operador, pedido, detalle)
        resp = self._toggle(self.operador, pedido, detalle)
        detalle.refresh_from_db()
        self.assertEqual(detalle.estado_linea, 'pendiente')
        self.assertTrue(resp.json()['ok'])


class CrearPedidoTests(RolesTestCase):
    def setUp(self):
        super().setUp()
        self.producto, self.stock = self.crear_producto(stock=20)

    def _datos(self, *lineas):
        """POST del formulario de alta; lineas: tuplas (producto, cantidad)."""
        datos = {
            'nombre_cliente': 'Cliente Nuevo',
            'prioridad': 'media',
            'tipo_entrega': 'retiro',
            'form-TOTAL_FORMS': str(len(lineas)),
            'form-INITIAL_FORMS': '0',
            'form-MIN_NUM_FORMS': '1',
            'form-MAX_NUM_FORMS': '1000',
        }
        for i, (producto, cantidad) in enumerate(lineas):
            datos[f'form-{i}-producto'] = producto.pk
            datos[f'form-{i}-cantidad_solicitada'] = cantidad
        return datos

    def test_supervisor_crea_pedido_con_varias_lineas(self):
        producto2, _ = self.crear_producto(nombre='Producto 2')
        self.client.force_login(self.supervisor)
        resp = self.client.post(reverse('crear_pedido'), self._datos((self.producto, 5), (producto2, 2)))
        self.assertRedirects(resp, reverse('pedidos'))
        pedido = Pedido.objects.get()
        self.assertEqual(pedido.usuario, self.supervisor)
        self.assertEqual(pedido.estado, 'pendiente')
        self.assertEqual(
            list(pedido.detalles.order_by('pk').values_list('producto', 'cantidad_solicitada')),
            [(self.producto.pk, 5), (producto2.pk, 2)],
        )

    def test_formulario_de_alta_muestra_una_sola_fila(self):
        self.client.force_login(self.supervisor)
        resp = self.client.get(reverse('crear_pedido'))
        self.assertEqual(len(resp.context['formset'].forms), 1)

    def test_formulario_de_edicion_no_agrega_filas_vacias(self):
        pedido = self.crear_pedido(detalles=[(self.producto, 5, 'pendiente')])
        self.client.force_login(self.supervisor)
        resp = self.client.get(reverse('editar_pedido', args=[pedido.pk]))
        self.assertEqual(len(resp.context['formset'].forms), 1)

    def test_operador_no_puede_crear_pedido(self):
        self.client.force_login(self.operador)
        resp = self.client.post(reverse('crear_pedido'), self._datos((self.producto, 5)))
        self.assertRedirects(resp, reverse('dashboard'))
        self.assertFalse(Pedido.objects.exists())

    def test_operador_no_puede_editar_pedido(self):
        pedido = self.crear_pedido(detalles=[(self.producto, 5, 'pendiente')])
        self.client.force_login(self.operador)
        resp = self.client.get(reverse('editar_pedido', args=[pedido.pk]))
        self.assertRedirects(resp, reverse('dashboard'))

    def test_operador_ve_e_inicia_pedido_creado_por_supervisor(self):
        self.client.force_login(self.supervisor)
        self.client.post(reverse('crear_pedido'), self._datos((self.producto, 5)))
        pedido = Pedido.objects.get()

        self.client.force_login(self.operador)
        resp = self.client.get(reverse('pedidos'))
        self.assertContains(resp, 'Cliente Nuevo')
        self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'en_preparacion'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'en_preparacion')
