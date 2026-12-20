from datetime import datetime

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import User, Event, EventCategory, Booking, Review


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email address already exists.')
        return email

    def save(self, commit=True, role=None):
        user = super().save(commit=False)
        if role:
            user.role = role
        user.is_active = True
        if commit:
            user.save()
        return user


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ('name', 'description', 'category', 'date', 'time', 'location',
                  'ticket_price', 'total_tickets', 'poster')
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'time': forms.TimeInput(attrs={'type': 'time'}),
            'description': forms.Textarea(attrs={'rows': 6}),
        }

    def clean(self):
        cleaned_data = super().clean()
        event_date = cleaned_data.get('date')
        event_time = cleaned_data.get('time')
        if event_date and event_time:
            event_datetime = timezone.make_aware(
                datetime.combine(event_date, event_time),
                timezone.get_current_timezone(),
            )
            if event_datetime < timezone.now():
                self.add_error('date', 'Event date and time cannot be in the past.')
        return cleaned_data


class CategoryForm(forms.ModelForm):
    class Meta:
        model = EventCategory
        fields = ('name', 'description')


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ('quantity',)

    def clean_quantity(self):
        quantity = self.cleaned_data['quantity']
        if quantity < 1:
            raise forms.ValidationError('Quantity must be at least 1.')
        return quantity


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ('rating', 'comment')
        widgets = {'comment': forms.Textarea(attrs={'rows': 4})}
