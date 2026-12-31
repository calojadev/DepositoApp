from django import forms
from django.forms import formset_factory
from .models import Pedido, DetallePedido, Producto


class PedidoForm(forms.ModelForm):
    class Meta:
        model = Pedido
        fields = ['nombre_cliente', 'prioridad', 'tipo_entrega', 'fecha_entrega', 'observaciones']
        widgets = {
            'nombre_cliente': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nombre del cliente'}),
            'fecha_entrega': forms.DateInput(
                attrs={'type': 'date', 'class': 'form-control'},
                format='%Y-%m-%d',
            ),
            'prioridad': forms.Select(attrs={'class': 'form-select'}),
            'tipo_entrega': forms.Select(attrs={'class': 'form-select'}),
            'observaciones': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }


class DetallePedidoForm(forms.ModelForm):
    class Meta:
        model = DetallePedido
        fields = ['producto', 'cantidad_solicitada']
        widgets = {
            'producto': forms.Select(attrs={'class': 'form-select producto-select'}),
            'cantidad_solicitada': forms.NumberInput(
                attrs={'class': 'form-control', 'min': 1, 'value': 1}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['producto'].queryset = Producto.objects.filter(activo=True).order_by('nombre')


class ProductoForm(forms.ModelForm):
    stock_inicial = forms.IntegerField(
        label='Stock inicial',
        min_value=0,
        initial=0,
        required=False,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'value': 0}),
    )
    ubicacion = forms.CharField(
        label='Ubicación',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Estante A3, Pasillo 2'}),
    )

    class Meta:
        model = Producto
        fields = ['nombre', 'sku', 'codigo_barras', 'descripcion', 'categoria', 'unidad_medida', 'stock_minimo']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nombre del producto'}),
            'sku': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Se generará automáticamente si se deja vacío'}),
            'codigo_barras': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Escanea el del producto o déjalo vacío para generarlo',
                'autocomplete': 'off',
            }),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'categoria': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Electrónica, Alimentos'}),
            'unidad_medida': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: unidad, kg, litro'}),
            'stock_minimo': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
        }

    def clean_codigo_barras(self):
        codigo = self.cleaned_data.get('codigo_barras')
        if codigo:
            otro = Producto.buscar_por_codigo(codigo)
            if otro and otro.pk != self.instance.pk:
                raise forms.ValidationError(f'Ese código ya pertenece a "{otro.nombre}".')
        return codigo


class MovimientoLineaForm(forms.Form):
    producto = forms.ModelChoiceField(
        queryset=Producto.objects.filter(activo=True).order_by('nombre'),
        label='Producto',
        widget=forms.Select(attrs={'class': 'form-select producto-select'}),
    )
    cantidad = forms.IntegerField(
        label='Cantidad',
        min_value=1,
        initial=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'value': 1}),
    )
    observacion = forms.CharField(
        label='Observación',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Opcional'}),
    )


EntradaLineaFormSet = formset_factory(MovimientoLineaForm, extra=1)
SalidaLineaFormSet = formset_factory(MovimientoLineaForm, extra=1)
