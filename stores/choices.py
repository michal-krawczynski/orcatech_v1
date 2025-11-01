from django.db import models


class LegalForm(models.IntegerChoices):
    SOLE_TRADER = 1, "Działalność gospodarcza"
    LTD = 2, "Spółka z o.o."
    JOINT_STOCK = 3, "Spółka akcyjna"
    FOUNDATION = 4, "Fundacja / stowarzyszenie"


class AddressType(models.IntegerChoices):
    BUSINESS = 1, "Siedziba"
    CORRESPOND = 2, "Korespondencja"


class WebsiteType(models.IntegerChoices):
    MAIN = 1, "Strona główna"
    SHOP = 2, "Sklep"


class PersonRole(models.IntegerChoices):
    OWNER = 1, "Właściciel"
    DIRECTOR = 2, "Członek zarządu"


class BankAccountType(models.IntegerChoices):
    COMPANY = 1, "Rachunek firmowy"
    PERSONAL = 2, "Osobisty (dla JDG)"
