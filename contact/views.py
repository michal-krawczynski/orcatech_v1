from rest_framework import generics, status, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import ValidationError
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from .models import ContactSubmission, ContactComment
from .serializers import ContactSubmissionSerializer, ContactCommentSerializer

class ContactSubmissionListView(generics.ListAPIView):
    """
    GET: List all contact submissions.
    """
    queryset = ContactSubmission.objects.all().order_by('-created_at')
    serializer_class = ContactSubmissionSerializer
    permission_classes = [permissions.IsAuthenticated]


class ContactSubmissionDetailView(generics.RetrieveAPIView):
    """
    GET: Retrieve a specific contact submission.
    """
    queryset = ContactSubmission.objects.all()
    serializer_class = ContactSubmissionSerializer
    permission_classes = [permissions.IsAuthenticated]


class ContactCommentCreateView(generics.CreateAPIView):
    """
    POST: Create a new comment for a contact submission.
    """
    serializer_class = ContactCommentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        contact_submission_id = self.kwargs.get('pk')
        try:
            contact_submission = ContactSubmission.objects.get(id=contact_submission_id)
        except ContactSubmission.DoesNotExist:
            raise ValidationError({'detail': 'Contact submission does not exist.'})

        serializer.save(contact_submission=contact_submission)


class ContactView(APIView):
    """
    POST: Create a new contact submission and send confirmation email.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        form_data = request.data
        serializer = ContactSubmissionSerializer(data=form_data)
        if serializer.is_valid():
            submission = serializer.save()

            # Send confirmation email
            try:
                self.send_confirmation_email(submission)
            except Exception as e:
                return Response({
                    'error': 'An error occurred while sending the confirmation email.',
                    'details': str(e)
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            return Response({
                'message': 'Submission successfully created!',
                'submission_id': submission.id
            }, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def send_confirmation_email(self, submission):
        """
        Send a confirmation email to the user.
        """
        email_content = render_to_string('email_templates/confirmation_email.html', {
            'name': submission.name,
            'message': submission.message,
        })

        send_mail(
            subject='Potwierdzenie zgłoszenia kontaktowego',
            message='',
            html_message=email_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[submission.email],
            fail_silently=False,
        )

class UpdateContactStatusView(APIView):
    """
    Endpoint for updating the status of a contact submission.
    """
    def patch(self, request, pk):
        try:
            contact_submission = ContactSubmission.objects.get(pk=pk)
        except ContactSubmission.DoesNotExist:
            return Response({'error': 'Contact submission not found.'}, status=status.HTTP_404_NOT_FOUND)

        new_status = request.data.get('status')
        if new_status not in dict(ContactSubmission.STATUS_CHOICES):
            return Response({'error': 'Invalid status.'}, status=status.HTTP_400_BAD_REQUEST)

        contact_submission.status = new_status
        contact_submission.save()

        serializer = ContactSubmissionSerializer(contact_submission)
        return Response(serializer.data, status=status.HTTP_200_OK)