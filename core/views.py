from decimal import Decimal
from html import escape
import uuid
from datetime import datetime

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Sum
from django.db.models.deletion import ProtectedError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils import timezone

from .forms import RegistrationForm, EventForm, CategoryForm, BookingForm, ReviewForm
from .models import User, EventCategory, Event, Booking, Payment, Review

ROLE_DASHBOARDS = {
    User.Roles.ADMIN: 'admin_dashboard',
    User.Roles.ORGANIZER: 'organizer_dashboard',
    User.Roles.CUSTOMER: 'customer_dashboard',
}


def role_required(*roles):
    def decorator(view):
        def wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')
            if request.user.is_blocked:
                logout(request)
                messages.error(request, 'Your account is blocked.')
                return redirect('login')
            if request.user.role not in roles:
                raise Http404
            return view(request, *args, **kwargs)
        return wrapped
    return decorator


def home(request):
    return event_list(request)


def login_view(request):
    if request.method == 'POST':
        selected_role = request.POST.get('role')
        if selected_role not in User.Roles.values:
            messages.error(request, 'Please select an account type.')
        else:
            user = authenticate(
                request,
                username=request.POST.get('username'),
                password=request.POST.get('password'),
            )
            if user is None:
                messages.error(request, 'Invalid username or password. Please try again.')
            elif user.role != selected_role:
                messages.error(request, 'Selected account type does not match this account.')
            elif user.is_blocked:
                messages.error(request, 'Your account is blocked.')
            else:
                login(request, user)
                messages.success(request, 'Login successful. Welcome!')
                return redirect(ROLE_DASHBOARDS[user.role])
    return render(request, 'core/login.html')


@login_required
@require_POST
def logout_view(request):
    logout(request)
    return redirect('home')


def register(request, role):
    if role not in ('customer', 'organizer'):
        raise Http404
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            form.save(role=role)
            messages.success(
                request,
                'Registration successful! Please log in using your credentials.',
            )
            return redirect('login')
    else:
        form = RegistrationForm()
    return render(request, 'core/register.html', {'form': form, 'role': role.title()})


@login_required
def dashboard(request):
    if request.user.is_blocked:
        return redirect('login')
    dashboard_name = ROLE_DASHBOARDS.get(request.user.role)
    if dashboard_name is None:
        raise Http404
    return redirect(dashboard_name)


@role_required('admin')
def admin_dashboard(request):
    context = {
        'customer_count': User.objects.filter(role='customer', is_superuser=False).count(),
        'organizer_count': User.objects.filter(role='organizer', is_superuser=False).count(),
        'event_count': Event.objects.count(),
        'booking_count': Booking.objects.count(),
        'pending_event_count': Event.objects.filter(status=Event.Status.PENDING).count(),
        'approved_event_count': Event.objects.filter(status=Event.Status.APPROVED).count(),
        'rejected_event_count': Event.objects.filter(status=Event.Status.REJECTED).count(),
        'active_page': 'overview',
        'page_title': 'Overview',
    }
    return render(request, 'core/admin/dashboard.html', context)


@role_required('admin')
def admin_customers(request):
    return render(request, 'core/admin/customers.html', {
        'accounts': User.objects.filter(
            role=User.Roles.CUSTOMER, is_superuser=False,
        ).order_by('username'),
        'active_page': 'customers',
        'page_title': 'Customers',
    })


@role_required('admin')
def admin_organizers(request):
    return render(request, 'core/admin/organizers.html', {
        'accounts': User.objects.filter(
            role=User.Roles.ORGANIZER, is_superuser=False,
        ).order_by('username'),
        'active_page': 'organizers',
        'page_title': 'Organizers',
    })


@role_required('admin')
def admin_event_approvals(request):
    return render(request, 'core/admin/event_approvals.html', {
        'events': Event.objects.filter(
            status=Event.Status.PENDING,
        ).select_related('organizer', 'category'),
        'active_page': 'approvals',
        'page_title': 'Event Approvals',
    })


@role_required('admin')
def admin_events(request):
    return render(request, 'core/admin/events.html', {
        'events': Event.objects.select_related('organizer', 'category').all(),
        'active_page': 'events',
        'page_title': 'All Events',
    })


@role_required('admin')
def admin_categories(request):
    return render(request, 'core/admin/categories.html', {
        'categories': EventCategory.objects.all(),
        'active_page': 'categories',
        'page_title': 'Categories',
    })


@role_required('admin')
def admin_bookings(request):
    return render(request, 'core/admin/bookings.html', {
        'bookings': Booking.objects.select_related('customer', 'event').all(),
        'active_page': 'bookings',
        'page_title': 'Bookings',
    })


@role_required('admin')
def admin_payments(request):
    return render(request, 'core/admin/payments.html', {
        'payments': Payment.objects.select_related(
            'booking', 'booking__customer', 'booking__event',
        ).all(),
        'active_page': 'payments',
        'page_title': 'Payments',
    })


@role_required('admin')
def category_create(request):
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Category added.')
            return redirect('admin_categories')
        messages.error(request, 'Category could not be added. Check the form errors.')
    else:
        form = CategoryForm()
    return render(request, 'core/admin/category_form.html', {
        'form': form,
        'active_page': 'categories',
        'page_title': 'Add Category',
    })


@role_required('admin')
def category_update(request, pk):
    category = get_object_or_404(EventCategory, pk=pk)
    if request.method == 'POST':
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            messages.success(request, 'Category updated.')
            return redirect('admin_categories')
        messages.error(request, 'Category could not be updated. Check the form errors.')
    else:
        form = CategoryForm(instance=category)
    return render(request, 'core/admin/category_form.html', {
        'form': form,
        'category': category,
        'active_page': 'categories',
        'page_title': 'Edit Category',
    })


@role_required('admin')
def category_delete(request, pk):
    category = get_object_or_404(EventCategory, pk=pk)
    if request.method == 'POST':
        try:
            category.delete()
            messages.success(request, 'Category deleted.')
        except ProtectedError:
            messages.error(request, 'Category cannot be deleted because it is used by events.')
        return redirect('admin_categories')
    return render(request, 'core/admin/confirm_delete.html', {
        'object': category,
        'active_page': 'categories',
        'page_title': 'Delete Category',
    })


@role_required('admin')
@require_POST
def event_status(request, pk, status):
    event = get_object_or_404(Event, pk=pk)
    if status not in ('approved', 'rejected'):
        raise Http404
    event.status = status
    event.save(update_fields=['status'])
    messages.success(request, f'Event {status}.')
    return redirect('admin_events')


@role_required('admin')
@require_POST
def toggle_user(request, pk):
    user = get_object_or_404(
        User,
        pk=pk,
        role__in=(User.Roles.CUSTOMER, User.Roles.ORGANIZER),
        is_superuser=False,
    )
    user.is_blocked = not user.is_blocked
    user.save(update_fields=['is_blocked'])
    action = 'blocked' if user.is_blocked else 'activated'
    messages.success(request, f'Account {action}.')
    return redirect('admin_customers' if user.role == User.Roles.CUSTOMER else 'admin_organizers')


@role_required('organizer')
def organizer_dashboard(request):
    events = Event.objects.filter(organizer=request.user)
    bookings = Booking.objects.filter(event__organizer=request.user)
    confirmed = bookings.filter(status='confirmed')
    revenue = confirmed.aggregate(total=Sum('total_amount'))['total'] or Decimal('0')
    context = {
        'events': events,
        'bookings': bookings.select_related('customer', 'event'),
        'event_count': events.count(),
        'ticket_count': confirmed.aggregate(total=Sum('quantity'))['total'] or 0,
        'revenue': revenue,
    }
    return render(request, 'core/organizer/dashboard.html', context)


@role_required('organizer')
def event_create(request):
    if request.method == 'POST':
        form = EventForm(request.POST, request.FILES)
        if form.is_valid():
            event = form.save(commit=False)
            event.organizer = request.user
            event.available_tickets = event.total_tickets
            event.save()
            messages.success(request, 'Event submitted for approval.')
            return redirect('organizer_dashboard')
    else:
        form = EventForm()
    return render(request, 'core/organizer/event_form.html', {'form': form})


@role_required('organizer')
def event_update(request, pk):
    event = get_object_or_404(Event, pk=pk, organizer=request.user)
    if request.method == 'POST':
        form = EventForm(request.POST, request.FILES, instance=event)
        if form.is_valid():
            updated = form.save(commit=False)
            sold = event.sold_tickets
            if updated.total_tickets < sold:
                form.add_error('total_tickets', f'Total tickets cannot be less than {sold} already sold.')
            else:
                updated.available_tickets = updated.total_tickets - sold
                updated.status = Event.Status.PENDING
                updated.save()
                messages.success(request, 'Event updated and submitted for approval.')
                return redirect('organizer_dashboard')
    else:
        form = EventForm(instance=event)
    return render(request, 'core/organizer/event_form.html', {'form': form, 'event': event})


@role_required('organizer')
def event_delete(request, pk):
    event = get_object_or_404(Event, pk=pk, organizer=request.user)
    if request.method == 'POST':
        event.delete()
        messages.success(request, 'Event deleted.')
        return redirect('organizer_dashboard')
    return render(request, 'core/organizer/confirm_delete.html', {'event': event})


@role_required('organizer')
def availability_update(request, pk):
    event = get_object_or_404(Event, pk=pk, organizer=request.user)
    sold = event.sold_tickets
    if request.method == 'POST':
        try:
            total = int(request.POST.get('total_tickets', 0))
        except (TypeError, ValueError):
            total = 0
        if total < max(1, sold):
            messages.error(request, f'Total tickets must be at least {max(1, sold)}.')
        else:
            event.total_tickets = total
            event.available_tickets = total - sold
            event.save(update_fields=['total_tickets', 'available_tickets'])
            messages.success(request, 'Availability updated.')
            return redirect('organizer_dashboard')
    return render(request, 'core/organizer/availability.html', {'event': event, 'sold': sold})


@role_required('customer')
def customer_dashboard(request):
    events = Event.objects.filter(status=Event.Status.APPROVED)
    query = request.GET
    if query.get('q'):
        events = events.filter(name__icontains=query['q'])
    if query.get('category'):
        if query['category'].isdigit():
            events = events.filter(category_id=query['category'])
        else:
            events = events.none()
    if query.get('date'):
        try:
            filter_date = datetime.strptime(query['date'], '%Y-%m-%d').date()
            events = events.filter(date=filter_date)
        except ValueError:
            events = events.none()
    if query.get('location'):
        events = events.filter(location__icontains=query['location'])
    return render(request, 'core/customer/dashboard.html', {
        'events': events,
        'categories': EventCategory.objects.all(),
        'bookings': Booking.objects.filter(customer=request.user).select_related('event'),
    })


def event_list(request):
    events = Event.objects.filter(status=Event.Status.APPROVED)
    if request.GET.get('q'):
        events = events.filter(name__icontains=request.GET['q'])
    if request.GET.get('category'):
        if request.GET['category'].isdigit():
            events = events.filter(category_id=request.GET['category'])
        else:
            events = events.none()
    if request.GET.get('date'):
        try:
            filter_date = datetime.strptime(request.GET['date'], '%Y-%m-%d').date()
            events = events.filter(date=filter_date)
        except ValueError:
            events = events.none()
    if request.GET.get('location'):
        events = events.filter(location__icontains=request.GET['location'])
    return render(request, 'core/event_list.html', {'events': events, 'categories': EventCategory.objects.all()})


def event_detail(request, pk):
    event = get_object_or_404(Event, pk=pk, status=Event.Status.APPROVED)
    return render(request, 'core/event_detail.html', {
        'event': event,
        'reviews': event.reviews.select_related('customer'),
    })


def _event_datetime(event):
    return timezone.make_aware(
        datetime.combine(event.date, event.time),
        timezone.get_current_timezone(),
    )


def _payment_block_reason(booking, now=None):
    if booking.event.status != Event.Status.APPROVED:
        return 'This event is no longer approved for payment.'
    if (now or timezone.now()) >= _event_datetime(booking.event):
        return 'This event has already started and can no longer be paid for.'
    if booking.quantity > booking.event.available_tickets:
        return 'Tickets are no longer available.'
    return None


@role_required('customer')
def booking_create(request, pk):
    event = get_object_or_404(Event, pk=pk, status=Event.Status.APPROVED)
    if timezone.now() >= _event_datetime(event):
        messages.error(request, 'This event can no longer be booked.')
        return redirect('event_detail', pk=pk)
    if Booking.objects.filter(customer=request.user, event=event).exclude(status='cancelled').exists():
        messages.error(request, 'You already have an active booking for this event.')
        return redirect('customer_dashboard')
    if request.method == 'POST':
        form = BookingForm(request.POST)
        if form.is_valid():
            quantity = form.cleaned_data['quantity']
            if quantity > event.available_tickets:
                form.add_error('quantity', f'Only {event.available_tickets} tickets are available.')
            else:
                with transaction.atomic():
                    event = Event.objects.select_for_update().get(pk=event.pk)
                    if Booking.objects.filter(
                        customer=request.user, event=event,
                    ).exclude(status=Booking.Status.CANCELLED).exists():
                        messages.error(request, 'You already have an active booking for this event.')
                        return redirect('customer_dashboard')
                    if quantity > event.available_tickets:
                        form.add_error('quantity', 'Not enough tickets are available.')
                    else:
                        booking = form.save(commit=False)
                        booking.customer = request.user
                        booking.event = event
                        booking.total_amount = event.ticket_price * quantity
                        booking.save()
                        return redirect('payment', booking_id=booking.pk)
    else:
        form = BookingForm()
    return render(request, 'core/customer/booking.html', {'event': event, 'form': form})


@role_required('customer')
def payment(request, booking_id):
    booking = get_object_or_404(Booking, pk=booking_id, customer=request.user)
    if booking.status != Booking.Status.PENDING:
        return redirect('booking_history')
    block_reason = _payment_block_reason(booking)
    if block_reason:
        messages.error(request, block_reason)
        return redirect('booking_history')
    if request.method == 'POST':
        with transaction.atomic():
            locked_booking = Booking.objects.select_for_update().get(pk=booking.pk)
            if locked_booking.status != Booking.Status.PENDING:
                return redirect('booking_history')
            event = Event.objects.select_for_update().get(pk=locked_booking.event_id)
            locked_booking.event = event
            block_reason = _payment_block_reason(locked_booking)
            if block_reason:
                messages.error(request, block_reason)
                if block_reason == 'Tickets are no longer available.':
                    locked_booking.status = Booking.Status.CANCELLED
                    locked_booking.save(update_fields=['status'])
                return redirect('booking_history')
            payment_obj = Payment.objects.create(
                booking=locked_booking,
                amount=locked_booking.total_amount,
                status=Payment.Status.SUCCESSFUL,
                transaction_id='SIM-' + uuid.uuid4().hex[:16].upper(),
            )
            locked_booking.status = Booking.Status.CONFIRMED
            locked_booking.save(update_fields=['status'])
            event.available_tickets -= locked_booking.quantity
            event.save(update_fields=['available_tickets'])
        send_mail(
            'Booking confirmation',
            f'Booking confirmed for {event.name}. Transaction: {payment_obj.transaction_id}.',
            None,
            [request.user.email],
        )
        messages.success(request, 'Payment successful. Booking confirmed.')
        return redirect('booking_history')
    return render(request, 'core/customer/payment.html', {'booking': booking})


@role_required('customer')
def booking_history(request):
    bookings = Booking.objects.filter(customer=request.user).select_related('event')
    now = timezone.now()
    for booking in bookings:
        booking.can_pay = (
            booking.status == Booking.Status.PENDING
            and _payment_block_reason(booking, now=now) is None
        )
    return render(request, 'core/customer/bookings.html', {'bookings': bookings})


@role_required('customer')
@require_POST
def booking_cancel(request, booking_id):
    booking = get_object_or_404(Booking, pk=booking_id, customer=request.user)
    event_datetime = timezone.make_aware(
        datetime.combine(booking.event.date, booking.event.time),
        timezone.get_current_timezone(),
    )
    if booking.status == 'cancelled':
        messages.info(request, 'Booking is already cancelled.')
    elif timezone.now() >= event_datetime:
        messages.error(request, 'Cancellation is only allowed before the event.')
    else:
        with transaction.atomic():
            booking = Booking.objects.select_for_update().select_related('event').get(pk=booking.pk)
            event = Event.objects.select_for_update().get(pk=booking.event_id)
            if booking.status == 'confirmed':
                event.available_tickets += booking.quantity
                event.save(update_fields=['available_tickets'])
            booking.status = 'cancelled'
            booking.save(update_fields=['status'])
        messages.success(request, 'Booking cancelled.')
    return redirect('booking_history')


@role_required('customer')
def download_ticket(request, booking_id):
    booking = get_object_or_404(
        Booking, pk=booking_id, customer=request.user, status='confirmed',
        payment__status=Payment.Status.SUCCESSFUL,
    )
    transaction_id = getattr(getattr(booking, 'payment', None), 'transaction_id', 'N/A')
    customer_name = escape(booking.customer.get_full_name() or booking.customer.username)
    event_name = escape(booking.event.name)
    event_date = escape(f'{booking.event.date} {booking.event.time}')
    location = escape(booking.event.location)
    transaction_id = escape(transaction_id)
    content = (
        '<html><body><h1>Event Ticket</h1>'
        f'<p>Booking ID: {booking.id}</p>'
        f'<p>Customer: {customer_name}</p>'
        f'<p>Event: {event_name}</p>'
        f'<p>Date: {event_date}</p>'
        f'<p>Location: {location}</p>'
        f'<p>Tickets: {booking.quantity}</p>'
        f'<p>Transaction: {transaction_id}</p>'
        '</body></html>'
    )
    response = HttpResponse(content, content_type='text/html')
    response['Content-Disposition'] = f'attachment; filename="ticket-{booking.id}.html"'
    return response


@role_required('customer')
def add_review(request, booking_id):
    booking = get_object_or_404(
        Booking, pk=booking_id, customer=request.user, status='confirmed',
        payment__status=Payment.Status.SUCCESSFUL,
    )
    if timezone.now() <= _event_datetime(booking.event):
        messages.error(request, 'Reviews are allowed only after the event.')
        return redirect('booking_history')
    if Review.objects.filter(customer=request.user, event=booking.event).exists():
        messages.error(request, 'You have already submitted a review.')
        return redirect('booking_history')
    if request.method == 'POST':
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.customer = request.user
            review.event = booking.event
            review.save()
            messages.success(request, 'Review submitted.')
            return redirect('booking_history')
    else:
        form = ReviewForm()
    return render(request, 'core/customer/review.html', {'form': form, 'event': booking.event})
