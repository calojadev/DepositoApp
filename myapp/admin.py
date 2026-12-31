from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import (
    Usuario, Producto, StockInventario,
    Pedido, DetallePedido, MovimientoStock, Auditoria,
)


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('Rol', {'fields': ('rol',)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Rol', {'fields': ('rol',)}),
    )
    list_display = ('username', 'first_name', 'last_name', 'email', 'rol', 'is_staff')
    list_filter = ('rol', 'is_staff', 'is_active')


class StockInventarioInline(admin.TabularInline):
    model = StockInventario
    extra = 0
    fields = ('cantidad_disponible', 'ubicacion', 'ultima_actualizacion')
    readonly_fields = ('ultima_actualizacion',)


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'codigo_barras', 'categoria', 'unidad_medida', 'stock_minimo', 'get_stock', 'get_ubicacion', 'fecha_creacion')
    search_fields = ('nombre', 'categoria', 'codigo_barras')
    list_filter = ('categoria', 'fecha_creacion')
    inlines = [StockInventarioInline]

    @admin.display(description='Stock Disponible')
    def get_stock(self, obj):
        try:
            return obj.stock_inventario.cantidad_disponible
        except StockInventario.DoesNotExist:
            return 0

    @admin.display(description='Ubicación')
    def get_ubicacion(self, obj):
        try:
            return obj.stock_inventario.ubicacion or '—'
        except StockInventario.DoesNotExist:
            return '—'


class DetallePedidoInline(admin.TabularInline):
    model = DetallePedido
    extra = 1
    fields = ('producto', 'cantidad_solicitada', 'cantidad_despachada', 'estado_linea')


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = ('id', 'usuario', 'estado', 'prioridad', 'tipo_entrega', 'fecha_pedido', 'fecha_entrega')
    search_fields = ('usuario__username', 'usuario__first_name', 'usuario__last_name')
    list_filter = ('estado', 'prioridad', 'tipo_entrega', 'fecha_pedido')
    inlines = [DetallePedidoInline]


@admin.register(DetallePedido)
class DetallePedidoAdmin(admin.ModelAdmin):
    list_display = ('pedido', 'producto', 'cantidad_solicitada', 'cantidad_despachada', 'estado_linea')
    list_filter = ('estado_linea',)


@admin.register(MovimientoStock)
class MovimientoStockAdmin(admin.ModelAdmin):
    list_display = ('producto', 'tipo', 'cantidad', 'usuario', 'fecha_movimiento')
    list_filter = ('tipo', 'fecha_movimiento')
    search_fields = ('producto__nombre',)
    readonly_fields = ('fecha_movimiento',)


@admin.register(Auditoria)
class AuditoriaAdmin(admin.ModelAdmin):
    list_display = ('accion', 'usuario', 'descripcion', 'fecha')
    list_filter = ('accion', 'fecha')
    readonly_fields = ('usuario', 'accion', 'descripcion', 'fecha')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
