from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, EventCategory, Event, Booking, Payment, Review

admin.site.register(User, UserAdmin)
admin.site.register(EventCategory)
admin.site.register(Event)
admin.site.register(Booking)
admin.site.register(Payment)
admin.site.register(Review)
