from rest_framework import serializers


class CamelCaseToSnakeMixin(serializers.Serializer):
    """
    Mixin zamienia camelCase → snake_case w incoming data
    """

    def to_internal_value(self, data):
        snake_data = {self.camel_to_snake(k): v for k, v in data.items()}
        return super().to_internal_value(snake_data)

    @staticmethod
    def camel_to_snake(name):
        import re
        return re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()


class RegisterSerializer(CamelCaseToSnakeMixin, serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=40, allow_blank=True, required=False)
    address = serializers.CharField(max_length=255)
    city = serializers.CharField(max_length=100)
    postal_code = serializers.CharField(max_length=20)
    country = serializers.CharField(max_length=60)
    nip = serializers.CharField(max_length=20, allow_blank=True, required=False)
    password = serializers.CharField(write_only=True)
    password2 = serializers.CharField(write_only=True)

    def validate(self, data):
        if data['password'] != data['password2']:
            raise serializers.ValidationError("Hasła nie są zgodne.")
        return data

class LoginSerializer(serializers.Serializer):
    email    = serializers.EmailField(required=False, allow_blank=True)
    username = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField()

    def validate(self, attrs):
        user = attrs.get('username') or attrs.get('email')
        if not user:
            raise serializers.ValidationError({"email": "Pole wymagane."})
        return {"username": user, "password": attrs["password"]}
