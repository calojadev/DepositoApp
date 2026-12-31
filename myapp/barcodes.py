"""Generación y búsqueda de códigos de barras."""
import re

# GS1 reserva los prefijos 20-29 para uso interno: no chocan con códigos de fabricante.
PREFIJOS_INTERNOS = range(20, 30)


def digito_ean13(doce):
    """Dígito de control de los primeros 12 dígitos de un EAN-13."""
    suma = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(doce))
    return str(-suma % 10)


def es_ean13_valido(codigo):
    return bool(re.fullmatch(r'[0-9]{13}', codigo)) and digito_ean13(codigo[:12]) == codigo[12]


def candidatos_internos(pk):
    """EAN-13 internos posibles para un producto, en orden de preferencia."""
    for prefijo in PREFIJOS_INTERNOS:
        base = f'{prefijo}{pk:010d}'
        yield base + digito_ean13(base)


def variantes(codigo):
    """Un UPC-A (12 dígitos) puede llegar del lector como EAN-13 con un 0 delante."""
    if re.fullmatch(r'[0-9]{12}', codigo):
        return [codigo, '0' + codigo]
    if re.fullmatch(r'0[0-9]{12}', codigo):
        return [codigo, codigo[1:]]
    return [codigo]

