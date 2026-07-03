from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('pedidos/', views.pedidos, name='pedidos'),
    path('pedidos/crear/', views.crear_pedido, name='crear_pedido'),
    path('pedidos/<int:pk>/', views.detalle_pedido, name='detalle_pedido'),
    path('pedidos/<int:pk>/cambiar_estado/', views.cambiar_estado, name='cambiar_estado'),
    path('pedidos/<int:pk>/editar/', views.editar_pedido, name='editar_pedido'),
    path('pedidos/<int:pk>/detalles/<int:detalle_pk>/toggle/', views.toggle_linea_completado, name='toggle_linea'),
    path('productos/', views.productos, name='productos'),
    path('productos/nuevo/', views.nuevo_producto, name='nuevo_producto'),
    path('productos/<int:pk>/editar/', views.editar_producto, name='editar_producto'),
    path('productos/<int:pk>/eliminar/', views.eliminar_producto, name='eliminar_producto'),
    path('productos/<int:pk>/toggle-activo/', views.toggle_activo_producto, name='toggle_activo_producto'),
    path('productos/<int:pk>/qr.png', views.qr_image, name='qr_image'),
    path('stock/entrada/', views.entrada_stock, name='entrada_stock'),
    path('stock/salida/', views.salida_manual, name='salida_manual'),
    path('qr/', views.escanear_qr, name='escanear_qr'),
    path('movimientos/', views.movimientos, name='movimientos'),
]
