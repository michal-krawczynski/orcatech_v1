from django.urls import reverse
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase, APIClient
from .models import Portfolio, GalleryImage
from blog.models import Post
from services.models import Service
from .serializers import PortfolioSerializer, GalleryImageSerializer
import tempfile
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
import io

User = get_user_model()


def create_test_image():
    """Helper function to create a test image."""
    image = Image.new('RGB', (100, 100), color='red')
    tmp_file = io.BytesIO()
    image.save(tmp_file, format='JPEG')
    tmp_file.seek(0)
    return SimpleUploadedFile('test.jpg', tmp_file.read(), content_type='image/jpeg')


class PortfolioAPITestCase(APITestCase):
    def setUp(self):
        # Tworzenie użytkowników
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client = APIClient()

        # Tworzenie portfolia
        self.portfolio = Portfolio.objects.create(
            title='Test Portfolio',
            description='This is a test portfolio.',
            author=self.user,
            main_image=create_test_image()
        )

        # Tworzenie galerii zdjęć
        self.gallery_image = GalleryImage.objects.create(
            portfolio=self.portfolio,
            image=create_test_image(),
            caption='Test Image'
        )

        # Tworzenie postów blogowych
        self.post = Post.objects.create(
            title='Test Post',
            content='This is a test blog post.',
            author=self.user
        )

        # Tworzenie usług
        self.service = Service.objects.create(
            name='Test Service',
            description='This is a test service.'
        )

    def test_portfolio_list(self):
        """Testowanie listy portfolio z limitem."""
        url = reverse('portfolio-list')
        response = self.client.get(url, {'limit': 1})
        portfolios = Portfolio.objects.all().order_by('-created_at')[:1]
        serializer = PortfolioSerializer(portfolios, many=True)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, serializer.data)

    def test_portfolio_detail(self):
        """Testowanie szczegółów portfolio."""
        url = reverse('portfolio-detail', args=[self.portfolio.id])
        response = self.client.get(url)
        portfolio = Portfolio.objects.get(id=self.portfolio.id)
        serializer = PortfolioSerializer(portfolio)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, serializer.data)

    def test_portfolio_create_unauthenticated(self):
        """Testowanie tworzenia portfolio bez uwierzytelnienia."""
        url = reverse('portfolio-create')
        data = {
            'title': 'New Portfolio',
            'description': 'Description for new portfolio.',
            'main_image': create_test_image()
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_portfolio_create_authenticated(self):
        """Testowanie tworzenia portfolio z uwierzytelnieniem."""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('portfolio-create')
        data = {
            'title': 'New Portfolio',
            'description': 'Description for new portfolio.',
            'main_image': create_test_image()
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Portfolio.objects.count(), 2)
        self.assertEqual(Portfolio.objects.get(id=response.data['id']).author, self.user)

    def test_gallery_image_create_unauthenticated(self):
        """Testowanie dodawania zdjęcia do galerii bez uwierzytelnienia."""
        url = reverse('portfolio-gallery-create')
        data = {
            'portfolio': self.portfolio.id,
            'image': create_test_image(),
            'caption': 'Another Test Image'
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_gallery_image_create_authenticated(self):
        """Testowanie dodawania zdjęcia do galerii z uwierzytelnieniem."""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('portfolio-gallery-create')
        data = {
            'portfolio': self.portfolio.id,
            'image': create_test_image(),
            'caption': 'Another Test Image'
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(GalleryImage.objects.count(), 2)
        self.assertEqual(GalleryImage.objects.get(id=response.data['id']).portfolio, self.portfolio)

    def test_gallery_image_create_invalid_portfolio(self):
        """Testowanie dodawania zdjęcia do nieistniejącego portfolio."""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('portfolio-gallery-create')
        data = {
            'portfolio': 999,  # Nieistniejące ID
            'image': create_test_image(),
            'caption': 'Invalid Portfolio Image'
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('portfolio', response.data)

    def test_search_no_query(self):
        """Testowanie wyszukiwania bez zapytania."""
        url = reverse('search')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])

    def test_search_with_query(self):
        """Testowanie wyszukiwania z zapytaniem."""
        url = reverse('search')
        response = self.client.get(url, {'q': 'Test'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('blogs', response.data)
        self.assertIn('portfolios', response.data)
        self.assertIn('services', response.data)

        # Sprawdzenie blogów
        self.assertEqual(len(response.data['blogs']), 1)
        self.assertEqual(response.data['blogs'][0]['title'], self.post.title)

        # Sprawdzenie portfolio
        self.assertEqual(len(response.data['portfolios']), 1)
        self.assertEqual(response.data['portfolios'][0]['title'], self.portfolio.title)

        # Sprawdzenie usług
        self.assertEqual(len(response.data['services']), 1)
        self.assertEqual(response.data['services'][0]['name'], self.service.name)

    def test_search_partial_query(self):
        """Testowanie wyszukiwania z częściowym dopasowaniem."""
        url = reverse('search')
        response = self.client.get(url, {'q': 'Test Portfolio'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('portfolios', response.data)
        self.assertEqual(len(response.data['portfolios']), 1)
        self.assertEqual(response.data['portfolios'][0]['title'], self.portfolio.title)

    def test_search_case_insensitive(self):
        """Testowanie wyszukiwania niezależnie od wielkości liter."""
        url = reverse('search')
        response = self.client.get(url, {'q': 'test'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['blogs']), 1)
        self.assertEqual(len(response.data['portfolios']), 1)
        self.assertEqual(len(response.data['services']), 1)

    def test_search_no_results(self):
        """Testowanie wyszukiwania bez wyników."""
        url = reverse('search')
        response = self.client.get(url, {'q': 'NonExistentQuery'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['blogs']), 0)
        self.assertEqual(len(response.data['portfolios']), 0)
        self.assertEqual(len(response.data['services']), 0)


class PortfolioModelTestCase(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='modeluser', password='testpass123')
        self.portfolio = Portfolio.objects.create(
            title='Model Portfolio',
            description='Description for model portfolio.',
            author=self.user,
            main_image=create_test_image()
        )

    def test_portfolio_str(self):
        """Testowanie reprezentacji stringowej modelu Portfolio."""
        self.assertEqual(str(self.portfolio), 'Model Portfolio')


class GalleryImageModelTestCase(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='galleryuser', password='testpass123')
        self.portfolio = Portfolio.objects.create(
            title='Gallery Portfolio',
            description='Description for gallery portfolio.',
            author=self.user,
            main_image=create_test_image()
        )
        self.gallery_image = GalleryImage.objects.create(
            portfolio=self.portfolio,
            image=create_test_image(),
            caption='Gallery Image Caption'
        )

    def test_gallery_image_str(self):
        """Testowanie reprezentacji stringowej modelu GalleryImage."""
        expected_str = f"Image for {self.portfolio.title}"
        self.assertEqual(str(self.gallery_image), expected_str)
