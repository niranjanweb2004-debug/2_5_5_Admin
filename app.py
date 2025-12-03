# # app.py
# """
# ShopManager SaaS Platform - Multi-tenant with Admin Dashboard
# Run:
#   pip install flask flask-login flask-sqlalchemy pandas reportlab
#   python app.py
# """
# import os, uuid, json, re, base64
# from datetime import datetime, timedelta
# from functools import wraps
# from io import BytesIO

# from flask import (Flask, render_template, request, redirect, url_for,
#                    flash, send_file, jsonify)
# from flask_sqlalchemy import SQLAlchemy
# from flask_login import (LoginManager, login_user, logout_user, login_required,
#                          current_user, UserMixin)
# from werkzeug.security import generate_password_hash, check_password_hash
# import pandas as pd
# from reportlab.lib.pagesizes import A6, landscape
# from reportlab.pdfgen import canvas
# from reportlab.lib.units import mm

# # ---------- CONFIG ----------
# BASE_DIR = os.path.abspath(os.path.dirname(__file__))
# TEMPLATES_DIR = os.path.join(BASE_DIR, 'templates')
# STATIC_DIR = os.path.join(BASE_DIR, 'static')
# DB_PATH = os.path.join(BASE_DIR, 'store.db')
# SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-change-me')

# os.makedirs(TEMPLATES_DIR, exist_ok=True)
# os.makedirs(STATIC_DIR, exist_ok=True)
# os.makedirs(os.path.join(STATIC_DIR, 'css'), exist_ok=True)
# os.makedirs(os.path.join(STATIC_DIR, 'js'), exist_ok=True)

# app = Flask(__name__, template_folder=TEMPLATES_DIR, static_folder=STATIC_DIR)
# app.config['SECRET_KEY'] = SECRET_KEY
# app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{DB_PATH}"
# app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
# db = SQLAlchemy(app)
# login = LoginManager(app)
# login.login_view = 'login'

# # ---------- HELPERS & MODELS ----------
# def gen_id(prefix):
#     return f"{prefix}-{uuid.uuid4().hex[:8]}"

# class RoleEnum:
#     SUPER_ADMIN = "super_admin"
#     ADMIN = "admin"
#     CASHIER = "cashier"

# class SubscriptionStatus:
#     ACTIVE = "active"
#     EXPIRED = "expired"
#     CANCELLED = "cancelled"

# # MULTI-TENANT MODELS
# class Tenant(db.Model):
#     """Har shop owner ka separate tenant"""
#     __tablename__ = 'tenants'
    
#     tenant_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("T"))
#     shop_name = db.Column(db.String(255), nullable=False)
#     owner_name = db.Column(db.String(255), nullable=False)
    
#     # Shop Details
#     shop_category = db.Column(db.String(100), nullable=False)  # 'clothing', 'medical', 'electronics', 'grocery'
#     shop_address = db.Column(db.Text)
#     city = db.Column(db.String(100))
#     pincode = db.Column(db.String(10))
    
#     # Contact Info
#     mobile = db.Column(db.String(15), unique=True, nullable=False)
#     email = db.Column(db.String(255), unique=True, nullable=False)
#     gst_number = db.Column(db.String(20))
    
#     # Subscription
#     subscription_plan = db.Column(db.String(50), default='basic')  # 'basic', 'professional', 'enterprise'
#     subscription_status = db.Column(db.String(20), default='active')
#     subscription_start = db.Column(db.DateTime, default=datetime.utcnow)
#     subscription_end = db.Column(db.DateTime)
    
#     # Business Metrics (for admin analytics)
#     total_sales_count = db.Column(db.Integer, default=0)
#     total_revenue = db.Column(db.Float, default=0.0)
#     total_customers = db.Column(db.Integer, default=0)
#     total_products = db.Column(db.Integer, default=0)
    
#     created_at = db.Column(db.DateTime, default=datetime.utcnow)
#     updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

# class User(UserMixin, db.Model):
#     __tablename__ = 'users'
#     user_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("U"))
    
#     # Tenant relationship
#     tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'))
    
#     name = db.Column(db.String(100))
#     email = db.Column(db.String(200), unique=True, index=True, nullable=False)
#     password_hash = db.Column(db.String(200), nullable=False)
#     role = db.Column(db.String(20), default=RoleEnum.CASHIER)
#     profile_picture = db.Column(db.Text)
#     created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
#     def get_id(self): return self.user_id
#     def set_password(self, password): self.password_hash = generate_password_hash(password)
#     def check_password(self, password): return check_password_hash(self.password_hash, password)

# class Subscription(db.Model):
#     __tablename__ = 'subscriptions'
#     subscription_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("SUB"))
#     user_id = db.Column(db.String, db.ForeignKey('users.user_id'), nullable=False)
#     tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
#     plan = db.Column(db.String(50), nullable=False)
#     start_date = db.Column(db.DateTime, default=datetime.utcnow)
#     end_date = db.Column(db.DateTime, nullable=False)
#     status = db.Column(db.String(20), default=SubscriptionStatus.ACTIVE)
    
#     def is_active(self):
#         now = datetime.utcnow()
#         return self.status == SubscriptionStatus.ACTIVE and self.end_date >= now
    
#     def days_left(self):
#         delta = self.end_date - datetime.utcnow()
#         return max(delta.days, 0)

# class Customer(db.Model):
#     __tablename__ = 'customers'
#     customer_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("C"))
#     tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
#     name = db.Column(db.String(200), nullable=False, index=True)
#     phone = db.Column(db.String(50), nullable=True, index=True)
#     created_at = db.Column(db.DateTime, default=datetime.utcnow)
#     sales = db.relationship('Sale', backref='customer', lazy=True)
#     payments = db.relationship('Payment', backref='customer', lazy=True)

#     def balance(self):
#         total_sales = db.session.query(db.func.coalesce(db.func.sum(Sale.total_price),0.0)).filter(
#             Sale.customer_id==self.customer_id, Sale.tenant_id==self.tenant_id
#         ).scalar() or 0.0
#         total_paid = db.session.query(db.func.coalesce(db.func.sum(Payment.amount),0.0)).filter(
#             Payment.customer_id==self.customer_id
#         ).scalar() or 0.0
#         return round(total_sales - total_paid, 2)

# class Product(db.Model):
#     __tablename__ = 'products'
#     product_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("P"))
#     tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
#     name = db.Column(db.String(200), nullable=False, index=True)
#     price = db.Column(db.Float, nullable=False)
#     purchase_price = db.Column(db.Float, nullable=True)
#     quantity_in_stock = db.Column(db.Integer, default=0, index=True)
#     category = db.Column(db.String(100))
#     created_at = db.Column(db.DateTime, default=datetime.utcnow)
#     updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

# class Sale(db.Model):
#     __tablename__ = 'sales'
#     sale_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("S"))
#     tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
#     sale_datetime = db.Column(db.DateTime, default=datetime.utcnow)
#     total_price = db.Column(db.Float, nullable=False)
#     total_cost = db.Column(db.Float, nullable=True)
#     cashier_id = db.Column(db.String, db.ForeignKey('users.user_id'), nullable=True)
#     customer_id = db.Column(db.String, db.ForeignKey('customers.customer_id'), nullable=True)
#     comments = db.Column(db.String, nullable=True)
#     items = db.relationship('SaleItem', backref='sale', cascade='all, delete-orphan')
#     payments = db.relationship('Payment', backref='sale', lazy=True)

#     def amount_paid(self):
#         s = db.session.query(db.func.coalesce(db.func.sum(Payment.amount),0.0)).filter(
#             Payment.sale_id==self.sale_id
#         ).scalar() or 0.0
#         return round(s, 2)
    
#     def due_amount(self):
#         return round(self.total_price - self.amount_paid(), 2)

# class SaleItem(db.Model):
#     __tablename__ = 'sale_items'
#     id = db.Column(db.Integer, primary_key=True)
#     sale_id = db.Column(db.String, db.ForeignKey('sales.sale_id'))
#     product_id = db.Column(db.String, db.ForeignKey('products.product_id'))
#     tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
#     product_name = db.Column(db.String(200))
#     quantity_sold = db.Column(db.Integer, nullable=False)
#     unit_price = db.Column(db.Float, nullable=False)
#     unit_cost = db.Column(db.Float, nullable=True)
#     line_total = db.Column(db.Float, nullable=False)

# class Payment(db.Model):
#     __tablename__ = 'payments'
#     payment_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("PAY"))
#     tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
#     customer_id = db.Column(db.String, db.ForeignKey('customers.customer_id'), nullable=True)
#     sale_id = db.Column(db.String, db.ForeignKey('sales.sale_id'), nullable=True)
#     amount = db.Column(db.Float, nullable=False)
#     method = db.Column(db.String(50), nullable=True)
#     note = db.Column(db.String, nullable=True)
#     created_at = db.Column(db.DateTime, default=datetime.utcnow)

# with app.app_context():
#     db.create_all()

# # ---------- LOGIN & AUTH ----------
# @login.user_loader
# def load_user(user_id):
#     return User.query.get(user_id)

# def subscription_required(f):
#     @wraps(f)
#     def wrapped(*args, **kwargs):
#         if current_user.role == RoleEnum.SUPER_ADMIN:
#             return f(*args, **kwargs)
#         sub = Subscription.query.filter_by(tenant_id=current_user.tenant_id).first()
#         if not sub or not sub.is_active():
#             flash("This feature requires an active subscription. You get a free 7-day trial on registration.", "warning")
#             return redirect(url_for('subscription'))
#         return f(*args, **kwargs)
#     return wrapped

# def super_admin_required(f):
#     @wraps(f)
#     def wrapped(*args, **kwargs):
#         if current_user.role != RoleEnum.SUPER_ADMIN:
#             flash("Access denied - Super Admin only", "danger")
#             return redirect(url_for('dashboard'))
#         return f(*args, **kwargs)
#     return wrapped

# def get_current_tenant_id():
#     if current_user.role == RoleEnum.SUPER_ADMIN:
#         return None
#     return current_user.tenant_id

# # ---------- TEMPLATES & STATIC AUTO-BUILDER ----------
# def ensure_files():
#     files = {
#         'base.html': BASE_HTML,
#         'dashboard.html': DASHBOARD_HTML,
#         'products.html': PRODUCTS_HTML,
#         'product_form.html': PRODUCT_FORM_HTML,
#         'product_lookup.html': PRODUCT_LOOKUP_HTML,
#         'sales.html': SALES_HTML,
#         'sale_form.html': SALE_FORM_HTML,
#         'invoice.html': INVOICE_HTML,
#         'login.html': LOGIN_HTML,
#         'register.html': REGISTER_HTML,
#         'subscription.html': SUBSCRIPTION_HTML,
#         'profile.html': PROFILE_HTML,
#         'customers.html': CUSTOMERS_HTML,
#         'customer_view.html': CUSTOMER_VIEW_HTML,
#         'search_customers.html': SEARCH_CUSTOMERS_HTML,
#         'customers_due.html': CUSTOMERS_DUE_HTML,
#         'customers_advance.html': CUSTOMERS_ADVANCE_HTML,
#         'admin_dashboard.html': ADMIN_DASHBOARD_HTML,
#         'admin_shops_list.html': ADMIN_SHOPS_LIST_HTML,
#         'admin_shop_detail.html': ADMIN_SHOP_DETAIL_HTML
#     }
    
#     for name, content in files.items():
#         path = os.path.join(TEMPLATES_DIR, name)
#         with open(path, 'w', encoding='utf-8') as f:
#             f.write(content)
    
#     css_path = os.path.join(STATIC_DIR, 'css', 'custom.css')
#     with open(css_path, 'w', encoding='utf-8') as f:
#         f.write(CSS_CONTENT)
    
#     js_path = os.path.join(STATIC_DIR, 'js', 'sale_cart.js')
#     with open(js_path, 'w', encoding='utf-8') as f:
#         f.write(SALE_CART_JS)
    
#     dash_js = os.path.join(STATIC_DIR, 'js', 'dashboard.js')
#     with open(dash_js, 'w', encoding='utf-8') as f:
#         f.write(DASHBOARD_JS)

# # ---------- TEMPLATES CONTENT ----------
# BASE_HTML = '''<!doctype html>
# <html lang="en">
# <head>
#     <meta charset="utf-8">
#     <title>ShopManager - {% block title %}{% endblock %}</title>
#     <meta name="viewport" content="width=device-width, initial-scale=1">
#     <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
#     <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
#     <link rel="stylesheet" href="{{ url_for('static', filename='css/custom.css') }}">
# </head>
# <body>
#     <nav class="navbar navbar-expand-lg navbar-dark bg-primary">
#         <div class="container-fluid">
#             <a class="navbar-brand fw-bold" href="{{ url_for('dashboard') }}">
#                 <span class="d-none d-sm-inline">🏪 ShopManager</span>
#                 <span class="d-inline d-sm-none">🏪 SM</span>
#             </a>
            
#             <div class="d-none d-lg-flex ms-auto">
#                 {% if current_user.is_authenticated %}
#                 <span class="navbar-text me-3 text-white">
#                     <small>Hi, {{ current_user.name }}</small>
#                     {% if current_user.role == 'super_admin' %}
#                     <span class="badge bg-warning ms-1">Super Admin</span>
#                     {% endif %}
#                 </span>
#                 <a class="btn btn-outline-light btn-sm me-2" href="{{ url_for('subscription') }}">
#                     <small>📅 Subscription</small>
#                 </a>
#                 <a class="btn btn-outline-light btn-sm me-2" href="{{ url_for('profile') }}">
#                     <small>👤 Profile</small>
#                 </a>
#                 <a class="btn btn-light btn-sm" href="{{ url_for('logout') }}">
#                     <small>🚪 Logout</small>
#                 </a>
#                 {% else %}
#                 <a class="btn btn-light btn-sm" href="{{ url_for('login') }}">🔐 Login</a>
#                 {% endif %}
#             </div>

#             <button class="navbar-toggler d-lg-none" type="button" data-bs-toggle="offcanvas" data-bs-target="#mobileSidebar">
#                 <span class="navbar-toggler-icon"></span>
#             </button>
#         </div>
#     </nav>

#     <div class="container-fluid">
#         <div class="row">
#             <!-- Mobile Sidebar -->
#             <div class="offcanvas offcanvas-start d-lg-none" tabindex="-1" id="mobileSidebar">
#                 <div class="offcanvas-header bg-primary text-white">
#                     <div class="d-flex align-items-center w-100">
#                         {% if current_user.is_authenticated %}
#                         <div class="me-3">
#                             {% if current_user.profile_picture %}
#                             <img src="{{ current_user.profile_picture }}" class="rounded-circle" style="width: 50px; height: 50px; object-fit: cover;">
#                             {% else %}
#                             <div class="bg-light rounded-circle d-flex align-items-center justify-content-center" style="width: 50px; height: 50px;">
#                                 <span class="text-primary fw-bold fs-6">{{ current_user.name[0]|upper }}</span>
#                             </div>
#                             {% endif %}
#                         </div>
#                         <div class="flex-grow-1">
#                             <h6 class="offcanvas-title mb-1">{{ current_user.name }}</h6>
#                             <small class="opacity-75 d-block">{{ current_user.email }}</small>
#                             <div class="mt-1">
#                                 {% if current_user.role == 'super_admin' %}
#                                 <span class="badge bg-warning">Super Admin</span>
#                                 {% else %}
#                                     {% set sub = current_user.tenant.subscriptions[0] if current_user.tenant and current_user.tenant.subscriptions %}
#                                     {% if sub and sub.is_active() %}
#                                     <span class="badge bg-success">✅ Active</span>
#                                     <small class="d-block">📅 {{ sub.end_date.strftime('%d/%m/%Y') }}</small>
#                                     {% else %}
#                                     <span class="badge bg-warning">❌ Inactive</span>
#                                     {% endif %}
#                                 {% endif %}
#                             </div>
#                         </div>
#                         {% endif %}
#                     </div>
#                     <button type="button" class="btn-close btn-close-white" data-bs-dismiss="offcanvas"></button>
#                 </div>
                
#                 <div class="offcanvas-body p-0">
#                     <div class="p-3 border-bottom bg-light">
#                         <div class="row g-2">
#                             <div class="col-6">
#                                 <a class="btn btn-outline-primary w-100 btn-sm" href="{{ url_for('subscription') }}">
#                                     📅 Subscription
#                                 </a>
#                             </div>
#                             <div class="col-6">
#                                 <a class="btn btn-outline-primary w-100 btn-sm" href="{{ url_for('profile') }}">
#                                     👤 Profile
#                                 </a>
#                             </div>
#                             <div class="col-12 mt-2">
#                                 <a class="btn btn-danger w-100 btn-sm" href="{{ url_for('logout') }}">
#                                     🚪 Logout
#                                 </a>
#                             </div>
#                         </div>
#                     </div>

#                     <nav class="nav flex-column">
#                         {% if current_user.role == 'super_admin' %}
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'admin_dashboard' %}active{% endif %}" href="{{ url_for('admin_dashboard') }}">👑 Admin Dashboard</a>
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'admin_shops_list' %}active{% endif %}" href="{{ url_for('admin_shops_list') }}">🏪 All Shops</a>
#                         <div class="dropdown-divider mx-3"></div>
#                         {% endif %}
                        
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'dashboard' %}active{% endif %}" href="{{ url_for('dashboard') }}">📊 Dashboard</a>
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'products' %}active{% endif %}" href="{{ url_for('products') }}">📦 Products</a>
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'product_lookup' %}active{% endif %}" href="{{ url_for('product_lookup') }}">🔍 Product Lookup</a>
#                         <div class="dropdown-divider mx-3"></div>
#                         <a class="nav-link sidebar-link {% if request.endpoint in ['sales', 'new_sale'] %}active{% endif %}" href="{{ url_for('sales') }}">💰 Sales / Billing</a>
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'new_sale' %}active{% endif %}" href="{{ url_for('new_sale') }}">🛒 New Sale</a>
#                         <div class="dropdown-divider mx-3"></div>
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'customers' %}active{% endif %}" href="{{ url_for('customers') }}">👥 Customer History</a>
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'search_customers' %}active{% endif %}" href="{{ url_for('search_customers') }}">🔎 Search Customer</a>
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'customers_due' %}active{% endif %}" href="{{ url_for('customers_due') }}">⏰ Customers with Due</a>
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'customers_advance' %}active{% endif %}" href="{{ url_for('customers_advance') }}">💳 Customers with Advance</a>
#                         <div class="dropdown-divider mx-3"></div>
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'export_products' %}active{% endif %}" href="{{ url_for('export_products') }}">📤 Export Products</a>
#                         <a class="nav-link sidebar-link {% if request.endpoint == 'export_sales' %}active{% endif %}" href="{{ url_for('export_sales') }}">📥 Export Sales</a>
#                     </nav>
#                 </div>
#             </div>

#             <!-- Desktop Sidebar -->
#             <nav class="col-lg-2 bg-light sidebar py-3 d-none d-lg-block">
#                 <div class="text-center mb-4">
#                     {% if current_user.is_authenticated %}
#                     {% if current_user.profile_picture %}
#                     <img src="{{ current_user.profile_picture }}" class="rounded-circle mb-2" style="width: 60px; height: 60px; object-fit: cover;">
#                     {% else %}
#                     <div class="bg-primary rounded-circle d-inline-flex align-items-center justify-content-center mb-2" style="width: 60px; height: 60px;">
#                         <span class="text-white fw-bold fs-5">{{ current_user.name[0]|upper }}</span>
#                     </div>
#                     {% endif %}
#                     <h6 class="mb-1">{{ current_user.name }}</h6>
#                     <small class="text-muted">{{ current_user.email }}</small>
#                     <div class="mt-2">
#                         {% if current_user.role == 'super_admin' %}
#                         <span class="badge bg-warning">Super Admin</span>
#                         {% else %}
#                             {% set sub = current_user.tenant.subscriptions[0] if current_user.tenant and current_user.tenant.subscriptions %}
#                             {% if sub and sub.is_active() %}
#                             <span class="badge bg-success">✅ Active</span>
#                             <small class="text-muted d-block">📅 {{ sub.end_date.strftime('%d/%m/%Y') }}</small>
#                             {% else %}
#                             <span class="badge bg-warning">❌ Inactive</span>
#                             {% endif %}
#                         {% endif %}
#                     </div>
#                     {% endif %}
#                 </div>

#                 <ul class="nav flex-column">
#                     {% if current_user.role == 'super_admin' %}
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'admin_dashboard' %}active{% endif %}" href="{{ url_for('admin_dashboard') }}">👑 Admin Dashboard</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'admin_shops_list' %}active{% endif %}" href="{{ url_for('admin_shops_list') }}">🏪 All Shops</a></li>
#                     <li class="nav-item"><div class="dropdown-divider mx-3 my-2"></div></li>
#                     {% endif %}
                    
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'dashboard' %}active{% endif %}" href="{{ url_for('dashboard') }}">📊 Dashboard</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'products' %}active{% endif %}" href="{{ url_for('products') }}">📦 Products</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'product_lookup' %}active{% endif %}" href="{{ url_for('product_lookup') }}">🔍 Product Lookup</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint in ['sales', 'new_sale'] %}active{% endif %}" href="{{ url_for('sales') }}">💰 Sales / Billing</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'new_sale' %}active{% endif %}" href="{{ url_for('new_sale') }}">🛒 New Sale</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'customers' %}active{% endif %}" href="{{ url_for('customers') }}">👥 Customer History</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'search_customers' %}active{% endif %}" href="{{ url_for('search_customers') }}">🔎 Search Customer</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'customers_due' %}active{% endif %}" href="{{ url_for('customers_due') }}">⏰ Customers with Due</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'customers_advance' %}active{% endif %}" href="{{ url_for('customers_advance') }}">💳 Customers with Advance</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'export_products' %}active{% endif %}" href="{{ url_for('export_products') }}">📤 Export Products</a></li>
#                     <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'export_sales' %}active{% endif %}" href="{{ url_for('export_sales') }}">📥 Export Sales</a></li>
#                 </ul>
#             </nav>

#             <!-- Main Content -->
#             <main class="col-12 col-lg-10 py-3 py-lg-4">
#                 {% block page_header %}
#                 <!-- Header only shown on specific pages -->
#                 {% if request.endpoint not in ['product_lookup', 'customers', 'customers_due', 'customers_advance'] %}
#                 <div class="page-header mb-4">
#                     <div class="d-flex justify-content-between align-items-center">
#                         <div>
#                             <h2 class="h4 mb-1">{% block page_title %}{% endblock %}</h2>
#                             <nav aria-label="breadcrumb">
#                                 <ol class="breadcrumb mb-0 small">
#                                     <li class="breadcrumb-item"><a href="{{ url_for('dashboard') }}" class="text-decoration-none">Dashboard</a></li>
#                                     <li class="breadcrumb-item active">{% block breadcrumb %}{% endblock %}</li>
#                                 </ol>
#                             </nav>
#                         </div>
#                         {% block page_actions %}{% endblock %}
#                     </div>
#                 </div>
#                 {% endif %}
#                 {% endblock %}

#                 {% with messages = get_flashed_messages(with_categories=true) %}
#                     {% if messages %}
#                         {% for cat, msg in messages %}
#                             <div class="alert alert-{{ cat }} alert-dismissible fade show" role="alert">
#                                 {{ msg }}
#                                 <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
#                             </div>
#                         {% endfor %}
#                     {% endif %}
#                 {% endwith %}
                
#                 {% block content %}{% endblock %}
#             </main>
#         </div>
#     </div>

#     <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js"></script>
#     <script src="{{ url_for('static', filename='js/dashboard.js') }}"></script>
# </body>
# </html>'''

# # ... (REST OF THE TEMPLATES WILL BE SIMILAR BUT WITH TENANT FILTERING)
# # Due to character limits, I'll show key templates. Others follow similar pattern.

# DASHBOARD_HTML = '''{% extends "base.html" %}
# {% block title %}Dashboard{% endblock %}
# {% block page_title %}Dashboard{% endblock %}
# {% block breadcrumb %}Dashboard{% endblock %}
# {% block content %}
# <div class="row g-2 mb-4">
#     <div class="col-6 col-md-3">
#         <div class="card dashboard-card h-100">
#             <div class="card-body p-3">
#                 <h6 class="card-title text-muted small">Revenue (Total)</h6>
#                 <h4 class="text-primary mb-1">₹ {{ '%.2f'|format(total_revenue or 0.0) }}</h4>
#                 <small class="text-muted">Profit: ₹ {{ '%.2f'|format(total_profit or 0.0) }}</small>
#             </div>
#         </div>
#     </div>
#     <div class="col-6 col-md-3">
#         <div class="card dashboard-card h-100">
#             <div class="card-body p-3">
#                 <h6 class="card-title text-muted small">Items Sold</h6>
#                 <h4 class="text-success mb-1">{{ total_items_sold or 0 }}</h4>
#                 <small class="text-muted">Total bills: {{ total_bills or 0 }}</small>
#             </div>
#         </div>
#     </div>
#     <div class="col-12 col-md-6">
#         <div class="card dashboard-card h-100">
#             <div class="card-body p-3">
#                 <h6 class="card-title text-muted small">Low Stock Alert</h6>
#                 {% if low_stock %}
#                     <div class="table-responsive">
#                         <table class="table table-sm table-borderless mb-0">
#                             <tbody>
#                                 {% for p in low_stock %}
#                                 <tr>
#                                     <td class="small">{{ p.name }}</td>
#                                     <td class="text-end"><span class="badge bg-warning">{{ p.quantity_in_stock }}</span></td>
#                                 </tr>
#                                 {% endfor %}
#                             </tbody>
#                         </table>
#                     </div>
#                 {% else %}
#                     <p class="text-success mb-0 small">✅ No low stock items</p>
#                 {% endif %}
#             </div>
#         </div>
#     </div>
# </div>

# <div class="row g-3">
#     <div class="col-12 col-lg-6">
#         <div class="card">
#             <div class="card-body">
#                 <h6 class="card-title">Sales Trend (Last 30 Days)</h6>
#                 <div class="chart-container">
#                     <canvas id="revenueChart"></canvas>
#                 </div>
#             </div>
#         </div>
#     </div>
#     <div class="col-12 col-lg-6">
#         <div class="card">
#             <div class="card-body">
#                 <h6 class="card-title">Best Selling Products</h6>
#                 <div class="chart-container">
#                     <canvas id="bestChart"></canvas>
#                 </div>
#             </div>
#         </div>
#     </div>
# </div>
# {% endblock %}'''

# ADMIN_DASHBOARD_HTML = '''{% extends "base.html" %}
# {% block title %}Admin Dashboard{% endblock %}
# {% block page_title %}👑 Super Admin Dashboard{% endblock %}
# {% block breadcrumb %}Admin Dashboard{% endblock %}
# {% block content %}
# <div class="row mb-4">
#     <!-- Overall Stats -->
#     <div class="col-md-4">
#         <div class="card bg-primary text-white">
#             <div class="card-body">
#                 <h4>{{ total_shops }}</h4>
#                 <p class="mb-0">Total Shops</p>
#             </div>
#         </div>
#     </div>
#     <div class="col-md-4">
#         <div class="card bg-success text-white">
#             <div class="card-body">
#                 <h4>{{ active_shops }}</h4>
#                 <p class="mb-0">Active Shops</p>
#             </div>
#         </div>
#     </div>
#     <div class="col-md-4">
#         <div class="card bg-info text-white">
#             <div class="card-body">
#                 <h4>₹{{ "%.2f"|format(total_revenue) }}</h4>
#                 <p class="mb-0">Total Revenue</p>
#             </div>
#         </div>
#     </div>
# </div>

# <div class="row">
#     <!-- Shop Categories -->
#     <div class="col-md-6">
#         <div class="card">
#             <div class="card-body">
#                 <h5 class="card-title">Shop Categories</h5>
#                 <div class="table-responsive">
#                     <table class="table table-sm">
#                         <thead>
#                             <tr>
#                                 <th>Category</th>
#                                 <th class="text-end">Shops</th>
#                                 <th class="text-end">Action</th>
#                             </tr>
#                         </thead>
#                         <tbody>
#                             {% for category, count in category_stats %}
#                             <tr>
#                                 <td>
#                                     {% if category == 'clothing' %}👕 Clothing
#                                     {% elif category == 'medical' %}💊 Medical  
#                                     {% elif category == 'electronics' %}📱 Electronics
#                                     {% elif category == 'grocery' %}🛒 Grocery
#                                     {% else %}{{ category|title }}{% endif %}
#                                 </td>
#                                 <td class="text-end">{{ count }}</td>
#                                 <td class="text-end">
#                                     <a href="{{ url_for('admin_export_by_category', category=category) }}" 
#                                        class="btn btn-sm btn-outline-primary">
#                                        Export
#                                     </a>
#                                     <a href="{{ url_for('admin_shops_list') }}?category={{ category }}" 
#                                        class="btn btn-sm btn-outline-info">
#                                        View
#                                     </a>
#                                 </td>
#                             </tr>
#                             {% endfor %}
#                         </tbody>
#                     </table>
#                 </div>
#             </div>
#         </div>
#     </div>

#     <!-- Subscription Plans -->
#     <div class="col-md-6">
#         <div class="card">
#             <div class="card-body">
#                 <h5 class="card-title">Subscription Plans</h5>
#                 <div class="table-responsive">
#                     <table class="table table-sm">
#                         <thead>
#                             <tr>
#                                 <th>Plan</th>
#                                 <th class="text-end">Shops</th>
#                                 <th class="text-end">Revenue</th>
#                             </tr>
#                         </thead>
#                         <tbody>
#                             {% for plan, count in plan_stats %}
#                             <tr>
#                                 <td>
#                                     {% if plan == 'basic' %}🥉 Basic
#                                     {% elif plan == 'professional' %}🥈 Professional
#                                     {% elif plan == 'enterprise' %}🥇 Enterprise
#                                     {% else %}{{ plan|title }}{% endif %}
#                                 </td>
#                                 <td class="text-end">{{ count }}</td>
#                                 <td class="text-end">
#                                     ₹{{ "%.2f"|format(calculate_plan_revenue(plan)) }}
#                                 </td>
#                             </tr>
#                             {% endfor %}
#                         </tbody>
#                     </table>
#                 </div>
#             </div>
#         </div>
#     </div>
# </div>

# <!-- Recent Shops -->
# <div class="row mt-4">
#     <div class="col-12">
#         <div class="card">
#             <div class="card-body">
#                 <div class="d-flex justify-content-between align-items-center">
#                     <h5 class="card-title">Recently Joined Shops</h5>
#                     <a href="{{ url_for('admin_shops_list') }}" class="btn btn-sm btn-primary">View All Shops</a>
#                 </div>
#                 <div class="table-responsive">
#                     <table class="table table-striped">
#                         <thead>
#                             <tr>
#                                 <th>Shop Name</th>
#                                 <th>Category</th>
#                                 <th>Owner</th>
#                                 <th>Mobile</th>
#                                 <th>Plan</th>
#                                 <th>Revenue</th>
#                                 <th>Joined</th>
#                                 <th>Actions</th>
#                             </tr>
#                         </thead>
#                         <tbody>
#                             {% for shop in recent_shops %}
#                             <tr>
#                                 <td>{{ shop.shop_name }}</td>
#                                 <td>
#                                     <span class="badge bg-secondary">{{ shop.shop_category|title }}</span>
#                                 </td>
#                                 <td>{{ shop.owner_name }}</td>
#                                 <td>{{ shop.mobile }}</td>
#                                 <td>
#                                     <span class="badge 
#                                         {% if shop.subscription_plan == 'basic' %}bg-primary
#                                         {% elif shop.subscription_plan == 'professional' %}bg-success
#                                         {% elif shop.subscription_plan == 'enterprise' %}bg-warning
#                                         {% else %}bg-secondary{% endif %}">
#                                         {{ shop.subscription_plan|title }}
#                                     </span>
#                                 </td>
#                                 <td>₹{{ "%.2f"|format(shop.total_revenue) }}</td>
#                                 <td>{{ shop.created_at.strftime('%d/%m/%Y') }}</td>
#                                 <td>
#                                     <a href="{{ url_for('admin_shop_detail', tenant_id=shop.tenant_id) }}" 
#                                        class="btn btn-sm btn-outline-primary">View</a>
#                                 </td>
#                             </tr>
#                             {% endfor %}
#                         </tbody>
#                     </table>
#                 </div>
#             </div>
#         </div>
#     </div>
# </div>
# {% endblock %}'''

# # ... (OTHER TEMPLATES FOLLOW SIMILAR PATTERN WITH TENANT FILTERING)

# CSS_CONTENT = '''/* custom.css - Same as before */
# body { 
#     font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial; 
#     font-size: 14px;
#     background-color: #f8f9fa;
# }
# .sidebar { 
#     min-height: auto; 
#     border-bottom: 1px solid #dee2e6;
# }
# @media (min-width: 992px) {
#     .sidebar { 
#         min-height: 100vh; 
#         border-bottom: none;
#         border-right: 1px solid #dee2e6;
#         box-shadow: 2px 0 4px rgba(0,0,0,0.05);
#     }
# }
# /* ... rest of CSS same as before */'''

# SALE_CART_JS = '''// sale_cart.js - Same as before'''
# DASHBOARD_JS = '''// dashboard.js - Same as before'''

# # ---------- ROUTES ----------
# @app.route('/')
# @login_required
# def dashboard():
#     if current_user.role == RoleEnum.SUPER_ADMIN:
#         return redirect(url_for('admin_dashboard'))
    
#     tenant_id = current_user.tenant_id
#     total_revenue = db.session.query(db.func.coalesce(db.func.sum(Sale.total_price),0.0)).filter(
#         Sale.tenant_id == tenant_id
#     ).scalar() or 0.0
    
#     total_cost = db.session.query(db.func.coalesce(db.func.sum(Sale.total_cost),0.0)).filter(
#         Sale.tenant_id == tenant_id
#     ).scalar() or 0.0
    
#     total_profit = total_revenue - total_cost
#     total_items_sold = db.session.query(db.func.coalesce(db.func.sum(SaleItem.quantity_sold),0)).filter(
#         SaleItem.tenant_id == tenant_id
#     ).scalar() or 0
    
#     total_bills = db.session.query(db.func.count(Sale.sale_id)).filter(
#         Sale.tenant_id == tenant_id
#     ).scalar() or 0
    
#     low_stock = Product.query.filter(
#         Product.tenant_id == tenant_id,
#         Product.quantity_in_stock <= 10
#     ).limit(50).all()
    
#     return render_template('dashboard.html', 
#                          total_revenue=total_revenue, 
#                          total_profit=total_profit,
#                          total_items_sold=total_items_sold, 
#                          total_bills=total_bills, 
#                          low_stock=low_stock)

# # MULTI-TENANT REGISTRATION
# @app.route('/register', methods=['GET','POST'])
# def register():
#     if request.method=='POST':
#         # Shop Owner Details
#         shop_name = request.form.get('shop_name','').strip()
#         owner_name = request.form.get('owner_name','').strip()
#         shop_category = request.form.get('shop_category','').strip()
#         mobile = request.form.get('mobile','').strip()
#         email = request.form.get('email','').strip().lower()
#         password = request.form.get('password','')
        
#         # Validation
#         if not all([shop_name, owner_name, shop_category, mobile, email, password]):
#             flash('All fields are required','danger')
#             return redirect(url_for('register'))
        
#         # Check if shop already exists
#         if Tenant.query.filter_by(mobile=mobile).first():
#             flash('Mobile number already registered','danger')
#             return redirect(url_for('register'))
        
#         if Tenant.query.filter_by(email=email).first():
#             flash('Email already registered','danger')
#             return redirect(url_for('register'))
        
#         # Create Tenant (Shop)
#         tenant = Tenant(
#             shop_name=shop_name,
#             owner_name=owner_name,
#             shop_category=shop_category,
#             mobile=mobile,
#             email=email,
#             subscription_plan='free-trial',
#             subscription_status='active',
#             subscription_start=datetime.utcnow(),
#             subscription_end=datetime.utcnow() + timedelta(days=7)
#         )
#         db.session.add(tenant)
#         db.session.flush()  # Get tenant_id
        
#         # Create User account
#         user = User(
#             tenant_id=tenant.tenant_id,
#             name=owner_name,
#             email=email,
#             role='admin'
#         )
#         user.set_password(password)
#         db.session.add(user)
#         db.session.flush()
        
#         # Create Subscription
#         sub = Subscription(
#             user_id=user.user_id,
#             tenant_id=tenant.tenant_id,
#             plan='free-trial',
#             start_date=datetime.utcnow(),
#             end_date=datetime.utcnow() + timedelta(days=7),
#             status=SubscriptionStatus.ACTIVE
#         )
#         db.session.add(sub)
        
#         db.session.commit()
        
#         login_user(user)
#         flash('Registration successful! 7-day free trial activated.', 'success')
#         return redirect(url_for('dashboard'))
    
#     return render_template('register.html')

# @app.route('/login', methods=['GET','POST'])
# def login():
#     if request.method=='POST':
#         email = request.form.get('email','').strip().lower()
#         pw = request.form.get('password','')
#         user = User.query.filter_by(email=email).first()
#         if user and user.check_password(pw):
#             login_user(user)
#             flash('Logged in','success')
#             return redirect(url_for('dashboard'))
#         flash('Invalid credentials','danger')
#     return render_template('login.html')

# @app.route('/logout')
# @login_required
# def logout():
#     logout_user()
#     flash('Logged out','info')
#     return redirect(url_for('login'))

# # TENANT-SPECIFIC ROUTES (Filter by tenant_id)
# @app.route('/products')
# @login_required
# def products():
#     if current_user.role == RoleEnum.SUPER_ADMIN:
#         products = Product.query.all()
#     else:
#         products = Product.query.filter_by(tenant_id=current_user.tenant_id).order_by(Product.name).all()
#     return render_template('products.html', products=products)

# @app.route('/products/add', methods=['GET','POST'])
# @login_required
# @subscription_required
# def add_product():
#     if request.method == 'POST':
#         name = request.form.get('name').strip()
#         price = float(request.form.get('price') or 0.0)
#         pp = request.form.get('purchase_price')
#         purchase_price = float(pp) if pp else None
#         qty = int(request.form.get('quantity_in_stock') or 0)
#         category = request.form.get('category')
        
#         p = Product(
#             name=name, 
#             price=price, 
#             purchase_price=purchase_price, 
#             quantity_in_stock=qty, 
#             category=category,
#             tenant_id=current_user.tenant_id
#         )
#         db.session.add(p)
#         db.session.commit()
#         flash('Product added','success')
#         return redirect(url_for('products'))
#     return render_template('product_form.html', action='Add', product=None)

# # ... SIMILAR FOR OTHER ROUTES (edit_product, delete_product, etc.)

# @app.route('/sales')
# @login_required
# @subscription_required
# def sales():
#     if current_user.role == RoleEnum.SUPER_ADMIN:
#         sales = Sale.query.order_by(Sale.sale_datetime.desc()).limit(200).all()
#     else:
#         sales = Sale.query.filter_by(tenant_id=current_user.tenant_id).order_by(Sale.sale_datetime.desc()).limit(200).all()
#     return render_template('sales.html', sales=sales)

# @app.route('/sales/new', methods=['GET','POST'])
# @login_required
# @subscription_required
# def new_sale():
#     if request.method=='POST':
#         cart_json = request.form.get('cart_json','')
#         if not cart_json:
#             flash('Cart empty', 'warning')
#             return redirect(url_for('new_sale'))
        
#         try:
#             items = json.loads(cart_json)
#         except Exception:
#             flash('Invalid cart data', 'danger')
#             return redirect(url_for('new_sale'))
        
#         if not items:
#             flash('Cart empty', 'warning')
#             return redirect(url_for('new_sale'))

#         customer_name = (request.form.get('customer_name') or '').strip()
#         customer_phone_raw = (request.form.get('customer_phone') or '').strip()
#         customer_phone = clean_phone(customer_phone_raw)
#         comments = (request.form.get('comments') or '').strip()

#         if not customer_name:
#             flash('Customer name is required', 'danger')
#             return redirect(url_for('new_sale'))
        
#         if not customer_phone:
#             flash('Customer phone is required', 'danger')
#             return redirect(url_for('new_sale'))

#         # Find or create customer
#         customer = Customer.query.filter_by(
#             phone=customer_phone, 
#             tenant_id=current_user.tenant_id
#         ).first()
        
#         if not customer:
#             customer = Customer(
#                 name=customer_name, 
#                 phone=customer_phone,
#                 tenant_id=current_user.tenant_id
#             )
#             db.session.add(customer)
#             db.session.flush()

#         # Create sale
#         sale = Sale(
#             total_price=0.0, 
#             total_cost=0.0, 
#             cashier_id=current_user.user_id,
#             customer_id=customer.customer_id, 
#             comments=comments or None,
#             tenant_id=current_user.tenant_id
#         )
#         db.session.add(sale)
#         db.session.flush()
        
#         total_price = 0.0
#         total_cost = 0.0
        
#         for it in items:
#             pid = it.get('product_id')
#             qty = int(it.get('qty') or 0)
            
#             if qty <= 0:
#                 db.session.rollback()
#                 flash('Quantity must be > 0','danger')
#                 return redirect(url_for('new_sale'))
            
#             prod = Product.query.filter_by(
#                 product_id=pid, 
#                 tenant_id=current_user.tenant_id
#             ).first()
            
#             if not prod:
#                 db.session.rollback()
#                 flash(f'Product not found: {pid}','danger')
#                 return redirect(url_for('new_sale'))
            
#             if prod.quantity_in_stock < qty:
#                 db.session.rollback()
#                 flash(f'Insufficient stock for {prod.name} (have {prod.quantity_in_stock})','danger')
#                 return redirect(url_for('new_sale'))
            
#             line_total = prod.price * qty
#             line_cost = (prod.purchase_price or 0.0) * qty
            
#             si = SaleItem(
#                 sale_id=sale.sale_id, 
#                 product_id=prod.product_id,
#                 tenant_id=current_user.tenant_id,
#                 product_name=prod.name,
#                 quantity_sold=qty, 
#                 unit_price=prod.price, 
#                 unit_cost=prod.purchase_price, 
#                 line_total=line_total
#             )
#             db.session.add(si)
#             prod.quantity_in_stock -= qty
            
#             total_price += line_total
#             total_cost += line_cost
        
#         sale.total_price = round(total_price, 2)
#         sale.total_cost = round(total_cost, 2)
        
#         # Update tenant metrics
#         tenant = Tenant.query.get(current_user.tenant_id)
#         tenant.total_sales_count += 1
#         tenant.total_revenue += sale.total_price
        
#         db.session.commit()
#         flash(f'Sale created: {sale.sale_id} (Total: ₹{sale.total_price:.2f})','success')
#         return redirect(url_for('sales'))
    
#     return render_template('sale_form.html')

# # ADMIN DASHBOARD ROUTES
# @app.route('/admin/dashboard')
# @login_required
# @super_admin_required
# def admin_dashboard():
#     # Overall Statistics
#     total_shops = Tenant.query.count()
#     active_shops = Tenant.query.filter_by(subscription_status='active').count()
#     total_revenue = db.session.query(db.func.coalesce(db.func.sum(Tenant.total_revenue), 0.0)).scalar() or 0.0
    
#     # Subscription Plans Distribution
#     plan_stats = db.session.query(
#         Tenant.subscription_plan,
#         db.func.count(Tenant.tenant_id)
#     ).group_by(Tenant.subscription_plan).all()
    
#     # Shop Categories Distribution
#     category_stats = db.session.query(
#         Tenant.shop_category,
#         db.func.count(Tenant.tenant_id)
#     ).group_by(Tenant.shop_category).all()
    
#     # Recent Shops
#     recent_shops = Tenant.query.order_by(Tenant.created_at.desc()).limit(10).all()
    
#     return render_template('admin_dashboard.html',
#                          total_shops=total_shops,
#                          active_shops=active_shops,
#                          total_revenue=total_revenue,
#                          plan_stats=plan_stats,
#                          category_stats=category_stats,
#                          recent_shops=recent_shops)

# @app.route('/admin/shops')
# @login_required
# @super_admin_required
# def admin_shops_list():
#     # Filters
#     category_filter = request.args.get('category', '')
#     plan_filter = request.args.get('plan', '')
#     status_filter = request.args.get('status', '')
    
#     query = Tenant.query
    
#     if category_filter:
#         query = query.filter(Tenant.shop_category == category_filter)
#     if plan_filter:
#         query = query.filter(Tenant.subscription_plan == plan_filter)
#     if status_filter:
#         query = query.filter(Tenant.subscription_status == status_filter)
    
#     shops = query.order_by(Tenant.created_at.desc()).all()
    
#     return render_template('admin_shops_list.html',
#                          shops=shops,
#                          category_filter=category_filter,
#                          plan_filter=plan_filter,
#                          status_filter=status_filter)

# @app.route('/admin/shops/<tenant_id>')
# @login_required
# @super_admin_required
# def admin_shop_detail(tenant_id):
#     shop = Tenant.query.get_or_404(tenant_id)
    
#     # Shop statistics
#     shop_stats = {
#         'total_products': Product.query.filter_by(tenant_id=tenant_id).count(),
#         'total_customers': Customer.query.filter_by(tenant_id=tenant_id).count(),
#         'total_sales': Sale.query.filter_by(tenant_id=tenant_id).count(),
#     }
    
#     # Recent sales
#     recent_sales = Sale.query.filter_by(tenant_id=tenant_id).order_by(
#         Sale.sale_datetime.desc()
#     ).limit(10).all()
    
#     return render_template('admin_shop_detail.html',
#                          shop=shop,
#                          shop_stats=shop_stats,
#                          recent_sales=recent_sales)

# # DATA EXPORT APIs FOR ADMIN
# @app.route('/admin/export/shops')
# @login_required
# @super_admin_required
# def admin_export_shops():
#     shops = Tenant.query.all()
    
#     data = []
#     for shop in shops:
#         data.append({
#             'shop_id': shop.tenant_id,
#             'shop_name': shop.shop_name,
#             'owner_name': shop.owner_name,
#             'shop_category': shop.shop_category,
#             'mobile': shop.mobile,
#             'email': shop.email,
#             'city': shop.city,
#             'subscription_plan': shop.subscription_plan,
#             'subscription_status': shop.subscription_status,
#             'total_revenue': shop.total_revenue,
#             'total_sales': shop.total_sales_count,
#             'joined_date': shop.created_at.strftime('%Y-%m-%d')
#         })
    
#     df = pd.DataFrame(data)
#     buf = BytesIO()
#     df.to_csv(buf, index=False)
#     buf.seek(0)
    
#     return send_file(buf, as_attachment=True, 
#                     download_name=f'all_shops_export_{datetime.now().strftime("%Y%m%d")}.csv',
#                     mimetype='text/csv')

# @app.route('/admin/export/category/<category>')
# @login_required
# @super_admin_required
# def admin_export_by_category(category):
#     shops = Tenant.query.filter_by(shop_category=category).all()
    
#     data = []
#     for shop in shops:
#         data.append({
#             'shop_id': shop.tenant_id,
#             'shop_name': shop.shop_name,
#             'owner_name': shop.owner_name,
#             'shop_category': shop.shop_category,
#             'mobile': shop.mobile,
#             'city': shop.city,
#             'subscription_plan': shop.subscription_plan,
#             'total_revenue': shop.total_revenue,
#             'total_customers': shop.total_customers,
#             'total_products': shop.total_products
#         })
    
#     df = pd.DataFrame(data)
#     buf = BytesIO()
#     df.to_csv(buf, index=False)
#     buf.seek(0)
    
#     return send_file(buf, as_attachment=True,
#                     download_name=f'{category}_shops_export_{datetime.now().strftime("%Y%m%d")}.csv',
#                     mimetype='text/csv')

# # HELPER FUNCTIONS
# def clean_phone(p):
#     if not p: return None
#     s = re.sub(r'\D','',p)
#     return s if s else None

# def calculate_plan_revenue(plan):
#     shops = Tenant.query.filter_by(subscription_plan=plan).all()
#     return sum(shop.total_revenue for shop in shops)

# # ... (OTHER ROUTES LIKE customers, subscription, profile, etc. WITH TENANT FILTERING)

# # ---------- START APP ----------
# if __name__ == '__main__':
#     ensure_files()
#     with app.app_context():
#         # Create super admin if not exists
#         if User.query.filter_by(role=RoleEnum.SUPER_ADMIN).first() is None:
#             super_admin = User(
#                 name='Super Admin', 
#                 email='admin@shopmanager.com', 
#                 role=RoleEnum.SUPER_ADMIN
#             )
#             super_admin.set_password('admin123')
#             db.session.add(super_admin)
#             db.session.commit()
#             print("Created super admin: admin@shopmanager.com / admin123")
    
#     app.run(debug=True, host='0.0.0.0', port=5000)


# app.py
"""
ShopManager SaaS Platform - Multi-tenant with Admin Dashboard
Run:
  pip install flask flask-login flask-sqlalchemy pandas reportlab
  python app.py
"""
import os, uuid, json, re, base64
from datetime import datetime, timedelta
from functools import wraps
from io import BytesIO

from flask import (Flask, render_template, request, redirect, url_for,
                   flash, send_file, jsonify)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (LoginManager, login_user, logout_user, login_required,
                         current_user, UserMixin)
from werkzeug.security import generate_password_hash, check_password_hash
import pandas as pd
from reportlab.lib.pagesizes import A6, landscape
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm

# ---------- CONFIG ----------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, 'templates')
STATIC_DIR = os.path.join(BASE_DIR, 'static')
DB_PATH = os.path.join(BASE_DIR, 'store.db')
SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-change-me')

os.makedirs(TEMPLATES_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(os.path.join(STATIC_DIR, 'css'), exist_ok=True)
os.makedirs(os.path.join(STATIC_DIR, 'js'), exist_ok=True)

app = Flask(__name__, template_folder=TEMPLATES_DIR, static_folder=STATIC_DIR)
app.config['SECRET_KEY'] = SECRET_KEY
app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{DB_PATH}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)
login = LoginManager(app)
login.login_view = 'login'

# ---------- HELPERS & MODELS ----------
def gen_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8]}"

class RoleEnum:
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    CASHIER = "cashier"

class SubscriptionStatus:
    ACTIVE = "active"
    EXPIRED = "expired"
    CANCELLED = "cancelled"

# MULTI-TENANT MODELS
class Tenant(db.Model):
    """Har shop owner ka separate tenant"""
    __tablename__ = 'tenants'
    
    tenant_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("T"))
    shop_name = db.Column(db.String(255), nullable=False)
    owner_name = db.Column(db.String(255), nullable=False)
    
    # Shop Details
    shop_category = db.Column(db.String(100), nullable=False)
    shop_address = db.Column(db.Text)
    city = db.Column(db.String(100))
    pincode = db.Column(db.String(10))
    
    # Contact Info
    mobile = db.Column(db.String(15), unique=True, nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False)
    gst_number = db.Column(db.String(20))
    
    # Subscription
    subscription_plan = db.Column(db.String(50), default='basic')
    subscription_status = db.Column(db.String(20), default='active')
    subscription_start = db.Column(db.DateTime, default=datetime.utcnow)
    subscription_end = db.Column(db.DateTime)
    
    # Business Metrics
    total_sales_count = db.Column(db.Integer, default=0)
    total_revenue = db.Column(db.Float, default=0.0)
    total_customers = db.Column(db.Integer, default=0)
    total_products = db.Column(db.Integer, default=0)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    users = db.relationship('User', backref='tenant', lazy=True)
    subscriptions = db.relationship('Subscription', backref='tenant', lazy=True)

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    user_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("U"))
    tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'))
    name = db.Column(db.String(100))
    email = db.Column(db.String(200), unique=True, index=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default=RoleEnum.CASHIER)
    profile_picture = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def get_id(self): return self.user_id
    def set_password(self, password): self.password_hash = generate_password_hash(password)
    def check_password(self, password): return check_password_hash(self.password_hash, password)

class Subscription(db.Model):
    __tablename__ = 'subscriptions'
    subscription_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("SUB"))
    user_id = db.Column(db.String, db.ForeignKey('users.user_id'), nullable=False)
    tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
    plan = db.Column(db.String(50), nullable=False)
    start_date = db.Column(db.DateTime, default=datetime.utcnow)
    end_date = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default=SubscriptionStatus.ACTIVE)
    
    def is_active(self):
        now = datetime.utcnow()
        return self.status == SubscriptionStatus.ACTIVE and self.end_date >= now
    
    def days_left(self):
        delta = self.end_date - datetime.utcnow()
        return max(delta.days, 0)

class Customer(db.Model):
    __tablename__ = 'customers'
    customer_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("C"))
    tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
    name = db.Column(db.String(200), nullable=False, index=True)
    phone = db.Column(db.String(50), nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    sales = db.relationship('Sale', backref='customer', lazy=True)
    payments = db.relationship('Payment', backref='customer', lazy=True)

    def balance(self):
        total_sales = db.session.query(db.func.coalesce(db.func.sum(Sale.total_price),0.0)).filter(
            Sale.customer_id==self.customer_id, Sale.tenant_id==self.tenant_id
        ).scalar() or 0.0
        total_paid = db.session.query(db.func.coalesce(db.func.sum(Payment.amount),0.0)).filter(
            Payment.customer_id==self.customer_id
        ).scalar() or 0.0
        return round(total_sales - total_paid, 2)

class Product(db.Model):
    __tablename__ = 'products'
    product_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("P"))
    tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
    name = db.Column(db.String(200), nullable=False, index=True)
    price = db.Column(db.Float, nullable=False)
    purchase_price = db.Column(db.Float, nullable=True)
    quantity_in_stock = db.Column(db.Integer, default=0, index=True)
    category = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Sale(db.Model):
    __tablename__ = 'sales'
    sale_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("S"))
    tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
    sale_datetime = db.Column(db.DateTime, default=datetime.utcnow)
    total_price = db.Column(db.Float, nullable=False)
    total_cost = db.Column(db.Float, nullable=True)
    cashier_id = db.Column(db.String, db.ForeignKey('users.user_id'), nullable=True)
    customer_id = db.Column(db.String, db.ForeignKey('customers.customer_id'), nullable=True)
    comments = db.Column(db.String, nullable=True)
    items = db.relationship('SaleItem', backref='sale', cascade='all, delete-orphan')
    payments = db.relationship('Payment', backref='sale', lazy=True)

    def amount_paid(self):
        s = db.session.query(db.func.coalesce(db.func.sum(Payment.amount),0.0)).filter(
            Payment.sale_id==self.sale_id
        ).scalar() or 0.0
        return round(s, 2)
    
    def due_amount(self):
        return round(self.total_price - self.amount_paid(), 2)

class SaleItem(db.Model):
    __tablename__ = 'sale_items'
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.String, db.ForeignKey('sales.sale_id'))
    product_id = db.Column(db.String, db.ForeignKey('products.product_id'))
    tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
    product_name = db.Column(db.String(200))
    quantity_sold = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float, nullable=False)
    unit_cost = db.Column(db.Float, nullable=True)
    line_total = db.Column(db.Float, nullable=False)

class Payment(db.Model):
    __tablename__ = 'payments'
    payment_id = db.Column(db.String, primary_key=True, default=lambda: gen_id("PAY"))
    tenant_id = db.Column(db.String, db.ForeignKey('tenants.tenant_id'), nullable=False)
    customer_id = db.Column(db.String, db.ForeignKey('customers.customer_id'), nullable=True)
    sale_id = db.Column(db.String, db.ForeignKey('sales.sale_id'), nullable=True)
    amount = db.Column(db.Float, nullable=False)
    method = db.Column(db.String(50), nullable=True)
    note = db.Column(db.String, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

with app.app_context():
    db.create_all()

# ---------- LOGIN & AUTH ----------
@login.user_loader
def load_user(user_id):
    return User.query.get(user_id)

def subscription_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if current_user.role == RoleEnum.SUPER_ADMIN:
            return f(*args, **kwargs)
        sub = Subscription.query.filter_by(tenant_id=current_user.tenant_id).first()
        if not sub or not sub.is_active():
            flash("This feature requires an active subscription.", "warning")
            return redirect(url_for('subscription'))
        return f(*args, **kwargs)
    return wrapped

def super_admin_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if current_user.role != RoleEnum.SUPER_ADMIN:
            flash("Access denied - Super Admin only", "danger")
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return wrapped

# ---------- TEMPLATES CONTENT ----------
BASE_HTML = '''<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>ShopManager - {% block title %}{% endblock %}</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <link rel="stylesheet" href="{{ url_for('static', filename='css/custom.css') }}">
</head>
<body>
    <nav class="navbar navbar-expand-lg navbar-dark bg-primary">
        <div class="container-fluid">
            <a class="navbar-brand fw-bold" href="{{ url_for('dashboard') }}">🏪 ShopManager</a>
            
            <div class="d-none d-lg-flex ms-auto">
                {% if current_user.is_authenticated %}
                <span class="navbar-text me-3 text-white">
                    <small>Hi, {{ current_user.name }}</small>
                    {% if current_user.role == 'super_admin' %}
                    <span class="badge bg-warning ms-1">Super Admin</span>
                    {% endif %}
                </span>
                <a class="btn btn-outline-light btn-sm me-2" href="{{ url_for('subscription') }}">📅 Subscription</a>
                <a class="btn btn-outline-light btn-sm me-2" href="{{ url_for('profile') }}">👤 Profile</a>
                <a class="btn btn-light btn-sm" href="{{ url_for('logout') }}">🚪 Logout</a>
                {% else %}
                <a class="btn btn-light btn-sm" href="{{ url_for('login') }}">🔐 Login</a>
                {% endif %}
            </div>

            <button class="navbar-toggler d-lg-none" type="button" data-bs-toggle="offcanvas" data-bs-target="#mobileSidebar">
                <span class="navbar-toggler-icon"></span>
            </button>
        </div>
    </nav>

    <div class="container-fluid">
        <div class="row">
            <!-- Mobile Sidebar -->
            <div class="offcanvas offcanvas-start d-lg-none" tabindex="-1" id="mobileSidebar">
                <div class="offcanvas-header bg-primary text-white">
                    <h6 class="offcanvas-title">ShopManager</h6>
                    <button type="button" class="btn-close btn-close-white" data-bs-dismiss="offcanvas"></button>
                </div>
                
                <div class="offcanvas-body p-0">
                    <nav class="nav flex-column">
                        {% if current_user.role == 'super_admin' %}
                        <a class="nav-link sidebar-link {% if request.endpoint == 'admin_dashboard' %}active{% endif %}" href="{{ url_for('admin_dashboard') }}">👑 Admin Dashboard</a>
                        <a class="nav-link sidebar-link {% if request.endpoint == 'admin_shops_list' %}active{% endif %}" href="{{ url_for('admin_shops_list') }}">🏪 All Shops</a>
                        <div class="dropdown-divider mx-3"></div>
                        {% endif %}
                        
                        <a class="nav-link sidebar-link {% if request.endpoint == 'dashboard' %}active{% endif %}" href="{{ url_for('dashboard') }}">📊 Dashboard</a>
                        <a class="nav-link sidebar-link {% if request.endpoint == 'products' %}active{% endif %}" href="{{ url_for('products') }}">📦 Products</a>
                        <a class="nav-link sidebar-link {% if request.endpoint == 'sales' %}active{% endif %}" href="{{ url_for('sales') }}">💰 Sales</a>
                        <a class="nav-link sidebar-link {% if request.endpoint == 'customers' %}active{% endif %}" href="{{ url_for('customers') }}">👥 Customers</a>
                        <a class="nav-link sidebar-link {% if request.endpoint == 'subscription' %}active{% endif %}" href="{{ url_for('subscription') }}">📅 Subscription</a>
                    </nav>
                </div>
            </div>

            <!-- Desktop Sidebar -->
            <nav class="col-lg-2 bg-light sidebar py-3 d-none d-lg-block">
                <div class="text-center mb-4">
                    {% if current_user.is_authenticated %}
                    <h6 class="mb-1">{{ current_user.name }}</h6>
                    <small class="text-muted">{{ current_user.email }}</small>
                    <div class="mt-2">
                        {% if current_user.role == 'super_admin' %}
                        <span class="badge bg-warning">Super Admin</span>
                        {% else %}
                            {% set sub = current_user.tenant.subscriptions[0] if current_user.tenant and current_user.tenant.subscriptions %}
                            {% if sub and sub.is_active() %}
                            <span class="badge bg-success">✅ Active</span>
                            {% else %}
                            <span class="badge bg-warning">❌ Inactive</span>
                            {% endif %}
                        {% endif %}
                    </div>
                    {% endif %}
                </div>

                <ul class="nav flex-column">
                    {% if current_user.role == 'super_admin' %}
                    <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'admin_dashboard' %}active{% endif %}" href="{{ url_for('admin_dashboard') }}">👑 Admin Dashboard</a></li>
                    <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'admin_shops_list' %}active{% endif %}" href="{{ url_for('admin_shops_list') }}">🏪 All Shops</a></li>
                    <li class="nav-item"><div class="dropdown-divider mx-3 my-2"></div></li>
                    {% endif %}
                    
                    <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'dashboard' %}active{% endif %}" href="{{ url_for('dashboard') }}">📊 Dashboard</a></li>
                    <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'products' %}active{% endif %}" href="{{ url_for('products') }}">📦 Products</a></li>
                    <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'sales' %}active{% endif %}" href="{{ url_for('sales') }}">💰 Sales</a></li>
                    <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'customers' %}active{% endif %}" href="{{ url_for('customers') }}">👥 Customers</a></li>
                    <li class="nav-item"><a class="nav-link sidebar-link {% if request.endpoint == 'subscription' %}active{% endif %}" href="{{ url_for('subscription') }}">📅 Subscription</a></li>
                </ul>
            </nav>

            <!-- Main Content -->
            <main class="col-12 col-lg-10 py-3 py-lg-4">
                <div class="page-header mb-4">
                    <div class="d-flex justify-content-between align-items-center">
                        <div>
                            <h2 class="h4 mb-1">{% block page_title %}{% endblock %}</h2>
                            <nav aria-label="breadcrumb">
                                <ol class="breadcrumb mb-0 small">
                                    <li class="breadcrumb-item"><a href="{{ url_for('dashboard') }}">Dashboard</a></li>
                                    <li class="breadcrumb-item active">{% block breadcrumb %}{% endblock %}</li>
                                </ol>
                            </nav>
                        </div>
                        {% block page_actions %}{% endblock %}
                    </div>
                </div>

                {% with messages = get_flashed_messages(with_categories=true) %}
                    {% if messages %}
                        {% for cat, msg in messages %}
                            <div class="alert alert-{{ cat }} alert-dismissible fade show" role="alert">
                                {{ msg }}
                                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
                            </div>
                        {% endfor %}
                    {% endif %}
                {% endwith %}
                
                {% block content %}{% endblock %}
            </main>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>'''

DASHBOARD_HTML = '''{% extends "base.html" %}
{% block title %}Dashboard{% endblock %}
{% block page_title %}Dashboard{% endblock %}
{% block breadcrumb %}Dashboard{% endblock %}
{% block content %}
<div class="row g-2 mb-4">
    <div class="col-6 col-md-3">
        <div class="card dashboard-card h-100">
            <div class="card-body p-3">
                <h6 class="card-title text-muted small">Total Revenue</h6>
                <h4 class="text-primary mb-1">₹ {{ '%.2f'|format(total_revenue or 0.0) }}</h4>
            </div>
        </div>
    </div>
    <div class="col-6 col-md-3">
        <div class="card dashboard-card h-100">
            <div class="card-body p-3">
                <h6 class="card-title text-muted small">Items Sold</h6>
                <h4 class="text-success mb-1">{{ total_items_sold or 0 }}</h4>
            </div>
        </div>
    </div>
    <div class="col-6 col-md-3">
        <div class="card dashboard-card h-100">
            <div class="card-body p-3">
                <h6 class="card-title text-muted small">Total Bills</h6>
                <h4 class="text-info mb-1">{{ total_bills or 0 }}</h4>
            </div>
        </div>
    </div>
    <div class="col-6 col-md-3">
        <div class="card dashboard-card h-100">
            <div class="card-body p-3">
                <h6 class="card-title text-muted small">Low Stock Items</h6>
                <h4 class="text-warning mb-1">{{ low_stock|length or 0 }}</h4>
            </div>
        </div>
    </div>
</div>

<div class="row">
    <div class="col-12">
        <div class="card">
            <div class="card-body">
                <h5 class="card-title">Quick Actions</h5>
                <div class="row g-2">
                    <div class="col-md-3">
                        <a href="{{ url_for('products') }}" class="btn btn-outline-primary w-100">📦 Manage Products</a>
                    </div>
                    <div class="col-md-3">
                        <a href="{{ url_for('sales') }}" class="btn btn-outline-success w-100">💰 View Sales</a>
                    </div>
                    <div class="col-md-3">
                        <a href="{{ url_for('customers') }}" class="btn btn-outline-info w-100">👥 Customers</a>
                    </div>
                    <div class="col-md-3">
                        <a href="{{ url_for('subscription') }}" class="btn btn-outline-warning w-100">📅 Subscription</a>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>
{% endblock %}'''

PRODUCTS_HTML = '''{% extends "base.html" %}
{% block title %}Products Management{% endblock %}
{% block page_title %}Products Management{% endblock %}
{% block breadcrumb %}Products{% endblock %}
{% block page_actions %}
<a href="{{ url_for('add_product') }}" class="btn btn-primary btn-sm">+ Add Product</a>
{% endblock %}
{% block content %}
<div class="table-responsive">
    <table class="table table-striped table-hover">
        <thead class="table-light">
            <tr>
                <th>Name</th>
                <th>Price</th>
                <th>Stock</th>
                <th>Category</th>
                <th>Actions</th>
            </tr>
        </thead>
        <tbody>
            {% for p in products %}
            <tr>
                <td>{{ p.name }}</td>
                <td>₹ {{ '%.2f'|format(p.price) }}</td>
                <td>
                    {% if p.quantity_in_stock <= 10 %}
                    <span class="badge bg-warning">{{ p.quantity_in_stock }}</span>
                    {% else %}
                    <span class="badge bg-success">{{ p.quantity_in_stock }}</span>
                    {% endif %}
                </td>
                <td>{{ p.category or '-' }}</td>
                <td>
                    <div class="btn-group btn-group-sm">
                        <a class="btn btn-outline-secondary" href="{{ url_for('edit_product', product_id=p.product_id) }}">Edit</a>
                        <form method="post" action="{{ url_for('delete_product', product_id=p.product_id) }}" class="d-inline">
                            <button class="btn btn-outline-danger" onclick="return confirm('Delete this product?')">Delete</button>
                        </form>
                    </div>
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}'''

PRODUCT_FORM_HTML = '''{% extends "base.html" %}
{% block title %}{{ action }} Product{% endblock %}
{% block page_title %}{{ action }} Product{% endblock %}
{% block breadcrumb %}Products{% endblock %}
{% block content %}
<div class="card">
    <div class="card-body">
        <form method="post">
            <div class="row">
                <div class="col-md-6">
                    <div class="mb-3">
                        <label class="form-label">Product Name</label>
                        <input class="form-control" name="name" required value="{{ product.name if product else '' }}">
                    </div>
                    <div class="mb-3">
                        <label class="form-label">Price (₹)</label>
                        <input class="form-control" name="price" type="number" step="0.01" required value="{{ product.price if product else '' }}">
                    </div>
                </div>
                <div class="col-md-6">
                    <div class="mb-3">
                        <label class="form-label">Quantity in Stock</label>
                        <input class="form-control" name="quantity_in_stock" type="number" required value="{{ product.quantity_in_stock if product else 0 }}">
                    </div>
                    <div class="mb-3">
                        <label class="form-label">Category</label>
                        <input class="form-control" name="category" value="{{ product.category if product else '' }}">
                    </div>
                </div>
            </div>
            <button class="btn btn-primary">{{ action }}</button> 
            <a href="{{ url_for('products') }}" class="btn btn-secondary">Cancel</a>
        </form>
    </div>
</div>
{% endblock %}'''

SALES_HTML = '''{% extends "base.html" %}
{% block title %}Sales & Billing{% endblock %}
{% block page_title %}Sales History{% endblock %}
{% block breadcrumb %}Sales{% endblock %}
{% block page_actions %}
<a href="{{ url_for('new_sale') }}" class="btn btn-primary btn-sm">+ New Sale</a>
{% endblock %}
{% block content %}
<div class="table-responsive">
    <table class="table table-striped table-hover">
        <thead class="table-light">
            <tr>
                <th>Sale ID</th>
                <th>Date</th>
                <th>Customer</th>
                <th>Total</th>
                <th>Paid</th>
                <th>Due</th>
            </tr>
        </thead>
        <tbody>
            {% for s in sales %}
            <tr>
                <td><code>{{ s.sale_id }}</code></td>
                <td>{{ s.sale_datetime.strftime('%Y-%m-%d %H:%M') }}</td>
                <td>{{ s.customer.name if s.customer else 'Walk-in' }}</td>
                <td>₹ {{ '%.2f'|format(s.total_price) }}</td>
                <td>₹ {{ '%.2f'|format(s.amount_paid()) }}</td>
                <td>
                    {% if s.due_amount() > 0 %}
                    <span class="badge bg-danger">₹ {{ '%.2f'|format(s.due_amount()) }}</span>
                    {% else %}
                    <span class="badge bg-success">Paid</span>
                    {% endif %}
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}'''

SALE_FORM_HTML = '''{% extends "base.html" %}
{% block title %}Create New Sale{% endblock %}
{% block page_title %}Create New Sale{% endblock %}
{% block breadcrumb %}New Sale{% endblock %}
{% block content %}
<div class="card">
    <div class="card-body">
        <h5 class="card-title">New Sale</h5>
        <form method="post">
            <div class="row mb-3">
                <div class="col-md-6">
                    <label class="form-label">Customer Name</label>
                    <input class="form-control" name="customer_name" required>
                </div>
                <div class="col-md-6">
                    <label class="form-label">Mobile Number</label>
                    <input class="form-control" name="customer_phone" required>
                </div>
            </div>
            
            <div class="mb-3">
                <label class="form-label">Product Details (Simple format: Product1,Quantity1; Product2,Quantity2)</label>
                <textarea class="form-control" name="product_details" rows="3" placeholder="Example: Shirt,2; Pant,1; Shoes,1"></textarea>
                <small class="text-muted">Enter products in format: Product Name, Quantity</small>
            </div>
            
            <button type="submit" class="btn btn-success">Create Sale</button>
            <a href="{{ url_for('sales') }}" class="btn btn-secondary">Cancel</a>
        </form>
    </div>
</div>
{% endblock %}'''

CUSTOMERS_HTML = '''{% extends "base.html" %}
{% block title %}Customer Management{% endblock %}
{% block page_title %}Customer Management{% endblock %}
{% block breadcrumb %}Customers{% endblock %}
{% block content %}
<div class="table-responsive">
    <table class="table table-striped table-hover">
        <thead class="table-light">
            <tr>
                <th>Name</th>
                <th>Phone</th>
                <th>Balance</th>
                <th>Joined</th>
            </tr>
        </thead>
        <tbody>
            {% for c in customers %}
            <tr>
                <td>{{ c.name }}</td>
                <td>{{ c.phone or '-' }}</td>
                <td>
                    {% set bal=c.balance() %}
                    {% if bal>0 %}
                    <span class="badge bg-danger">₹ {{ '%.2f'|format(bal) }} Due</span>
                    {% elif bal<0 %}
                    <span class="badge bg-success">₹ {{ '%.2f'|format(-bal) }} Advance</span>
                    {% else %}
                    <span class="badge bg-secondary">₹ 0.00</span>
                    {% endif %}
                </td>
                <td>{{ c.created_at.strftime('%Y-%m-%d') }}</td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}'''

SUBSCRIPTION_HTML = '''{% extends "base.html" %}
{% block title %}Subscription Management{% endblock %}
{% block page_title %}Subscription Management{% endblock %}
{% block breadcrumb %}Subscription{% endblock %}
{% block content %}
<div class="row">
    <div class="col-12 col-lg-8">
        <div class="card">
            <div class="card-body">
                <h5 class="card-title">Current Subscription</h5>
                {% if subscription %}
                <div class="row">
                    <div class="col-md-6">
                        <p><strong>Plan:</strong> {{ subscription.plan }}</p>
                        <p><strong>Start Date:</strong> {{ subscription.start_date.strftime('%Y-%m-%d') }}</p>
                        <p><strong>End Date:</strong> {{ subscription.end_date.strftime('%Y-%m-%d') }}</p>
                    </div>
                    <div class="col-md-6">
                        <p><strong>Status:</strong> 
                            {% if subscription.is_active() %}
                            <span class="badge bg-success">Active</span>
                            {% else %}
                            <span class="badge bg-danger">Expired</span>
                            {% endif %}
                        </p>
                        <p><strong>Days Left:</strong> {{ subscription.days_left() }}</p>
                    </div>
                </div>
                {% else %}
                <div class="alert alert-warning">
                    <strong>No subscription found.</strong>
                </div>
                {% endif %}
            </div>
        </div>
    </div>
</div>
{% endblock %}'''

LOGIN_HTML = '''{% extends "base.html" %}
{% block title %}Login{% endblock %}
{% block content %}
<div class="row justify-content-center">
    <div class="col-md-6">
        <div class="card">
            <div class="card-body">
                <h2 class="card-title text-center mb-4">Login</h2>
                <form method="post">
                    <div class="mb-3">
                        <label class="form-label">Email</label>
                        <input class="form-control" name="email" required>
                    </div>
                    <div class="mb-3">
                        <label class="form-label">Password</label>
                        <input class="form-control" name="password" type="password" required>
                    </div>
                    <button class="btn btn-primary w-100">Login</button> 
                    <div class="text-center mt-3">
                        <a href="{{ url_for('register') }}">Don't have an account? Register</a>
                    </div>
                </form>
            </div>
        </div>
    </div>
</div>
{% endblock %}'''

REGISTER_HTML = '''{% extends "base.html" %}
{% block title %}Register{% endblock %}
{% block content %}
<div class="row justify-content-center">
    <div class="col-md-8">
        <div class="card">
            <div class="card-body">
                <h2 class="card-title text-center mb-4">Register Your Shop</h2>
                <form method="post">
                    <div class="row">
                        <div class="col-md-6">
                            <div class="mb-3">
                                <label class="form-label">Shop Name</label>
                                <input class="form-control" name="shop_name" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Owner Name</label>
                                <input class="form-control" name="owner_name" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Shop Category</label>
                                <select name="shop_category" class="form-control" required>
                                    <option value="">Select Category</option>
                                    <option value="clothing">👕 Clothing</option>
                                    <option value="medical">💊 Medical</option>
                                    <option value="electronics">📱 Electronics</option>
                                    <option value="grocery">🛒 Grocery</option>
                                    <option value="other">Other</option>
                                </select>
                            </div>
                        </div>
                        <div class="col-md-6">
                            <div class="mb-3">
                                <label class="form-label">Mobile Number</label>
                                <input class="form-control" name="mobile" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Email</label>
                                <input class="form-control" name="email" type="email" required>
                            </div>
                            <div class="mb-3">
                                <label class="form-label">Password</label>
                                <input class="form-control" name="password" type="password" required>
                            </div>
                        </div>
                    </div>
                    <button class="btn btn-success w-100">Register Shop</button>
                    <div class="text-center mt-3">
                        <a href="{{ url_for('login') }}">Already have an account? Login</a>
                    </div>
                </form>
            </div>
        </div>
    </div>
</div>
{% endblock %}'''

PROFILE_HTML = '''{% extends "base.html" %}
{% block title %}Profile Management{% endblock %}
{% block page_title %}Profile Management{% endblock %}
{% block breadcrumb %}Profile{% endblock %}
{% block content %}
<div class="row">
    <div class="col-12 col-lg-8">
        <div class="card">
            <div class="card-body">
                <h5 class="card-title">Profile Information</h5>
                <form method="post" action="{{ url_for('update_profile') }}">
                    <div class="row mb-3">
                        <div class="col-md-6">
                            <label class="form-label">Full Name</label>
                            <input type="text" class="form-control" name="name" value="{{ current_user.name }}" required>
                        </div>
                        <div class="col-md-6">
                            <label class="form-label">Email Address</label>
                            <input type="email" class="form-control" value="{{ current_user.email }}" disabled>
                        </div>
                    </div>
                    <button type="submit" class="btn btn-primary">Update Profile</button>
                </form>
            </div>
        </div>
    </div>
</div>
{% endblock %}'''

ADMIN_DASHBOARD_HTML = '''{% extends "base.html" %}
{% block title %}Admin Dashboard{% endblock %}
{% block page_title %}👑 Super Admin Dashboard{% endblock %}
{% block breadcrumb %}Admin Dashboard{% endblock %}
{% block content %}
<div class="row mb-4">
    <div class="col-md-4">
        <div class="card bg-primary text-white">
            <div class="card-body text-center">
                <h4>{{ total_shops }}</h4>
                <p class="mb-0">Total Shops</p>
            </div>
        </div>
    </div>
    <div class="col-md-4">
        <div class="card bg-success text-white">
            <div class="card-body text-center">
                <h4>{{ active_shops }}</h4>
                <p class="mb-0">Active Shops</p>
            </div>
        </div>
    </div>
    <div class="col-md-4">
        <div class="card bg-info text-white">
            <div class="card-body text-center">
                <h4>₹{{ "%.2f"|format(total_revenue) }}</h4>
                <p class="mb-0">Total Revenue</p>
            </div>
        </div>
    </div>
</div>

<div class="row">
    <div class="col-md-6">
        <div class="card">
            <div class="card-body">
                <h5 class="card-title">Shop Categories</h5>
                <table class="table table-sm">
                    <thead>
                        <tr>
                            <th>Category</th>
                            <th class="text-end">Shops</th>
                            <th class="text-end">Action</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for category, count in category_stats %}
                        <tr>
                            <td>
                                {% if category == 'clothing' %}👕 Clothing
                                {% elif category == 'medical' %}💊 Medical  
                                {% elif category == 'electronics' %}📱 Electronics
                                {% elif category == 'grocery' %}🛒 Grocery
                                {% else %}{{ category|title }}{% endif %}
                            </td>
                            <td class="text-end">{{ count }}</td>
                            <td class="text-end">
                                <a href="{{ url_for('admin_export_by_category', category=category) }}" class="btn btn-sm btn-outline-primary">Export</a>
                            </td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>
    </div>

    <div class="col-md-6">
        <div class="card">
            <div class="card-body">
                <h5 class="card-title">Recent Shops</h5>
                <div class="table-responsive">
                    <table class="table table-sm">
                        <thead>
                            <tr>
                                <th>Shop Name</th>
                                <th>Category</th>
                                <th>Plan</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for shop in recent_shops %}
                            <tr>
                                <td>{{ shop.shop_name }}</td>
                                <td><span class="badge bg-secondary">{{ shop.shop_category|title }}</span></td>
                                <td><span class="badge bg-primary">{{ shop.subscription_plan|title }}</span></td>
                            </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>
</div>

<div class="row mt-4">
    <div class="col-12">
        <div class="card">
            <div class="card-body">
                <div class="d-flex justify-content-between align-items-center">
                    <h5 class="card-title">All Shops</h5>
                    <a href="{{ url_for('admin_shops_list') }}" class="btn btn-sm btn-primary">View All Shops</a>
                    <a href="{{ url_for('admin_export_shops') }}" class="btn btn-sm btn-success">Export All Shops</a>
                </div>
            </div>
        </div>
    </div>
</div>
{% endblock %}'''

ADMIN_SHOPS_LIST_HTML = '''{% extends "base.html" %}
{% block title %}All Shops{% endblock %}
{% block page_title %}All Shops Management{% endblock %}
{% block breadcrumb %}Shops List{% endblock %}
{% block content %}
<div class="card">
    <div class="card-body">
        <div class="d-flex justify-content-between align-items-center mb-3">
            <h5 class="card-title">All Shops ({{ shops|length }})</h5>
            <div>
                <a href="{{ url_for('admin_export_shops') }}" class="btn btn-success btn-sm">📤 Export All Shops</a>
            </div>
        </div>
        
        <div class="table-responsive">
            <table class="table table-striped">
                <thead>
                    <tr>
                        <th>Shop Name</th>
                        <th>Category</th>
                        <th>Owner</th>
                        <th>Contact</th>
                        <th>Plan</th>
                        <th>Revenue</th>
                        <th>Joined</th>
                    </tr>
                </thead>
                <tbody>
                    {% for shop in shops %}
                    <tr>
                        <td>
                            <strong>{{ shop.shop_name }}</strong>
                            {% if shop.city %}<br><small class="text-muted">{{ shop.city }}</small>{% endif %}
                        </td>
                        <td>
                            <span class="badge bg-secondary">{{ shop.shop_category|title }}</span>
                        </td>
                        <td>{{ shop.owner_name }}</td>
                        <td>
                            {{ shop.mobile }}<br>
                            <small class="text-muted">{{ shop.email }}</small>
                        </td>
                        <td>
                            <span class="badge bg-primary">{{ shop.subscription_plan|title }}</span>
                        </td>
                        <td>
                            <strong>₹{{ "%.2f"|format(shop.total_revenue) }}</strong><br>
                            <small class="text-muted">{{ shop.total_sales_count }} sales</small>
                        </td>
                        <td>{{ shop.created_at.strftime('%d/%m/%Y') }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</div>
{% endblock %}'''

# ---------- TEMPLATES & STATIC AUTO-BUILDER ----------
def ensure_files():
    files = {
        'base.html': BASE_HTML,
        'dashboard.html': DASHBOARD_HTML,
        'products.html': PRODUCTS_HTML,
        'product_form.html': PRODUCT_FORM_HTML,
        'sales.html': SALES_HTML,
        'sale_form.html': SALE_FORM_HTML,
        'customers.html': CUSTOMERS_HTML,
        'subscription.html': SUBSCRIPTION_HTML,
        'login.html': LOGIN_HTML,
        'register.html': REGISTER_HTML,
        'profile.html': PROFILE_HTML,
        'admin_dashboard.html': ADMIN_DASHBOARD_HTML,
        'admin_shops_list.html': ADMIN_SHOPS_LIST_HTML,
    }
    
    for name, content in files.items():
        path = os.path.join(TEMPLATES_DIR, name)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
    
    # Create simple CSS
    css_content = '''
    body { font-family: system-ui, -apple-system, sans-serif; background-color: #f8f9fa; }
    .sidebar { min-height: 100vh; border-right: 1px solid #dee2e6; }
    .sidebar-link { padding: 0.75rem 1rem; border-radius: 0.375rem; margin-bottom: 0.25rem; color: #495057; }
    .sidebar-link:hover { background-color: #e9ecef; color: #000; }
    .sidebar-link.active { background-color: #0d6efd; color: white !important; }
    .page-header { background: white; padding: 1.5rem; border-radius: 0.5rem; margin-bottom: 1.5rem; }
    .card { margin-bottom: 1rem; }
    '''
    
    css_path = os.path.join(STATIC_DIR, 'css', 'custom.css')
    with open(css_path, 'w', encoding='utf-8') as f:
        f.write(css_content)

# ---------- ROUTES ----------
@app.route('/')
@login_required
def dashboard():
    if current_user.role == RoleEnum.SUPER_ADMIN:
        return redirect(url_for('admin_dashboard'))
    
    tenant_id = current_user.tenant_id
    total_revenue = db.session.query(db.func.coalesce(db.func.sum(Sale.total_price),0.0)).filter(
        Sale.tenant_id == tenant_id
    ).scalar() or 0.0
    
    total_items_sold = db.session.query(db.func.coalesce(db.func.sum(SaleItem.quantity_sold),0)).filter(
        SaleItem.tenant_id == tenant_id
    ).scalar() or 0
    
    total_bills = db.session.query(db.func.count(Sale.sale_id)).filter(
        Sale.tenant_id == tenant_id
    ).scalar() or 0
    
    low_stock = Product.query.filter(
        Product.tenant_id == tenant_id,
        Product.quantity_in_stock <= 10
    ).all()
    
    return render_template('dashboard.html', 
                         total_revenue=total_revenue,
                         total_items_sold=total_items_sold, 
                         total_bills=total_bills, 
                         low_stock=low_stock)

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method=='POST':
        shop_name = request.form.get('shop_name','').strip()
        owner_name = request.form.get('owner_name','').strip()
        shop_category = request.form.get('shop_category','').strip()
        mobile = request.form.get('mobile','').strip()
        email = request.form.get('email','').strip().lower()
        password = request.form.get('password','')
        
        if not all([shop_name, owner_name, shop_category, mobile, email, password]):
            flash('All fields are required','danger')
            return redirect(url_for('register'))
        
        if Tenant.query.filter_by(mobile=mobile).first():
            flash('Mobile number already registered','danger')
            return redirect(url_for('register'))
        
        if Tenant.query.filter_by(email=email).first():
            flash('Email already registered','danger')
            return redirect(url_for('register'))
        
        # Create Tenant (Shop)
        tenant = Tenant(
            shop_name=shop_name,
            owner_name=owner_name,
            shop_category=shop_category,
            mobile=mobile,
            email=email,
            subscription_plan='free-trial',
            subscription_status='active',
            subscription_start=datetime.utcnow(),
            subscription_end=datetime.utcnow() + timedelta(days=7)
        )
        db.session.add(tenant)
        db.session.flush()
        
        # Create User account
        user = User(
            tenant_id=tenant.tenant_id,
            name=owner_name,
            email=email,
            role='admin'
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        
        # Create Subscription
        sub = Subscription(
            user_id=user.user_id,
            tenant_id=tenant.tenant_id,
            plan='free-trial',
            start_date=datetime.utcnow(),
            end_date=datetime.utcnow() + timedelta(days=7),
            status=SubscriptionStatus.ACTIVE
        )
        db.session.add(sub)
        
        db.session.commit()
        
        login_user(user)
        flash('Registration successful! 7-day free trial activated.', 'success')
        return redirect(url_for('dashboard'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method=='POST':
        email = request.form.get('email','').strip().lower()
        pw = request.form.get('password','')
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(pw):
            login_user(user)
            flash('Logged in','success')
            return redirect(url_for('dashboard'))
        flash('Invalid credentials','danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out','info')
    return redirect(url_for('login'))

@app.route('/products')
@login_required
def products():
    if current_user.role == RoleEnum.SUPER_ADMIN:
        products = Product.query.all()
    else:
        products = Product.query.filter_by(tenant_id=current_user.tenant_id).order_by(Product.name).all()
    return render_template('products.html', products=products)

@app.route('/products/add', methods=['GET','POST'])
@login_required
def add_product():
    if request.method == 'POST':
        name = request.form.get('name').strip()
        price = float(request.form.get('price') or 0.0)
        qty = int(request.form.get('quantity_in_stock') or 0)
        category = request.form.get('category')
        
        p = Product(
            name=name, 
            price=price, 
            quantity_in_stock=qty, 
            category=category,
            tenant_id=current_user.tenant_id
        )
        db.session.add(p)
        db.session.commit()
        flash('Product added','success')
        return redirect(url_for('products'))
    return render_template('product_form.html', action='Add', product=None)

@app.route('/products/edit/<product_id>', methods=['GET','POST'])
@login_required
def edit_product(product_id):
    p = Product.query.get_or_404(product_id)
    if request.method=='POST':
        p.name = request.form.get('name').strip()
        p.price = float(request.form.get('price') or 0.0)
        p.quantity_in_stock = int(request.form.get('quantity_in_stock') or 0)
        p.category = request.form.get('category')
        db.session.commit()
        flash('Product updated','success')
        return redirect(url_for('products'))
    return render_template('product_form.html', action='Edit', product=p)

@app.route('/products/delete/<product_id>', methods=['POST'])
@login_required
def delete_product(product_id):
    p = Product.query.get_or_404(product_id)
    db.session.delete(p)
    db.session.commit()
    flash('Product deleted','info')
    return redirect(url_for('products'))

@app.route('/sales')
@login_required
def sales():
    if current_user.role == RoleEnum.SUPER_ADMIN:
        sales = Sale.query.order_by(Sale.sale_datetime.desc()).limit(50).all()
    else:
        sales = Sale.query.filter_by(tenant_id=current_user.tenant_id).order_by(Sale.sale_datetime.desc()).limit(50).all()
    return render_template('sales.html', sales=sales)

@app.route('/sales/new', methods=['GET','POST'])
@login_required
def new_sale():
    if request.method=='POST':
        customer_name = request.form.get('customer_name','').strip()
        customer_phone = request.form.get('customer_phone','').strip()
        product_details = request.form.get('product_details','').strip()

        if not customer_name or not customer_phone:
            flash('Customer details are required','danger')
            return redirect(url_for('new_sale'))

        # Find or create customer
        customer = Customer.query.filter_by(
            phone=customer_phone, 
            tenant_id=current_user.tenant_id
        ).first()
        
        if not customer:
            customer = Customer(
                name=customer_name, 
                phone=customer_phone,
                tenant_id=current_user.tenant_id
            )
            db.session.add(customer)
            db.session.flush()

        # Create sale
        sale = Sale(
            cashier_id=current_user.user_id,
            customer_id=customer.customer_id,
            tenant_id=current_user.tenant_id
        )
        db.session.add(sale)
        db.session.flush()
        
        total_price = 0.0
        
        # Simple product parsing
        product_lines = product_details.split(';')
        for line in product_lines:
            if ',' in line:
                product_name, qty_str = line.strip().split(',', 1)
                product_name = product_name.strip()
                try:
                    qty = int(qty_str.strip())
                except:
                    continue
                
                # Find product
                product = Product.query.filter_by(
                    name=product_name,
                    tenant_id=current_user.tenant_id
                ).first()
                
                if product and product.quantity_in_stock >= qty:
                    line_total = product.price * qty
                    si = SaleItem(
                        sale_id=sale.sale_id,
                        product_id=product.product_id,
                        tenant_id=current_user.tenant_id,
                        product_name=product.name,
                        quantity_sold=qty,
                        unit_price=product.price,
                        line_total=line_total
                    )
                    db.session.add(si)
                    product.quantity_in_stock -= qty
                    total_price += line_total
        
        sale.total_price = round(total_price, 2)
        
        # Update tenant metrics
        tenant = Tenant.query.get(current_user.tenant_id)
        tenant.total_sales_count += 1
        tenant.total_revenue += sale.total_price
        
        db.session.commit()
        flash(f'Sale created: {sale.sale_id} (Total: ₹{sale.total_price:.2f})','success')
        return redirect(url_for('sales'))
    
    return render_template('sale_form.html')

@app.route('/customers')
@login_required
def customers():
    if current_user.role == RoleEnum.SUPER_ADMIN:
        customers = Customer.query.all()
    else:
        customers = Customer.query.filter_by(tenant_id=current_user.tenant_id).order_by(Customer.name).all()
    return render_template('customers.html', customers=customers)

@app.route('/subscription')
@login_required
def subscription():
    if current_user.role == RoleEnum.SUPER_ADMIN:
        flash('Super Admin has full access','info')
        return redirect(url_for('dashboard'))
    
    subscription = Subscription.query.filter_by(tenant_id=current_user.tenant_id).first()
    return render_template('subscription.html', subscription=subscription)

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html')

@app.route('/update_profile', methods=['POST'])
@login_required
def update_profile():
    name = request.form.get('name', '').strip()
    if not name:
        flash('Name is required', 'danger')
        return redirect(url_for('profile'))
    
    current_user.name = name
    db.session.commit()
    flash('Profile updated successfully', 'success')
    return redirect(url_for('profile'))

# ADMIN ROUTES
@app.route('/admin/dashboard')
@login_required
@super_admin_required
def admin_dashboard():
    total_shops = Tenant.query.count()
    active_shops = Tenant.query.filter_by(subscription_status='active').count()
    total_revenue = db.session.query(db.func.coalesce(db.func.sum(Tenant.total_revenue), 0.0)).scalar() or 0.0
    
    plan_stats = db.session.query(
        Tenant.subscription_plan,
        db.func.count(Tenant.tenant_id)
    ).group_by(Tenant.subscription_plan).all()
    
    category_stats = db.session.query(
        Tenant.shop_category,
        db.func.count(Tenant.tenant_id)
    ).group_by(Tenant.shop_category).all()
    
    recent_shops = Tenant.query.order_by(Tenant.created_at.desc()).limit(5).all()
    
    return render_template('admin_dashboard.html',
                         total_shops=total_shops,
                         active_shops=active_shops,
                         total_revenue=total_revenue,
                         plan_stats=plan_stats,
                         category_stats=category_stats,
                         recent_shops=recent_shops)

@app.route('/admin/shops')
@login_required
@super_admin_required
def admin_shops_list():
    shops = Tenant.query.order_by(Tenant.created_at.desc()).all()
    return render_template('admin_shops_list.html', shops=shops)

@app.route('/admin/export/shops')
@login_required
@super_admin_required
def admin_export_shops():
    shops = Tenant.query.all()
    
    data = []
    for shop in shops:
        data.append({
            'shop_name': shop.shop_name,
            'owner_name': shop.owner_name,
            'shop_category': shop.shop_category,
            'mobile': shop.mobile,
            'email': shop.email,
            'city': shop.city,
            'subscription_plan': shop.subscription_plan,
            'total_revenue': shop.total_revenue,
            'total_sales': shop.total_sales_count,
            'joined_date': shop.created_at.strftime('%Y-%m-%d')
        })
    
    df = pd.DataFrame(data)
    buf = BytesIO()
    df.to_csv(buf, index=False)
    buf.seek(0)
    
    return send_file(buf, as_attachment=True, 
                    download_name=f'all_shops_export.csv',
                    mimetype='text/csv')

@app.route('/admin/export/category/<category>')
@login_required
@super_admin_required
def admin_export_by_category(category):
    shops = Tenant.query.filter_by(shop_category=category).all()
    
    data = []
    for shop in shops:
        data.append({
            'shop_name': shop.shop_name,
            'owner_name': shop.owner_name,
            'shop_category': shop.shop_category,
            'mobile': shop.mobile,
            'city': shop.city,
            'subscription_plan': shop.subscription_plan,
            'total_revenue': shop.total_revenue,
        })
    
    df = pd.DataFrame(data)
    buf = BytesIO()
    df.to_csv(buf, index=False)
    buf.seek(0)
    
    return send_file(buf, as_attachment=True,
                    download_name=f'{category}_shops_export.csv',
                    mimetype='text/csv')

# ---------- START APP ----------
if __name__ == '__main__':
    ensure_files()
    with app.app_context():
        # Create super admin if not exists
        if User.query.filter_by(role=RoleEnum.SUPER_ADMIN).first() is None:
            super_admin = User(
                name='Super Admin', 
                email='admin@shopmanager.com', 
                role=RoleEnum.SUPER_ADMIN
            )
            super_admin.set_password('admin123')
            db.session.add(super_admin)
            db.session.commit()
            print("Created super admin: admin@shopmanager.com / admin123")
    
    print("Starting ShopManager SaaS Platform...")
    print("Access at: http://localhost:5000")
    print("Super Admin Login: admin@shopmanager.com / admin123")
    app.run(debug=True, host='0.0.0.0', port=5000)