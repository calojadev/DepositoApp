import re

from django.urls import reverse

from myapp import barcodes
from myapp.models import Auditoria, Producto

from .base import RolesTestCase


class CodigoDeBarrasTests(RolesTestCase):
    def _alta(self, **datos):
        self.client.force_login(self.supervisor)
        return self.client.post(reverse('nuevo_producto'), {'nombre': 'Nuevo', 'stock_minimo': 0, **datos})

    def test_digito_de_control_ean13(self):
        self.assertTrue(barcodes.es_ean13_valido('4006381333931'))
        self.assertFalse(barcodes.es_ean13_valido('4006381333932'))

    def test_producto_sin_codigo_recibe_ean13_interno_y_va_a_la_etiqueta(self):
        resp = self._alta()
        producto = Producto.objects.get()
        self.assertTrue(producto.codigo_barras.startswith('20'))
        self.assertTrue(barcodes.es_ean13_valido(producto.codigo_barras))
        self.assertRedirects(resp, reverse('etiqueta', args=[producto.pk]))
        self.assertTrue(Auditoria.objects.filter(accion='CODIGO_BARRAS').exists())

    def test_respeta_el_codigo_del_fabricante(self):
        resp = self._alta(codigo_barras='4006381333931')
        self.assertEqual(Producto.objects.get().codigo_barras, '4006381333931')
        self.assertRedirects(resp, reverse('productos'))

    def test_codigo_interno_ya_usado_pasa_al_siguiente_prefijo(self):
        primero = Producto.objects.create(nombre='A')
        ocupado = next(barcodes.candidatos_internos(primero.pk + 1))
        primero.codigo_barras = ocupado
        primero.save()
        segundo = Producto.objects.create(nombre='B')
        self.assertTrue(segundo.codigo_barras.startswith('21'))

    def test_rechaza_codigo_duplicado_incluso_como_upc(self):
        Producto.objects.create(nombre='Original', codigo_barras='036000291452')
        resp = self._alta(codigo_barras='0036000291452')
        self.assertContains(resp, 'ya pertenece')
        self.assertEqual(Producto.objects.count(), 1)

    def test_rechaza_codigo_con_caracteres_no_imprimibles(self):
        resp = self._alta(codigo_barras='código 1')
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Producto.objects.exists())

    def test_busqueda_upc_leido_como_ean13(self):
        producto = Producto.objects.create(nombre='UPC', codigo_barras='036000291452')
        self.assertEqual(Producto.buscar_por_codigo('0036000291452'), producto)

    def test_editar_dejando_vacio_genera_codigo(self):
        producto, _ = self.crear_producto()
        producto.codigo_barras = 'ABC-1'
        producto.save()
        self.client.force_login(self.supervisor)
        self.client.post(reverse('editar_producto', args=[producto.pk]),
                         {'nombre': producto.nombre, 'stock_minimo': 0, 'codigo_barras': ''})
        producto.refresh_from_db()
        self.assertTrue(barcodes.es_ean13_valido(producto.codigo_barras))


class EtiquetaYEscaneoTests(RolesTestCase):
    def setUp(self):
        super().setUp()
        self.producto, _ = self.crear_producto(nombre='Tornillo')

    def _pdf(self, **parametros):
        self.client.force_login(self.supervisor)
        resp = self.client.get(reverse('etiqueta_pdf', args=[self.producto.pk]), parametros)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertTrue(resp.content.startswith(b'%PDF'))
        paginas = len(re.findall(rb'/Type /Page\b', resp.content))
        ancho, alto = re.search(rb'/MediaBox \[ 0 0 ([\d.]+) ([\d.]+) \]', resp.content).groups()
        return resp, paginas, (round(float(ancho)), round(float(alto)))

    def test_pdf_termico_una_pagina_de_50x25_por_copia(self):
        _, paginas, tamano = self._pdf(copias=3)
        self.assertEqual((paginas, tamano), (3, (142, 71)))

    def test_pdf_a4_llena_la_hoja_por_defecto(self):
        _, paginas, tamano = self._pdf(formato='a4')
        self.assertEqual((paginas, tamano), (1, (595, 842)))
        resp = self.client.get(reverse('etiqueta', args=[self.producto.pk]), {'formato': 'a4'})
        self.assertEqual(resp.context['copias'], 24)

    def test_pdf_a4_pasa_a_otra_hoja_despues_de_24(self):
        self.assertEqual(self._pdf(formato='a4', copias=24)[1], 1)
        self.assertEqual(self._pdf(formato='a4', copias=25)[1], 2)

    def test_pdf_con_codigo_alfanumerico_largo_y_copias_invalidas(self):
        self.producto.codigo_barras = 'ABC-123456789012345678901234'
        self.producto.save()
        self.assertEqual(self._pdf(copias='x')[1], 1)

    def test_avisa_si_el_codigo_no_se_leera(self):
        self.client.force_login(self.supervisor)
        url = reverse('etiqueta', args=[self.producto.pk])
        self.assertFalse(self.client.get(url).context['codigo_largo'])
        self.producto.codigo_barras = 'ABCDEFGHIJKLMNOPQRST'
        self.producto.save()
        self.assertContains(self.client.get(url), 'es muy largo')
        self.assertFalse(self.client.get(url, {'formato': 'a4'}).context['codigo_largo'])

    def test_pdf_se_puede_incrustar_en_la_pagina(self):
        resp = self._pdf()[0]
        self.assertEqual(resp['X-Frame-Options'], 'SAMEORIGIN')
        self.assertTrue(resp['Content-Disposition'].startswith('inline'))

    def test_operador_no_accede_a_etiqueta_ni_escaneo(self):
        self.client.force_login(self.operador)
        for url in (
            reverse('etiqueta', args=[self.producto.pk]),
            reverse('etiqueta_pdf', args=[self.producto.pk]),
            reverse('escanear_codigo'),
        ):
            self.assertRedirects(self.client.get(url), reverse('dashboard'))

    def test_escanear_encuentra_producto_o_ofrece_registrarlo(self):
        self.client.force_login(self.supervisor)
        resp = self.client.get(reverse('escanear_codigo'), {'codigo': self.producto.codigo_barras})
        self.assertContains(resp, 'Tornillo')
        resp = self.client.get(reverse('escanear_codigo'), {'codigo': '999'})
        self.assertContains(resp, reverse('nuevo_producto') + '?codigo_barras=999')

    def test_formularios_de_stock_incluyen_el_mapa_de_codigos(self):
        self.client.force_login(self.supervisor)
        for nombre in ('entrada_stock', 'salida_manual'):
            resp = self.client.get(reverse(nombre))
            self.assertEqual(resp.context['codigos'], {self.producto.codigo_barras: self.producto.pk})

    def test_contado_solo_aparece_al_verificar_un_despacho(self):
        completado = self.crear_pedido(estado='completado', detalles=[(self.producto, 2, 'pendiente')])
        preparando = self.crear_pedido(estado='en_preparacion', detalles=[(self.producto, 2, 'pendiente')])
        self.client.force_login(self.supervisor)
        resp = self.client.get(reverse('detalle_pedido', args=[completado.pk]))
        self.assertContains(resp, f'data-codigo="{self.producto.codigo_barras}"')
        self.assertContains(resp, 'id="escaner-codigo"')
        resp = self.client.get(reverse('detalle_pedido', args=[preparando.pk]))
        self.assertNotContains(resp, 'id="escaner-codigo"')
