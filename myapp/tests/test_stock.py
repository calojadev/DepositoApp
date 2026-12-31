from django.urls import reverse

from myapp.models import Auditoria, MovimientoStock

from .base import RolesTestCase


class DescuentoStockAlDespacharTests(RolesTestCase):
    def _despachar(self, pedido):
        self.client.force_login(self.supervisor)
        return self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'despachado'})

    def test_descuenta_cantidad_correcta_con_stock_suficiente(self):
        producto, stock = self.crear_producto(stock=20)
        pedido = self.crear_pedido(estado='completado', detalles=[(producto, 5, 'completado')])
        self._despachar(pedido)
        stock.refresh_from_db()
        self.assertEqual(stock.cantidad_disponible, 15)
        detalle = pedido.detalles.first()
        self.assertEqual(detalle.cantidad_despachada, 5)
        self.assertEqual(detalle.estado_linea, 'despachado')

    def test_registra_movimiento_stock_y_auditoria(self):
        producto, stock = self.crear_producto(stock=20)
        pedido = self.crear_pedido(estado='completado', detalles=[(producto, 5, 'completado')])
        self._despachar(pedido)

        movimiento = MovimientoStock.objects.get(producto=producto)
        self.assertEqual(movimiento.tipo, 'salida')
        self.assertEqual(movimiento.cantidad, 5)
        self.assertEqual(movimiento.usuario, self.supervisor)

        self.assertTrue(
            Auditoria.objects.filter(
                accion='CAMBIO_ESTADO', descripcion__icontains=f'Pedido #{pedido.id}',
            ).exists()
        )
        self.assertTrue(
            Auditoria.objects.filter(
                accion='DESCUENTO_STOCK', descripcion__icontains=producto.nombre,
            ).exists()
        )

    def test_stock_insuficiente_no_deja_cantidad_negativa(self):
        producto, stock = self.crear_producto(stock=3)
        pedido = self.crear_pedido(estado='completado', detalles=[(producto, 8, 'completado')])
        self._despachar(pedido)

        stock.refresh_from_db()
        self.assertEqual(stock.cantidad_disponible, 0)
        detalle = pedido.detalles.first()
        # descontado = min(cantidad_solicitada, disponible) -> solo se descuenta lo que habia.
        self.assertEqual(detalle.cantidad_despachada, 3)
        self.assertEqual(detalle.estado_linea, 'parcial')

        movimiento = MovimientoStock.objects.get(producto=producto)
        self.assertEqual(movimiento.cantidad, 3)

    def test_stock_exactamente_igual_a_lo_solicitado(self):
        producto, stock = self.crear_producto(stock=5)
        pedido = self.crear_pedido(estado='completado', detalles=[(producto, 5, 'completado')])
        self._despachar(pedido)

        stock.refresh_from_db()
        self.assertEqual(stock.cantidad_disponible, 0)
        detalle = pedido.detalles.first()
        self.assertEqual(detalle.cantidad_despachada, 5)
        self.assertEqual(detalle.estado_linea, 'despachado')

    def test_descuenta_multiples_lineas_independientemente(self):
        producto1, stock1 = self.crear_producto(nombre='Producto 1', stock=10)
        producto2, stock2 = self.crear_producto(nombre='Producto 2', stock=2)
        pedido = self.crear_pedido(estado='completado', detalles=[
            (producto1, 4, 'completado'),
            (producto2, 5, 'completado'),
        ])
        self._despachar(pedido)

        stock1.refresh_from_db()
        stock2.refresh_from_db()
        self.assertEqual(stock1.cantidad_disponible, 6)
        self.assertEqual(stock2.cantidad_disponible, 0)

        det1 = pedido.detalles.get(producto=producto1)
        det2 = pedido.detalles.get(producto=producto2)
        self.assertEqual(det1.estado_linea, 'despachado')
        self.assertEqual(det1.cantidad_despachada, 4)
        self.assertEqual(det2.estado_linea, 'parcial')
        self.assertEqual(det2.cantidad_despachada, 2)

        self.assertEqual(MovimientoStock.objects.filter(producto=producto1, cantidad=4).count(), 1)
        self.assertEqual(MovimientoStock.objects.filter(producto=producto2, cantidad=2).count(), 1)

    def test_no_se_descuenta_stock_si_no_se_despacha(self):
        producto, stock = self.crear_producto(stock=20)
        pedido = self.crear_pedido(estado='pendiente', detalles=[(producto, 5, 'pendiente')])
        self.client.force_login(self.operador)
        self.client.post(reverse('cambiar_estado', args=[pedido.pk]), {'estado': 'en_preparacion'})

        stock.refresh_from_db()
        self.assertEqual(stock.cantidad_disponible, 20)
        self.assertFalse(MovimientoStock.objects.filter(producto=producto).exists())


class SalidaManualTests(RolesTestCase):
    def _salida(self, producto, *cantidades):
        self.client.force_login(self.supervisor)
        datos = {'form-TOTAL_FORMS': len(cantidades), 'form-INITIAL_FORMS': 0}
        for i, cantidad in enumerate(cantidades):
            datos[f'form-{i}-producto'] = producto.pk
            datos[f'form-{i}-cantidad'] = cantidad
        return self.client.post(reverse('salida_manual'), datos)

    def test_mismo_producto_en_dos_lineas_descuenta_el_total(self):
        producto, stock = self.crear_producto(stock=20)
        self._salida(producto, 5, 3)
        stock.refresh_from_db()
        self.assertEqual(stock.cantidad_disponible, 12)
        self.assertEqual(MovimientoStock.objects.count(), 2)

    def test_rechaza_si_el_total_de_las_lineas_supera_el_stock(self):
        producto, stock = self.crear_producto(stock=8)
        self._salida(producto, 5, 5)
        stock.refresh_from_db()
        self.assertEqual(stock.cantidad_disponible, 8)
        self.assertFalse(MovimientoStock.objects.exists())
