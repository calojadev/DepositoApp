import django.core.validators
from django.db import migrations, models

from myapp.barcodes import candidatos_internos


def asignar_codigos(apps, schema_editor):
    Producto = apps.get_model('myapp', 'Producto')
    for producto in Producto.objects.filter(codigo_barras__isnull=True):
        producto.codigo_barras = next(candidatos_internos(producto.pk))
        producto.save(update_fields=['codigo_barras'])


class Migration(migrations.Migration):

    dependencies = [
        ('myapp', '0010_remove_rol_vendedor'),
    ]

    operations = [
        migrations.AddField(
            model_name='producto',
            name='codigo_barras',
            field=models.CharField(blank=True, max_length=32, null=True, unique=True, validators=[django.core.validators.RegexValidator('^[!-~]+\\Z', 'Usa solo letras sin acentos, números y símbolos, sin espacios.')], verbose_name='Código de barras'),
        ),
        migrations.RunPython(asignar_codigos, migrations.RunPython.noop),
        migrations.DeleteModel(
            name='CodigoQR',
        ),
        migrations.AlterField(
            model_name='auditoria',
            name='accion',
            field=models.CharField(choices=[('CAMBIO_ESTADO', 'Cambio de estado de pedido'), ('DESCUENTO_STOCK', 'Descuento de stock'), ('CREACION_QR', 'Creación de código QR'), ('CODIGO_BARRAS', 'Generación de código de barras'), ('MOVIMIENTO_STOCK', 'Movimiento de stock')], max_length=50),
        ),
    ]
