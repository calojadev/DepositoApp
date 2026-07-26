from django.urls import reverse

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


class CambiarEstadoVendedorTests(RolesTestCase):
    def setUp(self):
        super().setUp()
        self.producto, self.stock = self.crear_producto(stock=20)

    def test_vendedor_no_puede_acceder_a_cambiar_estado(self):
        pedido = self.crear_pedido(
            usuario=self.vendedor, estado='pendiente', detalles=[(self.producto, 5, 'pendiente')],
        )
        self.client.force_login(self.vendedor)
        resp = self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'en_preparacion'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'pendiente')
        self.assertRedirects(resp, reverse('dashboard'))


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

    def test_vendedor_no_puede_acceder_a_toggle(self):
        pedido = self.crear_pedido(estado='en_preparacion', detalles=[(self.producto, 5, 'pendiente')])
        detalle = pedido.detalles.first()
        resp = self._toggle(self.vendedor, pedido, detalle)
        self.assertRedirects(resp, reverse('dashboard'))
        detalle.refresh_from_db()
        self.assertEqual(detalle.estado_linea, 'pendiente')


class VendedorPermisosPedidosAjenosTests(RolesTestCase):
    def setUp(self):
        super().setUp()
        self.producto, self.stock = self.crear_producto(stock=20)

    def test_vendedor_puede_ver_su_propio_pedido(self):
        pedido = self.crear_pedido(
            usuario=self.vendedor, estado='pendiente', detalles=[(self.producto, 5, 'pendiente')],
        )
        self.client.force_login(self.vendedor)
        resp = self.client.get(reverse('detalle_pedido', args=[pedido.pk]))
        self.assertEqual(resp.status_code, 200)

    def test_vendedor_no_puede_ver_pedido_ajeno(self):
        pedido = self.crear_pedido(
            usuario=self.otro_vendedor, estado='pendiente', detalles=[(self.producto, 5, 'pendiente')],
        )
        self.client.force_login(self.vendedor)
        resp = self.client.get(reverse('detalle_pedido', args=[pedido.pk]))
        self.assertRedirects(resp, reverse('pedidos'))

    def test_vendedor_puede_editar_su_propio_pedido(self):
        pedido = self.crear_pedido(
            usuario=self.vendedor, estado='pendiente', detalles=[(self.producto, 5, 'pendiente')],
        )
        self.client.force_login(self.vendedor)
        resp = self.client.get(reverse('editar_pedido', args=[pedido.pk]))
        self.assertEqual(resp.status_code, 200)

    def test_vendedor_no_puede_editar_pedido_ajeno(self):
        pedido = self.crear_pedido(
            usuario=self.otro_vendedor, estado='pendiente', detalles=[(self.producto, 5, 'pendiente')],
        )
        self.client.force_login(self.vendedor)
        resp = self.client.get(reverse('editar_pedido', args=[pedido.pk]))
        self.assertRedirects(resp, reverse('pedidos'))

    def test_vendedor_no_puede_editar_su_propio_pedido_despachado(self):
        pedido = self.crear_pedido(
            usuario=self.vendedor, estado='despachado', detalles=[(self.producto, 5, 'despachado')],
        )
        self.client.force_login(self.vendedor)
        resp = self.client.get(reverse('editar_pedido', args=[pedido.pk]))
        self.assertRedirects(resp, reverse('detalle_pedido', args=[pedido.pk]))

    def test_supervisor_puede_ver_pedido_de_cualquier_vendedor(self):
        pedido = self.crear_pedido(
            usuario=self.vendedor, estado='pendiente', detalles=[(self.producto, 5, 'pendiente')],
        )
        self.client.force_login(self.supervisor)
        resp = self.client.get(reverse('detalle_pedido', args=[pedido.pk]))
        self.assertEqual(resp.status_code, 200)
