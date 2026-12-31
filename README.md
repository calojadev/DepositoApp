# 📦 DepositoApp — Sistema de Gestión de Pedidos y Stock

> Sistema integral de gestión de almacén con autenticación basada en roles, escaneo de códigos de barras y control de inventario en tiempo real. Desarrollado con **Django + PostgreSQL** y listo para producción. Este proyecto está basado en mi experiencia previa trabajando como auxiliar de logistica para una empresa importadora y distribuidora de aceites para motor y derivados de petroleo.

## ⚡ Características Principales

### 🔐 Gestión de Usuarios con Control de Acceso Granular
- **3 roles de usuario**: Admin, Supervisor, Operador
- Control basado en permisos a nivel de vista y modelo
- Autenticación segura con hashing de contraseñas
- Audit trail completo de acciones críticas

### 📋 Gestión Integral de Pedidos
- **Ciclo de vida de pedidos**: Pendiente → En Preparación → Completado → Despachado
- Cambios de estado validados según rol y contexto
- Líneas de pedido con control individual de despacho
- Priorización (Baja, Media, Alta, Urgente)
- Tipos de entrega: Retiro en local / Entrega en puerta
- Soporte para clientes con nombre e identificación

### 📦 Control de Inventario Avanzado
- Gestión de stock con ubicaciones flexibles
- Movimientos de stock auditados (Entrada, Salida, Ajuste)
- Stock mínimo configurable por producto
- Deducción automática y sincronizada en cambios de estado
- Concurrencia protegida con `select_for_update`

### 📱 Códigos de Barras
- Registro del código del fabricante, o generación de un EAN-13 interno si el producto no tiene
- Etiquetas en PDF: impresora térmica (50×25 mm) u hoja A4 con 24 etiquetas
- Lector USB/Bluetooth, con la cámara como respaldo (en celulares requiere HTTPS)
- Escaneo en entrada/salida de stock y verificación de despachos contando unidades

### 🧪 Testing Comprehensivo
- **Cobertura de lógica crítica**: Transiciones de estado, deducción de stock, permisos
- Tests organizados por rol y caso de uso
- Validación de reglas de negocio con test cases exhaustivos
- Base de pruebas reutilizable para nuevos desarrollos

### 🏗️ Arquitectura Escalable
- Código refactorizado en módulos por dominio (`views/pedidos.py`, `views/stock.py`, etc.)
- Decoradores reutilizables para validaciones comunes
- Permisos extraídos en módulo centralizado
- Inyección de dependencias para mejor testabilidad

---

## 🛠️ Stack Tecnológico

| Componente | Tecnología | Versión |
|---|---|---|
| **Backend** | Django | 6.0.4 |
| **Lenguaje** | Python | 3.10+ |
| **BD Relacional** | PostgreSQL | 16 |
| **Frontend** | Bootstrap 5 + Vanilla JS | - |
| **Etiquetas PDF y códigos de barras** | reportlab | 5.2.0 |
| **Contenedorización** | Docker & Docker Compose | - |
| **Env Management** | django-environ | 0.11.2 |
| **Driver BD** | psycopg2-binary | 2.9.9 |

---

## 🚀 Inicio Rápido

### Requisitos Previos
- Docker & Docker Compose instalados
- Git
- Editor de código (VS Code recomendado)

### Instalación y Ejecución

#### **1. Clonar el repositorio**
```bash
git clone https://github.com/tu-usuario/DepositoApp.git
cd DepositoApp
```

#### **2. Configurar variables de entorno**
```bash
cp .env.example .env
# Editar .env con tus valores de producción
```

#### **3. Iniciar con Docker Compose**
```bash
docker-compose up -d
```

La aplicación estará disponible en: **http://localhost:8000**

#### **4. Crear superusuario (primera vez)**
```bash
docker-compose exec web python manage.py createsuperuser
```

#### **5. Acceder a la aplicación**
- **URL**: http://localhost:8000
- **Admin Django**: http://localhost:8000/admin
- Credenciales: Las que ingresaste en el paso 4

---

## 📊 Flujo de Negocio

```
ENTRADA DE PEDIDO
    ↓
Supervisor crea el pedido (PENDIENTE)
    ↓
Operador recibe el pedido
    ↓
Cambiar estado → EN_PREPARACION
    ↓
Operador verifica líneas
    ↓
Cambiar estado → COMPLETADO
(Líneas se resetean para re-verificación del Supervisor)
    ↓
Supervisor verifica las líneas (escaneando o a mano)
    ↓
Cambiar estado → DESPACHADO
    ↓
Stock se deduce (validación concurrente)
    ↓
Pedido completado ✓
```

---

## 🏛️ Estructura del Proyecto

```
DepositoApp/
├── manage.py                 # Punto de entrada Django
├── requirements.txt          # Dependencias Python
├── docker-compose.yml        # Orquestación de servicios
├── .env.example              # Variables de entorno (plantilla)
│
├── mysite/                   # Configuración del proyecto
│   ├── settings.py           # Configuración Django
│   ├── urls.py               # Rutas principales
│   ├── wsgi.py               # Servidor WSGI
│   └── asgi.py               # Servidor ASGI
│
└── myapp/                    # Aplicación principal
    ├── models.py             # Modelos: Usuario, Pedido, Stock, etc.
    ├── forms.py              # Formularios Django
    ├── barcodes.py           # Generación y búsqueda de códigos de barras
    ├── etiquetas.py          # PDF de etiquetas
    ├── permissions.py        # Lógica de permisos centralizada
    ├── decorators.py         # Decoradores reutilizables
    │
    ├── views/                # Vistas organizadas por dominio
    │   ├── pedidos.py        # Gestión de pedidos
    │   ├── stock.py          # Movimientos de stock
    │   ├── productos.py      # Catálogo de productos
    │   └── codigos.py        # Búsqueda por código de barras
    │
    ├── templates/myapp/      # Templates HTML con Bootstrap 5
    │   ├── base.html         # Template base
    │   ├── pedidos.html      # Listado de pedidos
    │   ├── detalle_pedido.html
    │   ├── crear_pedido.html
    │   └── ...
    │
    ├── tests/                # Suite de pruebas
    │   ├── base.py           # Clase base con factories
    │   ├── test_pedidos.py   # Tests de transiciones de estado
    │   └── test_stock.py     # Tests de inventario
    │
    └── migrations/           # Migraciones de BD (11 migraciones)
```

---

## 🔑 Modelos Principales

### **Usuario** (Extendido de `AbstractUser`)
```python
Roles disponibles:
- Admin (acceso total)
- Supervisor (crea, verifica y despacha pedidos)
- Operador (prepara pedidos, verifica líneas)
```

### **Pedido**
```python
Estados: Pendiente → En Preparación → Completado → Despachado / Cancelado
Prioridades: Baja, Media, Alta, Urgente
Tipos Entrega: Retiro en local / Entrega en puerta
Campos: usuario, nombre_cliente, fecha_pedido, observaciones, etc.
```

### **DetallePedido** (Líneas del pedido)
```python
Estados por línea: Pendiente, Completado, Parcial, Despachado, Cancelado
Tracking: cantidad_solicitada vs cantidad_despachada
```

### **StockInventario**
```python
OneToOne con Producto
Campos: cantidad_disponible, ubicacion, ultima_actualizacion
```

### **MovimientoStock**
```python
Auditado (usuario, fecha, tipo)
Tipos: Entrada, Salida, Ajuste
```

### **Producto**
```python
codigo_barras: único; si se deja vacío se genera un EAN-13 interno (prefijos 20-29)
```

### **Auditoria**
```python
Registro inmutable de acciones críticas
Acciones: Cambio de estado, Descuento de stock, Generación de código de barras, Movimiento stock
```

---

## ✅ Ejemplo de Tests

La suite de pruebas valida:

```python
# Tests de transiciones de estado
✓ Operador puede cambiar pendiente → en_preparacion
✓ Operador no puede saltar a completado sin verificar líneas
✓ Supervisor puede despachar con líneas completadas
✓ Supervisor puede crear pedidos

# Tests de permisos
✓ Operador no puede crear ni editar pedidos
✓ Admin ve todos los pedidos

# Tests de inventario
✓ Deducción correcta de stock en despacho
✓ Protección contra race conditions (select_for_update)
✓ Validación de stock mínimo
```

**Ejecutar tests:**
```bash
docker-compose exec web python manage.py test myapp.tests
```

---

## 🔐 Seguridad

- ✅ Autenticación requerida en todas las vistas
- ✅ CSRF protection habilitada
- ✅ Validación de permisos en capas (decorador + vista + BD)
- ✅ SQL injection prevenida (Django ORM)
- ✅ Concurrencia manejada con transacciones atómicas
- ✅ Audit trail completo de operaciones críticas
- ✅ Variables sensibles en `.env` (nunca en código)
- ✅ Hashing de contraseñas con algoritmo PBKDF2

---

## 📈 Mejoras Futuras

- [ ] API REST con Django REST Framework (para móvil)
- [ ] Mejoras de diseño front-end
- [ ] Dashboard de analytics (ventas, movimientos, KPIs)
- [ ] Notificaciones por email/SMS
- [ ] App móvil nativa (React Native)
- [ ] Exportación de reportes (PDF, Excel)
- [ ] Multi-sucursal / multi-almacén
- [ ] Reporte de trazabilidad de productos

---

## 🎓 Contexto Académico

Este proyecto fue desarrollado como parte del curso **"Proyecto y Construcción de Sistemas"** de la Universidad de la Integración de las Américas (UNIDA).

Conceptos demostrados:
- Ingeniería de software con ciclo completo (análisis, diseño, implementación, testing)
- Seguridad y permisos granulares
- Testing unitario e integración
- Control de versiones y CI/CD ready
- Containerización y despliegue

---

## 👨‍💻 Sobre el Autor

**Carlos Gómez** — Estudiante de Ingenieria en Sistemas (UNIDA, Paraguay)

- 🔧 Fullstack Python/Django developer en formación
- 🏢 Experiencia con sistemas reales de gestión de almacén
- 📚 Enfocado en la arquitectura limpia y seguridad
- 🎯 En búsqueda de oportunidades en empresas tech

**Portfolio:**
- 🌐 [GitHub](https://github.com/calojadev)
- 💼 LinkedIn: www.linkedin.com/in/carlos-gómez-83216a265
- ✉️ Email: caloja1604@gmail.com

---

**Última actualización**: Julio 2026  
**Estado del proyecto**: Listo para producción, mucho por mejorar. ✅
