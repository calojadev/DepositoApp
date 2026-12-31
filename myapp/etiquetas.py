"""PDF con las etiquetas de código de barras de un producto."""
import io

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import code128, createBarcodeDrawing
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from .barcodes import es_ean13_valido

TERMICA = (50 * mm, 25 * mm)
COLUMNAS, FILAS = 3, 8
POR_HOJA_A4 = COLUMNAS * FILAS
MARGEN_A4 = 8 * mm  # la mayoría de las impresoras no llegan al borde

ANCHO_BARRA = 0.33 * mm  # ancho normal de la barra más fina

FUENTE_NOMBRE = 'Helvetica-Bold'
FUENTE_CODIGO = 'Helvetica'


def _recortar(texto, fuente, tamano, ancho):
    if stringWidth(texto, fuente, tamano) <= ancho:
        return texto
    while texto and stringWidth(texto + '…', fuente, tamano) > ancho:
        texto = texto[:-1]
    return texto + '…'


def _crear_barras(codigo, alto):
    """EAN-13 si es válido, Code128 en cualquier otro caso. Devuelve (barras, función que dibuja)."""
    if es_ean13_valido(codigo):
        barras = createBarcodeDrawing(
            'EAN13', value=codigo, barWidth=ANCHO_BARRA, barHeight=alto, humanReadable=False,
        )
        return barras, lambda pdf: renderPDF.draw(barras, pdf, 0, 0)
    barras = code128.Code128(
        codigo, barWidth=ANCHO_BARRA, barHeight=alto, lquiet=3.3 * mm, rquiet=3.3 * mm,
    )
    return barras, lambda pdf: barras.drawOn(pdf, 0, 0)


def _ancho_util(ancho_etiqueta):
    return ancho_etiqueta - 2 * mm


def codigo_demasiado_largo(codigo, formato):
    """True si al reducirlo para que quepa, las barras quedan tan finas que puede no leerse."""
    if formato == 'a4':
        ancho, minimo = (A4[0] - 2 * MARGEN_A4) / COLUMNAS, 0.19 * mm
    else:
        ancho, minimo = TERMICA[0], 0.22 * mm  # unos 2 puntos a 203 dpi
    barras, _ = _crear_barras(codigo, 10 * mm)
    return ANCHO_BARRA * min(1, _ancho_util(ancho) / barras.width) < minimo


def _dibujar_barras(pdf, codigo, centro, y, ancho_maximo, alto):
    """Dibuja el código centrado; se reduce a lo ancho si no cabe."""
    barras, dibujar = _crear_barras(codigo, alto)
    escala = min(1, ancho_maximo / barras.width)
    pdf.saveState()
    pdf.translate(centro - barras.width * escala / 2, y)
    pdf.scale(escala, 1)
    dibujar(pdf)
    pdf.restoreState()


def _dibujar_etiqueta(pdf, producto, x, y, ancho, alto):
    """Dibuja una etiqueta centrada en el rectángulo (x, y, ancho, alto)."""
    centro = x + ancho / 2
    util = ancho - 4 * mm
    # Bloque de 21 mm: nombre, barras y número.
    base = y + (alto - 21 * mm) / 2

    pdf.setFont(FUENTE_NOMBRE, 8)
    pdf.drawCentredString(centro, base + 18 * mm, _recortar(producto.nombre, FUENTE_NOMBRE, 8, util))
    _dibujar_barras(pdf, producto.codigo_barras, centro, base + 4 * mm, _ancho_util(ancho), 13 * mm)
    texto = producto.codigo_barras
    if producto.sku:
        texto += f' · {producto.sku}'
    pdf.setFont(FUENTE_CODIGO, 7)
    pdf.drawCentredString(centro, base + 1 * mm, _recortar(texto, FUENTE_CODIGO, 7, util))


def generar_pdf(producto, formato, copias):
    """Devuelve los bytes del PDF. formato: 'a4' (3×8 por hoja) o 'termica' (una por página)."""
    salida = io.BytesIO()
    pagina = A4 if formato == 'a4' else TERMICA
    pdf = canvas.Canvas(salida, pagesize=pagina)
    pdf.setTitle(f'Etiquetas — {producto.nombre}')

    if formato == 'a4':
        ancho = (pagina[0] - 2 * MARGEN_A4) / COLUMNAS
        alto = (pagina[1] - 2 * MARGEN_A4) / FILAS
        for i in range(copias):
            posicion = i % POR_HOJA_A4
            if i and not posicion:
                pdf.showPage()
            fila, columna = divmod(posicion, COLUMNAS)
            x = MARGEN_A4 + columna * ancho
            y = pagina[1] - MARGEN_A4 - (fila + 1) * alto
            # Guía de corte
            pdf.setStrokeGray(0.7)
            pdf.setDash(2, 2)
            pdf.rect(x, y, ancho, alto)
            _dibujar_etiqueta(pdf, producto, x, y, ancho, alto)
    else:
        for i in range(copias):
            if i:
                pdf.showPage()
            _dibujar_etiqueta(pdf, producto, 0, 0, *pagina)

    pdf.save()
    return salida.getvalue()
