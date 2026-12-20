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

Set `EMAIL_BACKEND` to `django.core.mail.backends.smtp.EmailBackend` and configure SMTP settings in `event_management/settings.py` for production email delivery. The default development backend prints confirmation emails to the console.

The configured payment flow is simulated: it creates a successful payment and transaction record without contacting an external gateway.
