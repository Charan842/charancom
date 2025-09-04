from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.utils import timezone

# Create your models here.

class CustomUserManager(BaseUserManager):
    def create_user(self, prefix, first_name, last_name, date_of_birth, password=None, **extra_fields):
        if not prefix:
            raise ValueError('The prefix must be set')
        email = f"{prefix}@charan.uq"
        if not password:
            raise ValueError('The password must be set')
        extra_fields.pop('email', None)  # Remove email if present
        user = self.model(
            prefix=prefix,
            email=email,
            first_name=first_name,
            last_name=last_name,
            date_of_birth=date_of_birth,
            **extra_fields
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, prefix, first_name, last_name, date_of_birth, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(prefix, first_name, last_name, date_of_birth, password, **extra_fields)

class CustomUser(AbstractBaseUser, PermissionsMixin):
    prefix = models.CharField(max_length=150, unique=True)
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=30)
    last_name = models.CharField(max_length=30)
    date_of_birth = models.DateField()
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    THEME_CHOICES = [
        ("auto", "Auto"),
        ("light", "Light"),
        ("dark", "Dark"),
    ]
    theme = models.CharField(max_length=10, choices=THEME_CHOICES, default="auto")
    profile_pic = models.ImageField(upload_to='profile_pics/', default='profile_pics/default.png', blank=True)
    browser_notif = models.BooleanField(default=True)
    inapp_notif = models.BooleanField(default=True)

    objects = CustomUserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['prefix', 'first_name', 'last_name', 'date_of_birth']

    def __str__(self):
        return self.email

class Attachment(models.Model):
    email = models.ForeignKey('Email', on_delete=models.CASCADE, related_name='attachments')
    file = models.FileField(upload_to='attachments/')
    uploaded_at = models.DateTimeField(auto_now_add=True)

class Label(models.Model):
    name = models.CharField(max_length=32)
    color = models.CharField(max_length=16, default='#6366f1')  # Default to a blue shade
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='labels')

    def __str__(self):
        return self.name

class Email(models.Model):
    STATUS_CHOICES = [
        ('inbox', 'Inbox'),
        ('sent', 'Sent'),
        ('archived', 'Archived'),
    ]
    sender = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='sent_emails')
    recipient = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='received_emails')
    subject = models.CharField(max_length=255)
    body = models.TextField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='inbox')
    is_read = models.BooleanField(default=False)
    sent_at = models.DateTimeField(default=timezone.now)
    archived_at = models.DateTimeField(null=True, blank=True)
    starred = models.BooleanField(default=False)
    labels = models.ManyToManyField('Label', blank=True, related_name='emails')
    notified = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.subject} ({self.sender} → {self.recipient})"

class ContactAdminRequest(models.Model):
    email = models.EmailField(blank=True, null=True)
    alt_contact = models.CharField(max_length=255, blank=True, null=True)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    handled = models.BooleanField(default=False)
    def __str__(self):
        return f"ContactAdminRequest from {self.email or 'Unknown'} at {self.created_at}"

class Notification(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='notifications')
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)
    def __str__(self):
        return f"Notification for {self.user.email}: {self.message[:30]}..."
