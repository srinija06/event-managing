from datetime import date, time, timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Booking, Event, EventCategory, Payment, Review


User = get_user_model()


class EventManagementWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category, _ = EventCategory.objects.get_or_create(name='Music')
        cls.organizer = User.objects.create_user(
            username='org-fixture-01', email='org-fixture-01@example.test',
            password='Organizer-pass-123', role='organizer',
        )
        cls.other_organizer = User.objects.create_user(
            username='org-fixture-02', email='org-fixture-02@example.test',
            password='Organizer-pass-123', role='organizer',
        )
        cls.customer = User.objects.create_user(
            username='cust-fixture-01', password='Customer-pass-123',
            role='customer', email='cust-fixture-01@example.test',
        )
        cls.admin = User.objects.create_superuser(
            username='site-owner-fixture', password='Admin-pass-123',
            email='site-owner@example.test',
        )

    def create_event(self, **overrides):
        values = {
            'organizer': self.organizer,
            'category': self.category,
            'name': 'Community Concert',
            'description': 'A community music event.',
            'date': date.today() + timedelta(days=3),
            'time': time(18, 30),
            'location': 'Central Hall',
            'ticket_price': '25.00',
            'total_tickets': 20,
            'available_tickets': 20,
            'status': Event.Status.APPROVED,
        }
        values.update(overrides)
        return Event.objects.create(**values)

    def login_as(self, user):
        self.client.force_login(user)

    def test_createsuperuser_can_access_application_admin(self):
        self.assertEqual(self.admin.role, User.Roles.ADMIN)
        response = self.client.post(reverse('login'), {
            'role': 'admin', 'username': self.admin.username, 'password': 'Admin-pass-123',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.redirect_chain[0][0], reverse('admin_dashboard'))
        self.assertContains(response, 'Overview')
        self.assertContains(response, 'Login successful. Welcome!')

    def test_registration_login_logout_and_role_restrictions(self):
        response = self.client.post(reverse('register', args=['customer']), {
            'username': 'new-customer',
            'email': 'new@example.test',
            'password1': 'Strong-pass-9284',
            'password2': 'Strong-pass-9284',
        }, follow=True)
        self.assertEqual(response.redirect_chain[0][0], reverse('login'))
        self.assertContains(response, 'Registration successful! Please log in using your credentials.')
        created = User.objects.get(username='new-customer')
        self.assertEqual(created.role, User.Roles.CUSTOMER)
        self.assertTrue(created.is_active)
        self.assertNotEqual(created.password, 'Strong-pass-9284')
        self.assertTrue(created.check_password('Strong-pass-9284'))
        response = self.client.post(reverse('login'), {
            'role': 'customer', 'username': 'new-customer', 'password': 'Strong-pass-9284',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.redirect_chain[0][0], reverse('customer_dashboard'))
        self.assertContains(response, 'Customer Dashboard')
        self.assertContains(response, 'Login successful. Welcome!')
        self.client.post(reverse('logout'))
        self.assertNotIn('_auth_user_id', self.client.session)
        response = self.client.post(reverse('register', args=['organizer']), {
            'username': 'new-organizer',
            'email': 'new-organizer@example.test',
            'password1': 'Strong-pass-9284',
            'password2': 'Strong-pass-9284',
        }, follow=True)
        self.assertEqual(response.redirect_chain[0][0], reverse('login'))
        self.assertContains(response, 'Registration successful! Please log in using your credentials.')
        created_organizer = User.objects.get(username='new-organizer')
        self.assertEqual(created_organizer.role, User.Roles.ORGANIZER)
        self.client.post(reverse('logout'))
        response = self.client.post(reverse('login'), {
            'role': 'organizer', 'username': 'new-organizer', 'password': 'Strong-pass-9284',
        }, follow=True)
        self.assertEqual(response.redirect_chain[0][0], reverse('organizer_dashboard'))
        self.assertContains(response, 'Organizer Dashboard')
        self.client.post(reverse('logout'))
        self.client.post(reverse('login'), {
            'role': 'customer', 'username': self.customer.username, 'password': 'Customer-pass-123',
        })
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 404)

    def test_invalid_login_duplicate_username_and_duplicate_email_are_reported(self):
        login_page = self.client.get(reverse('login'))
        for role in ('Admin', 'Organizer', 'Customer'):
            self.assertContains(login_page, role)
        registration_page = self.client.get(reverse('register', args=['customer']))
        self.assertContains(registration_page, 'Customer')
        self.assertContains(registration_page, 'Organizer')
        self.assertNotContains(registration_page, '>Admin<')
        response = self.client.post(reverse('login'), {
            'role': 'customer', 'username': self.customer.username, 'password': 'wrong-password',
        })
        self.assertContains(response, 'Invalid username or password. Please try again.')
        payload = {
            'username': self.customer.username,
            'email': 'new-address@example.test',
            'password1': 'Strong-pass-9284',
            'password2': 'Strong-pass-9284',
        }
        response = self.client.post(reverse('register', args=['customer']), payload)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'A user with that username already exists.')
        self.assertFalse(User.objects.filter(email='new-address@example.test').exists())
        payload['username'] = 'another-customer'
        payload['email'] = 'CUST-FIXTURE-01@example.test'
        response = self.client.post(reverse('register', args=['customer']), payload)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'An account with this email address already exists.')
        self.assertFalse(User.objects.filter(username='another-customer').exists())
        response = self.client.get(reverse('register', args=['admin']))
        self.assertEqual(response.status_code, 404)
        response = self.client.post(reverse('login'), {
            'role': 'organizer', 'username': self.customer.username, 'password': 'Customer-pass-123',
        })
        self.assertContains(response, 'Selected account type does not match this account.')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_seed_categories_appear_in_admin_organizer_and_customer_pages(self):
        names = [
            'Music', 'Dance', 'Sports', 'Technology', 'Education',
            'Cultural', 'Entertainment', 'Business', 'Food', 'Art',
        ]
        for name in names:
            EventCategory.objects.get_or_create(name=name)

        self.login_as(self.admin)
        admin_page = self.client.get(reverse('admin_categories'))
        self.assertTrue(all(name in admin_page.content.decode() for name in names))

        self.client.logout()
        self.login_as(self.organizer)
        organizer_form = self.client.get(reverse('event_create'))
        self.assertTrue(all(name in organizer_form.content.decode() for name in names))

        self.client.logout()
        self.login_as(self.customer)
        customer_page = self.client.get(reverse('customer_dashboard'))
        self.assertTrue(all(name in customer_page.content.decode() for name in names))

    def test_blocked_accounts_cannot_login_or_open_customer_dashboard(self):
        self.customer.is_blocked = True
        self.customer.save(update_fields=['is_blocked'])
        response = self.client.post(reverse('login'), {
            'role': 'customer', 'username': self.customer.username, 'password': 'Customer-pass-123',
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.login_as(self.customer)
        self.assertEqual(self.client.get(reverse('customer_dashboard')).status_code, 302)

    def test_admin_can_approve_reject_and_view_events_bookings_and_payments(self):
        event = self.create_event(status=Event.Status.PENDING)
        self.login_as(self.admin)
        self.assertEqual(self.client.get(reverse('event_status', args=[event.pk, 'approved'])).status_code, 405)
        self.assertEqual(self.client.post(reverse('event_status', args=[event.pk, 'approved'])).status_code, 302)
        event.refresh_from_db()
        self.assertEqual(event.status, Event.Status.APPROVED)
        self.client.post(reverse('event_status', args=[event.pk, 'rejected']))
        event.refresh_from_db()
        self.assertEqual(event.status, Event.Status.REJECTED)
        booking = Booking.objects.create(
            customer=self.customer, event=event, quantity=1, total_amount='25.00',
            status=Booking.Status.CONFIRMED,
        )
        Payment.objects.create(
            booking=booking, amount='25.00', status=Payment.Status.SUCCESSFUL,
            transaction_id='SIM-ADMIN-TEST',
        )
        response = self.client.get(reverse('admin_events'))
        self.assertContains(response, event.name)
        self.assertContains(response, 'Rejected')
        response = self.client.get(reverse('admin_bookings'))
        self.assertContains(response, self.customer.username)
        self.assertContains(response, event.name)
        response = self.client.get(reverse('admin_payments'))
        self.assertContains(response, 'SIM-ADMIN-TEST')

    def test_admin_approval_updates_customer_and_organizer_views(self):
        approved_event = self.create_event(name='Approved By Admin', status=Event.Status.PENDING)
        rejected_event = self.create_event(name='Rejected By Admin', status=Event.Status.PENDING)
        self.login_as(self.admin)
        approvals = self.client.get(reverse('admin_event_approvals'))
        self.assertContains(approvals, approved_event.name)
        self.assertContains(approvals, rejected_event.name)
        response = self.client.post(
            reverse('event_status', args=[approved_event.pk, 'approved']), follow=True,
        )
        self.assertContains(response, 'Event approved.')
        self.assertContains(response, 'Approved')
        response = self.client.post(
            reverse('event_status', args=[rejected_event.pk, 'rejected']), follow=True,
        )
        self.assertContains(response, 'Event rejected.')
        self.client.logout()

        self.login_as(self.customer)
        customer_events = self.client.get(reverse('customer_dashboard'))
        self.assertContains(customer_events, approved_event.name)
        self.assertNotContains(customer_events, rejected_event.name)
        self.client.logout()

        self.login_as(self.organizer)
        organizer_events = self.client.get(reverse('organizer_dashboard'))
        self.assertContains(organizer_events, 'Approved')
        self.assertContains(organizer_events, 'Rejected')

    def test_admin_management_pages_filter_records_and_show_empty_states(self):
        event = self.create_event(status=Event.Status.PENDING)
        self.login_as(self.admin)
        customers = self.client.get(reverse('admin_customers'))
        self.assertContains(customers, self.customer.username)
        self.assertContains(customers, self.customer.email)
        self.assertNotContains(customers, self.organizer.email)

        organizers = self.client.get(reverse('admin_organizers'))
        self.assertContains(organizers, self.organizer.username)
        self.assertContains(organizers, self.organizer.email)
        self.assertNotContains(organizers, self.customer.username)

        approvals = self.client.get(reverse('admin_event_approvals'))
        self.assertContains(approvals, event.name)
        self.assertContains(approvals, self.organizer.username)
        self.assertContains(approvals, self.category.name)
        self.assertContains(approvals, 'Pending')

        bookings = self.client.get(reverse('admin_bookings'))
        self.assertContains(bookings, 'No bookings found.')
        payments = self.client.get(reverse('admin_payments'))
        self.assertContains(payments, 'No payment transactions found.')
        for route in (
            'admin_dashboard', 'admin_customers', 'admin_organizers',
            'admin_event_approvals', 'admin_events', 'admin_categories',
            'admin_bookings', 'admin_payments',
        ):
            self.assertContains(customers, reverse(route))
        self.assertNotContains(self.client.get(reverse('admin_dashboard')), '<table', html=False)

    def test_admin_overview_statistics_are_dynamic_and_include_all_statuses(self):
        self.create_event(name='Pending Count', status=Event.Status.PENDING)
        self.create_event(name='Approved Count', status=Event.Status.APPROVED)
        self.create_event(name='Rejected Count', status=Event.Status.REJECTED)
        Booking.objects.create(
            customer=self.customer,
            event=Event.objects.get(name='Pending Count'),
            quantity=1,
            total_amount='25.00',
        )
        self.login_as(self.admin)
        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response.context['customer_count'], 1)
        self.assertEqual(response.context['organizer_count'], 2)
        self.assertEqual(response.context['event_count'], 3)
        self.assertEqual(response.context['booking_count'], 1)
        self.assertEqual(response.context['pending_event_count'], 1)
        self.assertEqual(response.context['approved_event_count'], 1)
        self.assertEqual(response.context['rejected_event_count'], 1)
        for label in ('Total Customers', 'Total Organizers', 'Total Events', 'Total Bookings',
                      'Pending Events', 'Approved Events', 'Rejected Events'):
            self.assertContains(response, label)

    def test_admin_category_crud_and_user_block_activation(self):
        self.login_as(self.admin)
        response = self.client.post(reverse('category_create'), {'name': 'Theatre', 'description': 'Plays'})
        self.assertEqual(response.status_code, 302)
        category = EventCategory.objects.get(name='Theatre')
        response = self.client.post(reverse('category_update', args=[category.pk]), {
            'name': 'Performing Arts', 'description': 'Live performances',
        })
        self.assertEqual(response.status_code, 302)
        category.refresh_from_db()
        self.assertEqual(category.name, 'Performing Arts')
        duplicate = self.client.post(reverse('category_create'), {
            'name': 'Performing Arts', 'description': 'Duplicate name',
        })
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(EventCategory.objects.filter(name='Performing Arts').count(), 1)
        self.client.post(reverse('category_delete', args=[category.pk]))
        self.assertFalse(EventCategory.objects.filter(pk=category.pk).exists())
        used_category = EventCategory.objects.create(name='In Use')
        event = self.create_event(category=used_category)
        response = self.client.post(reverse('category_delete', args=[used_category.pk]), follow=True)
        self.assertContains(response, 'Category cannot be deleted because it is used by events.')
        self.assertTrue(EventCategory.objects.filter(pk=used_category.pk).exists())
        self.assertTrue(Event.objects.filter(pk=event.pk).exists())
        self.client.post(reverse('toggle_user', args=[self.customer.pk]))
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_blocked)
        self.client.post(reverse('toggle_user', args=[self.customer.pk]))
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_blocked)
        self.assertEqual(self.client.post(reverse('toggle_user', args=[self.admin.pk])).status_code, 404)

        self.client.post(reverse('toggle_user', args=[self.organizer.pk]))
        self.organizer.refresh_from_db()
        self.assertTrue(self.organizer.is_blocked)
        organizer_client = Client()
        organizer_client.force_login(self.organizer)
        self.assertEqual(organizer_client.get(reverse('organizer_dashboard')).status_code, 302)
        self.assertNotIn('_auth_user_id', organizer_client.session)
        self.client.post(reverse('toggle_user', args=[self.organizer.pk]))
        self.organizer.refresh_from_db()
        self.assertFalse(self.organizer.is_blocked)

    def test_customer_and_organizer_empty_states_exclude_administrators(self):
        User.objects.filter(role=User.Roles.CUSTOMER).delete()
        User.objects.filter(role=User.Roles.ORGANIZER).delete()
        self.login_as(self.admin)
        customers = self.client.get(reverse('admin_customers'))
        self.assertContains(customers, 'No customers registered yet.')
        self.assertFalse(any(account.pk == self.admin.pk for account in customers.context['accounts']))
        organizers = self.client.get(reverse('admin_organizers'))
        self.assertContains(organizers, 'No organizers registered yet.')
        self.assertFalse(any(account.pk == self.admin.pk for account in organizers.context['accounts']))

    def test_organizer_creates_updates_deletes_and_uploads_poster(self):
        buffer = BytesIO()
        Image.new('RGB', (12, 12), color='blue').save(buffer, format='PNG')
        image = SimpleUploadedFile('poster.png', buffer.getvalue(), content_type='image/png')
        self.login_as(self.organizer)
        response = self.client.post(reverse('event_create'), {
            'name': 'Organizer Event',
            'description': 'Created for integration testing.',
            'category': self.category.pk,
            'date': (date.today() + timedelta(days=5)).isoformat(),
            'time': '19:30',
            'location': 'Test Venue',
            'ticket_price': '10.00',
            'total_tickets': '8',
            'poster': image,
        })
        self.assertEqual(response.status_code, 302)
        event = Event.objects.get(name='Organizer Event')
        self.assertEqual(event.organizer, self.organizer)
        self.assertEqual(event.status, Event.Status.PENDING)
        self.assertEqual(event.available_tickets, 8)
        self.assertTrue(bool(event.poster))
        response = self.client.post(reverse('event_update', args=[event.pk]), {
            'name': 'Organizer Event Updated',
            'description': 'Updated description.',
            'category': self.category.pk,
            'date': (date.today() + timedelta(days=6)).isoformat(),
            'time': '20:00',
            'location': 'New Venue',
            'ticket_price': '12.00',
            'total_tickets': '8',
        })
        self.assertEqual(response.status_code, 302)
        event.refresh_from_db()
        self.assertEqual(event.name, 'Organizer Event Updated')
        self.assertEqual(event.status, Event.Status.PENDING)
        self.client.post(reverse('event_delete', args=[event.pk]))
        self.assertFalse(Event.objects.filter(pk=event.pk).exists())

    def test_organizer_is_limited_to_own_events_and_booking_data(self):
        own = self.create_event(name='Own Event')
        theirs = self.create_event(name='Other Event', organizer=self.other_organizer)
        self.login_as(self.organizer)
        self.assertEqual(self.client.get(reverse('event_update', args=[theirs.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('event_delete', args=[theirs.pk])).status_code, 404)
        Booking.objects.create(customer=self.customer, event=own, quantity=1, total_amount='25.00')
        Booking.objects.create(customer=self.customer, event=theirs, quantity=1, total_amount='25.00')
        response = self.client.get(reverse('organizer_dashboard'))
        self.assertContains(response, 'Own Event')
        self.assertNotContains(response, 'Other Event')

    def test_organizer_dashboard_reports_approval_bookings_sales_and_revenue(self):
        event = self.create_event(status=Event.Status.PENDING)
        Booking.objects.create(
            customer=self.customer, event=event, quantity=3, total_amount='75.00',
            status=Booking.Status.CONFIRMED,
        )
        self.login_as(self.organizer)
        response = self.client.get(reverse('organizer_dashboard'))
        self.assertContains(response, 'Pending')
        self.assertContains(response, self.customer.username)
        self.assertContains(response, '75.00')
        self.assertEqual(event.sold_tickets, 3)

    def test_organizer_manages_ticket_availability_without_undercutting_sales(self):
        event = self.create_event(total_tickets=10, available_tickets=7)
        Booking.objects.create(
            customer=self.customer, event=event, quantity=3, total_amount='75.00',
            status=Booking.Status.CONFIRMED,
        )
        self.login_as(self.organizer)
        response = self.client.post(reverse('availability_update', args=[event.pk]), {'total_tickets': '15'})
        self.assertEqual(response.status_code, 302)
        event.refresh_from_db()
        self.assertEqual(event.available_tickets, 12)
        response = self.client.post(reverse('availability_update', args=[event.pk]), {'total_tickets': '2'})
        self.assertEqual(response.status_code, 200)
        event.refresh_from_db()
        self.assertEqual(event.total_tickets, 15)
        response = self.client.post(reverse('availability_update', args=[event.pk]), {'total_tickets': '0'})
        self.assertEqual(response.status_code, 200)
        event.refresh_from_db()
        self.assertEqual(event.total_tickets, 15)

    def test_customer_listing_search_filters_details_and_approval_visibility(self):
        approved = self.create_event(name='Approved Jazz Night')
        self.create_event(name='Pending Jazz Night', status=Event.Status.PENDING)
        self.login_as(self.customer)
        response = self.client.get(reverse('customer_dashboard'), {'q': 'Jazz'})
        self.assertContains(response, 'Approved Jazz Night')
        self.assertNotContains(response, 'Pending Jazz Night')
        response = self.client.get(reverse('customer_dashboard'), {'category': self.category.pk})
        self.assertContains(response, approved.name)
        response = self.client.get(reverse('customer_dashboard'), {'date': approved.date.isoformat()})
        self.assertContains(response, approved.name)
        response = self.client.get(reverse('customer_dashboard'), {'location': 'Central'})
        self.assertContains(response, approved.name)
        self.assertEqual(self.client.get(reverse('event_detail', args=[approved.pk])).status_code, 200)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_booking_payment_stock_history_email_and_downloaded_ticket(self):
        event = self.create_event()
        self.login_as(self.customer)
        response = self.client.post(reverse('booking_create', args=[event.pk]), {'quantity': '2'})
        self.assertEqual(response.status_code, 302)
        booking = Booking.objects.get(customer=self.customer, event=event)
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertEqual(booking.total_amount, 50)
        response = self.client.post(reverse('payment', args=[booking.pk]))
        self.assertEqual(response.status_code, 302)
        booking.refresh_from_db()
        event.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(event.available_tickets, 18)
        self.assertEqual(booking.payment.status, Payment.Status.SUCCESSFUL)
        self.assertTrue(booking.payment.transaction_id.startswith('SIM-'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.customer.email])
        self.assertEqual(mail.outbox[0].subject, 'Booking confirmation')
        self.assertIn(event.name, mail.outbox[0].body)
        self.assertIn(booking.payment.transaction_id, mail.outbox[0].body)
        self.assertEqual(self.client.get(reverse('booking_history')).status_code, 200)
        ticket = self.client.get(reverse('download_ticket', args=[booking.pk]))
        self.assertEqual(ticket.status_code, 200)
        self.assertIn('attachment;', ticket['Content-Disposition'])
        self.assertContains(ticket, event.name)

    def test_duplicate_invalid_and_unapproved_booking_attempts_are_rejected(self):
        event = self.create_event()
        self.login_as(self.customer)
        self.assertEqual(self.client.post(reverse('booking_create', args=[event.pk]), {'quantity': '0'}).status_code, 200)
        self.assertFalse(Booking.objects.filter(customer=self.customer).exists())
        self.client.post(reverse('booking_create', args=[event.pk]), {'quantity': '1'})
        self.assertEqual(Booking.objects.filter(customer=self.customer, event=event).count(), 1)
        response = self.client.post(reverse('booking_create', args=[event.pk]), {'quantity': '1'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Booking.objects.filter(customer=self.customer, event=event).count(), 1)
        pending = self.create_event(name='Not Approved', status=Event.Status.PENDING)
        self.assertEqual(self.client.post(reverse('booking_create', args=[pending.pk]), {'quantity': '1'}).status_code, 404)

    def test_booking_creation_rechecks_for_an_active_booking_after_locking_event(self):
        event = self.create_event()
        self.login_as(self.customer)
        original_filter = Booking.objects.filter
        filter_calls = [0]

        def filter_with_concurrent_booking(*args, **kwargs):
            filter_calls[0] += 1
            if filter_calls[0] == 2:
                Booking.objects.create(
                    customer=self.customer, event=event, quantity=1, total_amount='25.00',
                )
            return original_filter(*args, **kwargs)

        with patch.object(Booking.objects, 'filter', side_effect=filter_with_concurrent_booking):
            response = self.client.post(reverse('booking_create', args=[event.pk]), {'quantity': '1'})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(filter_calls[0], 2)
        self.assertEqual(Booking.objects.filter(customer=self.customer, event=event).count(), 1)

    def test_my_bookings_offers_pay_now_only_for_valid_pending_bookings(self):
        valid_event = self.create_event(name='Payable Event')
        pending_event = self.create_event(name='Unapproved Event', status=Event.Status.PENDING)
        past_event = self.create_event(
            name='Started Event', date=date.today() - timedelta(days=1),
        )
        sold_out_event = self.create_event(name='Sold Out Event', available_tickets=0)
        for event in (valid_event, pending_event, past_event, sold_out_event):
            Booking.objects.create(
                customer=self.customer, event=event, quantity=1, total_amount='25.00',
            )

        self.login_as(self.customer)
        response = self.client.get(reverse('booking_history'))
        self.assertEqual(response.content.decode().count('>Pay Now</a>'), 1)
        self.assertContains(response, reverse('payment', args=[Booking.objects.get(event=valid_event).pk]))

    def test_payment_rejects_unapproved_or_started_events(self):
        unapproved_event = self.create_event(name='Approval Revoked')
        past_event = self.create_event(
            name='Payment Too Late', date=date.today() - timedelta(days=1),
        )
        bookings = [
            Booking.objects.create(
                customer=self.customer, event=event, quantity=1, total_amount='25.00',
            )
            for event in (unapproved_event, past_event)
        ]
        unapproved_event.status = Event.Status.REJECTED
        unapproved_event.save(update_fields=['status'])

        self.login_as(self.customer)
        for booking in bookings:
            response = self.client.post(reverse('payment', args=[booking.pk]))
            self.assertEqual(response.status_code, 302)
            booking.refresh_from_db()
            self.assertEqual(booking.status, Booking.Status.PENDING)
            self.assertFalse(Payment.objects.filter(booking=booking).exists())

    def test_payment_revalidates_approval_date_and_stock_inside_transaction(self):
        cases = (
            ('revoked', {'status': Event.Status.REJECTED}, Booking.Status.PENDING),
            ('past', {'date': date.today() - timedelta(days=1)}, Booking.Status.PENDING),
            ('sold-out', {'available_tickets': 0}, Booking.Status.CANCELLED),
        )
        self.login_as(self.customer)
        for name, changes, expected_status in cases:
            event = self.create_event(name=f'Revalidate {name}')
            booking = Booking.objects.create(
                customer=self.customer, event=event, quantity=1, total_amount='25.00',
            )
            original_select_for_update = Event.objects.select_for_update

            def update_before_locked_read(*args, **kwargs):
                Event.objects.filter(pk=event.pk).update(**changes)
                return original_select_for_update(*args, **kwargs)

            with patch.object(
                Event.objects, 'select_for_update', side_effect=update_before_locked_read,
            ):
                response = self.client.post(reverse('payment', args=[booking.pk]))

            self.assertEqual(response.status_code, 302)
            booking.refresh_from_db()
            self.assertEqual(booking.status, expected_status)
            self.assertFalse(Payment.objects.filter(booking=booking).exists())

    def test_downloaded_ticket_escapes_user_entered_html(self):
        event = self.create_event(name='<script>alert("event")</script>', location='<img src=x onerror=alert(1)>')
        self.customer.first_name = '<script>alert("customer")</script>'
        self.customer.save(update_fields=['first_name'])
        booking = Booking.objects.create(
            customer=self.customer, event=event, quantity=1, total_amount='25.00',
            status=Booking.Status.CONFIRMED,
        )
        Payment.objects.create(
            booking=booking, amount='25.00', status=Payment.Status.SUCCESSFUL,
            transaction_id='SIM-ESCAPE-TEST',
        )
        self.login_as(self.customer)

        ticket = self.client.get(reverse('download_ticket', args=[booking.pk]))
        content = ticket.content.decode()
        self.assertEqual(ticket.status_code, 200)
        self.assertNotIn('<script>', content)
        self.assertNotIn('<img src=x', content)
        self.assertIn('&lt;script&gt;', content)
        self.assertIn('&lt;img src=x', content)

    def test_cancellation_restores_inventory_and_rejects_late_cancel(self):
        event = self.create_event()
        booking = Booking.objects.create(
            customer=self.customer, event=event, quantity=2, total_amount='50.00',
            status=Booking.Status.CONFIRMED,
        )
        Payment.objects.create(
            booking=booking, amount='50.00', status=Payment.Status.SUCCESSFUL,
            transaction_id='SIM-CANCEL-TEST',
        )
        self.login_as(self.customer)
        self.client.post(reverse('booking_cancel', args=[booking.pk]))
        booking.refresh_from_db()
        event.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(event.available_tickets, 22)
        late_event = self.create_event(
            name='Event Started', date=date.today() - timedelta(days=1), time=time(18, 30),
        )
        late_booking = Booking.objects.create(
            customer=self.customer, event=late_event, quantity=1, total_amount='25.00',
            status=Booking.Status.CONFIRMED,
        )
        self.client.post(reverse('booking_cancel', args=[late_booking.pk]))
        late_booking.refresh_from_db()
        self.assertEqual(late_booking.status, Booking.Status.CONFIRMED)
        booking.payment.refresh_from_db()
        self.assertEqual(booking.payment.status, Payment.Status.SUCCESSFUL)

    def test_reviews_require_completed_paid_booking_and_are_unique(self):
        event = self.create_event(
            date=date.today() - timedelta(days=1), status=Event.Status.APPROVED,
        )
        booking = Booking.objects.create(
            customer=self.customer, event=event, quantity=1, total_amount='25.00',
            status=Booking.Status.CONFIRMED,
        )
        Payment.objects.create(
            booking=booking, amount='25.00', status=Payment.Status.SUCCESSFUL,
            transaction_id='SIM-REVIEW-TEST',
        )
        self.login_as(self.customer)
        response = self.client.post(reverse('add_review', args=[booking.pk]), {
            'rating': '5', 'comment': 'Great event.',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Review.objects.filter(customer=self.customer, event=event).count(), 1)
        self.client.post(reverse('add_review', args=[booking.pk]), {'rating': '4', 'comment': 'Duplicate'})
        self.assertEqual(Review.objects.filter(customer=self.customer, event=event).count(), 1)

    def test_forms_reject_invalid_event_dates_and_invalid_reviews(self):
        self.login_as(self.organizer)
        response = self.client.post(reverse('event_create'), {
            'name': 'Past Event',
            'description': 'Invalid date.',
            'category': self.category.pk,
            'date': (date.today() - timedelta(days=1)).isoformat(),
            'time': '18:30',
            'location': 'Central Hall',
            'ticket_price': '10.00',
            'total_tickets': '10',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Event.objects.filter(name='Past Event').exists())
        self.login_as(self.customer)
        future_event = self.create_event(date=date.today() - timedelta(days=1))
        booking = Booking.objects.create(
            customer=self.customer, event=future_event, quantity=1, total_amount='25.00',
            status=Booking.Status.CONFIRMED,
        )
        Payment.objects.create(
            booking=booking, amount='25.00', status=Payment.Status.SUCCESSFUL,
            transaction_id='SIM-INVALID-REVIEW',
        )
        response = self.client.post(reverse('add_review', args=[booking.pk]), {
            'rating': '8', 'comment': 'Invalid rating.',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Review.objects.filter(customer=self.customer, event=future_event).exists())

    def test_template_structure_and_responsive_styles_are_present(self):
        event = self.create_event()
        response = self.client.get(reverse('event_list'))
        self.assertContains(response, '<nav', html=False)
        self.assertContains(response, 'event-card')
        self.assertContains(response, event.name)
        css = (Path(__file__).resolve().parent.parent / 'static' / 'css' / 'responsive.css').read_text()
        self.assertIn('@media (max-width:480px)', css)
        self.assertIn('grid-template-columns:1fr', css)
        self.assertEqual(self.client.get(reverse('event_detail', args=[event.pk])).status_code, 200)

    def test_all_existing_page_templates_render(self):
        event = self.create_event()
        past_event = self.create_event(
            name='Past Review Event', date=date.today() - timedelta(days=1),
        )
        bookable_event = self.create_event(name='Bookable Event')
        payment_event = self.create_event(name='Payment Event')
        pending_booking = Booking.objects.create(
            customer=self.customer, event=payment_event, quantity=1, total_amount='25.00',
        )
        confirmed_booking = Booking.objects.create(
            customer=self.customer, event=past_event, quantity=1, total_amount='25.00',
            status=Booking.Status.CONFIRMED,
        )
        Payment.objects.create(
            booking=confirmed_booking, amount='25.00', status=Payment.Status.SUCCESSFUL,
            transaction_id='SIM-RENDER-TEST',
        )

        self.assertEqual(self.client.get(reverse('home')).status_code, 200)
        self.assertEqual(self.client.get(reverse('login')).status_code, 200)
        self.assertEqual(self.client.get(reverse('register', args=['customer'])).status_code, 200)
        self.assertEqual(self.client.get(reverse('register', args=['organizer'])).status_code, 200)
        self.assertEqual(self.client.get(reverse('event_detail', args=[event.pk])).status_code, 200)

        self.login_as(self.admin)
        admin_routes = (
            'admin_dashboard', 'admin_customers', 'admin_organizers',
            'admin_event_approvals', 'admin_events', 'admin_categories',
            'admin_bookings', 'admin_payments',
        )
        for route in admin_routes:
            response = self.client.get(reverse(route))
            self.assertEqual(response.status_code, 200, route)
            self.assertContains(response, 'ADMINISTRATION')
        self.assertEqual(self.client.get(reverse('category_create')).status_code, 200)
        self.assertEqual(self.client.get(reverse('category_update', args=[self.category.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('category_delete', args=[self.category.pk])).status_code, 200)

        self.client.logout()
        self.login_as(self.organizer)
        self.assertEqual(self.client.get(reverse('organizer_dashboard')).status_code, 200)
        self.assertEqual(self.client.get(reverse('event_create')).status_code, 200)
        self.assertEqual(self.client.get(reverse('event_update', args=[event.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('event_delete', args=[event.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('availability_update', args=[event.pk])).status_code, 200)

        self.client.logout()
        self.login_as(self.customer)
        self.assertEqual(self.client.get(reverse('customer_dashboard')).status_code, 200)
        self.assertEqual(self.client.get(reverse('booking_create', args=[bookable_event.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('payment', args=[pending_booking.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('booking_history')).status_code, 200)
        self.assertEqual(self.client.get(reverse('add_review', args=[confirmed_booking.pk])).status_code, 200)
