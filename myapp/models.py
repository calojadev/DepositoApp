from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.core.validators import RegexValidator

from . import barcodes


class Usuario(AbstractUser):
    ROLES = [
        ('admin', 'Administrador'),
        ('supervisor', 'Supervisor'),
        ('operador', 'Operador'),
    ]
    rol = models.CharField(max_length=20, choices=ROLES, default='operador')

    def __str__(self):
        return f'{self.get_full_name() or self.username} ({self.get_rol_display()})'

    class Meta:
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'


class Producto(models.Model):
    nombre = models.CharField(max_length=200)
    sku = models.CharField('SKU', max_length=50, unique=True, null=True, blank=True)
    codigo_barras = models.CharField(
        'Código de barras',
        max_length=32,
        unique=True,
        null=True,
        blank=True,
        validators=[RegexValidator(r'^[!-~]+\Z', 'Usa solo letras sin acentos, números y símbolos, sin espacios.')],
    )
    descripcion = models.TextField(blank=True)
    categoria = models.CharField(max_length=100, blank=True)
    unidad_medida = models.CharField(max_length=50, blank=True)
    stock_minimo = models.PositiveIntegerField(default=0)
    activo = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        self.codigo_barras = (self.codigo_barras or '').strip() or None
        super().save(*args, **kwargs)
        # Sin código del fabricante se asigna uno interno (necesita el pk ya creado).
        if not self.codigo_barras:
            self.codigo_barras = next(
                codigo for codigo in barcodes.candidatos_internos(self.pk)
                if not Producto.objects.filter(codigo_barras=codigo).exists()
            )
            super().save(update_fields=['codigo_barras'])

    @classmethod
    def buscar_por_codigo(cls, codigo):
        """Devuelve el producto con ese código de barras, o None."""
        return cls.objects.filter(codigo_barras__in=barcodes.variantes(codigo)).first()

    class Meta:
        verbose_name = 'Producto'
        verbose_name_plural = 'Productos'


class StockInventario(models.Model):
    producto = models.OneToOneField(Producto, on_delete=models.CASCADE, related_name='stock_inventario')
    cantidad_disponible = models.PositiveIntegerField(default=0)
    ubicacion = models.CharField(max_length=200, blank=True, help_text='Ej: Estante A3, Pasillo 2, Sector Frío')
    ultima_actualizacion = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Stock de {self.producto.nombre}: {self.cantidad_disponible}'

    class Meta:
        verbose_name = 'Stock de Inventario'
        verbose_name_plural = 'Stocks de Inventario'


class Pedido(models.Model):
    ESTADOS = [
        ('pendiente', 'Pendiente'),
        ('en_preparacion', 'En Preparación'),
        ('completado', 'Completado'),
        ('despachado', 'Despachado'),
        ('cancelado', 'Cancelado'),
    ]
    PRIORIDADES = [
        ('baja', 'Baja'),
        ('media', 'Media'),
        ('alta', 'Alta'),
        ('urgente', 'Urgente'),
    ]
    TIPOS_ENTREGA = [
        ('retiro', 'Retiro en local'),
        ('entrega', 'Entrega en puerta'),
    ]

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='pedidos',
    )
    nombre_cliente = models.CharField(max_length=200, default='')
    fecha_pedido = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    estado = models.CharField(max_length=20, choices=ESTADOS, default='pendiente')
    prioridad = models.CharField(max_length=10, choices=PRIORIDADES, default='media')
    tipo_entrega = models.CharField(max_length=10, choices=TIPOS_ENTREGA, default='retiro')
    observaciones = models.TextField(blank=True)
    fecha_entrega = models.DateField(null=True, blank=True)

    def __str__(self):
        return f'Pedido #{self.id}'

    class Meta:
        verbose_name = 'Pedido'
        verbose_name_plural = 'Pedidos'
        ordering = ['fecha_pedido']


class DetallePedido(models.Model):
    ESTADOS_LINEA = [
        ('pendiente', 'Pendiente'),
        ('completado', 'Completado'),
        ('parcial', 'Parcialmente Despachado'),
        ('despachado', 'Despachado'),
        ('cancelado', 'Cancelado'),
    ]

    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name='detalles')
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad_solicitada = models.PositiveIntegerField()
    cantidad_despachada = models.PositiveIntegerField(default=0)
    estado_linea = models.CharField(max_length=20, choices=ESTADOS_LINEA, default='pendiente')

    def __str__(self):
        return f'{self.cantidad_solicitada}x {self.producto.nombre} (Pedido #{self.pedido.id})'

    class Meta:
        verbose_name = 'Detalle de Pedido'
        verbose_name_plural = 'Detalles de Pedido'


class MovimientoStock(models.Model):
    TIPOS = [
        ('entrada', 'Entrada'),
        ('salida', 'Salida'),
        ('ajuste', 'Ajuste'),
    ]

    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name='movimientos')
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='movimientos_stock',
    )
    tipo = models.CharField(max_length=10, choices=TIPOS)
    cantidad = models.PositiveIntegerField()
    fecha_movimiento = models.DateTimeField(auto_now_add=True)
    observacion = models.TextField(blank=True)

    def __str__(self):
        return f'{self.get_tipo_display()} {self.cantidad} — {self.producto.nombre}'

    class Meta:
        verbose_name = 'Movimiento de Stock'
        verbose_name_plural = 'Movimientos de Stock'
        ordering = ['-fecha_movimiento']


class Auditoria(models.Model):
    ACCIONES = [
        ('CAMBIO_ESTADO', 'Cambio de estado de pedido'),
        ('DESCUENTO_STOCK', 'Descuento de stock'),
        ('CREACION_QR', 'Creación de código QR'),
        ('CODIGO_BARRAS', 'Generación de código de barras'),
        ('MOVIMIENTO_STOCK', 'Movimiento de stock'),
    ]

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    accion = models.CharField(max_length=50, choices=ACCIONES)
    descripcion = models.TextField()
    fecha = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.get_accion_display()} — {self.fecha:%Y-%m-%d %H:%M}'

    class Meta:
        ordering = ['-fecha']
        verbose_name = 'Auditoría'
        verbose_name_plural = 'Auditorías'
