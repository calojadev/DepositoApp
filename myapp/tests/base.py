from django.contrib.auth import get_user_model
from django.test import TestCase

from myapp.models import DetallePedido, Pedido, Producto, StockInventario

Usuario = get_user_model()


class RolesTestCase(TestCase):
    """Provee un usuario por cada rol y helpers para crear productos/pedidos."""

    def setUp(self):
        self.admin = Usuario.objects.create_user(
            username='admin1', password='pass1234', rol='admin', is_staff=True,
        )
        self.vendedor = Usuario.objects.create_user(
            username='vendedor1', password='pass1234', rol='vendedor',
        )
        self.otro_vendedor = Usuario.objects.create_user(
            username='vendedor2', password='pass1234', rol='vendedor',
        )
        self.supervisor = Usuario.objects.create_user(
            username='supervisor1', password='pass1234', rol='supervisor',
        )
        self.operador = Usuario.objects.create_user(
            username='operador1', password='pass1234', rol='operador',
        )

    def crear_producto(self, nombre='Producto Test', stock=20, sku=None):
        producto = Producto.objects.create(nombre=nombre, sku=sku)
        stock_inv = StockInventario.objects.create(producto=producto, cantidad_disponible=stock)
        return producto, stock_inv

    def crear_pedido(self, usuario=None, estado='pendiente', detalles=None):
        """detalles: lista de tuplas (producto, cantidad_solicitada, estado_linea)."""
        pedido = Pedido.objects.create(
            usuario=usuario or self.vendedor,
            nombre_cliente='Cliente Test',
            estado=estado,
        )
        for producto, cantidad, estado_linea in (detalles or []):
            DetallePedido.objects.create(
                pedido=pedido,
                producto=producto,
                cantidad_solicitada=cantidad,
                estado_linea=estado_linea,
            )
        return pedido
