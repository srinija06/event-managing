"""event_management URL Configuration

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/3.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path
from core import views

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('', views.home, name='home'),
    path('events/', views.event_list, name='event_list'),
    path('events/<int:pk>/', views.event_detail, name='event_detail'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('register/<str:role>/', views.register, name='register'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-dashboard/customers/', views.admin_customers, name='admin_customers'),
    path('admin-dashboard/organizers/', views.admin_organizers, name='admin_organizers'),
    path('admin-dashboard/event-approvals/', views.admin_event_approvals, name='admin_event_approvals'),
    path('admin-dashboard/events/', views.admin_events, name='admin_events'),
    path('admin-dashboard/categories/', views.admin_categories, name='admin_categories'),
    path('admin-dashboard/bookings/', views.admin_bookings, name='admin_bookings'),
    path('admin-dashboard/payments/', views.admin_payments, name='admin_payments'),
    path('admin/categories/add/', views.category_create, name='category_create'),
    path('admin/categories/<int:pk>/edit/', views.category_update, name='category_update'),
    path('admin/categories/<int:pk>/delete/', views.category_delete, name='category_delete'),
    path('admin/events/<int:pk>/<str:status>/', views.event_status, name='event_status'),
    path('admin/users/<int:pk>/toggle/', views.toggle_user, name='toggle_user'),
    path('organizer/dashboard/', views.organizer_dashboard, name='organizer_dashboard'),
    path('organizer/events/add/', views.event_create, name='event_create'),
    path('organizer/events/<int:pk>/edit/', views.event_update, name='event_update'),
    path('organizer/events/<int:pk>/delete/', views.event_delete, name='event_delete'),
    path('organizer/events/<int:pk>/availability/', views.availability_update, name='availability_update'),
    path('customer/dashboard/', views.customer_dashboard, name='customer_dashboard'),
    path('customer/events/<int:pk>/book/', views.booking_create, name='booking_create'),
    path('customer/bookings/<int:booking_id>/payment/', views.payment, name='payment'),
    path('customer/bookings/', views.booking_history, name='booking_history'),
    path('customer/bookings/<int:booking_id>/cancel/', views.booking_cancel, name='booking_cancel'),
    path('customer/bookings/<int:booking_id>/ticket/', views.download_ticket, name='download_ticket'),
    path('customer/bookings/<int:booking_id>/review/', views.add_review, name='add_review'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
