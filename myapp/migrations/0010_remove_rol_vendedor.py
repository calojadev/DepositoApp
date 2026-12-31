from django.db import migrations, models


def vendedores_a_operador(apps, schema_editor):
    Usuario = apps.get_model('myapp', 'Usuario')
    Usuario.objects.filter(rol='vendedor').update(rol='operador')


class Migration(migrations.Migration):

    dependencies = [
        ('myapp', '0009_add_activo_to_producto'),
    ]

    operations = [
        migrations.RunPython(vendedores_a_operador, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='usuario',
            name='rol',
            field=models.CharField(choices=[('admin', 'Administrador'), ('supervisor', 'Supervisor'), ('operador', 'Operador')], default='operador', max_length=20),
        ),
    ]
