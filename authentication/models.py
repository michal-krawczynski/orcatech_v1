from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin, AbstractUser
from django.db import models
from django.utils.timezone import now



class CustomUserManager(BaseUserManager):
    def create_user(self, email, first_name, last_name, password=None, **extra):
        if not email:
            raise ValueError("Users must have an email address")
        email = self.normalize_email(email)
        user = self.model(
            email=email,
            first_name=first_name,
            last_name=last_name,
            **extra
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, first_name, last_name, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        if not extra["is_staff"] or not extra["is_superuser"]:
            raise ValueError("Superuser must have is_staff=True and is_superuser=True")
        return self.create_user(email, first_name, last_name, password, **extra)


class CustomUser(AbstractBaseUser, PermissionsMixin):
    email       = models.EmailField(unique=True, verbose_name="Email Address")
    first_name  = models.CharField(max_length=50, verbose_name="First Name")
    last_name   = models.CharField(max_length=50, verbose_name="Last Name")
    phone       = models.CharField(max_length=15, blank=True, verbose_name="Phone Number")
    address     = models.CharField(max_length=255, verbose_name="Address")
    city        = models.CharField(max_length=100, verbose_name="City")
    postal_code = models.CharField(max_length=10, verbose_name="Postal Code")
    country     = models.CharField(max_length=100, default="Poland", verbose_name="Country")
    nip         = models.CharField(max_length=15, blank=True, null=True, verbose_name="NIP")

    is_active   = models.BooleanField(default=True, verbose_name="Active")
    is_staff    = models.BooleanField(default=False, verbose_name="Staff")

    objects = CustomUserManager()

    USERNAME_FIELD  = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    def __str__(self):
        return self.email

    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip()



class LoginAttempt(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True)
    email = models.EmailField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(null=True, blank=True)
    success = models.BooleanField()
    timestamp = models.DateTimeField(default=now)

    def __str__(self):
        return f"Login attempt for {self.email or 'Unknown'} on {self.timestamp}"


class KeycloakUser(models.Model):
    keycloak_id = models.CharField(max_length=50, unique=True)
    email = models.EmailField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.email