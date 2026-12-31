from .codigos import escanear_codigo
from .pedidos import (
    cambiar_estado,
    crear_pedido,
    dashboard,
    detalle_pedido,
    editar_pedido,
    pedidos,
    toggle_linea_completado,
)
from .productos import (
    editar_producto,
    eliminar_producto,
    etiqueta,
    etiqueta_pdf,
    nuevo_producto,
    productos,
    toggle_activo_producto,
)
from .stock import entrada_stock, movimientos, salida_manual
