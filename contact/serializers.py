from rest_framework import serializers
from .models import ContactSubmission, ContactComment


class ContactCommentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactComment
        fields = ['id', 'contact_submission', 'content', 'created_at']
        read_only_fields = ['contact_submission', 'created_at']


class ContactSubmissionSerializer(serializers.ModelSerializer):
    comments = ContactCommentSerializer(many=True, read_only=True)

    class Meta:
        model = ContactSubmission
        fields = ['id', 'name', 'email', 'message', 'status', 'created_at', 'comments']
        read_only_fields = ['created_at', 'comments']
