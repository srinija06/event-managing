# Event Management System

## Requirements

- Python 3.7+
- MySQL 5.7+ or MySQL 8+

## Setup

```powershell
python -m pip install -r requirements.txt

$env:MYSQL_HOST="127.0.0.1"
$env:MYSQL_PORT="3307"
$env:MYSQL_DATABASE="event_management"
$env:MYSQL_USER="root"
$env:MYSQL_PASSWORD="<mysql-password>"

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Create the `event_management` database in MySQL before migration:

```sql
CREATE DATABASE event_management CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Booking confirmation emails are sent after a successful payment. The default development backend prints messages to the console. For actual delivery, set these variables in the process environment or in the root `.env` file:

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.example.com
EMAIL_PORT=587
EMAIL_HOST_USER=your-smtp-username
EMAIL_HOST_PASSWORD=your-smtp-password
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=events@example.com
```

Use the SMTP host, port, credentials, and TLS/SSL mode provided by your mail service. Keep real credentials out of source control. The configured payment flow is simulated: it creates a successful payment and transaction record without contacting an external gateway.
